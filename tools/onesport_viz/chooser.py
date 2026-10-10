# -*- coding: utf-8 -*-
"""
可视化决策器（Visualization Chooser）
═══════════════════════════════════════════════════════════════════════════
把「画面局势」翻译成「该在画面上画出什么」。

两条路径并存（用户明确要求）：

    ① **规则路径**（本模块 `choose()`）
       局势读数 → 规则匹配 → 可视化元素集合。
       确定性、可复现、零成本，适合批量处理与兜底。

    ② **Agent 自主路径**（`build_agent_prompt()`）
       把局势读数与「可视化工具箱」一起交给模型，由 Agent 读画面后自行决定画什么。
       适合好球集锦——那种"这一球最该被看懂的是什么"的判断，规则写不完。

两条路径输出同一种数据结构（`元素列表 + 每个元素的理由`），
所以可以混用：规则给出骨架，Agent 做增删。

## 设计纪律

1. **每条可视化必须带理由**（`why`）——否则观众不知道为什么画这个。
2. **克制**：默认最多 6 个元素。画面塞满了等于没画。
3. **一次只讲一件事**：同一时刻的高优先级可视化不超过 2 类。
"""

import os
import sys as _sys
_sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
_sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    from viz import elements as E
    from viz import situation as S
    from viz.xfg import estimate, fmt_annotation
except ImportError:                                    # 直接跑本文件时
    import elements as E
    import situation as S
    from xfg import estimate, fmt_annotation

# ═══ 可视化工具箱（交给 Agent 选择用的清单）═══
TOOLBOX = [
    {"id": "shot_arc", "type": "ParabolicArrow2", "name": "投篮抛物线",
     "表达": "球从出手到篮筐的飞行轨迹", "何时用": "有出手动作 / 要讲这球怎么进的"},
    {"id": "distance_label", "type": "SimpleText2D", "name": "距离标注",
     "表达": "出手点离篮筐多少米/英尺", "何时用": "讲投篮难度 / 超远三分 / 内线终结"},
    {"id": "xfg_label", "type": "SimpleText2D", "name": "命中概率标注",
     "表达": "xFG% 估算 + NBA 官方值 + 差值", "何时用": "讲这球该不该投 / 投得多好"},
    {"id": "xfg_badge", "type": "SimpleText2DWithNumber", "name": "概率数字徽标",
     "表达": "一个大号数字", "何时用": "画面上已经有其他文本、需要突出数字"},
    {"id": "vision_cone", "type": "PlayerVision", "name": "球员视线",
     "表达": "他在看哪里", "何时用": "讲判断失误 / 没看到人 / 抢断前的瞬间"},
    {"id": "pass_lane", "type": "PlayerTrajectory", "name": "传球路线",
     "表达": "球从谁到谁、走什么路径", "何时用": "有传球 / 有更好的出球点"},
    {"id": "dashed_trajectory", "type": "PlayerDashedTrajectory", "name": "预测路线（虚线）",
     "表达": "本该走的路线 / 将要去的位置", "何时用": "讲「更优选择」"},
    {"id": "ghost_player", "type": "PlayerGhost", "name": "幽灵球员",
     "表达": "半透明的预测位置", "何时用": "讲跑位预测 / 空位点"},
    {"id": "run_arrow", "type": "PlayerDashedArrow", "name": "跑位箭头",
     "表达": "球员移动方向", "何时用": "讲无球跑动 / 空切"},
    {"id": "spotlight", "type": "Spotlight3D", "name": "聚光",
     "表达": "把注意力引到一个人身上", "何时用": "讲解重点人物"},
    {"id": "radar", "type": "RadarAndDashedCircle", "name": "雷达圈",
     "表达": "影响范围 / 防守覆盖半径", "何时用": "讲协防距离 / 射程"},
    {"id": "target", "type": "TargetObject", "name": "目标标记",
     "表达": "圈出关键位置", "何时用": "讲空位点 / 错位点 / 篮下空档"},
    {"id": "zone_highlight", "type": "FieldArea", "name": "区域高亮",
     "表达": "标出一块区域", "何时用": "讲联防范围 / 被放空的区域"},
    {"id": "pick_and_roll", "type": "PickAndRoll", "name": "挡拆标记",
     "表达": "标出掩护人与持球人", "何时用": "有挡拆动作"},
    {"id": "magnifier", "type": "Magnifier", "name": "放大镜",
     "表达": "局部放大", "何时用": "讲脚步 / 手部接触 / 踩线"},
    {"id": "player_marker", "type": "PlayerCircle2", "name": "球员标记",
     "表达": "突出被分析对象", "何时用": "需要指向某个人"},
    {"id": "text_note", "type": "SimpleText2D", "name": "文字说明",
     "表达": "一句结论", "何时用": "任何需要点破的时刻"},
]


