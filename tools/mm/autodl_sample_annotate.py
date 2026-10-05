#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""AutoDL 4090 本机·sample/ 高密度 1 秒帧倒序标注器（2026-10-05 新线）

帧源  : 本机数据盘 /root/autodl-tmp/nba_frames/2026-02-01_独行侠vs火箭/sample/（10420 帧, 1s 间隔）
模型  : 百炼 qwen3-vl-plus（OpenAI 兼容端点, key 在 WORK/bailian_env.local）
口径  : kb.framefeat.v1（与 298 帧场景帧线同 schema, annotator=autodl-qwen3-vl-plus）
队列  : frame_010420 → frame_000001 倒序（先 Q4 关键时刻, 断点续跑）
产物  : WORK/results_sample.jsonl + progress.json; 队列空时 touch DONE 供 keepalive 停机
部署  : tmux 会话 annot_s1 内 keepalive 循环拉起, 崩溃自动重启
纪律  : key 只读环境文件; flock 单实例; 429/5xx 指数退避; 读不出填 unknown 禁止编造
"""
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

WORK = "/root/autodl-tmp/nba_annot_sample"
FRAMES_DIR = "/root/autodl-tmp/nba_frames/2026-02-01_独行侠vs火箭/sample"
RESULTS = os.path.join(WORK, "results_sample.jsonl")
ERRORS = os.path.join(WORK, "results_errors.jsonl")
PROGRESS = os.path.join(WORK, "progress.json")
DONE_MARK = os.path.join(WORK, "DONE")
ENV_FILE = os.path.join(WORK, "bailian_env.local")
LOCK = os.path.join(WORK, "runner.lock")

MODEL = "qwen3-vl-plus"
MAX_RETRY = 5
MAX_STRIKES = 3
PUSH_EVERY = 25          # 每 N 帧回写 progress(Hermes 侧每 15min 来镜像拉取)

SYSTEM = "你是 NBA 画面特征工程标注员（Qwen2.5-Omni 训练供数）。只输出一个 JSON 对象：不要 markdown 代码块、不要解释文字。读不出的一律填 \"unknown\"，禁止编造。"

PROMPT_TMPL = """标注这张 NBA 比赛画面帧（火箭 HOU 红白球衣 vs 独行侠 DAL 蓝深球衣，2026-02-01 交锋 HOU 111-107 DAL @Toyota Center 的全场回放；帧名 frame_%06d.jpg 的数字≈该回放视频的秒数）。回放/横幅里的终场比分不算当前比分，按画面记分牌读。这是 1 秒间隔密集帧，可能与相邻帧内容近似，仍按本帧画面独立判读。

按 kb.framefeat.v1 输出 JSON：
{"schema":"kb.framefeat.v1","frame":"frame_%06d.jpg",
 "material_type":"real_game",
 "game":{"quarter":"Q1|Q2|Q3|Q4|OT|unknown","game_clock":"m:ss|unknown","shot_clock":"整数|unknown","score":"HOU xx-xx DAL|unknown","source":"vlm_read","note":"记分牌判读依据一句（可含回放横幅说明）"},
 "possession":"HOU|DAL|unknown（简短描述可附在句中：谁持球/发球/推进方向）",
 "formation":"阵型与攻防描述一两句（offense: transition_early/horns/isolation/motion/low_post_set/unknown；defense: man/zone_2_3/switch_heavy/drop/unknown，写进描述）",
 "players":[{"id":"HOU_7|DAL_32|out_1","team":"HOU|DAL","zone":"paint|elbow_high|elbow_low|top|left_wing|right_wing|left_corner|right_corner|backcourt|unknown","action":"推进|退防|掩护|卡位|顺下|外弹|持球单打|无球跑动|协同防守|护框|抢板|unknown","pressure":"tight|open|double|unknown","visible":true,"desc":"球衣颜色+号码置信+位置一句话"}],
 "ball":{"zone":"paint|top|wing|corner|backcourt|unknown","with_player":"HOU_28|unknown"},
 "features":{"F2_qual":{"space_hint":"谁是空间点/哪里开阔|unknown","gravity_hint":"谁吸走两人防守|unknown","contest":"tight|open|unknown"},
             "F3_hint":{"phase":"early_offense|set_play|clock_pressure|dead_ball|unknown","transition":"yes|no|unknown"},
             "F4_qual":{"shot_quality_guess":"wide_open_three|open_three|contested_mid|rim_attempt|null"}},
 "teacher":{"event":"pick_and_roll|isolation|transition|fast_break|zone_defense|defense_set|dead_ball_reset|offensive_rebound|tactics_board|training_drill|unknown",
            "key_players":[],"space_creator":[],"gravity_creator":[],"actual_action":"一两句","alternatives":[{"option":"...","probability":0.5}],"why":"战术因果一句","counterfactual":"一句"},
 "annotator":"autodl-qwen3-vl-plus","confidence":0.0到1.0}

