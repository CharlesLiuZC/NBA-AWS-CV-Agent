# -*- coding: utf-8 -*-
"""构建篮球技战术术语表(中英对照+分类+定义) — 解说Agent/RAG/BasketJEV 共用
数据源: ①人工种子表(核心术语) ②enwiki 114 篇篮球词条(LLM 中英对照补全)
输出: knowledge_base/kg/tactics_glossary.json + tactics_glossary.md
用法: python build_tactics_glossary.py [--workers 6] [--no-llm](只出种子表)
"""
import json, os, sys, time, re, urllib.request, urllib.error
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed

ROOT = Path(__file__).resolve().parent.parent          # knowledge_base/
ENWIKI = ROOT / "processed" / "enwiki"
OUT_JSON = ROOT / "kg" / "tactics_glossary.json"
OUT_MD = ROOT / "kg" / "tactics_glossary.md"

CATS = ["防守战术", "进攻战术", "阵型落位", "基础术语", "统计规则", "比赛阶段", "技术动作"]

SEEDS = [
    # 防守战术
    {"zh": "二三联防", "en": "2-3 zone defense", "category": "防守战术", "def_zh": "两名前锋守底线两角、中锋坐镇篮下、两名后卫站弧顶的区域联防,护框最强但底角三分与短角是弱点。"},
    {"zh": "三二联防", "en": "3-2 zone defense", "category": "防守战术", "def_zh": "三名球员站外线、两名守内线的区域联防,对外线投篮压迫更强,篮下与两腰偏弱。"},
    {"zh": "一三一防守", "en": "1-3-1 defense", "category": "防守战术", "def_zh": "一人顶弧顶、三人横向站罚球线延长、一人守篮下的区域联防/压迫混合形态,常用双底线陷阱。"},
    {"zh": "一二一一场上紧逼", "en": "1-2-1-1 zone press", "category": "防守战术", "def_zh": "菱形站位的全场区域紧逼,发球后即夹击第一接球人,靠边线制造八秒违例与抢断。"},
    {"zh": "人盯人防守", "en": "man-to-man defense", "category": "防守战术", "def_zh": "每名防守者固定跟防一名对位者的基础防守体系,责任清晰,延伸出换防/挤过/绕过/夹击等分支。"},
    {"zh": "换人盯防(换防)", "en": "switch on defense", "category": "防守战术", "def_zh": "挡拆或掩护发生时防守者互换对位人的策略,消除错位漏人但可能制造大打小/小打大错位。"},
    {"zh": "收缩防守(协防)", "en": "help defense / sink", "category": "防守战术", "def_zh": "无球侧防守者向篮下收缩,准备补防突破的协同防守;代价是放空底角射手。"},
    {"zh": "包夹", "en": "double team", "category": "防守战术", "def_zh": "两名防守者同时围堵持球人的压迫策略,常用于逼球出星球员之手,代价是必有一个人被放空。"},
    {"zh": "陷阱夹击", "en": "trap", "category": "防守战术", "def_zh": "在边线/底线角主动形成双人夹击,利用边线当第三名防守者,逼迫跳传或八秒违例。"},
    {"zh": "绕前防守", "en": "front the post", "category": "防守战术", "def_zh": "防守者卡在低位接球人身前断绝喂球的内线防守,身后保护靠弱侧协防。"},
    {"zh": "虫式防守", "en": "amoeba defense", "category": "防守战术", "def_zh": "Tarkanian 发明的变化型区域紧逼,阵型随球流动不断变形,诱骗持球人进入埋伏区。"},
    {"zh": "box-and-one(四联一盯)", "en": "box-and-one defense", "category": "防守战术", "def_zh": "四人打区域联防+一人专门盯防对方头号得分手的混合防守。"},
    {"zh": "show/hedge(挡拆上抢)", "en": "hedge / show", "category": "防守战术", "def_zh": "防挡拆时大个子上提干扰持球人再回防自己人的两拍子策略,分为硬上抢与软展示。"},
    {"zh": "drop coverage(收缩防挡拆)", "en": "drop coverage", "category": "防守战术", "def_zh": "防挡拆时大个子留在罚球线附近守区不跟出,放对方中距离、护框优先的现代主流策略。"},
    # 进攻战术
    {"zh": "挡拆", "en": "pick and roll (PnR)", "category": "进攻战术", "def_zh": "掩护者给持球人做墙后切入篮下的二人配合,现代篮球最核心战术单元,衍生大量变化。"},
    {"zh": "手递手", "en": "handoff / DHO", "category": "进攻战术", "def_zh": "内线球员双手把球递给绕出的队友并顺势做墙的配合,常用于发动侧翼进攻。"},
    {"zh": "无球掩护", "en": "off-ball screen", "category": "进攻战术", "def_zh": "给无球队友做的掩护(下掩护/背掩护/交叉/电梯门),为射手创造接球出手空间。"},
    {"zh": "电梯门", "en": "elevator doors", "category": "进攻战术", "def_zh": "两名内线并排站位让射手从中间穿过后立即关门夹住追防者的双层掩护,勇士队招牌。"},
    {"zh": "普林斯顿进攻", "en": "Princeton offense", "category": "进攻战术", "def_zh": "强调空间/传球/反向跑动与不断读防守的团队进攻体系,核心是'让防守人一直做决定'。"},
    {"zh": "三角进攻", "en": "triangle offense", "category": "进攻战术", "def_zh": "强侧三人三角形站位为骨架、弱侧二人联动的体系,乔丹皮蓬与科比加索尔公牛湖人王朝招牌。"},
    {"zh": "七秒快攻(跑轰)", "en": "seven seconds or less", "category": "进攻战术", "def_zh": "德安东尼太阳队的高速进攻哲学:七秒内完成出手,大量提前推进与拖车三分。"},
    {"zh": "挡切体系(动进攻)", "en": "motion offense", "category": "进攻战术", "def_zh": "不给固定战术、靠连续传切掩护阅读防守的自由流动进攻,五人持续移动是铁律。"},
    {"zh": "五外站位(全员拉开)", "en": "five out", "category": "进攻战术", "def_zh": "五名球员全部站三分线外的极限空间站位,为持球突破清空禁区,现代小球常见。"},
    {"zh": "牛角战术发起", "en": "horns set", "category": "阵型落位", "def_zh": "两名内线站罚球线两角(牛角位)、持球人居弧顶、两射手沉底角的经典发起阵型。"},
    {"zh": "转换进攻(快攻)", "en": "transition / fast break", "category": "比赛阶段", "def_zh": "由守转攻的抢节奏阶段:抢板或抢断后第一时间长传或推进,赶在对方落位前完成攻击。"},
    {"zh": "二次进攻(冲抢前场板)", "en": "second chance", "category": "比赛阶段", "def_zh": "抢下前场篮板后获得的额外进攻回合,直接补篮或重新组织,是效率最高的得分来源之一。"},
    {"zh": "早进攻", "en": "early offense", "category": "比赛阶段", "def_zh": "对方立足未稳(3-8秒窗口)时发动的半成型攻击,快攻与阵地战之间的过渡形态。"},
    {"zh": "落位(半场阵地)", "en": "half-court set", "category": "比赛阶段", "def_zh": "双方均已落位后的阵地进攻阶段,战术配合与对位优劣成为主导。"},
    # 阵型落位
    {"zh": "低位背打", "en": "post up", "category": "阵型落位", "def_zh": "背对篮筐在低位(禁区腰位附近)接球强打的内线进攻方式。"},
    {"zh": "牛角位", "en": "elbow / horns", "category": "阵型落位", "def_zh": "罚球线两端延长线处的两个高位接应点,大量战术的策应与手递手发起点。"},
    {"zh": "底角三分", "en": "corner three", "category": "阵型落位", "def_zh": "两侧底角的三分出手,距离最短(6.7m)但突破分球价值最高的站位点位。"},
    {"zh": "四十五度(翼位)", "en": "wing", "category": "阵型落位", "def_zh": "三分线两侧 45 度的侧翼持球点,突破/投射/传导的三威胁位置。"},
    # 基础术语/技术动作
    {"zh": "空切", "en": "cut", "category": "技术动作", "def_zh": "无球球员快速切入篮下要球的跑动(直切/V切/反跑),撕裂防线的第一手段。"},
    {"zh": "反跑", "en": "backdoor cut", "category": "技术动作", "def_zh": "防守者过度封堵接球线时反向直插篮下的空切,常用在对方抢过掩护时。"},
    {"zh": "背掩护", "en": "back screen", "category": "技术动作", "def_zh": "掩护者从防守者身后设置的掩护,常为内线给射手做,制造换防大打小。"},
    {"zh": "欧洲步", "en": "Euro step", "category": "技术动作", "def_zh": "突破收球时横向迈两步错开护框者的终结步伐,吉诺比利/字母哥招牌。"},
    {"zh": "后撤步", "en": "step-back", "category": "技术动作", "def_zh": "运球中向后撤步拉开投篮空间的持球创造动作,哈登/东契奇的招牌武器。"},
    {"zh": "交叉变向", "en": "crossover", "category": "技术动作", "def_zh": "体前换手变向运球晃开重心的基础过人动作,艾弗森/欧文代表。"},
    {"zh": "空接", "en": "alley-oop", "category": "技术动作", "def_zh": "传球者抛向篮筐、接球者起跳空中接球直接扣/上篮的配合。"},
    {"zh": "打板", "en": "bank shot", "category": "技术动作", "def_zh": "借助篮板反弹入筐的投篮方式,45度角中距离与上篮常用,蒂姆·邓肯招牌。"},
    {"zh": "干拔", "en": "pull-up jumper", "category": "技术动作", "def_zh": "运球中急停直接起跳的跳投,无需收球调整的持球威胁延伸。"},
    {"zh": "犯规麻烦", "en": "foul trouble", "category": "基础术语", "def_zh": "球员个人犯规累积接近或达到限制(6犯离场),影响出场时间与防守强度的状态。"},
    {"zh": "垃圾时间", "en": "garbage time", "category": "基础术语", "def_zh": "胜负已定后双方换下主力的比赛尾段时间。"},
    {"zh": "绝杀", "en": "buzzer beater", "category": "基础术语", "def_zh": "计时器归零哨响前出手并命中的压哨球。"},
    {"zh": "失误", "en": "turnover", "category": "统计规则", "def_zh": "进攻方失去球权(被断/出界/违例/进攻犯规),bo5项基础数据之一。"},
    {"zh": "助攻", "en": "assist", "category": "统计规则", "def_zh": "直接导致队友得分的传球;NBA口径为得分者接球后不得运球超过两次拍地。"},
    {"zh": "正负值", "en": "plus-minus (+/-)", "category": "统计规则", "def_zh": "球员在场期间球队净胜/净负分值,粗糙但直观的在场影响力指标。"},
    {"zh": "使用率", "en": "usage rate", "category": "统计规则", "def_zh": "球员在场时占用球队回合终结权的比例,衡量球权集中度。"},
    {"zh": "真实命中率", "en": "true shooting % (TS%)", "category": "统计规则", "def_zh": "把三分与罚球折算进效率的投篮命中率:TS% = 得分 / (2×(出手+0.44×罚球出手))。"},
    {"zh": "攻防回合", "en": "possession", "category": "统计规则", "def_zh": "一次完整的进攻机会(以出手+篮板/失误/犯规终结),现代数据分析的基本单位。"},
    {"zh": "攻防效率", "en": "offensive/defensive rating", "category": "统计规则", "def_zh": "每百回合得分/失分,剔除节奏影响的球队攻防质量标准指标。"},
    # 比赛阶段
    {"zh": "攻防转换", "en": "transition", "category": "比赛阶段", "def_zh": "球权易主后由守转攻(或由攻转守)的比赛阶段,节奏与错位的高发窗口。"},
    {"zh": "关键球时刻", "en": "clutch time", "category": "比赛阶段", "def_zh": "最后五分钟分差五分以内的官方 clutch 口径,球星单打与犯规战术的高发段。"},
    {"zh": "暂停后的战术(ATO)", "en": "after timeout play (ATO)", "category": "比赛阶段", "def_zh": "暂停回来后第一回合的专属布置战术,教练功力的直接展示窗口。"},
    {"zh": "砍鲨战术", "en": "hack-a-shaq", "category": "防守战术", "def_zh": "对罚球差的对方球员故意犯规送其上罚球线的战术,以低命中率换球权。"},
    {"zh": "边线球战术", "en": "sideline out of bounds (SLOB)", "category": "进攻战术", "def_zh": "边线发球的既定战术配合,常见堆叠/单挡/假掩真切等快速出手机会。"},
    {"zh": "底线球战术", "en": "baseline out of bounds (BLOB)", "category": "进攻战术", "def_zh": "底线发球战术,篮下直接得分与底角三分是两大目标。"},
    {"zh": "ice/防挡拆下压", "en": "ice defense", "category": "防守战术", "def_zh": "防挡拆时把持球人往边线压、拒绝掩护发生的侧翼防守策略,现代 NBA 标配。"},
    {"zh": "错位单打", "en": "isolation mismatch", "category": "进攻战术", "def_zh": "利用换防制造的大打小/小打大错位后的清空单打,效率取决于对位差。"},
    {"zh": "拖车跟进", "en": "trailer", "category": "进攻战术", "def_zh": "快攻中落后的内线跟进者,负责冲抢篮板或弧顶接应,现代常为拖后三分点。"},
    {"zh": "无球端换防沟通", "en": "switch calls", "category": "防守战术", "def_zh": "防守组在掩护瞬间口头/手势统一换防决定的沟通机制,漏沟通=漏人三分。"},
]

