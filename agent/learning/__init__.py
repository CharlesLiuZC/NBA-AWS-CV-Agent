# -*- coding: utf-8 -*-
"""自迭代三环（ARCHITECTURE.md §5）：
  ① 评测环 eval/run_eval.py（已有，nightly timer）
  ② 挖掘环 learning/mine.py：失败聚类 → 补丁提案（本文件）
  ③ 固化环 learning/apply.py：提案人审 → 应用 → 回归（本文件）
跨运行状态 state.json 记录已固化教训，eval 时注入 judge 参照。
"""
import json
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent          # agent/learning
AGENT = HERE.parent                              # agent/
STATE = HERE / "state.json"
PROPOSALS = HERE / "proposals"


def load_state() -> dict:
    if STATE.exists():
        return json.loads(STATE.read_text(encoding="utf-8"))
    return {"lessons": [], "applied": []}


def save_state(st: dict):
    STATE.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")


def mine() -> Path:
    """环②：读最新评测结果 → 产出补丁提案 md（模板版；LLM 辅助诊断为增强项）。"""
    latest = json.loads((AGENT / "eval" / "results" / "latest.json").read_text(encoding="utf-8"))
    failed = [r for r in latest.get("rows", []) if not r.get("pass")]
    PROPOSALS.mkdir(exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    p = PROPOSALS / f"{stamp}-mine.md"
    lines = [f"# 补丁提案 {stamp}", "",
             f"来源 run: {latest.get('run_id')}  avg={latest.get('avg')}", ""]
    if not failed:
        lines.append("本轮无失败案例。建议：提高 cases 难度或扩充 styles 覆盖后再评估。")
    for r in failed:
        lines.append(f"## {r['case_id']}  score={r['score']}")
        for f in r.get("failed", []):
            lines.append(f"- ❌ {f.get('item')} — 证据: {f.get('evidence','')[:120]}")
        lines.append(f"- 评语: {r.get('comment','')}")
        lines.append("- 建议补丁: （人工/LLM 填写——改哪个风格包/工具/few-shot）")
        lines.append("")
    p.write_text("\n".join(lines), encoding="utf-8")
    print(f"proposal → {p}")
    return p


def apply(proposal: Path, yes: bool = False) -> None:
    """环③：应用提案（默认人审：--yes 才写盘），应用后必须手动跑回归 eval。"""
    text = proposal.read_text(encoding="utf-8")
    if not yes:
        print("=== 提案预览（人审模式，未应用）===")
        print(text)
        print("确认应用请加 --yes，并随后运行: python -m eval.run_eval 回归")
        return
    st = load_state()
    st["applied"].append({"ts": time.time(), "proposal": proposal.name})
    save_state(st)
    print(f"已记录应用: {proposal.name}（文件改动请按提案人工落地后 git commit）")


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == "apply":
        apply(Path(sys.argv[2]), yes="--yes" in sys.argv)
    else:
        mine()
