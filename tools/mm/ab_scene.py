#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""画面标注 A/B: glm-5.3-flash vs glm-5.3(主力) —— 同帧同 prompt 七键场景标注 + glm-5.3 盲评。

用途: 决定画面标注(vlm_scene_tag 类任务)用哪个模型跑量。
用法: python ab_scene.py [--n 10] [--img-dir tools/fast_data/b1/img] [--judge glm-5.3]
环境: ZHIPU_API_KEY(Coding Plan key,从环境读,严禁硬编码;本地未继承时用 PowerShell 从用户级注入)
产出: tools/mm/ab_scene_result.jsonl(逐帧逐模型+盲评) + tools/mm/ab_scene_report.md
注意: 与 AutoDL 侧 fix-asr 链共用同一 key(Coding Plan 并发≈5), 本脚本串行+429退避, 勿再加并发。
"""
import argparse
import base64
import json
import os
import random
import time
import urllib.error
import urllib.request
from pathlib import Path

ANTHROPIC_API = "https://open.bigmodel.cn/api/anthropic/v1/messages"
HERE = Path(__file__).resolve().parent
OUT = HERE / "ab_scene_result.jsonl"
REPORT = HERE / "ab_scene_report.md"

ROSTER_HINT = """两队球员名单(2025-26 赛季,用于识别画面球员与纠正音译):
休斯顿火箭: 杰伦·格林 阿尔佩伦·申京 凯文·杜兰特(若在场) 贾巴里·史密斯 阿门·汤普森 范弗里特 里德 谢泼德
达拉斯独行侠: 卢卡·东契奇(若已转会则忽略) 凯里·欧文 安东尼·戴维斯 克莱·汤普森 德里克·莱夫利 科比·怀特
球衣颜色参考: 火箭主场白/红,独行侠蓝/白;以画面实际为准。"""

SCENE_SYSTEM = f"""你是 NBA 比赛画面分析专家,负责为解说 AI 训练数据标注画面内容。{ROSTER_HINT}

对每一帧,按状态追踪范式回答(不确定就标 unknown,禁止编造):
1. shot_type: 转播镜头类型(closeup特写/follow跟拍/wide全景/replay回放/bench替补席/scoreboard记分牌/other)
2. court_zone: 画面主体球场区域(三分线外左/右/顶弧、禁区、中距离、后场,或 off-court 不在球场)
3. action: 正在发生的动作(如 持球突破/三分出手/篮下卡位/防守轮转/暂停/罚球/犯规判罚/回放高光)
4. offense: 进攻方球衣颜色特征或队伍判断(unknown 允许)
5. players_hint: 可辨识的球员(号码+位置特征),没有则 unknown
6. excitement: 画面激烈程度 1-5(5=对抗高潮/扣篮/绝杀类)
7. scoreboard: 若画面含记分牌,读出比分与剩余时间;否则 unknown

