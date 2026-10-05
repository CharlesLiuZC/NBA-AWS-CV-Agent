"""similar_plays：历史相似回合检索（知识库背景，非本场事实）。"""
from _common import arguments, similar


def handler(event, ctx):
    args = arguments(event)
    desc = str(args.get("desc", ""))
    k = int(args.get("k", 3) or 3)
    hits = [p for p in similar() if any(w in p.get("desc", "") for w in desc.split())]
    hits = (hits + [p for p in similar() if p not in hits])[:k]
    return {"results": hits, "note": "历史背景参考，非本场事实"}
