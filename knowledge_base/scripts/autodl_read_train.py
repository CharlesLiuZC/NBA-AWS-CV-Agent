# -*- coding: utf-8 -*-
"""只读探查 AutoDL: 定位 train_omni_lora.py + train.jsonl 样例格式(严禁写入/污染训练环境)"""
import sys, pathlib, os
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import paramiko
from common import log

HOST, PORT, USER = "connect.westc.seetacloud.com", 33115, "root"


def load_pw():
    pw = os.environ.get("AUTODL_PW")
    if pw:
        return pw
    env_file = pathlib.Path(__file__).resolve().parents[2] / "tools" / "autodl_env.local"
    for line in env_file.read_text(encoding="utf-8").splitlines():
        if line.startswith("AUTODL_PW="):
            return line.split("=", 1)[1].strip()
    return None


def run(ssh, cmd, timeout=60):
    _, out, err = ssh.exec_command(cmd, timeout=timeout)
    o, e = out.read().decode("utf-8", "replace"), err.read().decode("utf-8", "replace")
    return o + (f"\n[STDERR]{e}" if e.strip() else "")


def main():
    ssh = paramiko.SSHClient()
    ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    ssh.connect(HOST, PORT, USER, load_pw(), timeout=25)
    log("[ok] connected")
    log("[gpu] " + run(ssh, "nvidia-smi --query-gpu=utilization.gpu,memory.used --format=csv,noheader").strip())
    log("[find] " + run(ssh, "find /root -maxdepth 4 -name 'train_omni_lora.py' -not -path '*/venv/*' 2>/dev/null").strip())
    loc = run(ssh, "find /root -maxdepth 4 -name 'train_omni_lora.py' -not -path '*/venv/*' 2>/dev/null").strip().splitlines()
    if loc:
        f = loc[0].strip()
        log(f"[cat {f}]")
        log(run(ssh, f"sed -n '1,180p' {f}"))
        d = pathlib.PurePosixPath(f).parent
        log("[ls dir] " + run(ssh, f"ls -la {d} | head -30"))
        for j in run(ssh, f"find {d} -maxdepth 2 -name '*.jsonl' 2>/dev/null | head -5").splitlines():
            j = j.strip()
            if j:
                log(f"[sample {j}]")
                log(run(ssh, f"head -c 3000 {j}"))
    ssh.close()


if __name__ == "__main__":
    main()
