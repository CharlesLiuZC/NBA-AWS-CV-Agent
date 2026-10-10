# -*- coding: utf-8 -*-
"""
画面局势读取（Situation Reader）
═══════════════════════════════════════════════════════════════════════════
从「一帧（或一段）场上状态」里读出**可被可视化表达的事实**。

设计原则：**只读事实，不做判断**。判断交给 chooser.py 与 Agent。
每个函数返回的都是可验证的几何/运动量（距离、角度、夹角、通视性），
而不是"好/坏"这类主观结论——这样 Agent 才能自己下结论，也才能解释给观众听。

输入 Scene 的坐标一律**米制球场坐标**（原点在左下角，见 court.py）。

对应附件图的三个场景，本模块直接支撑：
    图 1  球迹抛弧 + 距离 + xFG%     → shot_context()
    图 2  骨骼视线，防守人没回头      → gaze_mismatch()
    图 3  传球路线箭头               → pass_lanes()
"""

import math
from dataclasses import dataclass, field

from court import (COURT_LEN, COURT_WID, HOOPS, dist_to_hoop, nearest_hoop,
                   is_three, is_interior, zone_of, INTERIOR_RADIUS)


@dataclass
class P:
    """一名场上球员的瞬时状态。"""
    tid: str                      # track id
    team: str                     # 'HOU' / 'DAL'
    x: float
    y: float
    name: str = ""                # 已知身份时填（如 "火箭7 凯文·杜兰特"）
    has_ball: bool = False
    vx: float = 0.0               # 速度分量（米/秒）
    vy: float = 0.0
    gaze_deg: float = None        # 视线朝向（度，0=+x 方向，逆时针）
    facing_deg: float = None      # 身体朝向
    height_m: float = 1.98

    @property
    def speed(self):
        return math.hypot(self.vx, self.vy)

    @property
    def pos(self):
        return (self.x, self.y)


@dataclass
class Scene:
    players: list = field(default_factory=list)
    ball: tuple = None            # (x, y) 球的位置；None = 未知
    t: float = 0.0                # 视频秒
    hoop: str = "left"
    score: tuple = None           # (home, away)
    period: int = None
    clock: float = None           # 本节剩余秒
    shot_clock: float = None
    shot_in_progress: bool = False      # 是否正处于出手动作中（由 CV 事件或 Agent 判定注入）
    style: str = "jumper"               # 出手方式（jumper/layup/dunk/...）

    @property
    def hoop_xy(self):
        return HOOPS[self.hoop]

    def by_team(self, team):
        return [p for p in self.players if p.team == team]

    def offense(self):
        """进攻方 = 持球人所属队；无人持球时返回 None。"""
        for p in self.players:
            if p.has_ball:
                return p.team
        return None

    def defense_of(self, team):
        return [p for p in self.players if p.team != team]

    def ball_handler(self):
        for p in self.players:
            if p.has_ball:
                return p
        return None


# ═══════════════════════ 基础几何 ═══════════════════════

def dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def nearest_defender(scene, p):
    """离 p 最近的**对方**球员及其距离。"""
    opp = [q for q in scene.players if q.team != p.team]
    if not opp:
        return None, None
    q = min(opp, key=lambda q: dist(p.pos, q.pos))
    return q, dist(p.pos, q.pos)


def defenders_within(scene, p, radius):
    return [q for q in scene.players
            if q.team != p.team and dist(p.pos, q.pos) <= radius]


def point_to_segment_dist(pt, a, b):
    """点到线段的距离。用于判断传球路线是否被防守者切断。"""
    px, py = pt
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy
    if L2 == 0:
        return dist(pt, a), 0.0
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L2))
    return dist(pt, (ax + t * dx, ay + t * dy)), t


# ═══════════════════════ 分析①：投篮 ═══════════════════════

