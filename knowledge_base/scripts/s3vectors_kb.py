"""Push basketball KB (85,730 bge-m3 vectors) into S3 Vectors.

Usage:
  python kb_to_s3vectors.py create-index
  python kb_to_s3vectors.py upload [--workers N]
  python kb_to_s3vectors.py query "查询句" [--topk 5]
"""
import argparse
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import numpy as np
import boto3
from boto3.dynamodb.types import Binary  # not used; placeholder removed below

ROOT = Path(r"D:/Desktop/NBA AWS/knowledge_base")
BUCKET = "nba-basketball-kb-489230204058"
INDEX = "basketball-corpus-v1"
REGION = "us-east-1"
BATCH = 500
TEXT_CAP = 400  # metadata is filterable by default: total must stay <=2048 bytes
TITLE_CAP = 60

SESSION = boto3.Session(profile_name="nba", region_name=REGION)
CLI = SESSION.client("s3vectors")


def create_index():
    try:
        r = CLI.create_index(
            vectorBucketName=BUCKET,
            indexName=INDEX,
            dataType="float32",
            dimension=1024,
            distanceMetric="cosine",
        )
        print("index created:", r.get("indexArn"))
    except CLI.exceptions.ConflictException:
        print("index already exists")


def load_metadata():
    metas = []
    with open(ROOT / "chunks.jsonl", encoding="utf-8") as f:
        for i, line in enumerate(f):
            d = json.loads(line)
            metas.append(
                {
                    "doc": d["doc"],
                    "title": d.get("title", "")[:TITLE_CAP],
                    "line": i,
                    "text": d.get("text", "")[:TEXT_CAP],
                }
            )
    return metas


def list_all_keys():
    keys = set()
    token = None
    while True:
        kw = {"vectorBucketName": BUCKET, "indexName": INDEX, "maxResults": 500}
        if token:
            kw["nextToken"] = token
        r = CLI.list_vectors(**kw)
        keys.update(v["key"] for v in r.get("vectors", []))
        token = r.get("nextToken")
        if not token:
            return keys


def repair():
    """Re-upload only vectors whose keys are missing (failed batches)."""
    vecs = np.load(ROOT / "vectors.npy", mmap_mode="r")
    metas = load_metadata()
    n = vecs.shape[0]
    existing = list_all_keys()
    print(f"existing keys in index: {len(existing)} / {n}")
    missing = [i for i in range(n) if f"c{i:06d}" not in existing]
    print(f"missing: {len(missing)}")
    t0 = time.time()
    done = 0
    failed = []

    def job(keys_idx):
        payload = []
        for j in keys_idx:
            payload.append(
                {
                    "key": f"c{j:06d}",
                    "data": {"float32": [round(float(x), 5) for x in vecs[j]]},
                    "metadata": metas[j],
                }
            )
        for attempt in range(5):
            try:
                CLI.put_vectors(vectorBucketName=BUCKET, indexName=INDEX, vectors=payload)
                return len(keys_idx), None
            except Exception as e:  # noqa: BLE001
                if "ValidationException" in str(e):
                    return 0, f"{keys_idx[0]}: {e}"[:200]
                time.sleep(2**attempt)
                err = e
        return 0, f"{keys_idx[0]}: {err}"[:200]

    groups = [missing[i:i + BATCH] for i in range(0, len(missing), BATCH)]
    with ThreadPoolExecutor(max_workers=6) as pool:
        for f in as_completed([pool.submit(job, g) for g in groups]):
            cnt, err = f.result()
            if err:
                failed.append(err)
            else:
                done += cnt
            print(f"  progress done={done} failed={len(failed)}", flush=True)
    print(f"REPAIR DONE {done}/{len(missing)} in {time.time()-t0:.0f}s failed={len(failed)}")
    for e in failed[:5]:
        print("FAIL", e)
    return 0 if not failed else 1


def upload(workers: int):
    vecs = np.load(ROOT / "vectors.npy", mmap_mode="r")
    metas = load_metadata()
    assert len(metas) == vecs.shape[0], (len(metas), vecs.shape)
    n = vecs.shape[0]
    print(f"uploading {n} vectors, dim={vecs.shape[1]}, batch={BATCH}, workers={workers}")

    t0 = time.time()
    done = 0
    failed = []

    def job(bi: int):
        lo = bi * BATCH
        hi = min(lo + BATCH, n)
        payload = []
        for j in range(lo, hi):
            payload.append(
                {
                    "key": f"c{j:06d}",
                    "data": {"float32": [round(float(x), 5) for x in vecs[j]]},
                    "metadata": metas[j],
                }
            )
        for attempt in range(6):
            try:
                CLI.put_vectors(vectorBucketName=BUCKET, indexName=INDEX, vectors=payload)
                return bi, hi - lo, None
            except Exception as e:  # noqa: BLE001 - retry any throttling/service error
                time.sleep(2**attempt)
                err = e
        return bi, 0, str(err)

    nbatches = (n + BATCH - 1) // BATCH
    pool = ThreadPoolExecutor(max_workers=workers)
    futures = [pool.submit(job, b) for b in range(nbatches)]
    done = 0
    for f in as_completed(futures):
        bi, cnt, err = f.result()
        if err:
            failed.append((bi, err))
        done += cnt
        if done % 5000 < BATCH:
            rate = done / max(time.time() - t0, 1)
            print(f"  {done}/{n} ({rate:.0f} vec/s) failed={len(failed)}", flush=True)
    print(f"DONE {done}/{n} in {time.time()-t0:.0f}s, failed_batches={len(failed)}")
    for bi, err in failed[:5]:
        print("FAIL batch", bi, err[:300])
    pool.shutdown()
    return 0 if not failed else 1


def query(q: str, topk: int):
    from sentence_transformers import SentenceTransformer

    model = SentenceTransformer(str(ROOT / "models" / "bge-m3"))
    qv = model.encode([q], normalize_embeddings=True)[0]
    t0 = time.time()
    r = CLI.query_vectors(
        vectorBucketName=BUCKET,
        indexName=INDEX,
        queryVector={"float32": [round(float(x), 5) for x in qv]},
        topK=topk,
        returnMetadata=True,
    )
    dt = (time.time() - t0) * 1000
    print(f"query={q!r}  S3Vectors latency={dt:.0f}ms  (embed excluded)")
    for rank, h in enumerate(r.get("vectors", []), 1):
        m = h.get("metadata", {})
        print(f"  #{rank} [{m.get('doc')}] {m.get('title')} (line={m.get('line')})")
        print(f"    {m.get('text','')[:120].replace(chr(10),' ')}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["create-index", "upload", "repair", "query"])
    ap.add_argument("q", nargs="?", default="")
    ap.add_argument("--topk", type=int, default=5)
    ap.add_argument("--workers", type=int, default=6)
    a = ap.parse_args()
    if a.cmd == "create-index":
        create_index()
    elif a.cmd == "upload":
        sys.exit(upload(a.workers))
    elif a.cmd == "repair":
        sys.exit(repair())
    else:
        query(a.q, a.topk)
