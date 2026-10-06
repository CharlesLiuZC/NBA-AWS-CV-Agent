# -*- coding: utf-8 -*-
"""Pro-Annotate 统一执行器: 六个槽位 job 的批量驱动。
用法: python pro_run.py <帧目录> <job1,job2,...> [limit]
job = identify | space_gravity | gaze_biomech | win_impact | counterfactual_pro | commentary_pro | all
每帧每 job 一次 GLM 视觉调用; 结果合并写入 processed/pro_annotate/<目录>/<帧名>__<job>.json
断点: 已存在的输出文件跳过。
"""
import sys, json, time, pathlib
SKILL = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(SKILL))
from pro_common import vision_json, kb_ctx, win_context_calc, player_lookup
sys.path.insert(0, r'D:/Desktop/NBA AWS/skills/glm-kb-annotate/scripts')
from glm_client import find_json_objects

KB = pathlib.Path(r"D:\Desktop\NBA AWS\knowledge_base")
OUT = KB / "processed" / "pro_annotate"

JOBS = {
    "identify": {
        "system": "你是 NBA 球员识别专家。只依据帧内可见事实(球衣号码/名字/体型/球队颜色/记分牌)输出 JSON: "
                  '{"players":[{"id":"HOU_7","name_guess":"杜兰特 KD","jersey":"7","body_type":"6\'11 纤长锋线",'
                  '"team":"HOU","style_hint":"单打终结/策应/防守扫荡(按号码表先验)","confidence":0.8}],'
                  '"unknown_players":[{"id":"out_1","body_type":"...","team":"DAL"}],"scoreboard":{"score":"...","clock":"...","quarter":"..."}}。'
                  "号码表: 火箭红白 #7杜兰特 #28申京 #12亚当斯 #10史密斯 #1阿门 #17伊森 #30卡佩拉 #5范弗里特; "
                  "独行侠蓝深 #32弗拉格 #11欧文 #2莱夫利 #21加福德 #25华盛顿 #3马绍尔 #7鲍威尔。认不出→out_N。读不出→unknown 禁止编造。",
        "prompt": "识别这帧画面: 记分牌读数(比分/节/时间/进攻钟)、场上每个可见球员(号码/球队/体型/站位区)。"
                  "站位区枚举: paint/elbow_high/elbow_low/top/left_wing/right_wing/left_corner/right_corner/backcourt。",
    },
    "space_gravity": {
        "system": "你是篮球空间分析大师。空间=无球无人的开放区域; 每个球员是高斯影响源(峰值在自身, 随距离衰减), "
                  "且身体朝向/动量方向会丢失身后影响力。输出 JSON: {\"space_field\":{\"open_zones\":[],\"controlled_zones\":[],"
                  "\"weakest_side\":\"...\"},\"gaussian_notes\":[{\"player\":\"HOU_7\",\"peak\":\"...\",\"reach\":\"...\","
                  "\"momentum_loss\":\"向X移动→身后Y区域影响力丢失\"}],\"gravity_rank\":[{\"player\":\"...\",\"level\":1,"
                  "\"evidence\":\"双人贴防/被放空\"}]}。 Gravity 不等于防守距离——是实际防守关注-预期关注之差。",
        "prompt": "分析这帧的空间与引力: 哪里开放(无球无人)、哪里被控制、每个球员的影响范围与动量丢失方向、"
                  "谁正吸引最多防守关注(排名)、谁被放空。",
    },
    "gaze_biomech": {
        "system": "你是运动生物力学分析师。基于可见骨骼线索(头部朝向/肩线/髋线/重心/支撑脚), 输出 JSON: "
                  '{"gaze_biomech":{"focal_player":"...","body_heading_qual":"面向篮筐/侧身/背身",'
                  '"head_gaze_qual":"注视右底角/盯球/扫描","attention_cone":{"center_deg_est":30,'
                  '"note":"肩线+髋线+头部定性估计(非eye tracking)"},'
                  '"load":"单脚起跳/双脚平衡/对抗失衡","visible_teammates":[],"visible_opponents":[]}}。读不出→unknown。',
        "prompt": "分析这帧核心球员的生物力学与视线: 身体朝向、头部注视方向、注意力锥中心估计(±35/60/90三层)、"
                  "负荷状态(起跳/平衡/对抗)、可见的队友与对手。",
    },
    "win_impact": {
        "system": "你是比赛关键度分析师。基于帧内记分牌事实计算胜负影响语境。输出 JSON: "
                  '{"win_context":{"score_diff":4,"leader":"HOU","time_sec":134,"possessions_left_est":8.2,'
                  '"avg_possession_sec":14.6,"scoring_event":{"team":"DAL","points":3,"new_diff":1,'
                  '"impact_qual":"拉回一分进入one-possession","win_prob_shift_qual":"high"},"leverage_qual":"clutch"}}。'
                  "计算规则: 剩余回合数=剩余秒/14.6; 分差≤5且Q4/Q5末5分钟=clutch; 3分球可跨越2个2分回合的时间账。",
        "prompt": "读取记分牌: 比分/节/时间/进攻钟。计算: 分差、领先方、剩余回合数估计、当前 leverage 等级、"
                  "以及'此帧前后若进/不进球对胜率的影响'定性判断。",
    },
    "counterfactual_pro": {
        "system": ("你是冠军级战术大师(反事实归因)。最高难度任务: 不要只看最后出手者——分析谁的提前组织调度/引力吸引/空间制造"
                   "才让这次进攻成立。输出 JSON: {\"counterfactual_pro\":{\"final_scorer\":\"...\",\"hidden_contributor\":\"...\","
                   "\"contribution_story\":\"完整归因链: 谁吸走防守→谁被放空→传球→命中(3-4句)\","
                   "\"decision_value_qual\":\"actual vs 最优选择的定性比较\","
                   "\"alternatives\":[{\"option\":\"...\",\"probability\":0.5}]},"
                   "\"gravity_chain\":{\"attractor\":\"...\",\"drawn_defenders\":[],\"released_teammate\":\"...\","
                   "\"gt_qual\":\"队友压力0.8→0.3(被放空)\"}}。alternatives 用手册动作空间: "
                   "持球(shoot/drive_l/drive_r/pass_corner/pass_wing/pass_roll/reset/hold), 无球(screen/roll/pop/cut/relocate/clear/stay/crash)。"),
        "prompt": "以专业解说+战术大师身份分析这帧: 若这是进攻瞬间, 谁是最终终结者? 谁是隐藏贡献者(引力/掩护/调度)? "
                  "给出完整归因链与反事实(如果隐藏贡献者不这样做会怎样)? 当前持球人的 Top-3 替代选项与概率?",
    },
    "commentary_pro": {
        "system": ("你是顶级 NBA 现场解说(冠军手册 §25 叙事模板)。基于帧内事实写一段 3-5 句的现场解说, "
                   "结构: 冻结瞬间→持球人的三条路→弱侧谁没碰球却改变了防守→空间打开的瞬间→实际选择→"
                   "『真正创造这个进球的不只是投篮人』。输出 JSON: {\"commentary_pro\":\"解说文本\"}。"
                   "禁止无数据神解说; 引用帧内可见的比分/号码/站位。"),
        "prompt": "以专业解说身份解说这帧画面(中文, 3-5 句, 用冠军叙事模板)。",
    },
}

