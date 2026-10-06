# -*- coding: utf-8 -*-
"""kb.pro.v1 共享: prompt 构造(注入知识库上下文) + GLM 调用 + 校验。
六 job (identify/space_gravity/gaze_biomech/win_impact/counterfactual_pro/commentary_pro) 复用。
"""
import sys, json, time, pathlib, base64

SKILL = pathlib.Path(__file__).resolve().parent
KB = pathlib.Path(r"D:\Desktop\NBA AWS\knowledge_base")
sys.path.insert(0, str(SKILL))
sys.path.insert(0, r'D:/Desktop/NBA AWS/skills/glm-kb-annotate/scripts')
from glm_client import chat, extract_json

KBCTX_FILES = {
    "player_cards": KB / "processed" / "gameday_1010" / "team_HOU_players.md",
    "player_cards_dal": KB / "processed" / "gameday_1010" / "team_DAL_players.md",
    "team_styles": KB / "processed" / "seed" / "team_styles.md",
    "rules": KB / "processed" / "seed" / "rules_tactics.md",
}
CACHE = {}

def kb_ctx(key, cap=2500):
    if key not in CACHE:
        f = KBCTX_FILES.get(key)
        CACHE[key] = f.read_text(encoding="utf-8", errors="replace")[:cap] if f and f.exists() else ""
    return CACHE[key]

def vision_json(img_path, prompt, system, temperature=0.1, max_tokens=2600, retries=2):
    for att in range(retries + 1):
        try:
            # 重试时附加严格 JSON 纠偏(模型偶发输出散文/标题而非 JSON)
            extra = "\n\n【重要】只输出一个合法 JSON 对象, 不要任何散文/标题/解释/代码围栏。" if att > 0 else ""
            txt = chat("glm-5.3-flash", prompt + extra, image_path=str(img_path),
                       system=system, temperature=temperature, max_tokens=max_tokens)
            j = extract_json(txt)
            if j:
                return j, txt
            # 容错: 逐行 JSONL
            arr = []
            for line in txt.splitlines():
                line = line.strip().rstrip(",")
                if line.startswith("{") and line.endswith("}"):
                    try:
                        arr.append(json.loads(line))
                    except Exception:
                        pass
            if len(arr) == 1:
                return arr[0], txt
            if att < retries:
                print(f"  [json retry {att}] non-JSON prose output", flush=True)
                time.sleep(8)
        except Exception as e:
            print(f"  [glm retry {att}] {repr(e)[:70]}", flush=True)
            time.sleep(20 + att * 25)
    return None, ""

def win_context_calc(quarter, clock_str, score_line):
    """确定性胜率语境计算(不靠 VLM 猜): 剩余回合数=剩余时间/14.6s。"""
    try:
        m, s = clock_str.split(":")
        t = int(m) * 60 + int(s)
    except Exception:
        return {}
    import re
    sc = re.findall(r"(\d+)\s*-\s*(\d+)", score_line or "")
    diff = int(sc[0][0]) - int(sc[0][1]) if sc else 0
    poss = max(0, round(t / 14.6, 1))
    lev = "garbage" if abs(diff) > 20 else ("clutch" if (quarter in ("Q4", "Q5") and t <= 300 and abs(diff) <= 5) else "normal")
    return {"score_diff": diff, "leader": "A" if diff > 0 else ("B" if diff < 0 else "tie"),
            "time_sec": t, "possessions_left_est": poss,
            "avg_possession_sec": 14.6, "leverage_qual": lev}

def player_lookup(prompt_extra=""):
    return (f"【火箭号码表】#7杜兰特(26.6分/6.0板/4.2助,3P43%,单打关键球) #28申京(19.1/10.3/4.9,策应中轴,低位+手递手) "
            f"#12亚当斯(篮板墙/掩护质量) #10贾巴里史密斯(3P35%,空间四号位) #1阿门汤普森(14.1/8.2/3.8,防守扫荡/转换) "
            f"#17伊森(抢断/前场篮板/底角) #30卡佩拉(吃饼/护框) #5范弗里特(控场/指挥) #36斯玛特 #31博格丹诺维奇\n"
            f"【独行侠号码表】#32弗拉格(状元,全能前锋) #11欧文(单打终结/控球大师) #2莱夫利(吃饼/护框) "
            f"#21加福德(顺下/空中接力) #25华盛顿(3D) #3马绍尔(衔接) #7鲍威尔 #34阿尔达马\n"
            f"【风格】火箭=防守身体流/篮板海/申京高位策应+KD单打; 独行侠=换防长度/双塔/弗拉格组织\n{prompt_extra}")
