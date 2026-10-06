# -*- coding: utf-8 -*-
"""端到端编排器：一段比赛视频 → 叠加成片（比赛日"换视频即可跑"的入口）。

流程：rtchain 跟踪(L1) → 事件检测(L2/L4 内联) → L8 叠加渲染 → 带原声成片

用法：
  # 比赛日全流程（新视频）：
  D:/anaconda3/python.exe tools/make_demo.py --video <新视频> --start 3300 --seconds 60
  # 复用已有 run 只重渲染：
  D:/anaconda3/python.exe tools/make_demo.py --run-dir artifacts/runs/<id> --t0 3348 --t1 3360
输出：artifacts/demos/demo_<runid>_t<start>.mp4
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY = sys.executable


def sh(cmd: list[str], cwd: Path | None = None, env=None):
    print(f"[make_demo] $ {' '.join(str(c) for c in cmd)}", flush=True)
    t0 = time.time()
    subprocess.run([str(c) for c in cmd], check=True, cwd=str(cwd or ROOT), env=env)
    print(f"[make_demo]   ↳ {time.time() - t0:.0f}s", flush=True)


def narrate(run_dir: Path, style: str | None):
    """P1-2 直连：events→fixture→解说词→数字守门（SOUL 纪律的机械化）。"""
    import json
    import os
    import re
    agent = ROOT / "agent"
    env = os.environ.copy()
    kb_env = ROOT / "knowledge_base" / ".env"
    if kb_env.exists():  # 智谱 OpenAI 兼容口借道（agent 的 settings 走 env）
        for line in kb_env.read_text(encoding="utf-8").splitlines():
            if "=" in line:
                k, v = line.split("=", 1)
                if k == "ZHIPU_API_KEY":
                    env.update(DEEPSEEK_API_KEY=v.strip(), DEEPSEEK_BASE_URL="https://open.bigmodel.cn/api/paas/v4",
                               DEEPSEEK_MODEL=os.environ.get("NARR_MODEL", "glm-4-flash"))
    fx = run_dir / "narr_fixture.json"
    sh([PY, "-m", "eval.make_fixture_from_run", "--run", run_dir.resolve(), "--out", fx.resolve()],
       cwd=agent, env=env)
    out_n = run_dir / "narration.json"
    cmd = [PY, "-m", "commentator.runtime.cli", "replay", fx.resolve(), "--out", out_n.resolve()]
    if style:
        cmd += ["--style", style]
    sh(cmd, cwd=agent, env=env)

    # 数字守门：解说文本里出现的每个数字必须能溯源到事件 JSON（c4 用例的机械化）
    narr = json.loads(out_n.read_text(encoding="utf-8"))["narration"]
    evs = json.loads(fx.read_text(encoding="utf-8")).get("bus", {}).get("events") or \
        json.loads(fx.read_text(encoding="utf-8")).get("events", [])
    allowed = set()

    def _norm(x: str):
        out = {x}
        if "." in x:
            f = float(x)
            out |= {str(int(f)), str(round(f)), x.rstrip("0").rstrip(".")}
        return out

    for e in evs:
        for n in re.findall(r"\d+(?:\.\d+)?", json.dumps(e, ensure_ascii=False)):
            allowed |= _norm(n)
    kept = []
    for n in narr:
        nums = re.findall(r"\d+(?:\.\d+)?", n.get("text", ""))
        bad = [x for x in nums if (x.rstrip("0").rstrip(".") if "." in x else x) not in allowed]
        if bad:
            print(f"[guard] ✂ 丢弃含不可溯源数字 {bad}: {n['text'][:40]}", flush=True)
            continue
        kept.append(n)
    (run_dir / "narration_guarded.json").write_text(
        json.dumps({"narration": kept}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[guard] 守门后 {len(kept)}/{len(narr)} 条 → narration_guarded.json")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", help="源视频路径（比赛日新素材）")
    ap.add_argument("--start", type=float, default=3250)
    ap.add_argument("--seconds", type=float, default=150)
    ap.add_argument("--audio", help="可选解说 wav（事件词检用）")
    ap.add_argument("--run-dir", help="复用已有 run（跳过 L1/L4）")
    ap.add_argument("--t0", type=float, help="渲染窗口起（默认事件前 4s）")
    ap.add_argument("--t1", type=float)
    ap.add_argument("--freeze-top", type=int, default=2)
    ap.add_argument("--narrate", action="store_true", help="生成解说词(直连事件JSON)+数字守门")
    ap.add_argument("--style", default=None)
    ap.add_argument("--facts-only", action="store_true",
                    help="止于事实层(经唯一 builder 产 worldstate.jsonl,不渲染)——T3/T4 消费者入口")
    a = ap.parse_args()

    if a.run_dir:
        run_dir = Path(a.run_dir)
    else:
        if not a.video:
            ap.error("需要 --video 或 --run-dir")
        cmd = [PY, "cv/scripts/run_pipeline.py", "--video", a.video,
               "--start", a.start, "--max-seconds", a.seconds]
        if a.audio:
            cmd += ["--audio", a.audio]
        sh(cmd)
        runs = sorted((ROOT / "artifacts" / "runs").glob("2*"), key=lambda p: p.stat().st_mtime)
        run_dir = runs[-1]
    print(f"[make_demo] run: {run_dir.name}")

    if not (run_dir / "events.json").exists():
        cmd = [PY, "cv/scripts/detect_events.py", "--run-dir", run_dir]
        if a.audio:
            cmd += ["--audio", a.audio]
        sh(cmd)

    # T2 切片1(no-bypass 第一刀): CV 产出 tracks/events 后,进程内 import 唯一入口
    # 生成 FrameState(worldstate.jsonl,严格 as-of)。唯一 writer 仍是
    # world_model/state_builder.py(唯一入口=world_model/pipeline_entry.py,其薄封装);
    # make_demo 从此 import world_model,不再以子进程/手动命令方式旁路调用 builder。
    sys.path.insert(0, str(ROOT))
    from world_model.pipeline_entry import build_worldstate
    build_worldstate(run_dir / "tracks.jsonl", run_dir / "events.json",
                     run_dir / "team_map.json", run_dir / "worldstate.jsonl")

    if a.narrate:
        narrate(run_dir, a.style)

    if a.facts_only:
        ws = run_dir / "worldstate.jsonl"
        assert ws.exists() and ws.stat().st_size > 0, "facts-only 模式下 worldstate.jsonl 必须已产出"
        print(f"[make_demo] facts-only 完成: {ws} ({ws.stat().st_size} B)")
        return

    cmd = [PY, "cv/render/overlay.py", "--run-dir", run_dir,
           "--freeze-top", a.freeze_top]
    if a.t0 is not None:
        cmd += ["--t0", a.t0]
    if a.t1 is not None:
        cmd += ["--t1", a.t1]
    sh(cmd)


if __name__ == "__main__":
    main()
