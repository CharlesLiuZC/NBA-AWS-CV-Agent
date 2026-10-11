# -*- coding: utf-8 -*-
"""新 4090 实例(westb:24485)首次接管探针:注入公钥转免密 + GPU/训练实况盘点。
密码只从 gitignored 的 tools/autodl_env.local 读取,不回显不落日志。"""
import os
import sys

import paramiko

ENV_PATH = os.path.join(os.path.dirname(__file__), 'autodl_env.local')


def load_env():
    env = {}
    with open(ENV_PATH, encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith('#') or '=' not in line:
                continue
            k, v = line.split('=', 1)
            env[k.strip()] = v.strip()
    return env


def main():
    env = load_env()
    host = env['AUTODL_4090V2_HOST']
    port = int(env['AUTODL_4090V2_PORT'])
    pw = env['AUTODL_4090V2_PW']

    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect(host, port=port, username='root', password=pw, timeout=25)

    # 注入本机公钥,转免密(与既有 id_h800_basketjev 体系一致)
    pub_path = os.path.expanduser('~/.ssh/id_h800_basketjev.pub')
    if os.path.exists(pub_path):
        pub = open(pub_path).read().strip()
        inj = (
            'mkdir -p ~/.ssh && chmod 700 ~/.ssh && '
            'touch ~/.ssh/authorized_keys && chmod 600 ~/.ssh/authorized_keys && '
            'grep -qF "no-port-forwarding" /dev/null; '
            'grep -qF "{k}" ~/.ssh/authorized_keys || echo "{k}" >> ~/.ssh/authorized_keys'
        ).format(k=pub)
        _in, _out, _err = c.exec_command(inj, timeout=15)
        _out.channel.recv_exit_status()
        print('[pubkey] injected:', _err.read().decode('utf-8', 'replace')[:100] or 'ok')

    cmds = r'''
echo ===HOST===
hostname; uptime
echo ===GPU===
nvidia-smi --query-gpu=name,utilization.gpu,memory.used,memory.total --format=csv,noheader 2>&1
nvidia-smi --query-compute-apps=pid,process_name,used_memory --format=csv,noheader 2>&1
echo ===CGROUP_MEM===
cat /sys/fs/cgroup/memory.max
echo ===TOP_PROCS===
ps aux --sort=-%cpu | head -12
echo ===TMUX_SCREEN===
tmux ls 2>&1; screen -ls 2>&1
echo ===DISK===
df -h /root/autodl-tmp 2>&1 | tail -1; df -h / 2>&1 | tail -1
echo ===AUTODL_TMP===
ls -la /root/autodl-tmp 2>&1 | head -25
echo ===ENV===
ls /root/miniconda3/envs 2>&1
'''
    _in, out, err = c.exec_command(cmds, timeout=40)
    print(out.read().decode('utf-8', 'replace'))
    e = err.read().decode('utf-8', 'replace')
    if e.strip():
        print('[stderr]', e[:300])
    c.close()


if __name__ == '__main__':
    sys.exit(main())
