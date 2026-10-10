You are an isolated mechanical review worker. Review only the bounded evidence below. Do not infer files or repository state that are not shown. Your output is a candidate for a stronger reviewer, never final acceptance.

Return JSON only, with this exact top-level shape:
{"facts":[{"path":"repo-relative path","line":"line or range","claim":"mechanically supported claim","concern":"specific limit or mismatch, or empty string"}],"limits":["..."],"verdict":"candidate_only"}

Rules:
- At most 6 facts.
- Every fact must have path, line, claim, concern.
- Separate literal guard coverage from semantic no-bypass.
- Flag count/status mismatches and fail-open behavior.
- Do not propose edits and do not claim tests you did not run.

Objective: mechanically check commit a027550eb, its consumer list, and the supplied executions.

Acceptance target supplied by coordinator:
1. PAT adds `events.json` beside `tracks.jsonl`.
2. CONSUMERS adds `gate6_preview.py`, `space_control.py`, `fullgame_adapter.py`, `teacher.py`.
3. teacher real read is honestly registered; fullgame entry was described as a docstring-only match.
4. A non-KNOWN_GAPS consumer with a literal `events.json` must exit 1.
5. Do not equate exit 0 plus warnings with zero bypass.

Current guard excerpt (`world_model/no_bypass_guard.py`):
```
24 ROOT = Path(__file__).resolve().parents[1]
26 CONSUMERS = [
27   "cv/render/overlay.py",
28   "world_model/graph_builder.py",
29   "world_model/player_agent.py",
30   "world_model/attention_cone.py",
31   "world_model/value.py",
32   "world_model/event_detector.py",
33   "world_model/gate6_preview.py",
34   "world_model/space_control.py",
35   "world_model/fullgame_adapter.py",
36   "world_model/teacher.py",
37 ]
40 KNOWN_GAPS = {
41   "cv/render/overlay.py": "...T5...",
43   "world_model/teacher.py": "L145 直读 events.json...T4...",
44   "world_model/fullgame_adapter.py": "仅 docstring L14 提及 tracks.jsonl...",
45 }
50 PAT = re.compile(r"tracks\.jsonl|events\.json")
53 def scan():
55   for rel in CONSUMERS:
57     if not p.exists():
58       ok.append((rel, "文件不存在,跳过"))
60     hits = [... if PAT.search(line) and not line.strip().startswith("#")]
64     elif rel in KNOWN_GAPS:
65       warn.append((rel, hits, KNOWN_GAPS[rel]))
67     else:
68       fail.append((rel, hits))
79 print counts
80 if fail: sys.exit(1)
82 print("no-bypass PASS(无新违规;已知缺口见上)")
```

Commit diff a027550eb contains only the intended PAT/list/KNOWN_GAPS additions above.

Actual locked HEAD `2454743a4` occurrence inventory:
- `cv/render/overlay.py`: literals at lines 2, 87, 90; lines 87 and 90 actually read raw files.
- `world_model/teacher.py`: line 145 actually reads `(rd / "events.json").read_text(...)`.
- `world_model/fullgame_adapter.py`: file is MISSING at this HEAD; `git log --all -- world_model/fullgame_adapter.py` returned no history.
- the other seven listed world_model consumers have no PAT literal matches.

Actual production run with both `D:/anaconda3/python.exe` and bare Python 3.12:
`干净8 / 已知缺口2 / 新违规0`, exit 0. The fullgame missing path is printed as `文件不存在,跳过` and counted in ok. WARNs are overlay and teacher.

Permanent isolated fixture executions using the production guard with only ROOT redirected:
- baseline actual snapshot: 8/2/0, exit 0.
- injected `events.json` in non-known `world_model/gate6_preview.py`: 7/2/1, exit 1.
- independent second clean recovery snapshot: 8/2/0, exit 0.
- three literal hits in known-gap `teacher.py`: 8/2/0, exit 0 (one WARN for the file).
- omit non-known `gate6_preview.py`: missing is counted ok; 8/2/0, exit 0.

