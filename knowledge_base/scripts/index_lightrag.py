# -*- coding: utf-8 -*-
"""LightRAG 图层索引(精选子集, glm-4-flash 抽取实体, bge-m3 嵌入)。
可断点续跑: lightrag_data/inserted_ids.json 记录进度。重跑即续。
"""
import os, sys, json, asyncio, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from common import PROC, ROOT, log, load_env

os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")
os.environ.setdefault("HF_HOME", str(ROOT / "models" / "hf"))
os.environ["EMBEDDING_TIMEOUT"] = "600"  # LightRAG 默认 30s, bge-m3 首批不够
os.environ["LLM_TIMEOUT"] = "120"        # flash 正常几秒, 120s 不回就快失败重试
RAG_PKGS = "D:/Tools/py_pkgs/rag_pkgs"  # 2026-10-09: rag_pkgs 版本链断裂(hub/tokenizers ABI), 主环境已装 lightrag-hku+st6.1.0; rag_pkgs 降为末位兜底
if RAG_PKGS not in sys.path:
    sys.path.append(RAG_PKGS)

env = load_env()
GRAPH_CAP = 300
BATCH = 6
SLEEP = 5.0

PATTERNS = ["湖人", "凯尔特人", "塞爾提克", "勇士", "火箭", "马刺", "熱火", "热火", "雄鹿", "公鹿",
            "掘金", "金塊", "76人", "尼克斯", "尼克", "篮网", "籃網", "快船", "快艇", "太阳", "太陽",
            "独行侠", "小牛", "灰熊", "鹈鹕", "鵜鶘", "国王", "开拓者", "拓荒者", "森林狼", "灰狼",
            "雷霆", "爵士", "魔术", "魔術", "老鹰", "老鷹", "黄蜂", "黃蜂", "公牛", "骑士", "騎士",
            "活塞", "奇才", "巫師", "猛龙", "暴龍", "步行者", "溜馬",
            "战术", "戰術", "进攻", "進攻", "防守", "联防", "聯防", "挡拆", "擋拆", "掩护", "掩護",
            "后卫", "後衛", "前锋", "前鋒", "中锋", "中鋒", "教练", "教練", "總教練",
            "解说", "解說", "评述", "轉播", "转播",
            "詹姆斯", "库里", "居里", "杜兰特", "约基奇", "約基治", "东契奇", "東契奇", "当锡",
            "乔丹", "佐敦", "科比", "高比", "姚明", "文班亚马", "字母哥", "恩比德", "塔图姆",
            "哈登", "欧文", "艾榮", "波波维奇", "波波維奇", "科尔", "柯爾", "三角进攻", "普林斯顿"]

def collect():
    import re
    docs = []
    for p in sorted(PROC.rglob("*.md")):
        rel = p.relative_to(PROC).as_posix()
        grp = rel.split("/", 1)[0]
        raw = p.read_text(encoding="utf-8", errors="replace")
        title, body = p.stem, raw
        if raw.startswith("---"):
            end = raw.find("\n---", 3)
            if end > 0:
                m = re.search(r"title: (.+)", raw[4:end])
                if m:
                    title = m.group(1)
                body = raw[end + 4:]
        body = body.strip()
        if len(body) < 250:
            continue
        pri = 0
        if grp in ("seed", "nba_cn"):
            pri = 0
        elif grp in ("tactics_glossary", "enwiki", "bili_tactics", "bing_tactics"):
            pri = 0  # 技战术基础知识优先入图(2026-10-09: 术语表+enwiki战术词条+B站UP战术)
        elif grp == "wikipedia_zh" and any(k in title for k in PATTERNS):
            pri = 1
        elif grp in ("arxiv", "openalex", "doaj", "gutenberg"):
            pri = 2
        else:
            continue
        cap = 20000 if grp == "tactics_glossary" else 6000
        docs.append((pri, -len(body), rel, f"# {title}\n\n{body[:cap]}"))  # 截断表格区, 只留叙述
    docs.sort()
    docs = docs[:GRAPH_CAP]
    log(f"graph tier docs={len(docs)}")
    return docs

