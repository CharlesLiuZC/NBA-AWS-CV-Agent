# -*- coding: utf-8 -*-
"""部署 H800 归档上传脚本(LF 行尾)+刷新凭证+nohup 启动。"""
import os
import time
from pathlib import Path

import boto3
import paramiko

HERE = Path(__file__).parent
HOST, PORT, USER = "connect.westb.seetacloud.com", 42877, "root"
KEY = os.path.expanduser("~/.ssh/id_h800_basketjev")

# 1) 新凭证
sess = boto3.Session(profile_name="nba", region_name="us-east-1")
cred = sess.get_credentials().get_frozen_credentials()
env = (f"export AWS_ACCESS_KEY_ID={cred.access_key}\n"
       f"export AWS_SECRET_ACCESS_KEY={cred.secret_key}\n"
       f"export AWS_SESSION_TOKEN={cred.token}\n"
       f"export AWS_DEFAULT_REGION=us-east-1\n")

cli = paramiko.SSHClient()
cli.set_missing_host_key_policy(paramiko.AutoAddPolicy())
cli.connect(HOST, port=PORT, username=USER,
            pkey=paramiko.Ed25519Key.from_private_key_file(KEY),
            timeout=25, allow_agent=False, look_for_keys=False)
sftp = cli.open_sftp()
with sftp.open("/root/.aws_bj_env", "w") as f:
    f.write(env)
sftp.chmod("/root/.aws_bj_env", 0o600)
sh = (HERE / "h800_archive_upload.sh").read_text(encoding="utf-8").replace("\r\n", "\n")
with sftp.open("/root/h800_archive_upload.sh", "w") as f:
    f.write(sh)
sftp.chmod("/root/h800_archive_upload.sh", 0o755)
sftp.close()
print("script deployed")

_i, _o, _e = cli.exec_command(
    "pgrep -f h800_archive_upload.sh >/dev/null && echo ALREADY_RUNNING || "
    "(nohup bash /root/h800_archive_upload.sh >/dev/null 2>&1 & echo LAUNCHED)", timeout=30)
print(_o.read().decode().strip())
time.sleep(20)
_i, _o, _e = cli.exec_command("tail -6 /root/autodl-tmp/logs/aws_archive_upload.log", timeout=30)
print("--- early log ---")
print(_o.read().decode())
cli.close()
