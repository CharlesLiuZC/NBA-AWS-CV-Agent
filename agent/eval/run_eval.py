# -*- coding: utf-8 -*-
"""夜间评测：cases.jsonl → 解说 → LLM-judge → eval/results/。
用法（cwd=agent/）：python -m eval.run_eval [--case c1_xxx]
"""
import argparse
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
RUBRIC = (HERE / "rubric.md").read_text(encoding="utf-8")


def judge(case: dict, narration: list, raw: str, game_state: dict | None = None,
          gate_blocked: int = 0) -> dict:
    from commentator.models import get_model
    from strands import Agent
    payload = {
        "case_id": case["id"],
        "expect": case["expect"],
        "game_state": game_state or {},
        "narration": narration,
        "raw_model_output_pre_gate": raw[:600],
        "gate_blocked": gate_blocked,
    }
    agent = Agent(model=get_model(), callback_handler=None,
                  system_prompt=RUBRIC + "\n只输出 JSON。")
    import re
    m = re.search(r"\{.*\}", str(agent(json.dumps(payload, ensure_ascii=False))), re.S)
    if not m:
        return {"case_id": case["id"], "pass": False, "score": 0,
                "failed": [{"item": "judge 输出不可解析", "evidence": ""}], "comment": "judge parse fail"}
    return json.loads(m.group(0))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", default="")
    ap.add_argument("--via-endpoint", default="",
                    help="解说走线上 /api/chat（部署的 AgentCore runtime+生产模型）而非本地 commentate")
    args = ap.parse_args()

    from commentator.agent import commentate, build_commentary_prompt, parse_narration, gate_bus_narration

    cases = [json.loads(l) for l in (HERE / "cases.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    if args.case:
        cases = [c for c in cases if c["id"] == args.case]

    def _endpoint_commentate(url: str, bus: dict) -> dict:
        import urllib.request
        req = urllib.request.Request(
            url, data=json.dumps({"prompt": build_commentary_prompt(bus)}).encode("utf-8"),
            headers={"Content-Type": "application/json"})
        body = json.loads(urllib.request.urlopen(req, timeout=180).read())
        raw = str(body.get("text") or body.get("response") or "")
        narration, blocked = gate_bus_narration(parse_narration(raw), bus)
        return {"narration": narration, "raw": raw, "gate_blocked": blocked}

    out_dir = HERE / "results"
    out_dir.mkdir(exist_ok=True)
    run_id = time.strftime("%Y%m%d-%H%M%S") + ("-prod" if args.via_endpoint else "")
    rows = []
    for case in cases:
        bus = json.loads((HERE.parent / case["bus"]).resolve().read_text(encoding="utf-8"))
        t0 = time.time()
        out = _endpoint_commentate(args.via_endpoint, bus) if args.via_endpoint else commentate(bus)
        res = judge(case, out["narration"], out["raw"], bus.get("game_state"),
                    out.get("gate_blocked", 0))
        res.update(case_id=case["id"], narr_n=len(out["narration"]), dur=round(time.time() - t0, 1))
        rows.append(res)
        print(f"[{res['case_id']}] score={res['score']} pass={res['pass']} narr={res['narr_n']} {res['comment']}")

    rp = out_dir / f"run-{run_id}.jsonl"
    rp.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows), encoding="utf-8")
    latest = out_dir / "latest.json"
    latest.write_text(json.dumps({"run_id": run_id, "rows": rows,
                                  "avg": round(sum(r["score"] for r in rows) / len(rows), 2) if rows else 0},
                                 ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"results → {rp}")
    sys.exit(0)


if __name__ == "__main__":
    main()