def _find(tid, scene):
    for p in scene.players:
        if p.tid == tid:
            return p
    return None


# ═══════════════════════════ 规则路径 ═══════════════════════════

def choose(scene, readings=None, budget=6, min_score=0.4, force_shot=None):
    """由局势读数挑出可视化元素。

    返回 [{"id","element","why","score"}]，按 score 降序，截断到 budget。
    """
    r = readings or S.summary(scene)
    t = scene.t
    t0, t1 = t, t + 3.0
    cand = []

    def add(cid, el, why, score):
        cand.append({"id": cid, "element": el, "why": why, "score": round(score, 3)})

    hoop_n = r["shot"]["hoop_norm"] if r.get("shot") else S._norm(scene.hoop_xy)

    # ── 1. 抢断风险（最高优先：这是"马上要发生的事"）───────────────
    sr = r.get("steal_risk") or {}
    if sr.get("alert"):
        th = sr["threats"][0]
        h = _find(sr["handler"], scene)
        if h and h.gaze_deg is not None:
            import math
            a = math.radians(h.gaze_deg)
            L = 4.0
            cone = [S._norm(h.pos),
                    S._norm((h.x + L * 0.6 * math.cos(a) - 1.2 * math.sin(a),
                             h.y + L * 0.6 * math.sin(a) + 1.2 * math.cos(a))),
                    S._norm((h.x + L * math.cos(a), h.y + L * math.sin(a))),
                    S._norm((h.x + L * 0.6 * math.cos(a) + 1.2 * math.sin(a),
                             h.y + L * 0.6 * math.sin(a) - 1.2 * math.cos(a)))]
            add("vision_cone", E.vision_cone(S._norm(h.pos), cone, t0, t1),
                f"{h.name or h.tid} 的视线朝前，身后 {th['dist_m']}m 有人逼抢却没看见",
                0.95)
        d = _find(th["defender"], scene)
        if d:
            add("pass_lane", E.pass_lane([S._norm(d.pos), S._norm(
                ((d.x + (h.x if h else d.x)) / 2, (d.y + (h.y if h else d.y)) / 2)),
                S._norm(h.pos) if h else S._norm(d.pos)], t0, t1, dashed=True, color=(255, 80, 80, 240)),
                f"{th['defender_name'] or th['defender']} 从背后上抢", 0.90)
            add("spotlight", E.spotlight(S._norm(d.pos), t0, t1, 0.09, (255, 80, 80, 170)),
                "聚焦逼抢者", 0.60)

    # ── 2. 投篮（★ 只在「确实有出手动作」时才画，否则突破回合会被误画弧线）──
    sh = r.get("shot")
    want_shot = scene.shot_in_progress if force_shot is None else force_shot
    if want_shot and sh and sh.get("distance_m") is not None:
        est = estimate(sh["distance_m"], sh.get("defender_distance_m"),
                       style=scene.style,
                       is_three=sh["is_three"])
        mid = ((sh["shooter_norm"][0] + hoop_n[0]) / 2, sh["shooter_norm"][1] + 0.22)
        add("shot_arc", E.shot_arc(sh["shooter_norm"], hoop_n, t0, t1),
            f"{sh['distance_m']}m 投篮轨迹，入筐角 {sh['arc']['entry_angle_deg']}°",
            0.92)
        add("distance_label", E.distance_label(sh["shooter_norm"], mid, sh["distance_m"], t0, t1),
            "标出出手距离", 0.85)
        add("xfg_label", E.probability_label(
            (mid[0], mid[1] + 0.06), est, None, t0, t1),
            f"这球难度：{est['difficulty']}（估算 xFG% {est['xfg_pct']}）", 0.88)
        add("xfg_badge", E.number_badge((hoop_n[0] - 0.06, hoop_n[1] + 0.10),
                                        f"{est['xfg']*100:.0f}", t0, t1),
            "概率数字突出显示", 0.55)

    # ── 3. 传球选择（持球且有路线选择）──────────────────────────
    lanes = r.get("pass_lanes") or []
    if lanes and not sr.get("alert"):
        for i, ln in enumerate(lanes[:3]):
            safe = ln["safety"]
            col = (64, 220, 120, 235) if safe >= 0.8 else (
                (255, 200, 0, 230) if safe >= 0.55 else (255, 90, 90, 230))
            add(f"pass_lane_{ln['to']}",
                E.pass_lane(ln["path_norm"], t0, t1 + 1.5, dashed=(safe < 0.8), color=col),
                f"传给{ln['to_name'] or ln['to']}：{ln['length_m']}m，"
                f"线路被 {ln['blocker_count']} 人干扰，安全度 {safe:.2f}",
                0.75 - i * 0.08 + (0.10 if safe >= 0.8 else 0))

    # ── 4. 包夹 → 谁被放空 ───────────────────────────────────
    dt = r.get("double_team") or {}
    if dt.get("is_double"):
        add("text_note", E.overlay_text((0.04, 0.90),
                                        f"包夹！{dt['defenders'][0]['tid']} + "
                                        f"{dt['defenders'][1]['tid']} 一起上", t0, t1),
            "点破防守策略", 0.80)
        if dt.get("freed_teammate"):
            f = dt["freed_teammate"]
            add("target", E.target(f["position_norm"], t0, t1, 0.045, (64, 220, 120, 240)),
                f"{f['name'] or f['tid']} 被放空 {f['space_m']}m —— 这就是机会", 0.86)

    # ── 5. 错位 ────────────────────────────────────────────
    for m in (r.get("mismatch") or [])[:1]:
        add("radar", E.radar(m["position_norm"], t0, t1, 0.07, (255, 160, 0, 220)),
            f"错位：{m['offense_name']} 比对手高 {m['height_diff_m']}m", 0.72)

    # ── 6. 空切机会 ─────────────────────────────────────────
    for c in (r.get("cuts") or [])[:1]:
        add("dashed_trajectory",
            E.pass_lane([c["position_norm"], c["hoop_norm"]], t0, t1 + 1.5,
                        dashed=True, color=(255, 220, 80, 240)),
            f"{c['name'] or c['tid']} 的防守者背对 {c['guard_looking_away_deg']}°，"
            f"这条路只被 {c['path_blockers']} 人挡", 0.83)
        add("ghost_player", E.ghost_player(c["hoop_norm"], t0, t1 + 1.5),
            "预测的空切终点", 0.62)

    # ── 7. 协防距离 ─────────────────────────────────────────
    hlp = r.get("help") or {}
    if hlp.get("will_help"):
        add("radar", E.radar((hlp["defenders"][0]["norm"]), t0, t1, 0.075, (0, 200, 255, 200)),
            f"协防就在 {hlp['closest_help_m']}m 外 —— 突破会被夹住", 0.70)

    cand.sort(key=lambda c: -c["score"])
    return [c for c in cand if c["score"] >= min_score][:budget]


