#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""AutoDL 训练督导 Agent（跑在 Hermes，stdlib-only）

闭环：巡检(单次SSH快照) → 状态机(IDLE/RUNNING/DONE/CRASHED) → 故障手册
     → 已知类自动修复(仅采集线重启,带日上限) → 训练线只诊断+提案 → 成本守门
纪律：训练类修复一律不自动执行，生成 pending 提案走微信批准；
     本脚本永远 exit 0（旧看门狗 failure_streak 的教训）。

用法：
  supervisor.py patrol [--dry-run]     巡检一轮（cron 入口）
  supervisor.py approve <id>           批准提案并在 AutoDL 执行
  supervisor.py reject <id>            拒绝提案
  supervisor.py pending                列出待批提案
  supervisor.py status                 查看上次巡检状态
  supervisor.py selftest               内置快照自测（无SSH无发送）
"""
import argparse
import hashlib
import json
import re
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
CONFIG = json.loads((HERE / "config.json").read_text(encoding="utf-8"))
HERMES_PY = "~/.hermes/hermes-agent/venv/bin/python"
STATE_FILE = HERE / "state.json"
PENDING_DIR = HERE / "pending"
LOG_FILE = HERE / "supervisor.log"

# 故障手册：训练线只诊断给方案，不自动执行（pending 提案人工批准）
ERROR_PLAYBOOK = [
    (r"NoMatchingPeftModuleError",
     "PEFT target_modules 层名不匹配。修法:加载 Thinker 后打印 [n for n,_ in model.named_modules() if 'proj' in n] 取真实层名;"
     "直连 Thinker 类时无 thinker. 前缀,正则应如 model\\.layers\\.\\d+\\.self_attn\\.(q_proj|k_proj|v_proj|o_proj)$ 并避开 audio_tower"),
    (r"CUDA out of memory",
     "显存溢出。修法:Omni 走 --no-quant(bf16 LoRA 24G可跑7B)或 --bs 1 --accum 加倍;YOLO 降 batch 至 8/imgsz 降 768"),
    (r"Cannot install|error in .* sdist|rolling back|metadata_errors",
     "pip 依赖回滚事务。修法:pip install --only-binary :all: <pkg>==<钉版>(先例 av==14.2.0);bitsandbytes 需 torch>=2.4,本机2.3建议 --no-quant 路径"),
    (r"No space left",
     "磁盘写满。修法:清 venv_*/cache 或把大产物转 OSS 后删除;数据盘阈值见 config"),
]


def log(msg):
    line = f"[{time.strftime('%m-%d %H:%M:%S')}] {msg}"
    print(line)
    try:
        with LOG_FILE.open("a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass


def load_state():
    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    return {"idle_streak": 0, "notify": {}, "restarts": {}, "done_notified": {}, "boot_seen": None}


def save_state(st):
    STATE_FILE.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")


def ssh_hermes_to_autodl(cmd, timeout=60):
    """在 Hermes 上执行 ssh autodl '<cmd>'（本函数只在 Hermes 侧运行）"""
    r = subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=15",
                        CONFIG["autodl_ssh"], cmd],
                       capture_output=True, text=True, timeout=timeout)
    return r.stdout


def wechat(text):
    subprocess.run(["bash", "-c",
                    f"{HERMES_PY} -m hermes_cli.main send -t weixin '{text}' >/dev/null 2>&1"],
                   timeout=30)


# ---------------- 快照 ----------------

def build_snapshot_cmd():
    s = CONFIG["paths"]["logs"]
    parts = []
    for t in ("asr", "bili", "omni", "para"):
        f = f"{s}/{t}_status.json"
        parts.append(f"echo ===ST:{t}===; stat -c %Y {f} 2>/dev/null; cat {f} 2>/dev/null")
    parts += [
        "echo ===GPU===; nvidia-smi --query-gpu=utilization.gpu,memory.used --format=csv,noheader 2>/dev/null",
        "echo ===TMUX===; tmux ls 2>&1",
        "echo ===PROC===; ps aux | grep -E 'python.*(train|crawl|extract|whisper|yolo|lora)' | grep -v grep | grep -vE 'tensorboard|jupyter'",
        "echo ===DISK===; df --output=pcent /root/autodl-tmp | tail -1",
        "echo ===BOOT===; stat -c %Y /proc/1 2>/dev/null",
        "echo ===SHUT===; command -v shutdown || echo none",
    ]
    for lg in ("omni_train", "bili_crawl", "para_run", "asr_run", "bili_run"):
        parts.append(f"echo ===LOG:{lg}===; tail -c 600 {s}/{lg}.log 2>/dev/null")
    return " ; ".join(parts)


def parse_snapshot(text):
    sec, cur = {}, None
    for line in text.splitlines():
        m = re.search(r"===([A-Z:]+)(?::(\w+))?===", line)
        if m:
            before = line[:m.start()].strip()
            if before and cur:
                sec[cur].append(before)  # 状态json无结尾换行时,下一标记粘在同一行
            cur = f"{m.group(1)}:{m.group(2)}" if m.group(2) else m.group(1)
            sec[cur] = []
        elif cur:
            sec[cur].append(line)
    return {k: "\n".join(v).strip() for k, v in sec.items()}


# ---------------- 状态机 ----------------

def track_state(body, now):
    """body = 'mtime\\n{json}' 原始两行；返回 (state, detail)"""
    if not body:
        return "NO_STATUS", ""
    lines = body.splitlines()
    if lines[0].strip().isdigit():
        mtime, raw = int(lines[0]), "\n".join(lines[1:]).strip()
    else:
        mtime, raw = 0, body.strip()
    if not raw:
        return "NO_STATUS", ""
    stage, ts = None, mtime
    try:
        j = json.loads(raw)
        stage, ts = j.get("stage"), int(j.get("ts") or mtime)
    except (json.JSONDecodeError, ValueError):
        pass
    fresh = now - ts <= CONFIG["fresh_sec"]
    if stage == "done":
        return "DONE", f"ts={ts}"
    if stage in ("error", "failed"):
        return "CRASHED", f"stage={stage}"
    if fresh:
        return "RUNNING", f"stage={stage}"
    return "STALE", f"ts={ts}"


def gpu_busy(sec):
    m = re.search(r"(\d+)\s*%", sec or "")
    return bool(m) and int(m.group(1)) > 5


def tmux_sessions(sec):
    if not sec or "no server running" in sec:
        return set()
    return {ln.split(":")[0].strip() for ln in sec.splitlines() if ":" in ln}


# ---------------- 通知与提案 ----------------

def notify(st, key, text, dedup=None):
    dedup = dedup or CONFIG["notify_dedup_sec"]
    now = time.time()
    if now - st["notify"].get(key, 0) < dedup:
        return False
    st["notify"][key] = now
    wechat(f"[督导] {text}")
    log(f"NOTIFY {key}: {text}")
    return True


def propose(st, title, diagnosis, exec_cmd, dry=False):
    """训练线修复/关机等重大动作：生成 pending 提案+微信推送，等 approve"""
    for p in PENDING_DIR.glob("*.json"):
        if p.name != "done" and json.loads(p.read_text(encoding="utf-8")).get("title") == title:
            return None  # 同名提案未决不重复
    pid = hashlib.sha1(f"{title}{time.time()}".encode()).hexdigest()[:6]
    item = {"id": pid, "title": title, "diagnosis": diagnosis,
            "exec_cmd": exec_cmd, "asked_at": time.time()}
    if not dry:
        PENDING_DIR.mkdir(exist_ok=True)
        (PENDING_DIR / f"{pid}.json").write_text(
            json.dumps(item, ensure_ascii=False, indent=1), encoding="utf-8")
        wechat(f"[督导提案 {pid}] {title}\n诊断:{diagnosis}\n"
               f"回复'批准 {pid}'执行,或'拒绝 {pid}'。{CONFIG['pending_expire_sec']//60}分钟未批自动过期")
    log(f"PROPOSE {pid}: {title}")
    return pid


def expire_pending():
    if not PENDING_DIR.exists():
        return
    now = time.time()
    for p in PENDING_DIR.glob("*.json"):
        it = json.loads(p.read_text(encoding="utf-8"))
        if now - it["asked_at"] > CONFIG["pending_expire_sec"]:
            p.rename(p.with_suffix(".expired"))
            log(f"EXPIRE {it['id']}: {it['title']}")


# ---------------- 巡检主流程 ----------------

def patrol(dry=False):
    st = load_state()
    now = time.time()
    expire_pending()
    if dry:
        sec = parse_snapshot(_snap_running(int(time.time())))
    else:
        try:
            raw = ssh_hermes_to_autodl(build_snapshot_cmd())
        except subprocess.TimeoutExpired:
            notify(st, "unreachable", "AutoDL SSH 超时不可达,实例可能已关机/被释放", dedup=3600)
            save_state(st)
            return
        if not raw.strip():
            notify(st, "unreachable", "AutoDL SSH 不可达,实例可能已关机/被释放", dedup=3600)
            save_state(st)
            return
        sec = parse_snapshot(raw)

    states, acts = {}, []
    for t, tcfg in CONFIG["tracks"].items():
        body = sec.get(f"ST:{t}", "")
        states[t] = track_state(body, now) if tcfg.get("status") else ("NO_STATUS", "")

    sessions = tmux_sessions(sec.get("TMUX"))
    procs = bool((sec.get("PROC") or "").strip())
    busy = gpu_busy(sec.get("GPU")) or any(s == "RUNNING" for s, _ in states.values()) or bool(sessions) or procs

    # 1) 采集线：会话丢失且未完成 → 自动重启（带日上限）
    day = time.strftime("%Y-%m-%d")
    for t, tcfg in CONFIG["tracks"].items():
        if tcfg.get("kind") != "collector":
            continue
        state, _ = states[t]
        r = st["restarts"].setdefault(t, {"date": day, "count": 0})
        if r["date"] != day:
            r["date"], r["count"] = day, 0
        if state == "DONE":
            continue
        if tcfg.get("tmux") in sessions:
            continue
        if r["date"] == day and r["count"] >= CONFIG["restart_cap_per_day"]:
            notify(st, f"{t}_cap", f"{t} 采集今日重启已达上限({r['count']}),请人工检查", dedup=6 * 3600)
            continue
        if not dry:
            subprocess.run(["bash", "-c", f"ssh -o BatchMode=yes {CONFIG['autodl_ssh']} '{tcfg['restart']}'"],
                           timeout=60, capture_output=True)
        r["count"] += 1
        acts.append(f"RESTART {t}(第{r['count']}次/日)")
        notify(st, f"{t}_restart", f"{t} 采集会话丢失已自动重启(第{r['count']}次/日)")

    # 2) oneshot/train 线完成 → 一次性通报
    for t, (state, detail) in states.items():
        if state == "DONE" and t not in st["done_notified"]:
            st["done_notified"][t] = now
            acts.append(f"DONE({t})")
            notify(st, f"done_{t}_{int(now)//3600}", f"{t} 轨道完成 {detail}")

    # 3) 训练线崩溃 → 诊断 + 提案（不自动执行）
    for t, tcfg in CONFIG["tracks"].items():
        if tcfg.get("kind") != "train":
            continue
        state, _ = states[t]
        if state != "CRASHED" and t not in ("omni",):
            continue
        logbody = sec.get(f"LOG:{t}_train") or sec.get(f"LOG:{t}_run") or ""
        hit = next(((pat, fix) for pat, fix in ERROR_PLAYBOOK if re.search(pat, logbody)), None)
        if hit:
            propose(st, f"{t} 训练故障修复", f"命中[{hit[0]}] {hit[1]}", tcfg.get("fix_cmd"), dry=dry)
            acts.append(f"DIAGNOSE({t})")
        elif state == "CRASHED":
            propose(st, f"{t} 训练崩溃(未知类)", f"状态CRASHED,日志尾部:{logbody[-200:]}", None, dry=dry)
            acts.append(f"ESCALATE({t})")

    # 4) 成本守门
    boot = int(sec.get("BOOT", "0") or 0)
    if boot:
        est = (now - boot) / 3600 * CONFIG["rate_yuan_hour"]
        if est > CONFIG["daily_budget_yuan"]:
            notify(st, "budget", f"本次开机估算花费 ¥{est:.0f} 已超预算 ¥{CONFIG['daily_budget_yuan']},建议关机或调额", dedup=3600)
            acts.append(f"BUDGET ¥{est:.0f}")

    # 5) 磁盘
    m = re.search(r"(\d+)%", sec.get("DISK", ""))
    if m and int(m.group(1)) >= 90:
        notify(st, "disk", f"AutoDL 数据盘已用 {m.group(1)}%,请清理或转 OSS", dedup=6 * 3600)

    # 6) 空转守门：连续 N 轮全闲 → 提议关机（等批准）
    if busy:
        st["idle_streak"] = 0
    else:
        st["idle_streak"] = st.get("idle_streak", 0) + 1
        if st["idle_streak"] >= CONFIG["idle_patrols"]:
            has_pending = any(p.suffix == ".json" for p in PENDING_DIR.glob("*.json")) if PENDING_DIR.exists() else False
            shut = sec.get("SHUT", "none")
            exec_cmd = "shutdown now" if shut and shut != "none" else None
            hint = "" if exec_cmd else "(实例内无 shutdown 命令,请到 AutoDL 控制台关机)"
            if not has_pending:
                pid = propose(st, "GPU 空转提议关机",
                              f"连续{st['idle_streak']}轮巡检 GPU 0%/无任务/无会话,按 ¥{CONFIG['rate_yuan_hour']}/h 计费白烧钱{hint}",
                              exec_cmd, dry=dry)
                acts.append(f"PROPOSE_SHUTDOWN({pid})")
    if not busy:
        note = f"(空转{st['idle_streak']}轮)" if st["idle_streak"] else ""
        log(f"patrol done{note} states={ {t: s for t, (s, _) in states.items()} }")
    else:
        log(f"patrol done states={ {t: s for t, (s, _) in states.items()} } busy")
    if not dry:
        save_state(st)
    if acts:
        log("ACTIONS: " + "; ".join(acts))


# ---------------- CLI ----------------

def cmd_approve(pid, reject=False):
    p = PENDING_DIR / f"{pid}.json"
    if not p.exists():
        print(f"提案 {pid} 不存在"); return 1
    it = json.loads(p.read_text(encoding="utf-8"))
    if reject or not it.get("exec_cmd"):
        if not reject and not it.get("exec_cmd"):
            wechat(f"[督导] 提案 {pid} 无可执行命令,仅作诊断存档")
        p.rename(p.with_suffix(".rejected"))
        log(f"REJECT {pid}"); return 0
    log(f"APPROVE {pid}: exec {it['exec_cmd']}")
    r = subprocess.run(["ssh", "-o", "BatchMode=yes", CONFIG["autodl_ssh"], it["exec_cmd"]],
                       capture_output=True, text=True, timeout=180)
    out = (r.stdout + r.stderr).strip()[-300:]
    p.rename(p.with_suffix(".done"))
    wechat(f"[督导] 提案 {pid} 已执行({it['title']}) exit={r.returncode} {out}")
    return 0


def cmd_status():
    st = load_state()
    print(json.dumps(st, ensure_ascii=False, indent=1))
    if PENDING_DIR.exists():
        for p in sorted(PENDING_DIR.glob("*.json")):
            it = json.loads(p.read_text(encoding="utf-8"))
            print(f"PENDING {it['id']}: {it['title']}")


# ---------------- 自测快照（无SSH无发送） ----------------

def _snap_running(now_ts):
    return f"""===ST:asr===
{now_ts - 99999}
{{"track":"asr","ts":{now_ts - 99999},"stage":"done","segments":4665}}
===ST:bili===
{now_ts}
{{"track":"bili_crawl","ts":{now_ts},"stage":"running","have":20}}
===ST:omni===
{now_ts}
{{"track":"omni_lora","ts":{now_ts},"stage":"training","epoch":1}}
===ST:para===
{now_ts - 99999}
{{"track":"para","ts":{now_ts - 99999},"stage":"done","out":4665}}
===GPU===
82 %, 21000 MiB
===TMUX===
bili: 1 sessions
omni: 1 sessions
===PROC===
root 123 python train_omni_lora.py
===DISK===
52%
===BOOT===
{now_ts - 7000}
===SHUT===
/usr/sbin/shutdown"""


SELFTEST_SNAP_IDLE = """===ST:asr===
1791054293
{"track":"asr","ts":1791054293,"stage":"done"}
===ST:bili===
1791055428
{"track":"bili_crawl","ts":1791055428,"stage":"done","have":14}
===ST:omni===
1791057742
{"track":"omni_lora","ts":1791057742,"stage":"load_model"}
===GPU===
0 %, 1 MiB
===TMUX===
no server running on /tmp/tmux-0/default
===PROC===
===DISK===
52%
===BOOT===
1791054000
===SHUT===
/usr/sbin/shutdown"""


def selftest():
    now = time.time()
    ok = True

    def chk(name, cond):
        nonlocal ok
        print(("PASS " if cond else "FAIL ") + name)
        ok = ok and cond

    sec = parse_snapshot(_snap_running(int(time.time())))
    states = {t: track_state(sec.get(f"ST:{t}", ""), now)[0]
              for t in ("asr", "bili", "omni", "para")}
    chk("running快照: bili/omni=RUNNING", states["bili"] == "RUNNING" and states["omni"] == "RUNNING")
    chk("running快照: asr/para=DONE", states["asr"] == "DONE" and states["para"] == "DONE")
    chk("running快照: busy=True", gpu_busy(sec["GPU"]) and bool(tmux_sessions(sec["TMUX"])))

    sec2 = parse_snapshot(SELFTEST_SNAP_IDLE)
    states2 = {t: track_state(sec2.get(f"ST:{t}", ""), now)[0] for t in ("asr", "bili", "omni")}
    chk("idle快照: 全部非RUNNING", all(s != "RUNNING" for s in states2.values()))
    chk("idle快照: tmux空", not tmux_sessions(sec2["TMUX"]))

    crash = "Traceback...NoMatchingPeftModuleError: Target modules thinker..."
    hit = next((p for p, _ in ERROR_PLAYBOOK if re.search(p, crash)), None)
    chk("故障手册: 命中PEFT类", hit is not None)

    stale = track_state("1000\n{\"ts\": 1000, \"stage\": \"training\"}", now)
    chk("陈旧心跳 → STALE", stale[0] == "STALE")

    now_ts = int(now)
    glued = (f'===ST:omni===\n{now_ts}\n{{"track":"omni_lora","ts":{now_ts},"stage":"train"}}'
             f'===ST:bili===\n{now_ts}\n{{"track":"bili_crawl","ts":{now_ts},"stage":"running"}}'
             '===GPU===\n85 %')
    s3 = parse_snapshot(glued)
    st_omni = track_state(s3.get("ST:omni", ""), now)
    chk("无换行粘标记: omni=RUNNING+GPU可读", st_omni[0] == "RUNNING" and gpu_busy(s3["GPU"]))
    print("SELFTEST " + ("ALL PASS" if ok else "HAS FAILURES"))
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p1 = sub.add_parser("patrol"); p1.add_argument("--dry-run", action="store_true")
    sub.add_parser("selftest")
    p3 = sub.add_parser("approve"); p3.add_argument("id")
    p4 = sub.add_parser("reject"); p4.add_argument("id")
    sub.add_parser("pending"); sub.add_parser("status")
    a = ap.parse_args()
    if a.cmd == "patrol":
        patrol(dry=a.dry_run)
    elif a.cmd == "selftest":
        sys.exit(selftest())
    elif a.cmd == "approve":
        sys.exit(cmd_approve(a.id))
    elif a.cmd == "reject":
        sys.exit(cmd_approve(a.id, reject=True))
    elif a.cmd == "pending":
        cmd_status()
    elif a.cmd == "status":
        cmd_status()


if __name__ == "__main__":
    main()