# 每个 job 期望的顶层槽位键——缺它=模型输出碎片, 拒绝入库
EXPECTED = {
    "identify": "players", "space_gravity": "space_field", "gaze_biomech": "gaze_biomech",
    "win_impact": "win_context", "counterfactual_pro": "counterfactual_pro",
    "commentary_pro": "commentary_pro",
}

def run_job(frame_dir, job, limit=8, every=1, start_from=0):
    cfg = JOBS[job]
    fd = pathlib.Path(frame_dir)
    outd = KB / "processed" / "pro_annotate" / fd.name
    outd.mkdir(parents=True, exist_ok=True)
    imgs = sorted(fd.glob("*.jpg")) + sorted(fd.glob("*.png"))
    picks = imgs[::every][start_from:start_from + limit]
    ctx_extra = player_lookup() if job in ("identify", "counterfactual_pro", "commentary_pro") else \
        kb_ctx("rules", 1200) if job == "win_impact" else ""
    ok = skip = 0
    for img in picks:
        out = outd / f"{img.stem}__{job}.json"
        if out.exists():
            continue
        # 链式 job 依赖 identify 前置产物; 没有则跳过(不算 FAIL, 保持批次范围=已识别帧)
        if job != "identify":
            base = outd / f"{img.stem}__identify.json"
            if not base.exists():
                skip += 1
                continue
            # 注入 identify 结果作为上下文(链式)
            try:
                prev_ctx = "已知球员与比分: " + json.dumps(
                    {k: v for k, v in json.loads(base.read_text(encoding='utf-8')).items()
                     if k in ("game", "possession")}, ensure_ascii=False)[:300]
            except Exception:
                prev_ctx = ""
        # win_impact 的确定性部分
        pre = {}
        if job == "win_impact":
            g = {}
            base = outd / f"{img.stem}__identify.json"
            if base.exists():
                try:
                    g = json.loads(base.read_text(encoding="utf-8")).get("scoreboard") or {}
                except Exception:
                    pass
            pre = win_context_calc(g.get("quarter", "Q4"), g.get("clock", "2:14"), g.get("score", ""))
        j, raw = vision_json(img, cfg["prompt"] + ("\n" + ctx_extra if ctx_extra else "") + ("\n" + prev_ctx if prev_ctx else ""),
                             cfg["system"])
        # 槽位校验: 顶层缺期望键 = 碎片输出, 不入库
        if j and EXPECTED.get(job) not in j:
            cands = [o for o in find_json_objects(raw) if isinstance(o, dict) and EXPECTED.get(job) in o]
            j = max(cands, key=lambda o: len(o)) if cands else None
        if j and EXPECTED.get(job) in j:
            j.update({"schema": "kb.pro.v1", "bvid": fd.name, "frame": img.name,
                      "annotator": "glm-5.3-flash", "ts": time.time(), **pre})
            out.write_text(json.dumps(j, ensure_ascii=False, indent=1), encoding="utf-8")
            ok += 1
            print(f"[{job}] {img.name} ok", flush=True)
        else:
            # 原始响应留痕, 供断点诊断
            (outd / f"{img.stem}__{job}.raw.txt").write_text(raw or "(empty)", encoding="utf-8")
            print(f"[{job}] {img.name} FAIL", flush=True)
        time.sleep(1.5)
    print(f"[{job}] batch done ok={ok} skip={skip}/{len(picks)}", flush=True)
    return ok

if __name__ == "__main__":
    fd = sys.argv[1]
    jobs = sys.argv[2].split(",") if len(sys.argv) > 2 else ["identify", "counterfactual_pro"]
    limit = int(sys.argv[3]) if len(sys.argv) > 3 else 8
    every = int(sys.argv[4]) if len(sys.argv) > 4 else 1
    start = int(sys.argv[5]) if len(sys.argv) > 5 else 0
    for jb in jobs:
        if jb == "all":
            for name in JOBS:
                run_job(fd, name, limit, every, start)
        else:
            run_job(fd, jb, limit, every, start)
