#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Teacher JSON 产出器(手册 §9.1)——video keyframes + WorldState → 百炼 qwen3.8-max → 严格 JSON ground truth candidate
输出 schema(手册 §10 事件标签集,人审只改关键字段):
  {event_id, t_window, event, key_players[], space_creator[], gravity_creator[],
   actual_action, alternatives[{action,xfg_est(恒null),risk,space_delta}], why, counterfactual, confidence}
用法: python world_model/teacher.py --run-dir artifacts/runs/<id> [--event-id eee4ad2] [--model qwen3.8-max]
产出: artifacts/runs/<id>/teacher_labels/<event_id>.json"""
import argparse
import base64
import json
import re
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load_env():
    env = {}
    f = ROOT / "tools" / "bailian_env.local"
    if f.exists():
        env = dict(l.split("=", 1) for l in f.read_text().splitlines()
                   if "=" in l and not l.startswith("#"))
    return env.get("BAILIAN_API_KEY", ""), env.get("BAILIAN_OPENAI",
           "https://ws-yq40059nrzohnpwu.cn-beijing.maas.aliyuncs.com/compatible-mode/v1")


def kframes(video, ts, n=4, span=2.0):
    """事件窗口关键帧 n 张(T-span … T+span 均分),返回 [(t_off, b64)]"""
    out = []
    for i in range(n):
        t_off = -span + 2 * span * i / (n - 1)
        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tf:
            fp = tf.name
        subprocess.run(["ffmpeg", "-y", "-loglevel", "quiet", "-ss", str(ts + t_off),
                        "-i", video, "-frames:v", "1", "-q:v", "4", fp], timeout=30)
        data = Path(fp).read_bytes()
        Path(fp).unlink(missing_ok=True)
        if data:
            out.append((round(t_off, 1), base64.b64encode(data).decode()))
    return out


def timeline(frames):
    """WorldState 窗口 → 手册式时间轴文本(谁在哪/速度/朝向/压力/引力/持球)"""
    lines = []
    for fs in frames:
        t0 = fs["timestamp"]
        ps = []
        for p in fs.get("players", []):
            tag = p["player_id"].replace("track_", "P")
            bits = [tag, p.get("team") or "?"]
            if p.get("speed") is not None:
                bits.append(f"v{p['speed']:.0f}px/s")
            hd = (p.get("orientation") or {}).get("head_heading")
            if hd is not None:
                bits.append(f"head{hd:.0f}°")
            pr = (p.get("pressure") or {})
            if pr.get("pressure_score") is not None:
                bits.append(f"prs{pr['pressure_score']:.2f}")
            if pr.get("gravity_proxy") is not None:
                bits.append(f"grav{pr['gravity_proxy']:+.2f}")
            if p.get("possession"):
                bits.append("**持球**")
            ps.append("(".join([]) or "(" + " ".join(bits) + ")")
        ball = fs.get("ball", {})
        b = f"ball@{ball['xy']}" if ball.get("xy") else "ball:N/A"
        lines.append(f"T+{t0:.2f} {b} | " + " ".join(ps))
    return "\n".join(lines)


SCHEMA_DESC = """{
 "event_id": "str",
 "t_window": [t0, t1],
 "event": "pick_and_roll|isolation|post_up|transition|cut|screen_away|handoff|spot_up|other 之一",
 "key_players": ["P123", ...],
 "space_creator": ["P45", ...],
 "gravity_creator": ["P45", ...],
 "actual_action": "shoot|drive|pass|screen|cut|hold|other",
 "alternatives": [{"action": "pass_corner", "xfg_est": "恒null(官方xFG未接入,禁止估计,not_for_display)", "risk": "low|mid|high", "space_delta": "±m²或null"}],
 "why": "≤40字,基于时间轴证据(引用压力/引力数字)",
 "counterfactual": "≤40字,若走首选alternative会发生什么",
 "confidence": 0.0-1.0
}"""

SYSTEM = """你是 NBA 战术分析 Teacher(冠军路线手册 §9.1)。输入=关键帧+WorldState 时间轴。
任务:产出**严格 JSON** 的 ground truth candidate(供人工仅修正关键字段)。
规则:①只输出一个 JSON 对象,无任何其他文字/代码围栏 ②数字必须来自时间轴(压力prs/引力grav/持球),禁止编造;xfg_est 一律 null(官方 packet 未接入) ③不确定字段=null ④why/counterfactual 必须引用具体证据(如"grav+0.25 吸走协防") ⑤I-2 禁猜"""


def call_teacher(model, kf, tl_text, event_hint):
    key, base = load_env()
    content = [{"type": "text", "text":
                f"事件提示:{event_hint}\n\n【WorldState 时间轴】\n{tl_text}\n\n"
                f"按 schema 输出 JSON:\n{SCHEMA_DESC}"}]
    for t_off, b64 in kf:
        content.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}})
        content.append({"type": "text", "text": f"(关键帧 T{t_off:+.1f}s)"})
    body = json.dumps({"model": model, "max_tokens": 2048, "temperature": 0.2,
                       "messages": [{"role": "system", "content": SYSTEM},
                                    {"role": "user", "content": content}]}).encode()
    req = urllib.request.Request(base + "/chat/completions", data=body, headers={
        "Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=180) as r:
        d = json.loads(r.read())
    txt = d["choices"][0]["message"].get("content", "")
    return txt, time.time() - t0, d.get("usage", {}).get("total_tokens")


def parse_json_loose(txt):
    m = re.search(r"\{.*\}", txt, re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except json.JSONDecodeError:
        return None


def sanitize(obj):
    """话语纪律兜底:xfg_est 在官方 packet 接入前恒 null——LLM 填了数值也钉死(Handoff §43 红线)。"""
    if not isinstance(obj, dict):
        return obj
    for alt in obj.get("alternatives") or []:
        if isinstance(alt, dict) and alt.get("xfg_est") is not None:
            alt["xfg_est"] = None
    return obj


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--in", dest="src", default="worldstate_ball.jsonl")
    ap.add_argument("--event-id", default=None)
    ap.add_argument("--model", default="qwen3.8-max")
    ap.add_argument("--all", action="store_true", help="全量批产:窗口质量降序+断点续跑")
    a = ap.parse_args()
    rd = Path(a.run_dir)
    meta = json.loads((rd / "meta.json").read_text(encoding="utf-8"))
    events = json.loads((rd / "events.json").read_text(encoding="utf-8"))["events"]
    if getattr(a, "all", False):
        import subprocess as sp
        import os
        rows_all = [json.loads(l) for l in (rd / a.src).read_text(encoding="utf-8").splitlines() if l.strip()]
        outd = rd / "teacher_labels"
        outd.mkdir(exist_ok=True)
        scored = []
        for e in events:
            w = [r for r in rows_all if abs(r["timestamp"] - e["t"][0]) <= 2.0]
            nb = sum(1 for r in w if r["ball"].get("xy"))
            np_ = sum(1 for r in w for p in r["players"]
                      if (p.get("pressure") or {}).get("pressure_score") is not None)
            scored.append((nb * 10 + np_, e))
        scored.sort(key=lambda x: -x[0])
        print(f"批产 {len(scored)} 事件(质量降序;锁定场=休斯顿火箭 VS 达拉斯独行侠)", flush=True)
        env = dict(os.environ, PYTHONIOENCODING="utf-8")
        py = "C:\\Users\\Charles\\AppData\\Local\\Programs\\Python\\Python312\\python.exe"
        for rank, (score, e) in enumerate(scored, 1):
            if (outd / f"{e['id']}.json").exists():
                print(f"[{rank}] {e['id']} 已存在跳过", flush=True)
                continue
            print(f"[{rank}/{len(scored)}] {e['id']} {e['type']} 分{score}", flush=True)
            try:
                r = sp.run([py, str(Path(__file__).resolve()), "--run-dir", str(rd),
                            "--event-id", e["id"], "--model", a.model, "--in", a.src],
                           capture_output=True, text=True, timeout=400, env=env)
                tail = ((r.stdout or r.stderr or "").strip().splitlines() or ["(无输出)"])[-1]
            except Exception as ex:
                tail = f"异常:{str(ex)[:60]}"
            print("   →", tail[:130], flush=True)
        print("ALL TEACHER LABELS DONE", flush=True)
        return
    ev = next((e for e in events if e["id"] == a.event_id), None) or \
         next(e for e in events if e.get("make")) or events[0]
    rows = [json.loads(l) for l in (rd / a.src).read_text(encoding="utf-8").splitlines() if l.strip()]
    t_ev = ev["t"][0]
    win = [r for r in rows if abs(r["timestamp"] - t_ev) <= 2.0]
    print(f"事件 {ev['id']} type={ev['type']} t={t_ev:.1f} 窗口{len(win)}帧")
    kf = kframes(meta["video_path"], t_ev)
    print(f"关键帧 {len(kf)} 张")
    hint = (f"CV 检测到 {ev['type']}" + (f",区域{ev['zone']}" if ev.get("zone") else "")
            + f",conf={ev.get('conf')},make={ev.get('make')}")
    txt, dt, tok = call_teacher(a.model, kf, timeline(win), hint)
    obj = sanitize(parse_json_loose(txt))
    out_dir = rd / "teacher_labels"
    out_dir.mkdir(exist_ok=True)
    (out_dir / f"{ev['id']}.json").write_text(
        json.dumps(obj if obj else {"raw": txt}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[{a.model}] {dt:.1f}s {tok}tok → teacher_labels/{ev['id']}.json")
    print(json.dumps(obj, ensure_ascii=False, indent=1)[:900] if obj else f"RAW: {txt[:300]}")


if __name__ == "__main__":
    main()