def to_elements(chosen):
    return [c["element"] for c in chosen]


def explain(chosen):
    """给解说的理由清单（Agent 可以据此决定说什么）。"""
    return [{"id": c["id"], "why": c["why"], "score": c["score"]} for c in chosen]


# ═══════════════════════════ Agent 自主路径 ═══════════════════════════

AGENT_PROMPT = """你是篮球视频分析 Agent。现在要决定**在画面上画什么**，让观众看懂这一刻。

## 当前画面读数（几何事实，已核实）
{readings}

## 可用的可视化工具（只能从这里选）
{toolbox}

## 你的任务
读完局势，判断**这一刻最该被看懂的是什么**，然后挑选可视化工具去表达它。

## 纪律
1. **克制**：最多 6 个元素。画面塞满了等于没画。同一时刻不要讲两件事。
2. **每个元素都要有理由**：观众必须知道为什么画这个。说不出理由就别画。
3. **优先"马上要发生的事"**：抢断、空位、错位——这些正在发生的机会最值得标。
4. **优先"看不出来的东西"**：位置、距离观众自己看得见；**视线、判断、更好的选择**看不见，才需要你画。
5. **不要凭空创造事实**：读数里没有的东西不要画。读数说"未知"就不要猜。

## 输出（严格 JSON）
{{
  "focus": "这一刻最该被看懂的一件事（一句话）",
  "elements": [
    {{"id": "<工具箱里的 id>", "why": "为什么画它（一句话，能给解说直接用）",
      "target": "画在谁/哪个位置上", "priority": 1}}
  ],
  "narration_hint": "如果要配一句解说，该说哪句（大白话，带门道）"
}}
"""