def shot_context(scene, shooter=None):
    """投篮上下文 —— 直接喂给 xfg.estimate()（附件图 1 的弧线+概率）。

    返回：距离、是否三分、最近防守者距离、区域、内线/外线、入筐角等。
    """
    from shot import summarize
    p = shooter or scene.ball_handler()
    if p is None:
        return None
    hx, hy = scene.hoop_xy
    d = dist_to_hoop(p.x, p.y, scene.hoop)
    q, dd = nearest_defender(scene, p)
    sx = summarize(d)
    return {
        "shooter": p.tid,
        "shooter_name": p.name,
        "team": p.team,
        "position_m": (round(p.x, 2), round(p.y, 2)),
        "distance_m": round(d, 2),
        "distance_ft": round(d / 0.3048, 1),
        "is_three": is_three(p.x, p.y, scene.hoop),
        "zone": zone_of(p.x, p.y, scene.hoop),
        "is_interior": is_interior(p.x, p.y, scene.hoop),
        "nearest_defender": q.tid if q else None,
        "defender_distance_m": round(dd, 2) if dd is not None else None,
        "defenders_within_1_83m": len(defenders_within(scene, p, 1.83)),
        "arc": sx,
        "hoop_norm": _norm(scene.hoop_xy),
        "shooter_norm": _norm(p.pos),
    }


def _norm(pt):
    from court import to_norm
    return tuple(round(v, 5) for v in to_norm(*pt))


# ═══════════════════════ 分析②：传球 ═══════════════════════

