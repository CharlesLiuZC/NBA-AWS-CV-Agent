# -*- coding: utf-8 -*-
"""AWS 文档向量库: aws_kb/raw/**/*.json -> aws_kb/{chunks.jsonl,vectors.npy,vector_meta.json}
用法: anaconda python build_aws_kb.py   (4070 GPU 加速嵌入)
"""
import json
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent          # knowledge_base/scripts
KB = HERE.parent                                 # knowledge_base/
AWS_KB = KB / "aws_kb"
RAW = AWS_KB / "raw"

os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")
os.environ.setdefault("HF_HOME", str(KB / "models" / "hf"))
sys.path.insert(0, str(HERE))
RAG_PKGS = "D:/Tools/py_pkgs/rag_pkgs"
if RAG_PKGS not in sys.path:
    sys.path.insert(0, RAG_PKGS)

CHUNK, OVERLAP = 700, 120
MODEL = str(KB / "models" / "bge-m3")


def chunks_of(text: str, header: str):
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

    docs = []
    for p in sorted(RAW.rglob("*.json")):
        d = json.loads(p.read_text(encoding="utf-8"))
        title = d.get("title") or p.stem
        url = d.get("url", "")
        text = d.get("text", "").strip()
        if len(text) < 300:
            continue
        header = f"[{title}] ({url})"
        for c in chunks_of(text, header):
            docs.append({"doc": str(p.relative_to(RAW)), "title": title, "url": url, "text": c})
    print(f"chunks={len(docs)}")
    if not docs:
        return

    model = SentenceTransformer(MODEL, device="cuda")
    vecs = []
    B = 16
    for i in range(0, len(docs), B):
        vs = model.encode([d["text"] for d in docs[i:i + B]], batch_size=B,
                          normalize_embeddings=True, show_progress_bar=False)
        vecs.append(np.asarray(vs, dtype="float32"))
        if i % (B * 40) == 0:
            print(f"  embed {i}/{len(docs)}")
    V = np.vstack(vecs)
    np.save(AWS_KB / "vectors.npy", V)
    with (AWS_KB / "chunks.jsonl").open("w", encoding="utf-8") as w:
        for d in docs:
            w.write(json.dumps(d, ensure_ascii=False) + "\n")
    (AWS_KB / "vector_meta.json").write_text(json.dumps(
        {"model": MODEL, "dim": int(V.shape[1]), "chunks": len(docs),
         "normalized": True, "metric": "cosine", "source": "docs.aws.amazon.com + strandsagents.com"},
        ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[DONE] vectors {V.shape} -> aws_kb/")


if __name__ == "__main__":
    main()