async def llm_func(prompt, system_prompt=None, history_messages=None, **kw):
    from openai import AsyncOpenAI
    client = AsyncOpenAI(api_key=env["ZHIPU_API_KEY"], base_url=env["ZHIPU_BASE"],
                         timeout=90, max_retries=0)  # 快失败, 由外层重试
    msgs = []
    if system_prompt:
        msgs.append({"role": "system", "content": system_prompt})
    msgs += (history_messages or [])
    msgs.append({"role": "user", "content": prompt})
    last = None
    for i in range(4):
        try:
            r = await client.chat.completions.create(model=env.get("ZHIPU_MODEL", "glm-4-flash"),
                                                     messages=msgs, temperature=0.2, stream=True)
            parts = []
            async for ev in r:  # 流式收, 避免非流式长生成被网关挂死
                if ev.choices and ev.choices[0].delta and ev.choices[0].delta.content:
                    parts.append(ev.choices[0].delta.content)
            text = "".join(parts).strip()
            if text:
                return text
            last = RuntimeError("empty stream")
        except Exception as e:
            last = e
            await asyncio.sleep(3 * (i + 1))
    raise RuntimeError(f"LLM failed: {last}")

_emb = None
async def embed_func(texts):
    global _emb
    import numpy as np
    if _emb is None:
        from sentence_transformers import SentenceTransformer
        _emb = SentenceTransformer("BAAI/bge-m3", device="cuda")
    vecs = await asyncio.to_thread(
        lambda: _emb.encode(list(texts), batch_size=16, normalize_embeddings=True))
    return np.asarray(vecs, dtype="float32")

async def main():
    from lightrag import LightRAG
    from lightrag.utils import EmbeddingFunc
    await embed_func(["warmup"])  # 预热 bge-m3, 避免首批超时
    log("[warmup] embedding model ready")
    docs = collect()
    state_f = ROOT / "lightrag_data" / "inserted_ids.json"
    state_f.parent.mkdir(parents=True, exist_ok=True)
    done = set(json.loads(state_f.read_text(encoding="utf-8"))) if state_f.exists() else set()
    todo = [d for d in docs if d[2] not in done]
    log(f"todo={len(todo)} done={len(done)}")
    if not todo:
        log("[DONE] nothing to insert")
        return
    rag = LightRAG(
        working_dir=str(ROOT / "lightrag_data"),
        llm_model_func=llm_func,
        llm_model_max_async=3,  # 流式下并发3安全, 提升吞吐
        entity_extract_max_gleaning=0,  # 关闭二轮抽取, 调用量减半
        embedding_func=EmbeddingFunc(embedding_dim=1024, max_token_size=8192, func=embed_func),
        chunk_token_size=1100,
    )
    init = getattr(rag, "initialize_storages", None)
    if init:
        await init()
    n = 0
    try:
        for i in range(0, len(todo), BATCH):
            batch = todo[i:i + BATCH]
            try:
                texts = [d[3] for d in batch]
                ains = getattr(rag, "ainsert", None)
                if ains:
                    await ains(texts)
                else:
                    await asyncio.to_thread(rag.insert, texts)
                for d in batch:
                    done.add(d[2])
                state_f.write_text(json.dumps(sorted(done)), encoding="utf-8")
                n += len(batch)
                log(f"[inserted] {n}/{len(todo)} (total done {len(done)})")
            except Exception as e:
                log(f"[batch FAIL] {e} -- save state & continue")
                state_f.write_text(json.dumps(sorted(done)), encoding="utf-8")
            await asyncio.sleep(SLEEP)
    finally:
        fin = getattr(rag, "finalize_storages", None)
        if fin:
            await fin()
    log(f"[DONE] inserted={n}")

if __name__ == "__main__":
    asyncio.run(main())