【纪律（WorldState 缺失纪律）】读不出→"unknown" 禁止编造；视角外球员不进 players（尽量列全可见球员≥5，非比赛画面如实少列）；记分牌可见才填 game；先判断画面类型（比赛/回放/演播室/广告/观众，回放帧 game.note 里注明，非比赛段 material_type 照实填 broll 并如实简标）。
【球员号码表】HOU(红/白)：#7杜兰特 #28申京 #12亚当斯 #10贾巴里·史密斯 #1阿门·汤普森 #17伊森 #30卡佩拉 #8泰特 #5范弗里特 #15谢泼德 #36斯玛特 #31博格丹诺维奇。DAL(蓝/深)：#32弗拉格 #11欧文 #2莱夫利 #21加福德 #25P.J.华盛顿 #13马绍尔(实穿13号) #16考德威尔-马丁 #7鲍威尔 #0克里斯蒂 #34阿尔达马。认不出号码→out_1/out_2+颜色位置描述。裁判/教练=official_1 等或不进 players。"""


def log(msg):
    print(f"[{datetime.now().strftime('%m-%d %H:%M:%S')}] {msg}", flush=True)


def load_env():
    env = {}
    for ln in open(ENV_FILE, encoding="utf-8"):
        ln = ln.strip()
        if "=" in ln and not ln.startswith("#"):
            k, v = ln.split("=", 1)
            env[k.strip()] = v.strip().strip('"').strip("'")
    key = env.get("BAILIAN_API_KEY")
    base = env.get("BAILIAN_OPENAI") or env.get("BAILIAN_BASE")
    if not key or not base:
        log("FATAL: bailian_env.local 缺 BAILIAN_API_KEY/BAILIAN_OPENAI")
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


