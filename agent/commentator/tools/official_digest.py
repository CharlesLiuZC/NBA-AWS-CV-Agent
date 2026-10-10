# -*- coding: utf-8 -*-
"""official_digest — NBA 官方档案层直读工具(2026-10-07 全量版 digest)。

数据源: NBA 官方数据知识库 digest/ 层(美国官方 stats.nba.com 152 数据集 +
中国官方 api.nba.cn Gravity/xFG/Leverage 榜单,两队过滤)。

话语纪律: 本工具返回的是 **O 官方档案层**(赛季聚合口径),不是本场实测;
解说引用时必须区分 "赛季档案" 与 "本回合实测" 两层口径。
"""
import json
from pathlib import Path

from ..compat import tool

# 容器内=/app/digest(镜像 COPY); 本地开发=仓库 data/ 下全量包
_CANDIDATES = [
    Path(__file__).resolve().parents[3] / "digest",
    Path("/app/digest"),
    Path(__file__).resolve().parents[3] / "data" / "nba_official"
    / "NBA官方数据知识库_2026-10-07" / "digest",
]

# 指标名(含中文别名) -> digest 文件
NAME_MAP = {
    "gravity": "official_gravity.json", "引力": "official_gravity.json",
    "xfg": "official_xfg.json", "投篮难度": "official_xfg.json", "预期命中率": "official_xfg.json",
    "leverage": "official_leverage.json", "关键度": "official_leverage.json",
    "base": "players_base.json", "传统统计": "players_base.json",
    "advanced": "players_advanced.json",
    "drives": "tracking_Drives.json", "突破": "tracking_Drives.json",
    "speed": "tracking_SpeedDistance.json", "移动": "tracking_SpeedDistance.json",
    "catch": "tracking_CatchShoot.json", "接球投": "tracking_CatchShoot.json",
    "pullup": "tracking_PullUpShot.json", "运球后投": "tracking_PullUpShot.json",
    "passing": "tracking_Passing.json", "传球": "tracking_Passing.json",
    "touches": "tracking_Possessions.json", "触球": "tracking_Possessions.json",
    "defense": "tracking_Defense.json",
    "rebounding": "tracking_Rebounding.json",
    "efficiency": "tracking_Efficiency.json",
    "hustle": "hustle_player.json",
    "clutch": "clutch_player_L5.json", "关键球": "clutch_player_L5.json",
    "shot_zones": "shot_zones.json", "投篮分区": "shot_zones.json", "分区": "shot_zones.json",
    "rim": "defend_rim.json", "护框": "defend_rim.json",
    "本场": "game_20261009_china.json", "boxscore": "game_20261009_china.json", "pbp": "game_20261009_china.json", "赛果": "game_20261009_china.json",
}


def _digest_dir() -> Path | None:
    for c in _CANDIDATES:
        if c.is_dir():
            return c
    return None


@tool
def official_digest(name: str, scope: str = "") -> str:
    """查询 NBA 官方档案层数据( Gravity 引力榜 / xFG 投篮难度 / Leverage 关键度 /
    突破/接球投/运球后投/传球/触球/护框/ hustle /关键球/投篮分区等,2026-10-07 全量版,
    火箭 vs 独行侠两队过滤)。返回 O官方档案层(赛季口径,非本场实测);查不到返回 null,禁编造。

    Args:
        name: 指标名(中英文均可),如 "Gravity"、"xFG"、"投篮分区"
        scope: 可选球员/球队过滤(中文名或英文名片段),空=返回全部行
    """
    d = _digest_dir()
    if d is None:
        return json.dumps({"metric": name, "value": None,
                           "note": "digest 数据目录不可用(镜像未打包或路径缺失)"},
                          ensure_ascii=False)
    key = name.strip().lower()
    fname = NAME_MAP.get(key)
    if fname is None:  # 模糊回退:名字片段直接匹配文件名
        for k, v in NAME_MAP.items():
            if k in key or key in k:
                fname = v
                break
    if fname is None:
        avail = sorted({v for v in NAME_MAP.values()})
        return json.dumps({"metric": name, "value": None,
                           "note": f"未知指标;可用: {avail[:12]}"},
                          ensure_ascii=False)
    fp = d / fname
    if not fp.exists():
        return json.dumps({"metric": name, "value": None,
                           "note": f"digest 文件缺失: {fname}"}, ensure_ascii=False)
    doc = json.loads(fp.read_text(encoding="utf-8"))
    rows = doc.get("rows")
    if rows is None:
        # game_20261009_china.json 单场结构: teams[].players[] 展平为行(附队名)
        rows = []
        for _t in doc.get("teams") or []:
            for _p in _t.get("players") or []:
                rows.append({"team": _t.get("team"), **_p})
        if not rows and doc.get("key_plays"):
            rows = doc["key_plays"]
    if rows is None:
        rows = doc if isinstance(doc, list) else []
    meta = doc.get("meta", {}) if isinstance(doc, dict) else {}
    if scope:
        s = scope.strip().lower()
        rows = [r for r in rows
                if s in json.dumps(r, ensure_ascii=False).lower()]
    return json.dumps({
        "metric": name,
        "layer": "O官方档案层(赛季口径)",
        "source": meta.get("source", fname),
        "count": len(rows),
        "rows": rows[:8],
    }, ensure_ascii=False)
