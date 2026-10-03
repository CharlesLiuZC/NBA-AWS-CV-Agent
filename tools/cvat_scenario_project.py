# -*- coding: utf-8 -*-
"""场景化标注平台搭建（SCENARIO_ANNOTATION_SPEC.md v2 的 CVAT 落地）。

子命令:
  tags          : 给 task 2 (court) 追加 26 个场景/战术/高光 tag labels
  extract_shots : 从 L4 events.json 抽投篮事件卡帧 -> tools/shot_frames/
  create_s2     : 创建 S2-shot-cards 任务(shot/defender 事件卡 labels) + 传帧
"""
import io, json, sys, time, zipfile, csv
from pathlib import Path
import requests

ROOT = Path(r"D:\Desktop\NBA AWS")
BASE = "http://localhost:8080/api"
def _local_creds():
    import os, pathlib
    u = os.environ.get("CVAT_LOCAL_USER", "charles")
    env = pathlib.Path(__file__).resolve().parents[1] / "tools" / "cloud_env.local"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            if line.startswith("CVAT_LOCAL_PW="):
                return u, line.split("=", 1)[1].strip()
    return u, os.environ.get("CVAT_LOCAL_PW", "")

USER, PWD = _local_creds()
FRAMES137 = ROOT / "tools" / "annot_frames"
SHOT_FRAMES = ROOT / "tools" / "shot_frames"
EVENTS = ROOT / "artifacts" / "runs" / "20261002-164143-0362da728ad6" / "events.json"
TASK2_NAME = "court-kpt48-137frames"
S2_NAME = "S2-shot-cards"

# ---------- 场景/战术/高光 tag 集（术语 <- knowledge_base/seed/tactics_glossary.md）----------
PHASE_TAGS = [
    ("phase_fast_break", "快攻反击(含早攻)"),
    ("phase_halfcourt_off", "阵地进攻"),
    ("phase_second_chance", "二次进攻(前场板)"),
    ("phase_dead_ball", "死球(罚球/发球)"),
    ("phase_steal_turnover", "抢断/失误转换"),
]
OFF_TAGS = [
    ("off_pnr", "挡拆PnR"), ("off_dho", "手递手"), ("off_offscreen", "无球掩护"),
    ("off_cut", "空切"), ("off_iso", "单打"), ("off_postup", "背身低位"),
    ("off_spread", "拉开空间"), ("off_none", "无明确战术"),
]
DEF_TAGS = [
    ("def_man", "人盯人"), ("def_drop", "沉退"), ("def_hedge", "延阻"),
    ("def_switch", "换防"), ("def_trap", "包夹"), ("def_ice", "底线诱导"),
    ("def_zone", "联防"), ("def_help", "协防轮转"),
]
HL_TAGS = [
    ("hl_steal", "抢断"), ("hl_block", "盖帽"), ("hl_alleyoop", "空接"),
    ("hl_buzzer", "压哨"), ("hl_off_rebound", "前场篮板"),
]
ALL_TAGS = [(n, d) for grp in (PHASE_TAGS, OFF_TAGS, DEF_TAGS, HL_TAGS) for n, d in grp]


def _login(s):
    key = s.post(f"{BASE}/auth/login", json={"username": USER, "password": PWD}).json()["key"]
    return {"Authorization": f"Token {key}"}


def _find_task(h, name):
    r = requests.get(f"{BASE}/tasks", headers=h, params={"name": name}).json()
    return r["results"][0]["id"] if r["results"] else None


def _make_tag(name, tooltip):
    return {"name": name, "type": "any", "color": "#%06x" % ((hash(name) & 0xffffff)),
            "attributes": [], "svg": ""}


def cmd_tags():
    s = requests.Session()
    h = _login(s)
    tid = _find_task(h, TASK2_NAME)
    assert tid, f"task {TASK2_NAME} not found"
    existing = {l["name"] for l in s.get(f"{BASE}/labels", headers=h, params={"task_id": tid}).json()["results"]}
    new_tags = [{"name": n, "type": "any", "color": "#%06x" % ((0x77 * len(n)) & 0xffffff),
                 "attributes": [], "svg": "", "tooltip": d} for n, d in ALL_TAGS if n not in existing]
    if not new_tags:
        print("all tags already present")
        return
    r = s.patch(f"{BASE}/tasks/{tid}", headers={**h, "Content-Type": "application/json"},
                json={"labels": new_tags})
    print("PATCH task tags:", r.status_code, str(r.json())[:120] if r.status_code != 200 else "OK")