def call_vlm(img_path, key, base, max_tokens=2500):
    with open(img_path, "rb") as f:
        b64 = base64.b64encode(f.read()).decode()
    n = int(re.search(r"(\d{6})", os.path.basename(img_path)).group(1))
    body = json.dumps({
        "model": MODEL, "max_tokens": max_tokens, "temperature": 0.2,
        "messages": [{"role": "system", "content": SYSTEM},
                     {"role": "user", "content": [
                         {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}},
                         {"type": "text", "text": PROMPT_TMPL % (n, n)}]}],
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


def write_progress(frontier, done_count, remaining):
    json.dump({"frontier_frame": frontier, "done_count": done_count,
               "queue_remaining": remaining, "model": MODEL,
               "direction": "reverse_sample_1s", "updated_at": datetime.now().isoformat()},
              open(PROGRESS, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def main():
    limit, workers = 0, 6
    if "--limit" in sys.argv:
        limit = int(sys.argv[sys.argv.index("--limit") + 1])
    if "--workers" in sys.argv:
        workers = int(sys.argv[sys.argv.index("--workers") + 1])
    os.makedirs(WORK, exist_ok=True)
    guard = open(LOCK, "w")
    try:
        fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        log("已有实例在跑，退出")
        return

    key, base = load_env()
    done_frames = {r.get("frame") for r in load_jsonl(RESULTS) if r.get("frame")}
    strikes = {}
    for e in load_jsonl(ERRORS):
        strikes[e["frame"]] = strikes.get(e["frame"], 0) + 1

    all_frames = sorted((int(re.search(r"(\d+)", f).group(1)), f)
                        for f in os.listdir(FRAMES_DIR) if f.endswith(".jpg"))
    queue = [f for n, f in reversed(all_frames)
             if f not in done_frames and strikes.get(f, 0) < MAX_STRIKES]
    log(f"启动: 队列 {len(queue)}/{len(all_frames)} (done={len(done_frames)} workers={workers})")
    if limit:
        queue = queue[:limit]
    if not queue:
        log("队列空，任务完成")
        write_progress(0, len(done_frames), 0)
        open(DONE_MARK, "w").write(datetime.now().isoformat())
        return

    stats = {"ok": 0, "fail": 0, "wrote": 0, "dispatched": 0}
    state_lock = threading.Lock()
    t_start = time.time()
    done_local = set(done_frames)

    def annotate_one(fname):
        img = os.path.join(FRAMES_DIR, fname)
        obj, latency, usage, err = None, 0, 0, None
        for att in range(MAX_RETRY):
            try:
                txt, latency, usage = call_vlm(img, key, base)
                obj = parse_loose(txt)
                if obj and "players" in obj and "game" in obj:
                    break
                obj = None
                log(f"  {fname} att{att+1}: 解析失败(len={len(txt)})，重试")
            except urllib.error.HTTPError as e:
                err = f"HTTP {e.code}"
                wait = min(90, 8 * (2 ** att))
                log(f"  {fname} att{att+1}: {err}，退避 {wait}s")
                time.sleep(wait)
            except Exception as e:
                err = repr(e)[:100]
                log(f"  {fname} att{att+1}: {err}，退避 15s")
                time.sleep(15)
        with state_lock:
            if obj is None:
                with open(ERRORS, "a", encoding="utf-8") as f:
                    f.write(json.dumps({"frame": fname, "error": err or "parse_fail",
                                        "at": datetime.now().isoformat()}, ensure_ascii=False) + "\n")
                stats["fail"] += 1
                log(f"  {fname} 最终失败({err})")
            else:
                obj["frame"] = fname
                obj.setdefault("schema", "kb.framefeat.v1")
                obj.setdefault("annotator", "autodl-qwen3-vl-plus")
                obj.setdefault("confidence", 0.8)
                obj["_meta"] = {"model": MODEL, "latency_s": latency, "usage_tokens": usage}
                with open(RESULTS, "a", encoding="utf-8") as f:
                    f.write(json.dumps(obj, ensure_ascii=False) + "\n")
                stats["ok"] += 1
                stats["wrote"] += 1
                done_local.add(fname)
                el = time.time() - t_start
                log(f"  {fname} ok ({latency}s, {usage}tok) [{stats['ok']}/{len(queue)}] 均 {el/(stats['ok']+stats['fail']):.1f}s/帧")
            stats["dispatched"] += 1
            if stats["wrote"] >= PUSH_EVERY:
                write_progress(int(re.search(r"(\d+)", fname).group(1)),
                               len(done_local), len(queue) - stats["dispatched"])
                stats["wrote"] = 0

    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = [ex.submit(annotate_one, f) for f in queue]
        for _ in as_completed(futs):
            pass

    write_progress(0, len(done_local), len(queue) - stats["ok"] - stats["fail"])
    log(f"本轮退出: ok={stats['ok']} fail={stats['fail']}/{len(queue)}")
    if not [f for n, f in reversed(all_frames)
            if f not in done_local and strikes.get(f, 0) < MAX_STRIKES]:
        open(DONE_MARK, "w").write(datetime.now().isoformat())
        log("全部完成，写 DONE 标记")


if __name__ == "__main__":
    main()
