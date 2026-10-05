"""official_metric：官方深度赛场指标（赛季档案：xFG%/Gravity/Leverage）。"""
from _common import arguments, official


def handler(event, ctx):
    args = arguments(event)
    metric = str(args.get("metric", "")).lower()
    player = args.get("player")
    data = official().get("players", {})
    if player:
        for key, val in data.items():
            if str(player) in key:
                return {"player": key, "metrics": val}
        return {"player": player, "metrics": None, "note": "official.json 无此球员（诚实返回空，不编造）"}
    rows = [
        {"player": k, "metric": metric or "all", "value": v.get(metric) if metric else v}
        for k, v in data.items()
    ]
    rows.sort(key=lambda r: (r["value"] is not None, r["value"] or 0), reverse=True)
    return {"metric": metric, "players": rows[:20]}
