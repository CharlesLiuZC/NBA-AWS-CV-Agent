# -*- coding: utf-8 -*-
"""
投篮抛物线（Shot Arc）
═══════════════════════════════════════════════════════════════════════════
对应附件图 1 的红色弧线：从出手点到篮筐画抛物线，旁边标「10.7 m」。

## 为什么以「入筐角」为自变量

入筐角（球到篮筐时与水平面的夹角）**决定篮筐的有效开口**：
篮圈直径 0.4572 m，球直径 0.2388 m。垂直入筐时球心能在 0.2184 m 范围内落点；
入筐角 40° 时只剩 0.0555 m —— **这不是"难度"的修辞，是几何事实**。

由斜抛运动可推出闭式关系（θ=出手角，φ=入筐角，h0=出手高度，h=篮筐高度，d=水平距离）：

    tan θ = tan φ + 2(h − h0) / d

所以给定目标入筐角 φ 与距离 d，出手角 θ 直接算出，无需迭代。
出手角再反解速度：

    v² = g·d² / (2·cos²θ·(h0 + d·tanθ − h))

出手角随距离变化（近处更陡），与真实比赛一致：
    1 m 处约 75°、3 m 处约 60°、7 m 三分约 51°、10 m 超远约 49°。
"""

import math

G = 9.80665
M_PER_FOOT = 0.3048
RIM_HEIGHT = 3.048      # 篮筐 10 ft
RIM_DIAMETER = 0.4572   # 18 inch
BALL_DIAMETER = 0.2388  # 篮球约 9.4 inch


# ── 入筐角经验表（按距离）──────────────────────────────────────────────
def entry_angle_target(dist_m, style="jumper"):
    """目标入筐角（度）。依距离与出手方式取经验值。"""
    special = {
        "dunk": 25.0,        # 扣篮几乎直接砸进去
        "alley_oop": 28.0,
        "tip": 35.0,
        "layup": 58.0,
        "hook": 62.0,        # 勾手弧线高
        "floater": 60.0,     # 抛投就是靠高弧线越过大个子
        "putback": 52.0,
        "fadeaway": 44.0,    # 后仰弧线偏平
        "bank": 42.0,
    }
    if style in special:
        return special[style]
    if dist_m <= 1.0:
        return 72.0
    if dist_m <= 2.5:
        return 62.0
    if dist_m <= 4.5:
        return 55.0
    if dist_m <= 6.5:
        return 50.0
    if dist_m <= 8.0:
        return 47.0
    return 45.0


def release_angle(dist_m, style="jumper"):
    """由入筐角反解出手角（弧度）：tanθ = tanφ + 2(h−h0)/d"""
    phi = math.radians(entry_angle_target(dist_m, style))
    h0 = release_height(style)
    if dist_m <= 0.05:
        return math.radians(80.0)
    tan_theta = math.tan(phi) + 2 * (RIM_HEIGHT - h0) / dist_m
    return math.atan(tan_theta)


def release_height(style="jumper"):
    """出手高度（米）。跳投约 2.4 m（含起跳），站投约 2.1 m。"""
    return {
        "dunk": 3.20, "alley_oop": 3.30, "tip": 3.10, "layup": 2.60,
        "hook": 2.75, "floater": 2.65, "putback": 2.80,
        "fadeaway": 2.45, "bank": 2.35, "jumper": 2.40,
    }.get(style, 2.40)


def solve_velocity(dist_m, theta, h0, h_rim=RIM_HEIGHT):
    """解出满足过篮筐的出手速度。无解返回 None。"""
    if dist_m <= 0.05:
        return None
    denom = 2 * math.cos(theta) ** 2 * (h0 + dist_m * math.tan(theta) - h_rim)
    if denom <= 0:
        return None
    return math.sqrt(G * dist_m ** 2 / denom)


