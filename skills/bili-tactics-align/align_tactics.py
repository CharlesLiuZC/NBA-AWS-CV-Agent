#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""战术UP主视频三模态对齐+战术理解萃取(五件套 → mm_tactics_pairs + tactics_units)

输入(单视频五件套目录,来自 OSS 拉取或 bili_up_pipeline 产出):
  transcript.jsonl   带时间戳逐字稿(键名自适应 start/t0/sec)
  frames_index.json  场景切换关键帧时刻表(键名自适应 t/time/ts;帧文件或 frames.zip)
  audio16k.wav       16k 音频(可选,供副语言;本脚本默认跳过,复用 para_extract 产物)
输出:
  mm_tactics_pairs.jsonl  文本×画面×(副语言)对齐训练对,含 tactics 上下文与一致性
  tactics_units.jsonl     GLM 萃取的战术知识单元(战术名/体系/应对/要点) → 入知识库
  心跳 /root/autodl-tmp/logs/mm_tactics_status.json(supervisor 可监控)

用法(AutoDL):
  python align_tactics.py --bvid-dir /root/autodl-tmp/mm/tactics/BV1abqtBoEtR --extract-units
"""
import argparse
import base64
import json
import os
import time
import zipfile
from pathlib import Path

API = "https://open.bigmodel.cn/api/paas/v4/chat/completions"
MODEL = os.environ.get("GLM_VISION_MODEL", "glm-4.6v")

TACTICAL_PROMPT = """你是篮球战术分析专家,为"录像分析室"式战术教学视频标注画面(UP主在战术板/比赛画面上画箭头讲解)。
每帧输出一个 JSON 对象:
1. board_type: tactical_board战术板 / game_footage比赛画面 / whiteboard手写板 / talking_head出镜讲解 / mixed / other
2. formation: 可辨识落位或防守类型(如 2-3联防/3-2联防/人盯人/1-4高位/五out/box-1/unknown)
3. tactics_elem: 画面强调的战术元素,从/backdoor背切,curl卷曲,pindown下掩护,flare散开掩护,dho手递手,pnr挡拆,split切入,off_ball_screen无球掩护,help轮转,closeout扑防,deny拒制,gap间隙,transition转换/中选(可多个,逗号分隔,无则 none)
4. arrows: 画面跑位箭头描述(如"3条,右底角向禁区";无则 none)
5. key_insight: 该画面传达的战术要点,≤25字中文(不确定写 unknown,禁编造)
6. info_density: 信息密度1-5
只输出 JSON。"""

UNIT_PROMPT = """你是篮球战术知识编辑。以下是一段战术教学视频的解说文字与其对应画面标注。
萃取为结构化战术知识单元,输出 JSON:
{"name": 战术/概念名, "offense": 进攻方要点, "defense": 防守方要点或应对,
 "key_points": [要点1, 要点2], "prereq": 使用前提或适用场景}
