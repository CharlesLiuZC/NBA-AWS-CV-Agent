"""query_events：按时间窗/类型过滤 CV 事件。"""
from _common import arguments, events


def handler(event, ctx):
    args = arguments(event)
    t0 = float(args.get("t0", 0) or 0)
    t1 = float(args.get("t1", 1e9) or 1e9)
    kind = args.get("kind")
    out = [
        e for e in events()
        if t0 <= float(e.get("t", 0)) <= t1 and (not kind or e.get("kind") == kind)
    ]
    return {"events": out, "count": len(out)}