def arc_points(dist_m, style="jumper", n=48):
    """抛物线采样点 [(水平距离 m, 高度 m), …]，含起点与终点。"""
    h0 = release_height(style)
    theta = release_angle(dist_m, style)
    v = solve_velocity(dist_m, theta, h0)
    if v is None:
        return [(dist_m * i / (n - 1), h0 + (RIM_HEIGHT - h0) * i / (n - 1)) for i in range(n)]
    pts = []
    for i in range(n):
        x = dist_m * i / (n - 1)
        y = h0 + x * math.tan(theta) - G * x * x / (2 * v * v * math.cos(theta) ** 2)
        pts.append((x, y))
    return pts


def flight_time(dist_m, style="jumper"):
    """飞行时间（秒）—— 决定解说该在什么时候喊。"""
    theta = release_angle(dist_m, style)
    v = solve_velocity(dist_m, theta, release_height(style))
    if v is None:
        return 0.0
    return dist_m / (v * math.cos(theta))


def apex_height(pts):
    return max(y for _x, y in pts)


def entry_angle(dist_m, style="jumper"):
    """实际入筐角（度）。正常求解下应等于 entry_angle_target。"""
    theta = release_angle(dist_m, style)
    h0 = release_height(style)
    v = solve_velocity(dist_m, theta, h0)
    if v is None:
        return 90.0
    vx = v * math.cos(theta)
    vy = v * math.sin(theta) - G * dist_m / vx
    if vx <= 0 or vy >= 0:
        return 90.0
    return math.degrees(math.atan2(-vy, vx))


def rim_clearance(entry_deg):
    """篮筐有效开口比例（1.0 = 垂直入筐）。这是"好不好进"的几何解释。"""
    usable = RIM_DIAMETER * math.sin(math.radians(entry_deg)) - BALL_DIAMETER
    return max(0.0, usable / (RIM_DIAMETER - BALL_DIAMETER))


def bezier_control(pts):
    """由抛物线中点反推二次贝塞尔控制点（供 OnceSport CurvedLine 用）。

    二次贝塞尔 B(t)=(1−t)²P0+2(1−t)t·C+t²P2，取 t=0.5：
        C = 2·B(0.5) − (P0+P2)/2
    """
    p0, p2 = pts[0], pts[-1]
    mid = pts[len(pts) // 2]
    return (2 * mid[0] - (p0[0] + p2[0]) / 2, 2 * mid[1] - (p0[1] + p2[1]) / 2)


def summarize(dist_m, style="jumper"):
    pts = arc_points(dist_m, style=style)
    ea = entry_angle(dist_m, style=style)
    return {
        "distance_m": round(dist_m, 2),
        "distance_ft": round(dist_m / M_PER_FOOT, 1),
        "release_angle_deg": round(math.degrees(release_angle(dist_m, style)), 1),
        "entry_angle_deg": round(ea, 1),
        "release_height_m": release_height(style),
        "apex_m": round(apex_height(pts), 2),
        "apex_above_rim_m": round(apex_height(pts) - RIM_HEIGHT, 2),
        "rim_clearance": round(rim_clearance(ea), 3),
        "flight_time_s": round(flight_time(dist_m, style), 2),
    }


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    print("距离  英尺  出手角  入筐角  出手高  最高点  高于筐  有效开口  飞行时间")
    for d in (0.5, 1.0, 2.0, 3.5, 5.0, 6.5, 7.24, 9.0, 11.0):
        s = summarize(d)
        print(f"{s['distance_m']:>5.2f}{s['distance_ft']:>6.1f}{s['release_angle_deg']:>8.1f}"
              f"{s['entry_angle_deg']:>8.1f}{s['release_height_m']:>8.2f}{s['apex_m']:>8.2f}"
              f"{s['apex_above_rim_m']:>8.2f}{s['rim_clearance']:>10.3f}{s['flight_time_s']:>10.2f}")
    print("\n不同出手方式的入筐角（距离 4 m）：")
    for st in ("dunk", "layup", "hook", "floater", "jumper", "fadeaway"):
        s = summarize(4.0, st)
        print(f"  {st:<10} 出手角 {s['release_angle_deg']:>5.1f}°  入筐角 {s['entry_angle_deg']:>5.1f}°"
              f"  有效开口 {s['rim_clearance']:.3f}")
