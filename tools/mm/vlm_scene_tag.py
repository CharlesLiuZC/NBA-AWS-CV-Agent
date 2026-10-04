#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GLM-4.6V 画面标注器:锁定场关键帧 → 领域知识注入的场景标签(时间戳级)

用法(AutoDL 或本地均可,需 ZHIPU_API_KEY 环境变量):
  python vlm_scene_tag.py --video /root/autodl-tmp/data/cctv_dal_hou.mp4 --out tags.jsonl
  python vlm_scene_tag.py --resume            # 断点续跑(读已有 tags.jsonl 跳过)

产出 jsonl 每行: {"t": 秒, "frame": 路径, "shot_type", "court_zone", "action",
                  "offense", "players_hint", "excitement", "scoreboard", "raw"}
设计文档: docs/MM_ALIGNMENT_DESIGN.md §二/§三
"""
import argparse
import base64
import json
import os
import subprocess
import sys
import time
from pathlib import Path

API_BASE = "https://open.bigmodel.cn/api/paas/v4/chat/completions"
MODEL = os.environ.get("GLM_VISION_MODEL", "glm-4.6v")

# ── 领域知识注入:两队球员中文名热词 + 战术词汇(从知识库 teams_profile 提炼) ──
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


def probe_duration(video):
    r = subprocess.run(["ffprobe", "-v", "quiet", "-print_format", "json",
                        "-show_format", str(video)], capture_output=True, text=True)
    return float(json.loads(r.stdout)["format"]["duration"])


def extract_frame(video, t, out_dir, idx):
    """精准时间戳抽帧(视频 PTS 秒)"""
    fp = out_dir / f"f{idx:05d}_{t:.1f}s.jpg"
    if not fp.exists():
        subprocess.run(["ffmpeg", "-loglevel", "quiet", "-ss", str(t), "-i", str(video),
                        "-frames:v", "1", "-q:v", "3", str(fp)], check=True, timeout=60)
    return fp


def call_glm(image_path, retries=4):
    import urllib.request
    b64 = base64.b64encode(Path(image_path).read_bytes()).decode()
    body = json.dumps({
        "model": MODEL,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": [
                {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}},
                {"type": "text", "text": "标注这一帧,输出七键 JSON。"},
            ]},
        ],
        "thinking": {"type": "disabled"},  # glm-4.6v 是思考模型,禁思考防 content 被吞
        "temperature": 0.1, "max_tokens": 800,
    }).encode()
    for i in range(retries):
        try:
            req = urllib.request.Request(API_BASE, data=body, headers={
                "Authorization": f"Bearer {os.environ['ZHIPU_API_KEY']}",
                "Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=90) as resp:
                msg = json.loads(resp.read())["choices"][0]["message"]
            txt = (msg.get("content") or "").strip()
            txt = txt.removeprefix("```json").removeprefix("```").removesuffix("```").strip()
            return json.loads(txt)
        except urllib.error.HTTPError as e:
            if e.code == 429 and i < retries - 1:  # 限流长退避
                time.sleep(20 * (i + 1))
                continue
            if i == retries - 1:
                return {"error": f"HTTP{e.code}:{e.read()[:150].decode('utf-8', 'ignore')}"}
            time.sleep(5)
        except Exception as e:
            if i == retries - 1:
                return {"error": str(e)[:200]}
            time.sleep(3 * (i + 1))


FIELDS = ["shot_type", "court_zone", "action", "offense", "players_hint", "excitement", "scoreboard"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", required=True)
    ap.add_argument("--out", default="tags.jsonl")
    ap.add_argument("--frames-dir", default="mm_frames")
    ap.add_argument("--interval", type=float, default=30.0, help="关键帧间隔秒(全场≈390帧)")
    ap.add_argument("--resume", action="store_true")
    a = ap.parse_args()
    if not os.environ.get("ZHIPU_API_KEY"):
        sys.exit("缺 ZHIPU_API_KEY 环境变量(不落盘,从环境注入)")

    dur = probe_duration(a.video)
    done = set()
    if a.resume and Path(a.out).exists():
        for line in open(a.out, encoding="utf-8"):
            try:
                done.add(round(json.loads(line)["t"], 1))
            except (json.JSONDecodeError, KeyError):
                pass
    fdir = Path(a.frames_dir); fdir.mkdir(exist_ok=True)
    status = Path("/root/autodl-tmp/logs/mm_tag_status.json")

    def beat(stage, done_n, total_n):
        try:
            status.parent.mkdir(exist_ok=True)
            status.write_text(json.dumps({"track": "mm_tag", "ts": time.time(),
                                          "stage": stage, "done": done_n, "total": total_n}))
        except OSError:
            pass

    beat("idle", 0, 0)
    out = open(a.out, "a", encoding="utf-8")
    ts = [round(i * a.interval, 1) for i in range(int(dur // a.interval)) if round(i * a.interval, 1) not in done]
    beat("start", 0, len(ts) + len(done))
    print(f"时长 {dur:.0f}s, 待标注 {len(ts)} 帧(已跳过 {len(done)})")
    for i, t in enumerate(ts):
        fp = extract_frame(a.video, t, fdir, int(t * 10))
        tag = call_glm(fp)
        rec = {"t": t, "frame": str(fp), "raw": tag}
        rec.update({k: tag.get(k, "unknown") if isinstance(tag, dict) else "unknown" for k in FIELDS})
        out.write(json.dumps(rec, ensure_ascii=False) + "\n"); out.flush()
        beat("running", i + 1, len(ts))
        if (i + 1) % 10 == 0:
            print(f"[{i+1}/{len(ts)}] t={t}s {rec.get('shot_type')}/{rec.get('action')}")
        time.sleep(0.5)  # 限速礼貌
    beat("done", len(ts), len(ts))
    print(f"完成 → {a.out}")


if __name__ == "__main__":
    main()