ANTHROPIC_URL = "https://open.bigmodel.cn/api/anthropic/v1/messages"
MODEL = "glm-5.3-flash"

def call_glm(prompt: str, retries: int = 3) -> str:
    key = os.environ.get("ZHIPU_API_KEY", "")
    body = json.dumps({
        "model": MODEL,
        "max_tokens": 2048,
        "thinking": {"type": "enabled", "budget_tokens": 1024},
        "messages": [{"role": "user", "content": prompt}],
    }).encode()
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # 国内端点强制直连
    last = None
    for i in range(retries):
        try:
            req = urllib.request.Request(ANTHROPIC_URL, data=body, headers={
                "x-api-key": key, "anthropic-version": "2023-06-01",
                "content-type": "application/json"})
            with urllib.request.urlopen(req, timeout=90) as r:
                d = json.loads(r.read())
            texts = [b.get("text", "") for b in d.get("content", []) if b.get("type") == "text"]
            if texts and texts[0].strip():
                return texts[0]
            last = f"empty text blocks={d.get('content')}"
        except urllib.error.HTTPError as e:
            last = f"HTTP {e.code}"
            if e.code == 429:
                time.sleep(30 * (i + 1)); continue
        except Exception as e:
            last = str(e)
        time.sleep(8 * (i + 1))
    raise RuntimeError(f"GLM call failed: {last}")

