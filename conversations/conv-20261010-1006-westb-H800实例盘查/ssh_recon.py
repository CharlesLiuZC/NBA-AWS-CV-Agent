# -*- coding: utf-8 -*-
"""SSH 盘查 AutoDL westb:42877 H800 实例：数据/模型/环境/进程全清单。
密码从环境变量 WESTB_PW 读取，不落盘。输出写 recon_output.txt。"""
import os
import sys

import paramiko

HOST = "connect.westb.seetacloud.com"
PORT = 42877
USER = "root"

CMDS = r'''
echo ===HOST===; hostname; uptime; nproc; free -h | head -2
echo ===GPU===; nvidia-smi --query-gpu=name,memory.total,memory.used,utilization.gpu --format=csv 2>&1 | head -5; ls /proc/driver/nvidia/gpus 2>/dev/null || echo no-proc-nvidia
echo ===DF===; df -h | grep -Ev 'tmpfs|shm|overlay'
echo ===ROOT_LS===; ls -la /root/ | head -40
echo ===TMP_LS===; ls -la /root/autodl-tmp/ 2>/dev/null | head -50
echo ===TMP_DU===; du -sh /root/autodl-tmp/* 2>/dev/null | sort -rh | head -40
echo ===MODELS===; find /root/autodl-tmp /root -maxdepth 5 \( -name '*.pt' -o -name '*.pth' -o -name '*.safetensors' -o -name '*.ckpt' -o -name '*.onnx' \) -size +5M 2>/dev/null | head -80
echo ===MODEL_SIZES===; find /root/autodl-tmp -maxdepth 5 \( -name '*.pt' -o -name '*.safetensors' -o -name '*.ckpt' \) -size +5M -exec du -h {} \; 2>/dev/null | sort -rh | head -40
echo ===ENVS===; ls /root/miniconda3/envs 2>/dev/null; which python python3 2>/dev/null; python -V 2>&1
echo ===SCREEN===; screen -ls 2>&1 | head -10; tmux ls 2>&1 | head -10
echo ===PROCS===; ps aux --sort=-%cpu | grep -Ev 'ps aux|grep|sshd|systemd|containerd' | head -12
echo ===GIT===; for d in /root/autodl-tmp/*/; do [ -d "${d}.git" ] && echo "REPO: $d" && git -C "$d" log --oneline -3 2>/dev/null; done
echo ===DOCS===; for f in /root/autodl-tmp/*/README* /root/autodl-tmp/*/*.md /root/*.md; do [ -f "$f" ] && echo "--- $f ---" && head -15 "$f"; done 2>/dev/null | head -150
echo ===RECENT_LOGS===; find /root/autodl-tmp -maxdepth 3 \( -name '*.log' -o -name '*.txt' \) -mtime -7 2>/dev/null | head -25
echo ===RECENT_FILES===; ls -lt /root/autodl-tmp/ | head -12; find /root/autodl-tmp -maxdepth 2 -mtime -3 -type f 2>/dev/null | head -30
echo ===NETDISK===; ls /root/autodl-fs 2>/dev/null; ls /root/autodl-pub 2>/dev/null | head -5
'''


def main():
    key_path = os.path.expanduser("~/.ssh/id_h800_basketjev")
    pkey = paramiko.Ed25519Key.from_private_key_file(key_path)
    cli = paramiko.SSHClient()
    cli.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    cli.connect(HOST, port=PORT, username=USER, pkey=pkey, timeout=25,
                allow_agent=False, look_for_keys=False)
    out_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "recon_output.txt")
    with open(out_path, "w", encoding="utf-8") as f:
        stdin, stdout, stderr = cli.exec_command(CMDS, timeout=180)
        f.write(stdout.read().decode("utf-8", "replace"))
        err = stderr.read().decode("utf-8", "replace")
        if err.strip():
            f.write("\n===STDERR===\n" + err[:2000])
    cli.close()
    print("saved:", out_path)


if __name__ == "__main__":
    main()
