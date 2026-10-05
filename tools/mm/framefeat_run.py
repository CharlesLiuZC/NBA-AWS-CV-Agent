#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""kb.framefeat.v1 通用帧标注器（Hermes 版, 2026-10-05 交锋场次线）

由 hermes_sample_annotate.py 泛化: 帧目录/工作目录/比赛描述/标注者全部参数化,
支持任意场次目录。断点续跑+flock 单实例+429 退避+DONE 标记, 语义同前。
用法:
  python3 framefeat_run.py --frames <dir> --work <dir> [--game-desc "..."]
      [--workers 14] [--limit N] [--direction reverse|forward] [--annotator TAG]
"""
import argparse
import base64
import fcntl
import json
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime

SYSTEM = "你是 NBA 画面特征工程标注员（Qwen2.5-Omni 训练供数）。只输出一个 JSON 对象：不要 markdown 代码块、不要解释文字。读不出的一律填 \"unknown\"，禁止编造。"

PROMPT_TMPL = """标注这张 NBA 比赛画面帧（火箭 HOU 红白球衣 vs 独行侠 DAL 蓝深球衣；【比赛背景】{desc}；帧名 frame_%06d.jpg 的数字≈该回放视频的秒数）。回放/横幅里的比分不算当前比分，按画面记分牌读；回放/演播室/广告帧在 game.note 注明并如实降置信。

按 kb.framefeat.v1 输出 JSON：
{{"schema":"kb.framefeat.v1","frame":"frame_%06d.jpg",
 "material_type":"real_game",
 "game":{{"quarter":"Q1|Q2|Q3|Q4|OT|unknown","game_clock":"m:ss|unknown","shot_clock":"整数|unknown","score":"HOU xx-xx DAL|unknown","source":"vlm_read","note":"记分牌判读依据一句（可含回放横幅说明）"}},
 "possession":"HOU|DAL|unknown（简短描述可附在句中：谁持球/发球/推进方向）",
 "formation":"阵型与攻防描述一两句（offense: transition_early/horns/isolation/motion/low_post_set/unknown；defense: man/zone_2_3/switch_heavy/drop/unknown，写进描述）",
 "players":[{{"id":"HOU_7|DAL_32|out_1","team":"HOU|DAL","zone":"paint|elbow_high|elbow_low|top|left_wing|right_wing|left_corner|right_corner|backcourt|bench|sideline|unknown","action":"推进|退防|掩护|卡位|顺下|外弹|持球单打|无球跑动|协同防守|护框|抢板|unknown","pressure":"tight|open|double|unknown","visible":true,"desc":"球衣颜色+号码置信+位置一句话"}}],
 "ball":{{"zone":"paint|top|wing|corner|backcourt|unknown","with_player":"HOU_28|unknown"}},
 "features":{{"F2_qual":{{"space_hint":"谁是空间点/哪里开阔|unknown","gravity_hint":"谁吸走两人防守|unknown","contest":"tight|open|unknown"}},
             "F3_hint":{{"phase":"early_offense|set_play|clock_pressure|dead_ball|unknown","transition":"yes|no|unknown"}},
             "F4_qual":{{"shot_quality_guess":"wide_open_three|open_three|contested_mid|rim_attempt|null"}}}},
 "teacher":{{"event":"pick_and_roll|isolation|transition|fast_break|zone_defense|defense_set|dead_ball_reset|offensive_rebound|tactics_board|training_drill|unknown",
            "key_players":[],"space_creator":[],"gravity_creator":[],"actual_action":"一两句","alternatives":[{{"option":"...","probability":0.5}}],"why":"战术因果一句","counterfactual":"一句"}},
 "annotator":"{annotator}","confidence":0.0到1.0}}

【纪律（WorldState 缺失纪律）】读不出→"unknown" 禁止编造；视角外球员不进 players（尽量列全可见球员≥5，非比赛画面如实少列）；记分牌可见才填 game；先判断画面类型（比赛/回放/演播室/广告/观众），非比赛段 material_type 照实填 broll 并如实简标；替补席球员 zone=bench、场边 zone=sideline。
【球员号码表】HOU(红/白)：#7杜兰特 #28申京 #12亚当斯 #10贾巴里·史密斯 #1阿门·汤普森 #2芬尼-史密斯 #17伊森 #30卡佩拉 #8泰特 #5范弗里特 #15谢泼德 #36斯玛特 #31博格丹诺维奇。DAL(蓝/深)：#32弗拉格 #11欧文 #2莱夫利 #21加福德 #25P.J.华盛顿 #13马绍尔(实穿13号) #16考德威尔-马丁 #7鲍威尔 #0克里斯蒂 #34阿尔达马。认不出号码→out_1/out_2+颜色位置描述。裁判/教练=official_1 等或不进 players。"""