def cmd_extract_shots():
    evs = json.load(open(EVENTS, encoding="utf-8"))
    evs = evs if isinstance(evs, list) else evs.get("events", [])
    SHOT_FRAMES.mkdir(exist_ok=True)
    picks = []  # (t_sec, ev_idx, role)
    for i, e in enumerate(evs):
        if e["type"] not in ("shot", "make"):
            continue
        t = float(e["t"][0])
        offs = [-2.0, -1.0, -0.3, 0.5] if e["type"] == "shot" else [-1.5, -0.8, 0.0, 0.6]
        for o in offs:
            picks.append((round(t + o, 2), i, e["type"]))
    # 去重（0.3s 粒度）
    seen = set()
    picks_dedup = []
    for t, i, kind in sorted(picks):
        key = (i, round(t / 0.3))
        if key in seen:
            continue
        seen.add(key)
        picks_dedup.append((t, i, kind))
    print(f"events used: {len(set(i for _,i,_ in picks_dedup))}, frames: {len(picks_dedup)}")
    import subprocess
    VIDEO = ROOT / "videos" / "NBA常规赛_独行侠vs火箭中文解说全场回放_1080P.mp4"
    manifest = []
    for t, i, kind in picks_dedup:
        out = SHOT_FRAMES / f"e{i:02d}_t{t:08.2f}.jpg"
        if not (out.exists() and out.stat().st_size > 30000):
            r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", str(t), "-i", str(VIDEO),
                                "-frames:v", "1", "-q:v", "2", str(out)], capture_output=True, text=True)
            if r.returncode != 0 or not out.exists():
                print("FAIL", out.name)
                continue
        manifest.append((i, kind, t, out.name))
    with open(SHOT_FRAMES / "manifest.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["event_idx", "event_kind", "t_sec", "file"])
        for row in sorted(manifest):
            w.writerow(row)
    print(f"done: {len(manifest)} frames -> {SHOT_FRAMES}")


def _shot_card_labels():
    def attr(name, itype, values, default=None):
        d = {"name": name, "input_type": itype, "mutable": True, "values": values}
        if default is not None:
            d["default_value"] = default
        return d

    tags = [{"name": n, "type": "any", "color": "#%06x" % ((0x77 * len(n)) & 0xffffff),
             "attributes": [], "svg": "", "tooltip": d} for n, d in ALL_TAGS]
    shot = {
        "name": "shot", "type": "rectangle", "color": "#ff4444",
        "attributes": [
            attr("shot_type", "select", ["jump", "layup", "dunk", "floater", "hook", "ft"], "jump"),
            attr("zone", "select", ["paint", "mid", "left_corner", "right_corner",
                                    "left_wing", "right_wing", "top", "backend"], "mid"),
            attr("release_height", "select", ["low", "chest", "head", "above_head", "peak"], "head"),
            attr("release_angle", "select", ["flat", "normal", "high_arc"], "normal"),
            attr("jump_height", "select", ["none", "low", "normal", "high"], "normal"),
            attr("contest_dist", "select", ["smothered", "contested", "open", "wide_open"], "contested"),
            attr("contest_angle", "select", ["front", "side", "behind", "no_defender"], "front"),
            attr("gravity_at_shot", "select", ["1", "2", "3", "4", "5"], "3"),
            attr("make", "select", ["yes", "no", "unknown"], "unknown"),
            attr("xfg_official", "number", ["0", "1"], ""),
        ],
    }
    defender = {
        "name": "defender", "type": "rectangle", "color": "#4466ff",
        "attributes": [
            attr("role", "select", ["on_ball", "help", "screener_def", "irrelevant"], "on_ball"),
            attr("block_attempt", "checkbox", ["false"], "false"),
            attr("gravity", "select", ["1", "2", "3", "4", "5"], "3"),
        ],
    }
    return [shot, defender] + tags


def cmd_create_s2():
    s = requests.Session()
    h = _login(s)
    if _find_task(h, S2_NAME):
        print("S2 task exists")
        return
    r = s.post(f"{BASE}/tasks", headers={**h, "Accept": "application/vnd.cvat+json"}, json={
        "name": S2_NAME,
        "labels": _shot_card_labels(),
        "segment_size": 20,
        "image_quality": 95,
    })
    r.raise_for_status()
    tid = r.json()["id"]
    print("S2 task created:", tid)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for jpg in sorted(SHOT_FRAMES.glob("e*.jpg")):
            z.write(jpg, jpg.name)
        z.writestr("manifest.csv", (SHOT_FRAMES / "manifest.csv").read_bytes())
    buf.seek(0)
    r = s.post(f"{BASE}/tasks/{tid}/data", headers=h,
               files={"client_files[0]": ("shots.zip", buf, "application/zip")},
               data={"image_quality": 95, "use_zip_chunks": "true"})
    r.raise_for_status()
    for _ in range(120):
        st = s.get(f"{BASE}/tasks/{tid}", headers=h).json()
        if st["status"] == "annotation":
            print("S2 task ready:", tid, "size:", st["size"])
            return
        if st["status"] == "failed":
            raise RuntimeError(json.dumps(st.get("error_report", st)))
        time.sleep(5)
    raise TimeoutError("S2 not ready in 10min")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    {"tags": cmd_tags, "extract_shots": cmd_extract_shots, "create_s2": cmd_create_s2}[cmd]()
