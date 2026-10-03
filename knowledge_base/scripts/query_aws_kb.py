# -*- coding: utf-8 -*-
"""查询 AWS 知识库: Python312 query_aws_kb.py "AgentCore Runtime invoke 契约" [-k 6]"""
import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
KB = HERE.parent / "aws_kb"
RAG_PKGS = "D:/Tools/py_pkgs/rag_pkgs"
if RAG_PKGS not in sys.path:
    sys.path.insert(0, RAG_PKGS)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("query")
    ap.add_argument("-k", type=int, default=6)
    args = ap.parse_args()

    import numpy as np

    V = np.load(KB / "vectors.npy")
    docs = [json.loads(l) for l in (KB / "chunks.jsonl").open(encoding="utf-8")]

    from sentence_transformers import SentenceTransformer
    meta = json.loads((KB / "vector_meta.json").read_text(encoding="utf-8"))
    model = SentenceTransformer(meta["model"], device="cuda")
    q = model.encode([args.query], normalize_embeddings=True)[0].astype("float32")
    sims = V @ q
    idx = sims.argsort()[::-1][:args.k]
    for i in idx:
        d = docs[int(i)]
        print(f"\n[{float(sims[i]):.3f}] {d['title']}\n  {d['url']}")
        print("  " + d["text"][:400].replace("\n", " "))


if __name__ == "__main__":
    main()