DEFAULT_DESC = "2025-26 赛季常规赛火箭 vs 独行侠交锋之一，具体场次日期未知，以画面记分牌与横幅为准"


def log(msg):
    print(f"[{datetime.now().strftime('%m-%d %H:%M:%S')}] {msg}", flush=True)


def load_env(env_file):
    env = {}
    for ln in open(env_file, encoding="utf-8"):
        ln = ln.strip()
        if "=" in ln and not ln.startswith("#"):
            k, v = ln.split("=", 1)
            env[k.strip()] = v.strip().strip('"').strip("'")
    key = env.get("BAILIAN_API_KEY")
    base = env.get("BAILIAN_OPENAI") or env.get("BAILIAN_BASE")
    if not key or not base:
        log("FATAL: env 缺 BAILIAN_API_KEY/BAILIAN_OPENAI")
        sys.exit(1)
    return key, base.rstrip("/")


def load_jsonl(path):
    items = []
    if os.path.exists(path):
        for ln in open(path, encoding="utf-8"):
            ln = ln.strip()
            if ln:
                try:
                    items.append(json.loads(ln))
                except json.JSONDecodeError:
                    pass
    return items


def call_vlm(img_path, key, base, model, prompt, max_tokens=2500):
    with open(img_path, "rb") as f:
        b64 = base64.b64encode(f.read()).decode()
    body = json.dumps({
        "model": model, "max_tokens": max_tokens, "temperature": 0.2,
        "messages": [{"role": "system", "content": SYSTEM},
                     {"role": "user", "content": [
                         {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}},
                         {"type": "text", "text": prompt}]}],
    }).encode()
    req = urllib.request.Request(base + "/chat/completions", data=body, headers={
        "Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=180) as r:
        d = json.loads(r.read())
    txt = d["choices"][0]["message"].get("content", "") or ""
    return txt, round(time.time() - t0, 1), d.get("usage", {}).get("total_tokens")


def parse_loose(txt):
    m = re.search(r"\{.*\}", txt, re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except json.JSONDecodeError:
        try:
            return json.loads(m.group(0).replace("\n", " ").replace(",}", "}").replace(",]", "]"))
        except json.JSONDecodeError:
            return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--frames", required=True)
    ap.add_argument("--work", required=True)
    ap.add_argument("--game-desc", default=DEFAULT_DESC)
    ap.add_argument("--annotator", default="hermes-qwen3-vl-plus")
    ap.add_argument("--workers", type=int, default=14)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--direction", choices=["reverse", "forward"], default="reverse")
    ap.add_argument("--model", default="qwen3-vl-plus")
    a = ap.parse_args()

    os.makedirs(a.work, exist_ok=True)
    RESULTS = os.path.join(a.work, "results.jsonl")
    ERRORS = os.path.join(a.work, "errors.jsonl")
    PROGRESS = os.path.join(a.work, "progress.json")
    DONE_MARK = os.path.join(a.work, "DONE")
    LOCK = os.path.join(a.work, "runner.lock")
    env_candidates = [os.path.join(a.work, "bailian_env.local"),
                      os.path.expanduser("~/nba-annot/bailian_env.local")]
    env_file = next((p for p in env_candidates if os.path.exists(p)), None)
    if not env_file:
        log("FATAL: 找不到 bailian_env.local")
        sys.exit(1)

    guard = open(LOCK, "w")
    try:
        fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        log("已有实例在跑，退出")
        return

    key, base = load_env(env_file)
    done_frames = {r.get("frame") for r in load_jsonl(RESULTS) if r.get("frame")}
    strikes = {}
    for e in load_jsonl(ERRORS):
        strikes[e["frame"]] = strikes.get(e["frame"], 0) + 1

    all_frames = sorted((int(re.search(r"(\d+)", f).group(1)), f)
                        for f in os.listdir(a.frames) if f.endswith(".jpg"))
    if a.direction == "reverse":
        all_frames.reverse()
    queue = [f for n, f in all_frames
             if f not in done_frames and strikes.get(f, 0) < 3]
    log(f"启动: {os.path.basename(a.frames)} 队列 {len(queue)}/{len(all_frames)} (done={len(done_frames)} workers={a.workers})")
    if a.limit:
        queue = queue[:a.limit]
    if not queue:
        log("队列空，任务完成")
        json.dump({"done_count": len(done_frames), "queue_remaining": 0,
                   "updated_at": datetime.now().isoformat()},
                  open(PROGRESS, "w", encoding="utf-8"))
        open(DONE_MARK, "w").write(datetime.now().isoformat())
        return

    prompt_tmpl = (PROMPT_TMPL.replace("{desc}", a.game_desc)
                   .replace("{annotator}", a.annotator)
                   .replace("{{", "{").replace("}}", "}"))
    stats = {"ok": 0, "fail": 0, "wrote": 0, "disp": 0}
    lock = threading.Lock()
    t0 = time.time()
    done_local = set(done_frames)

    def one(fname):
        img = os.path.join(a.frames, fname)
        n = int(re.search(r"(\d+)", fname).group(1))
        prompt = prompt_tmpl % (n, n)
        obj, latency, usage, err = None, 0, 0, None
        for att in range(5):
            try:
                txt, latency, usage = call_vlm(img, key, base, a.model, prompt)
                obj = parse_loose(txt)
                if obj and "players" in obj and "game" in obj:
                    break
                obj = None
                log(f"  {fname} att{att+1}: 解析失败(len={len(txt)})")
            except urllib.error.HTTPError as e:
                err = f"HTTP {e.code}"
                wait = min(90, 8 * (2 ** att))
                log(f"  {fname} att{att+1}: {err}，退避 {wait}s")
                time.sleep(wait)
            except Exception as e:
                err = repr(e)[:100]
                log(f"  {fname} att{att+1}: {err}，退避 15s")
                time.sleep(15)
        with lock:
            if obj is None:
                with open(ERRORS, "a", encoding="utf-8") as f:
                    f.write(json.dumps({"frame": fname, "error": err or "parse_fail",
                                        "at": datetime.now().isoformat()}, ensure_ascii=False) + "\n")
                stats["fail"] += 1
                log(f"  {fname} 最终失败({err})")
            else:
                obj["frame"] = fname
                obj.setdefault("schema", "kb.framefeat.v1")
                obj.setdefault("annotator", a.annotator)
                obj.setdefault("confidence", 0.8)
                obj["_meta"] = {"model": a.model, "latency_s": latency,
                                "usage_tokens": usage, "gamedir": os.path.basename(a.frames)}
                with open(RESULTS, "a", encoding="utf-8") as f:
                    f.write(json.dumps(obj, ensure_ascii=False) + "\n")
                stats["ok"] += 1
                stats["wrote"] += 1
                done_local.add(fname)
                el = time.time() - t0
                log(f"  {fname} ok ({latency}s, {usage}tok) [{stats['ok']}/{len(queue)}] 均 {el/(stats['ok']+stats['fail']):.1f}s/帧")
            stats["disp"] += 1
            if stats["wrote"] >= 25:
                json.dump({"done_count": len(done_local),
                           "queue_remaining": len(queue) - stats["disp"],
                           "updated_at": datetime.now().isoformat()},
                          open(PROGRESS, "w", encoding="utf-8"))
                stats["wrote"] = 0

    with ThreadPoolExecutor(max_workers=a.workers) as ex:
        futs = [ex.submit(one, f) for f in queue]
        for _ in as_completed(futs):
            pass

    json.dump({"done_count": len(done_local), "queue_remaining": stats["fail"],
               "updated_at": datetime.now().isoformat()},
              open(PROGRESS, "w", encoding="utf-8"))
    log(f"本轮退出: ok={stats['ok']} fail={stats['fail']}/{len(queue)}")
    if not [f for n, f in all_frames if f not in done_local and strikes.get(f, 0) < 3]:
        open(DONE_MARK, "w").write(datetime.now().isoformat())
        log("全部完成，写 DONE")


if __name__ == "__main__":
    main()