只输出 JSON;文字与画面都不足以支撑则输出 {"skip": true}。"""


def call_glm(payload_msgs, image_path=None, model=MODEL, retries=4):
    if model.startswith("glm-5.3"):
        return _call_anthropic(model, payload_msgs, [image_path] if image_path else None, retries)
    import urllib.request
    content = [{"type": "text", "text": payload_msgs}]
    if image_path:
        b64 = base64.b64encode(Path(image_path).read_bytes()).decode()
        content.insert(0, {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}})
    body = json.dumps({"model": model, "thinking": {"type": "disabled"},
                       "temperature": 0.1, "max_tokens": 800,
                       "messages": [{"role": "user", "content": content}]}).encode()
    for i in range(retries):
        try:
            req = urllib.request.Request(API, data=body, headers={
                "Authorization": f"Bearer {os.environ['ZHIPU_API_KEY']}",
                "Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=90) as r:
                msg = json.loads(r.read())["choices"][0]["message"]
            txt = (msg.get("content") or "").strip()
            txt = txt.removeprefix("```json").removeprefix("```").removesuffix("```").strip()
            return json.loads(txt)
        except urllib.error.HTTPError as e:
            if e.code == 429 and i < retries - 1:
                time.sleep(20 * (i + 1))
                continue
            if i == retries - 1:
                return {"error": f"HTTP{e.code}"}
        except Exception as e:
            if i == retries - 1:
                return {"error": str(e)[:150]}
            time.sleep(3 * (i + 1))


ANTHROPIC_API = "https://open.bigmodel.cn/api/anthropic/v1/messages"


def _call_anthropic(model, prompt, images, retries=4):
    """Coding Plan 套餐通道:Anthropic 协议,多图+text 块,答案取 text 块"""
    import urllib.request
    content = [{"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                "data": base64.b64encode(open(p, "rb").read()).decode()}} for p in (images or []) if p]
    content.append({"type": "text", "text": prompt})
    body = json.dumps({"model": model, "max_tokens": 4096,
                       "messages": [{"role": "user", "content": content}]}).encode()
    for i in range(retries):
        try:
            req = urllib.request.Request(ANTHROPIC_API, data=body, headers={
                "x-api-key": os.environ["ZHIPU_API_KEY"],
                "anthropic-version": "2023-06-01", "Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=180) as r:
                blocks = json.loads(r.read()).get("content", [])
            txt = next((b.get("text", "") for b in blocks if b.get("type") == "text"), "").strip()
            txt = txt.removeprefix("```json").removesuffix("```").strip()
            return json.loads(txt) if txt else {"error": "empty_text_block"}
        except urllib.error.HTTPError as e:
            if e.code in (429, 529) and i < retries - 1:
                time.sleep(15 * (i + 1))
                continue
            return {"error": f"HTTP{e.code}"}
        except Exception as e:
            if i == retries - 1:
                return {"error": str(e)[:120]}
            time.sleep(3)


def beat(stage, done, total, bvid=""):
    try:
        p = Path("/root/autodl-tmp/logs/mm_tactics_status.json")
        p.parent.mkdir(exist_ok=True)
        p.write_text(json.dumps({"track": "mm_tactics", "ts": time.time(), "stage": stage,
                                 "bvid": bvid, "done": done, "total": total}))
    except OSError:
        pass


def load_frames_index(d):
    """自适应解析 frames_index.json → [(t, 帧路径)]"""
    idx = json.load(open(d / "frames_index.json", encoding="utf-8"))
    frames_dir = d / "frames"
    if not frames_dir.exists() and (d / "frames.zip").exists():
        zipfile.ZipFile(d / "frames.zip").extractall(d)
    tkeys, fkeys = ("t", "time", "ts", "timestamp", "sec", "second"), ("path", "file", "frame", "name", "img")
    out = []
    if isinstance(idx, list):
        for i, it in enumerate(idx):
            if isinstance(it, (int, float)):
                t, fp = float(it), frames_dir / f"{i:05d}.jpg"
            else:
                t = next((it[k] for k in tkeys if k in it), None)
                fn = next((it[k] for k in fkeys if k in it), None)
                if t is None:
                    continue
                fp = d / fn if fn and (d / fn).exists() else frames_dir / f"{i:05d}.jpg"
            out.append((float(t), fp))
    return sorted(out)


def load_transcript(d):
    rows = [json.loads(line) for line in open(d / "transcript.jsonl", encoding="utf-8") if line.strip()]
    sk = next((k for k in ("start", "t0", "sec", "from", "begin") if k in rows[0]), "start")
    ek = next((k for k in ("end", "t1", "to", "until") if k in rows[0]), "end")
    tk = next((k for k in ("text", "txt", "content") if k in rows[0]), "text")
    return [{"start": float(r[sk]), "end": float(r[ek]), "text": r[tk]} for r in rows]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bvid-dir", required=True)
    ap.add_argument("--out-dir", default=None)
    ap.add_argument("--win", type=float, default=12.0, help="解说段挂最近战术帧容差秒")
    ap.add_argument("--extract-units", action="store_true")
    ap.add_argument("--unit-chunk", type=int, default=8, help="萃取单元的解说段数")
    ap.add_argument("--tagger", default="glm-5.3-flash", help="标注跑量模型(Coding Plan)")
    ap.add_argument("--reviewer", default="glm-5.3", help="知识单元萃取/复核模型")
    ap.add_argument("--fps", type=float, default=0,
                    help=">0 时高密度抽帧(如 60)到 --dense-dir,供 boundary-behavior skill 消费")
    ap.add_argument("--dense-dir", default=None)
    a = ap.parse_args()
    d = Path(a.bvid_dir)
    global MODEL
    if a.fps > 0 and a.dense_dir:
        import subprocess
        Path(a.dense_dir).mkdir(parents=True, exist_ok=True)
        mp4s = list(d.glob("*.mp4"))
        if mp4s:
            subprocess.run(["ffmpeg", "-loglevel", "quiet", "-i", str(mp4s[0]),
                            "-vf", f"fps={a.fps}", "-q:v", "4",
                            str(Path(a.dense_dir) / "f%06d_%fps.jpg").replace("%fps", "xs")], timeout=3600)
            # ffmpeg 无法直接把时间编进文件名:重命名 fNNNNNN_xs.jpg → 按帧号换算秒
            for fp in sorted(Path(a.dense_dir).glob("f*_xs.jpg")):
                n = int(fp.name.split("_")[0][1:])
                fp.rename(fp.with_name(f"f{n:06d}_{n/a.fps:.3f}s.jpg"))
            print(f"高密度抽帧 {a.fps}fps → {a.dense_dir}")
    bvid = d.name
    outdir = Path(a.out_dir) if a.out_dir else d
    tags_fp = outdir / "mm_tags.jsonl"

    frames = load_frames_index(d)
    transcript = load_transcript(d)
    done = set()
    if tags_fp.exists():
        for line in open(tags_fp, encoding="utf-8"):
            try:
                done.add(round(json.loads(line)["t"], 1))
            except (json.JSONDecodeError, KeyError):
                pass
    todo = [(t, f) for t, f in frames if round(t, 1) not in done]
    print(f"{bvid}: {len(frames)}战术帧(待标{len(todo)}) 逐字稿{len(transcript)}段")
    beat("start", 0, len(todo), bvid)

    out = open(tags_fp, "a", encoding="utf-8")
    for i, (t, fp) in enumerate(todo):
        tag = call_glm("标注这一帧,输出 JSON。", fp, model=a.tagger) if fp.exists() else {"error": "no_frame"}
        rec = {"t": t, "raw": tag}
        if isinstance(tag, dict) and "error" not in tag:
            rec.update({k: tag.get(k, "unknown") for k in
                        ("board_type", "formation", "tactics_elem", "arrows", "key_insight", "info_density")})
        out.write(json.dumps(rec, ensure_ascii=False) + "\n")
        out.flush()
        beat("running", i + 1, len(todo), bvid)
        time.sleep(0.5)
    beat("tagged", len(frames), len(frames), bvid)

    # 对齐: 解说段 × 最近战术帧(±win)
    tagmap = {}
    for line in open(tags_fp, encoding="utf-8"):
        r = json.loads(line)
        if "error" not in r.get("raw", {}):
            tagmap[round(r["t"], 1)] = r
    ts_all = sorted(tagmap)
    import bisect
    pairs = []
    for r in transcript:
        mid = (r["start"] + r["end"]) / 2
        j = bisect.bisect_right(ts_all, mid) - 1
        scene = None
        if j >= 0 and mid - ts_all[j] <= a.win * 4:  # 场景切换帧稀疏,窗口放宽
            g = tagmap[ts_all[j]]
            scene = {k: g.get(k, "unknown") for k in
                     ("t", "board_type", "formation", "tactics_elem", "key_insight", "info_density")}
        pairs.append({"t_start": r["start"], "t_end": r["end"], "text": r["text"],
                      "tactics_scene": scene, "bvid": bvid})
    with open(outdir / "mm_tactics_pairs.jsonl", "w", encoding="utf-8") as f:
        for p in pairs:
            f.write(json.dumps(p, ensure_ascii=False) + "\n")
    n_sc = sum(1 for p in pairs if p["tactics_scene"])
    print(f"对齐 {len(pairs)} 段,挂战术画面 {n_sc}({n_sc/len(pairs):.0%}) → mm_tactics_pairs.jsonl")

    # 战术知识单元萃取
    if a.extract_units:
        units, uf = [], open(outdir / "tactics_units.jsonl", "w", encoding="utf-8")
        for c in range(0, len(transcript) - 1, a.unit_chunk):
            chunk = transcript[c:c + a.unit_chunk]
            scene_ctx = [p["tactics_scene"] for p in pairs[c:c + a.unit_chunk] if p["tactics_scene"]][:2]
            text = " ".join(x["text"] for x in chunk)[:1500]
            u = call_glm(f"解说:{text}\n画面标注:{json.dumps(scene_ctx, ensure_ascii=False)}\n萃取战术知识单元。")
            if isinstance(u, dict) and not u.get("skip") and "error" not in u:
                u.update({"bvid": bvid, "t": [chunk[0]["start"], chunk[-1]["end"]]})
                units.append(u)
                uf.write(json.dumps(u, ensure_ascii=False) + "\n")
                uf.flush()
            time.sleep(0.5)
        uf.close()
        print(f"战术知识单元 {len(units)} 条 → tactics_units.jsonl")
    beat("done", len(frames), len(frames), bvid)


if __name__ == "__main__":
    main()