def pass_lanes(scene, passer=None, max_lanes=5):
    """评估从持球人到每个队友的传球路线。

    对每条路线给出**风险**：路线中点附近有没有防守者、距离边线多近、
    接球人是否被贴防。这是「该传给谁」的几何依据。
    """
    p = passer or scene.ball_handler()
    if p is None:
        return []
    mates = [q for q in scene.players if q.team == p.team and q is not p]
    opp = [q for q in scene.players if q.team != p.team]
    out = []
    for m in mates:
        a, b = p.pos, m.pos
        L = dist(a, b)
        # 谁在传球线上
        blockers = []
        for q in opp:
            dd, t = point_to_segment_dist(q.pos, a, b)
            if dd <= 0.9 and 0.05 < t < 0.95:       # 站在线路上 0.9 m 内
                blockers.append({"tid": q.tid, "clearance_m": round(dd, 2)})
        # 接球人受压迫程度
        mq, md = nearest_defender(scene, m)
        # 边线距离（传球越靠边越危险）
        edge = min(m.y, COURT_WID - m.y)
        score = 1.0
        score -= 0.30 * len(blockers)
        score -= max(0.0, (1.2 - (md or 9))) * 0.25
        score += min(0.15, L / 30.0)
        out.append({
            "to": m.tid, "to_name": m.name, "to_team": m.team,
            "from": p.tid,
            "length_m": round(L, 2),
            "blockers": blockers,
            "blocker_count": len(blockers),
            "receiver_def_dist_m": round(md, 2) if md is not None else None,
            "receiver_open": (md or 9) >= 1.83,
            "edge_dist_m": round(edge, 2),
            "path_norm": [_norm(a), _norm(((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)), _norm(b)],
            "safety": round(max(0.0, min(1.0, score)), 3),
        })
    out.sort(key=lambda r: -r["safety"])
    return out[:max_lanes]


def open_man(scene, team=None):
    """最空的人（离最近防守者最远）。"""
    t = team or scene.offense()
    if not t:
        return None
    cands = scene.by_team(t)
    if not cands:
        return None
    best = max(cands, key=lambda p: (nearest_defender(scene, p)[1] or 0))
    q, d = nearest_defender(scene, best)
    return {"tid": best.tid, "name": best.name, "space_m": round(d, 2) if d else None,
            "position_norm": _norm(best.pos)}


# ═══════════════════════ 分析③：视线与注意力（附件图 2）═══════════════

def gaze_mismatch(scene, arc_deg=60.0):
    """★ 找出「没在看球的人」。

    附件图 2 的场景：红色（进攻）球员视线朝前，完全没意识到身后逼抢的人；
    而身后的防守者看到了球，于是大胆上抢。**这是可以几何判定的**：
        球到某球员的连线方向 vs 他的视线方向，夹角 > 阈值 ⇒ 他没在看球。

    返回每个球员的「视野内是否含球 / 含持球人」，以及最危险的漏看者。
    """
    ball = scene.ball or (scene.ball_handler().pos if scene.ball_handler() else None)
    if ball is None:
        return {"available": False, "note": "无球位置数据，无法判定视线"}
    out = []
    for p in scene.players:
        if p.gaze_deg is None:
            continue
        to_ball = math.degrees(math.atan2(ball[1] - p.y, ball[0] - p.x))
        delta = abs((to_ball - p.gaze_deg + 180) % 360 - 180)
        out.append({
            "tid": p.tid, "name": p.name, "team": p.team,
            "gaze_deg": p.gaze_deg,
            "bearing_to_ball_deg": round(to_ball, 1),
            "angle_to_ball_deg": round(delta, 1),
            "sees_ball": delta <= arc_deg / 2,
            "position_norm": _norm(p.pos),
        })
    blind = [r for r in out if not r["sees_ball"]]
    # 最危险：没看球、且离球最近
    danger = None
    if blind:
        b = min(blind, key=lambda r: dist(
            (r["position_norm"][0] * COURT_LEN, r["position_norm"][1] * COURT_WID), ball))
        danger = b
    return {
        "available": True,
        "field_of_view_deg": arc_deg,
        "ball_norm": _norm(ball),
        "players": out,
        "not_seeing_ball": [r["tid"] for r in blind],
        "most_at_risk": danger,
    }


# ═══════════════════════ 分析④：防守结构与机会 ═══════════════════════

def double_team(scene, on=None):
    """是否形成包夹，以及被包夹后哪个位置被放空。"""
    p = on or scene.ball_handler()
    if p is None:
        return {"is_double": False}
    near = defenders_within(scene, p, 2.4)
    if len(near) < 2:
        return {"is_double": False, "defenders_near": len(near)}
    # 包夹来自哪两侧
    sides = []
    for q in near:
        ang = math.degrees(math.atan2(q.y - p.y, q.x - p.x))
        sides.append({"tid": q.tid, "angle_deg": round(ang, 1),
                      "dist_m": round(dist(p.pos, q.pos), 2)})
    # 放空的人 = 防守方丢下的人：离球最远的进攻球员
    mates = [m for m in scene.players if m.team == p.team and m is not p]
    freed = None
    if mates:
        best = max(mates, key=lambda m: (nearest_defender(scene, m)[1] or 0))
        q, d = nearest_defender(scene, best)
        freed = {"tid": best.tid, "name": best.name,
                 "space_m": round(d, 2) if d else None, "position_norm": _norm(best.pos)}
    return {"is_double": True, "on": p.tid, "defenders": sides,
            "freed_teammate": freed, "ball_norm": _norm(p.pos)}


def mismatch(scene):
    """错位：进攻球员身边最近防守者与自己身高差 ≥ 8 cm。”"""
    out = []
    off = scene.offense()
    if not off:
        return out
    for p in scene.by_team(off):
        q, d = nearest_defender(scene, p)
        if q is None:
            continue
        diff = p.height_m - q.height_m
        if abs(diff) >= 0.08:
            out.append({
                "offense": p.tid, "offense_name": p.name, "offense_h": p.height_m,
                "defense": q.tid, "defense_h": q.height_m,
                "height_diff_m": round(diff, 2), "dist_m": round(d, 2),
                "advantage": "进攻方高" if diff > 0 else "防守方高",
                "position_norm": _norm(p.pos),
            })
    out.sort(key=lambda r: -abs(r["height_diff_m"]))
    return out


def help_distance(scene, on=None):
    """协防距离：最近的非对位防守者离持球人多远 ⇒ 突破会不会被补。"""
    p = on or scene.ball_handler()
    if p is None:
        return None
    opp = sorted(scene.defense_of(p.team) if scene.offense() else [],
                 key=lambda q: dist(p.pos, q.pos))
    if not opp:
        return None
    ds = [{"tid": q.tid, "dist_m": round(dist(p.pos, q.pos), 2),
           "norm": _norm(q.pos)} for q in opp[:3]]
    return {"on": p.tid, "defenders": ds,
            "closest_help_m": ds[0]["dist_m"],
            "will_help": ds[1]["dist_m"] <= 3.0 if len(ds) > 1 else False}


def cutting_opportunity(scene):
    """空切机会：无球进攻球员的防守者是否背对/看向别处，且通往篮下无人。"""
    off = scene.offense()
    if not off:
        return []
    out = []
    for p in scene.by_team(off):
        if p.has_ball:
            continue
        q, d = nearest_defender(scene, p)
        if q is None:
            continue
        # 防守者是否背对 p
        back = None
        if q.gaze_deg is not None:
            bearing = math.degrees(math.atan2(p.y - q.y, p.x - q.x))
            back = abs((bearing - q.gaze_deg + 180) % 360 - 180)
        hx, hy = scene.hoop_xy
        blockers = sum(1 for o in scene.defense_of(off)
                       if point_to_segment_dist(o.pos, p.pos, (hx, hy))[0] <= 1.2)
        out.append({
            "tid": p.tid, "name": p.name,
            "guard_dist_m": round(d, 2),
            "guard_looking_away_deg": round(back, 1) if back is not None else None,
            "backdoor": (back is not None and back > 70),
            "path_blockers": blockers,
            "opportunity": (back or 0) > 70 and blockers <= 1,
            "position_norm": _norm(p.pos), "hoop_norm": _norm((hx, hy)),
        })
    return out


def steal_risk(scene, reach_m=2.6, arc_deg=120.0):
    """★ 抢断风险（附件图 2 的核心场景）。

    图 2 里红色进攻球员视线朝前，**没意识到身后正在逼过来的人**；
    身后的防守者看到了球，于是大胆上抢。

    这个判断是纯几何的：
        ① 防守者进入「可及范围」（默认 2.6 m，约一步半的扑抢距离）
        ② 该防守者处于持球人**视野之外**（与持球人视线夹角 > 半视野）
        ③ 持球人也没有在看球（低头运球 / 背对）—— 可选，提高置信度
    三条同时满足 ⇒ 高概率被抢断。
    """
    p = scene.ball_handler()
    if p is None:
        return {"available": False, "note": "无人持球"}
    ball = scene.ball or p.pos
    out = []
    for q in scene.defense_of(p.team):
        d = dist(p.pos, q.pos)
        if d > reach_m:
            continue
        # q 相对 p 的方位
        bearing = math.degrees(math.atan2(q.y - p.y, q.x - p.x))
        # 持球人视野：他有 gaze 就用，否则用身体朝向，都没有则视为 360°（不判定）
        ref = p.gaze_deg if p.gaze_deg is not None else p.facing_deg
        off_axis = None
        if ref is not None:
            off_axis = abs((bearing - ref + 180) % 360 - 180)
        in_blind = (off_axis is not None and off_axis > arc_deg / 2)
        # 防守者自己看得到球吗（他不敢抢如果他自己也没看球）
        sees = None
        if q.gaze_deg is not None:
            tb = math.degrees(math.atan2(ball[1] - q.y, ball[0] - q.x))
            sees = abs((tb - q.gaze_deg + 180) % 360 - 180) <= 60
        risk = 0.0
        risk += max(0.0, (reach_m - d) / reach_m) * 0.45      # 越近越危险
        if in_blind:
            risk += 0.35
        if off_axis is not None:
            risk += min(0.15, off_axis / 360.0 * 0.30)
        if sees:
            risk += 0.10
        out.append({
            "defender": q.tid, "defender_name": q.name,
            "dist_m": round(d, 2),
            "bearing_deg": round(bearing, 1),
            "handler_gaze_deg": ref,
            "off_axis_deg": round(off_axis, 1) if off_axis is not None else None,
            "in_handler_blind_spot": in_blind,
            "defender_sees_ball": sees,
            "risk": round(min(1.0, risk), 3),
            "handler_norm": _norm(p.pos), "defender_norm": _norm(q.pos),
        })
    out.sort(key=lambda r: -r["risk"])
    return {
        "available": True,
        "handler": p.tid, "handler_name": p.name,
        "handler_gaze_known": p.gaze_deg is not None or p.facing_deg is not None,
        "threats": out,
        "max_risk": out[0]["risk"] if out else 0.0,
        "alert": bool(out and out[0]["risk"] >= 0.55),
    }


def summary(scene):
    """把上面所有读数打成一包，供 chooser 与 Agent 使用。"""
    return {
        "t": scene.t,
        "offense": scene.offense(),
        "ball_xy": scene.ball,
        "shot": shot_context(scene),
        "pass_lanes": pass_lanes(scene),
        "open_man": open_man(scene),
        "double_team": double_team(scene),
        "mismatch": mismatch(scene)[:3],
        "help": help_distance(scene),
        "gaze": gaze_mismatch(scene),
        "steal_risk": steal_risk(scene),
        "cuts": [c for c in cutting_opportunity(scene) if c["opportunity"]],
    }


if __name__ == "__main__":
    import sys, json
    sys.stdout.reconfigure(encoding="utf-8")
    # 构造附件图 2 的场景：火箭进攻，一名火箭球员视线朝前，独行侠在身后
    sc = Scene(t=124.5, hoop="right", ball=(20.0, 7.0), score=(21, 10), period=1, clock=246.0)
    sc.players = [
        P("h7",  "HOU", 19.0, 7.2, "火箭7 凯文·杜兰特", has_ball=True, gaze_deg=0.0,
          height_m=2.11, vx=1.2, vy=0.0),
        P("h28", "HOU", 17.5, 5.4, "火箭28 阿尔佩伦·申京", gaze_deg=20.0, height_m=2.11),
        P("h1",  "HOU", 15.0, 9.5, "火箭1 阿门·汤普森", gaze_deg=-40.0, height_m=2.01),
        P("d32", "DAL", 17.6, 7.9, "独行侠32 库珀·弗拉格", gaze_deg=5.0, height_m=2.06),
        P("d21", "DAL", 25.0, 6.0, "独行侠21 丹尼尔·加福德", gaze_deg=180.0, height_m=2.08),
        P("d00", "DAL", 21.5, 4.5, "独行侠00 马克斯·克里斯蒂", gaze_deg=190.0, height_m=1.96),
    ]
    s = summary(sc)
    print("=== 投篮上下文（附件图 1 用）===")
    sh = s["shot"]
    for k in ("shooter_name", "distance_m", "distance_ft", "is_three", "zone",
              "nearest_defender", "defender_distance_m"):
        print(f"  {k}: {sh[k]}")
    print(f"  抛物线: 入筐角 {sh['arc']['entry_angle_deg']}° 最高点 {sh['arc']['apex_m']}m "
          f"飞行 {sh['arc']['flight_time_s']}s")
    print("\n=== 传球路线（附件图 3 用）===")
    for r in s["pass_lanes"][:3]:
        print(f"  → {r['to_name']:<22} {r['length_m']:>5.1f}m  安全度 {r['safety']:.2f}  "
              f"拦截 {r['blocker_count']}  接球人空位 {r['receiver_open']}")
    print("\n=== 视线（附件图 2 用）===")
    g = s["gaze"]
    print(f"  没看球的人: {g['not_seeing_ball']}")
    if g["most_at_risk"]:
        r = g["most_at_risk"]
        print(f"  最危险: {r['tid']} 视线偏离球 {r['angle_to_ball_deg']}°")
    sr = s["steal_risk"]
    print(f"  抢断风险告警: {sr['alert']}  最高 {sr['max_risk']:.2f}")
    for t in sr["threats"][:2]:
        print(f"    ← {t['defender_name'] or t['defender']} 距 {t['dist_m']}m "
              f"偏离持球人视线 {t['off_axis_deg']}° 盲区={t['in_handler_blind_spot']} "
              f"他看得见球={t['defender_sees_ball']}")
    print("\n=== 其他 ===")
    print("  最空的人:", s["open_man"])
    print("  包夹:", s["double_team"]["is_double"],
          "| 放空:", (s["double_team"].get("freed_teammate") or {}).get("name"))
    print("  协防最近:", (s.get("help") or {}).get("closest_help_m"), "m")
    print("  错位:", [(m["offense_name"], m["height_diff_m"]) for m in s["mismatch"]])
