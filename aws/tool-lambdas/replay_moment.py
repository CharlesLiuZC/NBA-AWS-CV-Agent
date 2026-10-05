"""replay_moment：某时刻的回放上下文。"""
from _common import arguments, moments


def handler(event, ctx):
    args = arguments(event)
    t = float(args.get("t", 0) or 0)
    data = moments().get(str(t)) or moments().get(t) or {}
    if not data:  # 就近取 ±1s 内最近的时刻键
        best, best_d = None, 1.0
        for k, v in moments().items():
            try:
                d = abs(float(k) - t)
            except (TypeError, ValueError):
                continue
            if d <= best_d:
                best, best_d = v, d
        data = best or {}
    return {"t": t, "context": data}