def extract_json(text: str):
    m = re.search(r"\{[\s\S]*\}", text)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except Exception:
        return None

def build_enwiki_jobs():
    jobs = []
    for f in sorted(ENWIKI.glob("*.md")):
        title = f.stem.replace("__2", "").strip()
        head = f.read_text(encoding="utf-8", errors="ignore")[:900]
        if len(head) < 120:
            continue
        jobs.append({"en": title, "text": head})
    return jobs

PROMPT = """你是篮球技战术专家与术语翻译。根据英文维基百科词条《{title}》的节选,输出一个 JSON 对象(只要 JSON,不要其他文字):
{{"zh": "中文标准术语(如有约定俗成译名用译名,如 2-3 zone defense=二三联防)", "en": "{title}", "category": "从[防守战术,进攻战术,阵型落位,基础术语,统计规则,比赛阶段,技术动作]选一个最贴切的", "def_zh": "40-90字的中文定义,忠实于词条内容,写给篮球解说AI用"}}

词条节选:
{text}"""

def main():
    no_llm = "--no-llm" in sys.argv
    workers = 6
    for a in sys.argv[1:]:
        if a.startswith("--workers="):
            workers = int(a.split("=")[1])
    glossary = {s["zh"]: dict(s, source="seed") for s in SEEDS}
    print(f"seed terms: {len(glossary)}")
    jobs = [] if no_llm else build_enwiki_jobs()
    print(f"enwiki jobs: {len(jobs)}")
    done, fail = 0, []
    def work(j):
        p = PROMPT.format(title=j["en"], text=j["text"][:800])
        out = call_glm(p)
        obj = extract_json(out)
        if not obj or not obj.get("zh") or not obj.get("def_zh"):
            raise RuntimeError("unparseable")
        return obj
    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = {ex.submit(work, j): j for j in jobs}
        for fu in as_completed(futs):
            j = futs[fu]
            try:
                obj = fu.result()
                obj["source"] = "enwiki"
                glossary.setdefault(obj["zh"], obj)   # 种子优先,不覆盖
                done += 1
            except Exception as e:
                fail.append(j["en"])
            if done % 20 == 0:
                print(f"  progress {done}/{len(jobs)} (fail {len(fail)})")
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    items = sorted(glossary.values(), key=lambda x: (CATS.index(x["category"]) if x["category"] in CATS else 99, x["zh"]))
    OUT_JSON.write_text(json.dumps({"schema": "tactics_glossary.v1", "count": len(items), "terms": items},
                                   ensure_ascii=False, indent=1), encoding="utf-8")
    lines = ["# 篮球技战术术语表(中英对照)", "",
             f"> 共 {len(items)} 条 · 种子 {len(SEEDS)} + enwiki LLM 补全 {done} · 生成时间 {time.strftime('%Y-%m-%d %H:%M')}", ""]
    for cat in CATS:
        sub = [t for t in items if t["category"] == cat]
        if not sub:
            continue
        lines += [f"## {cat}({len(sub)})", "", "| 中文 | English | 定义 | 来源 |", "|---|---|---|---|"]
        lines += [f"| {t['zh']} | {t['en']} | {t['def_zh']} | {t['source']} |" for t in sub]
        lines.append("")
    if fail:
        lines += ["", f"> LLM 失败词条({len(fail)}): " + ", ".join(fail[:20])]
    OUT_MD.write_text("\n".join(lines), encoding="utf-8")
    print(f"DONE: {len(items)} terms -> {OUT_JSON}")
    print(f"  md: {OUT_MD}")
    print(f"  llm ok {done} / fail {len(fail)}")

if __name__ == "__main__":
    main()