只输出一个 JSON 对象,七个键,值全为短中文短语。"""

JUDGE_SYSTEM = """你是 NBA 转播画面标注的质量评审。评判标准:
①准确性(与图像相符,不编造画面里没有的东西) ②细节丰富度(具体到球员/号码/区域)
③篮球术语专业度 ④七键结构完整、unknown 使用诚实(不确定就 unknown 优于硬编)。"""


def call(model, system, image_path=None, user_text="", max_tokens=4096, retries=6):
    content = []
    if image_path:
        b64 = base64.b64encode(Path(image_path).read_bytes()).decode()
        content.append({"type": "image", "source": {
            "type": "base64", "media_type": "image/jpeg", "data": b64}})
    content.append({"type": "text", "text": user_text})
    body = {"model": model, "max_tokens": max_tokens, "system": system,
            "messages": [{"role": "user", "content": content}]}
    for i in range(retries):
        try:
            req = urllib.request.Request(
                ANTHROPIC_API, data=json.dumps(body).encode(), headers={
                    "x-api-key": os.environ["ZHIPU_API_KEY"],
                    "anthropic-version": "2023-06-01",
                    "Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=180) as r:
                blocks = json.loads(r.read()).get("content", [])
            txt = next((b.get("text", "") for b in blocks if b.get("type") == "text"), "").strip()
            txt = txt.removeprefix("```json").removeprefix("```").removesuffix("```").strip()
            return txt
        except urllib.error.HTTPError as e:
            detail = b""
            try:
                detail = e.read()[:400]
            except Exception:
                pass
            if e.code == 400 and b"thinking" in detail:
                # 部分模型强制思考: 补 thinking 块重试一次
                body = dict(body, max_tokens=max(max_tokens, 6144),
                            thinking={"type": "enabled", "budget_tokens": 2048})
                continue
            if e.code in (429, 529) and i < retries - 1:
                time.sleep(20 * (i + 1))
                continue
            return f"__HTTP{e.code}__{detail.decode('utf-8', 'ignore')[:120]}"
        except Exception as e:
            if i == retries - 1:
                return f"__ERR__{str(e)[:120]}"
            time.sleep(5 * (i + 1))


def parse_json(txt):
    if not txt or txt.startswith("__"):
        return {"error": (txt or "empty")[:150]}
    try:
        return json.loads(txt)
    except json.JSONDecodeError:
        a, b = txt.find("{"), txt.rfind("}")
        if a >= 0 and b > a:
            try:
                return json.loads(txt[a:b + 1])
            except json.JSONDecodeError:
                pass
        return {"error": "unparseable", "raw": txt[:200]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=10)
    ap.add_argument("--img-dir", default=str(HERE.parent / "fast_data" / "b1" / "img"))
    ap.add_argument("--models", default="glm-5.3-flash,glm-5.3")
    ap.add_argument("--judge", default="glm-5.3")
    a = ap.parse_args()
    if not os.environ.get("ZHIPU_API_KEY"):
        raise SystemExit("缺 ZHIPU_API_KEY(环境注入,不落盘)")

    frames = sorted(p for p in Path(a.img_dir).glob("*.jpg"))
    if not frames:
        raise SystemExit(f"无帧: {a.img_dir}")
    picks = [frames[round(i * (len(frames) - 1) / max(a.n - 1, 1))] for i in range(a.n)]
    models = a.models.split(",")

    done = set()
    if OUT.exists():
        for line in OUT.read_text(encoding="utf-8").splitlines():
            try:
                rec = json.loads(line)
                if rec.get("phase") == "judge":
                    done.add(rec["frame"])
            except json.JSONDecodeError:
                pass
    rng = random.Random(20261004)
    out = open(OUT, "a", encoding="utf-8")
    stats = {m: {"win": 0, "score": [], "lat": [], "err": 0} for m in models}
    tie = 0

    for fp in picks:
        if fp.name in done:
            continue
        tags = {}
        for m in models:
            t0 = time.time()
            txt = call(m, SCENE_SYSTEM, image_path=fp,
                       user_text="标注这一帧,输出七键 JSON。")
            lat = round(time.time() - t0, 1)
            rec = parse_json(txt)
            tags[m] = rec
            out.write(json.dumps({"phase": "tag", "frame": fp.name, "model": m,
                                  "latency": lat, "raw": rec}, ensure_ascii=False) + "\n")
            out.flush()
            stats[m]["lat"].append(lat)
            if "error" in rec:
                stats[m]["err"] += 1
            print(f"[tag] {fp.name} {m} {lat}s {'OK' if 'error' not in rec else rec['error']}", flush=True)

        # 盲评: 随机先后,甲/乙匿名
        ok = [m for m in models if "error" not in tags[m]]
        first = models[0] if rng.random() < 0.5 else models[1]
        second = [m for m in models if m != first][0]
        if len(ok) < 2:
            verdict = {"better": "平", "score_jia": 0, "score_yi": 0,
                       "reason": "有模型报错,无法盲评", "first_model": first}
        else:
            jt = (f"标注甲({first}):\n{json.dumps(tags[first], ensure_ascii=False)}\n\n"
                  f"标注乙({second}):\n{json.dumps(tags[second], ensure_ascii=False)}\n\n"
                  '只输出 JSON: {"better":"甲"|"乙"|"平","score_jia":0-10,"score_yi":0-10,"reason":"≤40字"}')
            verdict = parse_json(call(a.judge, JUDGE_SYSTEM, image_path=fp,
                                      user_text=jt, max_tokens=3072))
            verdict["first_model"] = first
        out.write(json.dumps({"phase": "judge", "frame": fp.name,
                              "verdict": verdict}, ensure_ascii=False) + "\n")
        out.flush()

        # 解盲统计
        better = verdict.get("better", "平")
        winner = None
        if better in ("甲", "乙") and len(ok) == 2:
            winner = first if better == "甲" else second
        if winner:
            stats[winner]["win"] += 1
        else:
            tie += 1
        for m, key in ((first, "score_jia"), (second, "score_yi")):
            try:
                stats[m]["score"].append(float(verdict[key]))
            except (KeyError, TypeError, ValueError):
                pass
        print(f"[judge] {fp.name} better={better} winner={winner} "
              f"{verdict.get('reason', '')}", flush=True)

    out.close()

    def avg(xs):
        return round(sum(xs) / len(xs), 2) if xs else 0

    lines = [f"# 画面标注 A/B 报告({time.strftime('%Y-%m-%d %H:%M')})",
             f"- 帧源: {a.img_dir}(均匀抽 {a.n} 帧) | 盲评模型: {a.judge} | 盲评顺序每帧随机",
             "", "| 模型 | 胜场 | 平均分 | 平均耗时s | 报错 |", "|---|---|---|---|---|"]
    for m in models:
        lines.append(f"| {m} | {stats[m]['win']} | {avg(stats[m]['score'])} | "
                     f"{avg(stats[m]['lat'])} | {stats[m]['err']} |")
    lines.append(f"| 平局 | {tie} | — | — | — |")
    lines.append("")
    lines.append("## 逐帧明细")
    lines.append("")
    lines.append("| 帧 | 更优 | 甲/乙分 | 理由 |")
    lines.append("|---|---|---|---|")
    if OUT.exists():
        for line in OUT.read_text(encoding="utf-8").splitlines():
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            if rec.get("phase") != "judge":
                continue
            v = rec["verdict"]
            lines.append(f"| {rec['frame']} | {v.get('better')} "
                         f"({v.get('first_model','?')}=甲) | {v.get('score_jia')}/{v.get('score_yi')} "
                         f"| {v.get('reason','')} |")
    REPORT.write_text("\n".join(lines), encoding="utf-8")
    print(f"\n报告 → {REPORT}")
    for m in models:
        print(f"{m}: 胜 {stats[m]['win']} | 分 {avg(stats[m]['score'])} | "
              f"延迟 {avg(stats[m]['lat'])}s | 错 {stats[m]['err']}")
    print(f"平局: {tie}")


if __name__ == "__main__":
    main()
