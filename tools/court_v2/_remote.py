# -*- coding: utf-8 -*-
"""court_v2 远程执行助手（AutoDL，凭据读 tools/cloud_env.local，不入库）。

用法（本地）:
  python _remote.py run "nvidia-smi"            # 执行命令
  python _remote.py put local_dir remote_dir    # 上传（目录递归）
  python _remote.py get remote local            # 下载
"""
import os
import stat
import sys
from pathlib import Path

ENV = Path(__file__).resolve().parents[1] / "cloud_env.local"
cfg = dict(l.split("=", 1) for l in ENV.read_text(encoding="utf-8").splitlines()
           if "=" in l and not l.startswith("#"))
HOST, PORT = cfg["AUTODL_HOST"], int(cfg["AUTODL_PORT"])
USER, PW = cfg["AUTODL_USER"], cfg["AUTODL_PW"]


def cli():
    import paramiko
    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect(HOST, PORT, USER, PW, timeout=30,
              allow_agent=False, look_for_keys=False)
    return c


def run(c, cmd, timeout=1800):
    _, o, e = c.exec_command(cmd, timeout=timeout)
    out, err = o.read().decode("utf-8", "replace"), e.read().decode("utf-8", "replace")
    code = o.channel.recv_exit_status()
    return code, out, err


def put(c, local, remote):
    s = c.open_sftp()
    local = Path(local)

    def up(src: Path, dst: str):
        s.mkdir(dst) if True else None

    n = 0
    if local.is_file():
        s.mkdir(remote.rsplit("/", 1)[0] or "/") if "/" in remote else None
        try:
            s.stat(remote.rsplit("/", 1)[0])
        except IOError:
            pass
        s.put(str(local), remote)
        n += 1
    else:
        def walk(d: Path, rd: str):
            nonlocal n
            try:
                s.stat(rd)
            except IOError:
                s.mkdir(rd)
            for f in sorted(d.iterdir()):
                if f.is_dir():
                    walk(f, f"{rd}/{f.name}")
                else:
                    s.put(str(f), f"{rd}/{f.name}")
                    n += 1
        walk(local, remote)
    s.close()
    return n


def get(c, remote, local):
    s = c.open_sftp()
    local = Path(local)
    local.mkdir(parents=True, exist_ok=True)

    def walk(rd: str, ld: Path):
        n = 0
        for attr in s.listdir_attr(rd):
            rp, lp = f"{rd}/{attr.filename}", ld / attr.filename
            if stat.S_ISDIR(attr.st_mode):
                lp.mkdir(exist_ok=True)
                n += walk(rp, lp)
            else:
                s.get(rp, str(lp))
                n += 1
        return n
    n = walk(remote, local)
    s.close()
    return n


if __name__ == "__main__":
    c = cli()
    try:
        if sys.argv[1] == "run":
            code, out, err = run(c, sys.argv[2])
            print(out)
            if err.strip():
                print("[stderr]", err[:2000])
            sys.exit(code)
        if sys.argv[1] == "put":
            print("uploaded:", put(c, sys.argv[2], sys.argv[3]))
        if sys.argv[1] == "get":
            print("downloaded:", get(c, sys.argv[2], sys.argv[3]))
    finally:
        c.close()
