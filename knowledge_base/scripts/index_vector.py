# -*- coding: utf-8 -*-
"""全量向量索引: processed/**/*.md -> chunks.jsonl + vectors.npy (bge-m3 / GPU)"""
import sys, os, json, re, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from common import PROC, ROOT, log

os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")
os.environ.setdefault("HF_HOME", str(ROOT / "models" / "hf"))
RAG_PKGS = "D:/Tools/py_pkgs/rag_pkgs"
if RAG_PKGS not in sys.path:
    sys.path.insert(0, RAG_PKGS)

CHUNK, OVERLAP = 700, 120
LOCAL_MODEL = ROOT / "models" / "bge-m3"
MODEL_NAME = str(LOCAL_MODEL) if LOCAL_MODEL.exists() else "BAAI/bge-m3"

def chunks_of(text, header):
    paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    out, cur = [], ""
    for p in paras:
        if len(cur) + len(p) + 1 <= CHUNK:
            cur = (cur + "\n" + p).strip()
        else:
            if cur:
                out.append(cur)
            while len(p) > CHUNK:
                out.append(p[:CHUNK])
                p = p[CHUNK - OVERLAP:]
            cur = p
    if cur:
        out.append(cur)
    return [f"{header}\n{c}" for c in out]

def main():
    import numpy as np
    from sentence_transformers import SentenceTransformer
    _cpu_model = None
    docs = []
    for p in sorted(PROC.rglob("*.md")):
        rel = p.relative_to(PROC).as_posix()
        raw = p.read_text(encoding="utf-8", errors="replace")
        body = raw
        title = p.stem
        if raw.startswith("---"):
            end = raw.find("\n---", 3)
            if end > 0:
                head = raw[4:end]
                m = re.search(r"title: (.+)", head)
                if m:
                    title = m.group(1)
                body = raw[end + 4:]
        body = body.strip()
        if len(body) < 200:
            continue
        header = f"[{title}] ({rel})"
        for c in chunks_of(body, header):
            docs.append({"doc": rel, "title": title, "text": c})
    log(f"chunks={len(docs)}")
    model = SentenceTransformer(MODEL_NAME, device="cuda")
    vecs = []
    B = 16
    import time as _time
    for i in range(0, len(docs), B):
        texts = [d["text"] for d in docs[i:i + B]]
        vs = None
        for attempt in range(3):  # 与 LightRAG 图层进程共存, 显存争抢时重试+CPU兜底
            try:
                vs = model.encode(texts, batch_size=B, normalize_embeddings=True, show_progress_bar=False)
                break
            except Exception as e:
                log(f"  [embed retry {attempt}] {repr(e)[:120]}")
                _time.sleep(20)
        if vs is None:
            try:
                if _cpu_model is None:
                    _cpu_model = SentenceTransformer(MODEL_NAME, device="cpu")
                vs = _cpu_model.encode(texts, batch_size=8, normalize_embeddings=True, show_progress_bar=False)
                log(f"  [fallback cpu] batch {i}")
            except Exception as e:
                log(f"  [skip batch {i}] {repr(e)[:120]}")
                vs = np.zeros((len(texts), 1024), dtype="float32")
        vecs.append(np.asarray(vs, dtype="float32"))
        if i % (B * 20) == 0:
            log(f"  embed {i}/{len(docs)}")
    V = np.vstack(vecs)
    np.save(ROOT / "vectors.npy", V)
    with (ROOT / "chunks.jsonl").open("w", encoding="utf-8") as w:
        for d in docs:
            w.write(json.dumps(d, ensure_ascii=False) + "\n")
    (ROOT / "vector_meta.json").write_text(json.dumps(
        {"model": MODEL_NAME, "dim": int(V.shape[1]), "chunks": len(docs),
         "normalized": True, "metric": "cosine"}, ensure_ascii=False, indent=2), encoding="utf-8")
    log(f"[DONE] vectors {V.shape} -> vectors.npy / chunks.jsonl")

if __name__ == "__main__":
    main()
