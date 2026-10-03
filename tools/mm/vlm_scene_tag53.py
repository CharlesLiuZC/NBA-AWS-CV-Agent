#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GLM-5.3-flash 画面标注器(重标注版): Coding Plan Anthropic 端点, 支持视觉输入

与 vlm_scene_tag.py(4.6v-flash 旧产物)并行保留, 输出 tags_53.jsonl 用于:
  1) 替换质量不达标的旧画面标签
  2) A/B 对照量化 5.3 vs 4.6v-flash 差异
用法: python vlm_scene_tag53.py --video <mp4> [--resume]
环境: ZHIPU_API_KEY(Coding Plan key)
"""
import argparse
import base64
import json
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import urllib.request

ANTHROPIC_API = "https://open.bigmodel.cn/api/anthropic/v1/messages"
MODEL = os.environ.get("GLM_VISION_MODEL", "glm-5.3-flash")
CONCURRENCY = 4          # 5.3 思考模型 ~10s/条, 4 并发是速度/限流平衡点
STATUS = Path("/root/autodl-tmp/logs/mm_tag53_status.json")

ROSTER_HINT = """两队球员名单(2025-26 赛季,用于识别画面球员与纠正音译):
休斯顿火箭: 杰伦·格林 阿尔佩伦·申京 凯文·杜兰特(若在场) 贾巴里·史密斯 阿门·汤普森 范弗里特 里德 谢泼德
达拉斯独行侠: 卢卡·东契奇(若已转会则忽略) 凯里·欧文 安东尼·戴维斯 克莱·汤普森 德里克·莱夫利 科比·怀特
球衣颜色参考: 火箭主场白/红,独行侠蓝/白;以画面实际为准。"""

SYSTEM_PROMPT = f"""你是 NBA 比赛画面分析专家,负责为解说 AI 训练数据标注画面内容。{ROSTER_HINT}

对每一帧,按状态追踪范式回答(不确定就标 unknown,禁止编造):
1. shot_type: 转播镜头类型(closeup特写/follow跟拍/wide全景/replay回放/bench替补席/scoreboard记分牌/other)
2. court_zone: 画面主体球场区域(三分线外左/右/顶弧、禁区、中距离、后场,或 off-court 不在球场)
3. action: 正在发生的动作(如 持球突破/三分出手/篮下卡位/防守轮转/暂停/罚球/犯规判罚/回放高光)
4. offense: 进攻方球衣颜色特征或队伍判断(unknown 允许)
5. players_hint: 可辨识的球员(号码+位置特征),没有则 unknown
6. excitement: 画面激烈程度 1-5(5=对抗高潮/扣篮/绝杀类)
7. scoreboard: 若画面含记分牌,读出比分与剩余时间;否则 unknown

只输出一个 JSON 对象,七个键,值全为短中文短语。"""

FIELDS = ["shot_type", "court_zone", "action", "offense", "players_hint", "excitement", "scoreboard"]


def beat(stage, done_n, total_n):
    try:
        STATUS.parent.mkdir(exist_ok=True)
        STATUS.write_text(json.dumps({"track": "mm_tag53", "model": MODEL, "ts": time.time(),
                                      "stage": stage, "done": done_n, "total": total_n}))
    except OSError:
        pass


def call_glm53(image_path, retries=4):
    b64 = base64.b64encode(Path(image_path).read_bytes()).decode()
    body = json.dumps({
        "model": MODEL,
        "max_tokens": 4096,          # thinking 占额, 给大
        "system": SYSTEM_PROMPT,
        "messages": [{"role": "user", "content": [
            {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": b64}},
            {"type": "text", "text": "标注这一帧,输出七键 JSON。"},
        ]}],
    }).encode()
    for i in range(retries):
        try:
            req = urllib.request.Request(ANTHROPIC_API, data=body, headers={
                "x-api-key": os.environ["ZHIPU_API_KEY"],
                "anthropic-version": "2023-06-01",
                "Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=180) as resp:
                blocks = json.loads(resp.read()).get("content", [])
            txt = next((b.get("text", "") for b in blocks if b.get("type") == "text"), "").strip()
            txt = txt.removeprefix("```json").removeprefix("```").removesuffix("```").strip()
            return json.loads(txt)
        except urllib.error.HTTPError as e:
            if e.code in (429, 529) and i < retries - 1:
                time.sleep(20 * (i + 1))
                continue
            if i == retries - 1:
                return {"error": f"HTTP{e.code}"}
            time.sleep(5)
        except Exception as e:
            if i == retries - 1:
                return {"error": str(e)[:200]}
            time.sleep(3 * (i + 1))


def probe_duration(video):
    r = subprocess.run(["ffprobe", "-v", "quiet", "-print_format", "json",
                        "-show_format", str(video)], capture_output=True, text=True)
    return float(json.loads(r.stdout)["format"]["duration"])


def extract_frame(video, t, out_dir, idx):
    fp = out_dir / f"f{idx:05d}_{t:.1f}s.jpg"
    if not fp.exists():
        subprocess.run(["ffmpeg", "-loglevel", "quiet", "-ss", str(t), "-i", str(video),
                        "-frames:v", "1", "-q:v", "3", str(fp)], check=True, timeout=60)
    return fp


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", required=True)
    ap.add_argument("--out", default="tags_53.jsonl")
    ap.add_argument("--frames-dir", default="mm_frames")
    ap.add_argument("--interval", type=float, default=30.0)
    ap.add_argument("--resume", action="store_true")
    a = ap.parse_args()
    if not os.environ.get("ZHIPU_API_KEY"):
        sys.exit("缺 ZHIPU_API_KEY")

    dur = probe_duration(a.video)
    done = set()
    if a.resume and Path(a.out).exists():
        for line in open(a.out, encoding="utf-8"):
            try:
                done.add(round(json.loads(line)["t"], 1))
            except (json.JSONDecodeError, KeyError):
                pass
    fdir = Path(a.frames_dir)
    ts = [round(i * a.interval, 1) for i in range(int(dur // a.interval))
          if round(i * a.interval, 1) not in done]
    beat("start", 0, len(ts))
    print(f"时长 {dur:.0f}s, 待标注 {len(ts)} 帧(已跳过 {len(done)}), {CONCURRENCY} 并发")

    out = open(a.out, "a", encoding="utf-8")
    n_ok = 0
    with ThreadPoolExecutor(max_workers=CONCURRENCY) as pool:
        futs = {}
        for t in ts:
            fp = extract_frame(a.video, t, fdir, int(t * 10))
            futs[pool.submit(call_glm53, fp)] = (t, fp)
        for i, fut in enumerate(as_completed(futs)):
            t, fp = futs[fut]
            tag = fut.result()
            rec = {"t": t, "frame": str(fp), "model": MODEL, "raw": tag}
            rec.update({k: tag.get(k, "unknown") if isinstance(tag, dict) else "unknown" for k in FIELDS})
            out.write(json.dumps(rec, ensure_ascii=False) + "\n")
            out.flush()
            n_ok += 1
            beat("running", n_ok, len(ts))
            if n_ok % 10 == 0:
                print(f"[{n_ok}/{len(ts)}] t={t}s {rec.get('shot_type')}/{rec.get('action')}", flush=True)
    beat("done", n_ok, len(ts))
    print(f"完成 → {a.out}")


if __name__ == "__main__":
    main()
