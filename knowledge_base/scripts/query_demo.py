# -*- coding: utf-8 -*-
"""查询 demo: 向量层(全量) + 图层(LightRAG mix 模式)。"""
import os, sys, json, pathlib, asyncio
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from common import ROOT, log

os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")
os.environ.setdefault("HF_HOME", str(ROOT / "models" / "hf"))
RAG_PKGS = "D:/Tools/py_pkgs/rag_pkgs"
if RAG_PKGS not in sys.path:
    sys.path.insert(0, RAG_PKGS)

QUERIES = [
    "火箭队的战术风格和人员配置有什么特点？",
    "三角进攻的要点和适用阵容是什么？",
    "大前锋在现代NBA的定位发生了什么变化？",
    "中文NBA解说和美式解说的风格差异是什么？",
]

def vector_search(query, topk=6):
    import numpy as np
    from sentence_transformers import SentenceTransformer
    V = np.load(ROOT / "vectors.npy")
    docs = [json.loads(l) for l in (ROOT / "chunks.jsonl").open(encoding="utf-8")]
    meta = json.loads((ROOT / "vector_meta.json").read_text(encoding="utf-8"))
    model = SentenceTransformer(meta["model"], device="cuda")
    q = model.encode([query], normalize_embeddings=True)[0].astype("float32")
    sims = V @ q
    idx = sims.argsort()[::-1][:topk]
    return [(float(sims[i]), docs[i]) for i in idx]

async def graph_answer(query):
    from lightrag import LightRAG
    from lightrag.utils import EmbeddingFunc
    import numpy as np, asyncio
    from common import load_env
    env = load_env()

    async def llm_func(prompt, system_prompt=None, history_messages=None, **kw):
        from openai import AsyncOpenAI
        client = AsyncOpenAI(api_key=env["ZHIPU_API_KEY"], base_url=env["ZHIPU_BASE"])
        msgs = ([{"role": "system", "content": system_prompt}] if system_prompt else []) \
            + (history_messages or []) + [{"role": "user", "content": prompt}]
        r = await client.chat.completions.create(model=env.get("ZHIPU_MODEL", "glm-4-flash"),
                                                 messages=msgs, temperature=0.3)
        return r.choices[0].message.content

    _emb = None
    async def embed_func(texts):
        nonlocal _emb
        if _emb is None:
            from sentence_transformers import SentenceTransformer
            _emb = SentenceTransformer("BAAI/bge-m3", device="cuda")
        vecs = await asyncio.to_thread(
            lambda: _emb.encode(list(texts), batch_size=16, normalize_embeddings=True))
        return np.asarray(vecs, dtype="float32")

    rag = LightRAG(working_dir=str(ROOT / "lightrag_data"), llm_model_func=llm_func,
                   embedding_func=EmbeddingFunc(embedding_dim=1024, max_token_size=8192, func=embed_func))
    await rag.initialize_storages()
    try:
        from lightrag import QueryParam
        return await rag.aquery(query, param=QueryParam(mode="mix"))
    finally:
        await rag.finalize_storages()

def main():
    only = sys.argv[1] if len(sys.argv) > 1 else None
    for q in (only and [only]) or QUERIES:
        log("\n" + "=" * 72)
        log(f"Q: {q}")
        log("-" * 72)
        try:
            for score, d in vector_search(q):
                log(f"[vec {score:.3f}] {d['title']}  ({d['doc']})")
                log("   " + d["text"][:180].replace("\n", " "))
        except FileNotFoundError:
            log("向量索引不存在, 先跑 index_vector.py")
        log("-" * 72)
        try:
            import asyncio
            ans = asyncio.run(graph_answer(q))
            log("[graph mix 回答]")
            log(ans)
        except Exception as e:
            log(f"[graph skip] {e}")

if __name__ == "__main__":
    main()
