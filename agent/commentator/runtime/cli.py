# -*- coding: utf-8 -*-
"""本地运行入口：
  python -m commentator.runtime.cli replay eval/fixtures/plays_b1_sample.json [--out out.json]
  python -m commentator.runtime.cli chat
"""
import argparse
import json
import sys
from pathlib import Path


def cmd_replay(args):
    from ..agent import commentate
    out = commentate(args.bus, style=args.style)
    narr = out["narration"]
    dest = Path(args.out) if args.out else Path(args.bus).with_name(
        Path(args.bus).stem + (f"_{args.style}" if args.style else "") + "_narration.json")
    dest.write_text(json.dumps({"style": args.style, "narration": narr}, ensure_ascii=False, indent=1),
                    encoding="utf-8")
    print(f"[style={args.style or 'SOUL默认'}] narration {len(narr)} 条 → {dest}")
    for n in narr:
        print(f"  [{n.get('t')}] {n.get('text')}")
    if not narr:
        print("!! 未解析出 narration，原始输出：")
        print(out["raw"][:800])
        sys.exit(2)


def cmd_chat(args):
    from ..agent import build_agent
    from ..memory import session
    agent = build_agent(args.style)
    sid = session.new_session()
    print(f"commentator chat（{sid}，style={args.style or '默认'}，Ctrl-D 退出）")
    while True:
        try:
            q = input("你> ").strip()
        except EOFError:
            break
        if not q:
            continue
        session.append(sid, "user", q)
        ans = str(agent(q))
        session.append(sid, "agent", ans)
        print(ans)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p1 = sub.add_parser("replay")
    p1.add_argument("bus")
    p1.add_argument("--out", default=None)
    p1.add_argument("--style", default=None, help="personality/styles/ 风格包名，如 passionate.zh")
    p2 = sub.add_parser("chat")
    p2.add_argument("--style", default=None)
    args = ap.parse_args()
    {"replay": cmd_replay, "chat": cmd_chat}[args.cmd](args)


if __name__ == "__main__":
    main()