def build_agent_prompt(scene, readings=None):
    import json
    r = readings or S.summary(scene)
    slim = {
        "t": r["t"],
        "offense": r["offense"],
        "shot": r["shot"],
        "pass_lanes": [{k: v for k, v in l.items() if k != "path_norm"}
                       for l in (r["pass_lanes"] or [])],
        "open_man": r["open_man"],
        "double_team": r["double_team"],
        "mismatch": r["mismatch"],
        "help": r["help"],
        "steal_risk": r["steal_risk"],
        "cuts": [{k: v for k, v in c.items() if k != "position_norm"}
                 for c in (r["cuts"] or [])],
    }
    return AGENT_PROMPT.format(
        readings=json.dumps(slim, ensure_ascii=False, indent=1),
        toolbox=json.dumps(TOOLBOX, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    import sys, math, json
    sys.stdout.reconfigure(encoding="utf-8")
    sys.path.insert(0, "..")
    from situation import Scene, P

    # 场景 A：附件图 2 —— 持球人没看见身后逼抢
    sc = Scene(t=124.5, hoop="right", ball=(19.0, 7.2), score=(21, 10))
    sc.players = [
        P("h7", "HOU", 19.0, 7.2, "火箭7 凯文·杜兰特", has_ball=True, gaze_deg=0.0, height_m=2.11),
        P("h28", "HOU", 17.5, 5.4, "火箭28 阿尔佩伦·申京", gaze_deg=20.0, height_m=2.11),
        P("h1", "HOU", 15.0, 9.5, "火箭1 阿门·汤普森", gaze_deg=-40.0, height_m=2.01),
        P("d32", "DAL", 17.6, 7.9, "独行侠32 库珀·弗拉格", gaze_deg=5.0, height_m=2.06),
        P("d21", "DAL", 25.0, 6.0, "独行侠21 丹尼尔·加福德", gaze_deg=180.0, height_m=2.08),
    ]
    print("=" * 72)
    print("场景 A：附件图 2 —— 持球人没看见身后逼抢")
    print("=" * 72)
    for c in choose(sc):
        print(f"  [{c['score']:.2f}] {c['id']:<20} {c['why']}")

    # 场景 B：附件图 1 —— 三分出手
    sc2 = Scene(t=300.0, hoop="right", ball=(20.5, 7.8), score=(34, 26))
    sc2.players = [
        P("h7", "HOU", 20.5, 7.8, "火箭7 凯文·杜兰特", has_ball=True, gaze_deg=0.0, height_m=2.11),
        P("d25", "DAL", 21.6, 6.9, "独行侠25 P·J·华盛顿", gaze_deg=200.0, height_m=2.01),
        P("h28", "HOU", 19.8, 5.0, "火箭28 阿尔佩伦·申京", gaze_deg=30.0, height_m=2.11),
        P("d21", "DAL", 25.5, 7.0, "独行侠21 丹尼尔·加福德", gaze_deg=180.0, height_m=2.08),
    ]
    print()
    print("=" * 72)
    print("场景 B：附件图 1 —— 三分出手")
    print("=" * 72)
    for c in choose(sc2):
        print(f"  [{c['score']:.2f}] {c['id']:<20} {c['why']}")

    print()
    print("=" * 72)
    print("生成的 XML（场景 B 前 3 个元素）")
    print("=" * 72)
    print(E.wrap(to_elements(choose(sc2))[:3]))
