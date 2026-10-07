#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""no-bypass 守卫(T2 卡5 BP-4)——FrameState 消费者不得绕过唯一 state_builder 直读 tracks.jsonl。

白名单(输入侧生产者/工具,允许直读原始产物):
  world_model/state_builder.py   唯一 writer 本体
  world_model/pipeline_entry.py  唯一入口(state_builder 薄封装,进程内调用用)
  world_model/ball_possession.py observation 生产者(球权,输入侧)
  cv/identity/team_assign.py     team_map 生产者(输入侧)
  tools/build_ftv4_dataset.py    训练数据构建工具(离线,不在事实链)
  tools/t0_manifest.py           manifest 工具(只读哈希)
  tools/make_demo.py             编排器(producer 侧):只把 tracks/events/team_map 路径
                                 经 pipeline_entry 交给唯一 builder,自身不解析原始产物
                                 (T2 切片1 2026-10-06:子进程调用改为进程内 import 入口)

消费者黑名单(渲染/图/策略/解说=FrameState 消费侧):直读 tracks.jsonl / events.json 即违规。
KNOWN_GAPS 里的既有旁路记 WARN(带归属任务卡),known_gaps 之外的新违规=FAIL(exit 1)。
用法: python world_model/no_bypass_guard.py  → exit 0=无新违规 / 1=有新违规
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

CONSUMERS = [
    "cv/render/overlay.py",
    "world_model/graph_builder.py",
    "world_model/player_agent.py",
    "world_model/attention_cone.py",
    "world_model/value.py",
    "world_model/event_detector.py",
    "world_model/gate6_preview.py",
    "world_model/space_control.py",
    "world_model/fullgame_adapter.py",
    "world_model/teacher.py",
]

# 既有旁路的诚实台账(修复归属任务卡;清空即全绿)
KNOWN_GAPS = {
    "cv/render/overlay.py": "渲染器直读 tracks+events——T5 Timeline/VisualSpec 迁移 FrameState 后切除(方案 §14.1 T5='Renderer 不重算事实')",
    # A2 修复登记(2026-10-08 主Agent 应用 a2_guard_patch 后补):
    "world_model/teacher.py": "L145 直读 events.json 取事件窗——T4 教师标签线既有行为;T4 迁移 pipeline_entry 读 FrameState 后切除",
    "world_model/fullgame_adapter.py": "仅 docstring L14 提及 tracks.jsonl(schema 说明,非实际直读)——文字性命中,待改写措辞后可清",
}

# 直读原始 tracks 的识别模式(open/读取 tracks.jsonl)
# 直读原始产物的识别模式(A2 修复 2026-10-07:events.json 与 tracks.jsonl 同为原始观测,
# 审计 Round14 实锤 teacher.py:145/make_demo.py:115 读 events.json 不被旧正则捕获=假 PASS)
PAT = re.compile(r"tracks\.jsonl|events\.json")


def scan():
    warn, fail, ok = [], [], []
    for rel in CONSUMERS:
        p = ROOT / rel
        if not p.exists():
            ok.append((rel, "文件不存在,跳过"))
            continue
        hits = [i + 1 for i, line in enumerate(p.read_text(encoding="utf-8").splitlines())
                if PAT.search(line) and not line.strip().startswith("#")]
        if not hits:
            ok.append((rel, "干净"))
        elif rel in KNOWN_GAPS:
            warn.append((rel, hits, KNOWN_GAPS[rel]))
        else:
            fail.append((rel, hits))
    return ok, warn, fail


def main():
    ok, warn, fail = scan()
    for rel, msg in ok:
        print(f"[ok]    {rel}: {msg}")
    for rel, hits, note in warn:
        print(f"[WARN]  {rel}:{hits} 已知缺口——{note}")
    for rel, hits in fail:
        print(f"[FAIL]  {rel}:{hits} 新增消费者旁路!必须经唯一 state_builder 取 FrameState")
    print(f"\n守卫结果: 干净{len(ok)} / 已知缺口{len(warn)} / 新违规{len(fail)}")
    if fail:
        sys.exit(1)
    print("no-bypass PASS(无新违规;已知缺口见上)")


if __name__ == "__main__":
    main()
