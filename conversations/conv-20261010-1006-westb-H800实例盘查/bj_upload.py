# -*- coding: utf-8 -*-
"""把 nba profile(SSO链)的临时凭证安全注入 H800 并启动 S3 上传(不落明文命令行)。
凭证经 paramiko sftp 写 /root/.aws_bj_env(600, 1h 自然失效);上传走 nohup 后台。"""
import os
import time

import boto3
import paramiko

HOST, PORT, USER = "connect.westb.seetacloud.com", 42877, "root"
KEY = os.path.expanduser("~/.ssh/id_h800_basketjev")
TARBALL = "/root/autodl-tmp/bj_aws_migrate.tgz"
S3_DST = "s3://nba-hackathon-489230204058-team41/basketjev/bj_aws_migrate.tgz"


def main():
    sess = boto3.Session(profile_name="nba", region_name="us-east-1")
    cred = sess.get_credentials().get_frozen_credentials()
    env = (
        f"export AWS_ACCESS_KEY_ID={cred.access_key}\n"
        f"export AWS_SECRET_ACCESS_KEY={cred.secret_key}\n"
        f"export AWS_SESSION_TOKEN={cred.token}\n"
        f"export AWS_DEFAULT_REGION=us-east-1\n"
    )
    cli = paramiko.SSHClient()
    cli.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    k = paramiko.Ed25519Key.from_private_key_file(KEY)
    cli.connect(HOST, port=PORT, username=USER, pkey=k, timeout=25,
                allow_agent=False, look_for_keys=False)
    sftp = cli.open_sftp()
    with sftp.open("/root/.aws_bj_env", "w") as f:
        f.write(env)
    sftp.chmod("/root/.aws_bj_env", 0o600)
    sftp.close()

    # ensure awscli in base conda
    _i, _o, _e = cli.exec_command(
        "which aws || /root/miniconda3/bin/aws --version 2>/dev/null || "
        "/root/miniconda3/bin/pip install -q awscli 2>&1 | tail -1", timeout=300)
    print("awscli:", _o.read().decode().strip()[:120])

    cmd = (f"mkdir -p /root/autodl-tmp/logs && nohup bash -c "
           f"'source /root/.aws_bj_env && aws s3 cp {TARBALL} {S3_DST} "
           f"--region us-east-1 --no-progress' > /root/autodl-tmp/logs/s3_upload.log 2>&1 & echo PID=$!")
    _i, _o, _e = cli.exec_command(cmd, timeout=30)
    print("launch:", _o.read().decode().strip())

    time.sleep(25)
    _i, _o, _e = cli.exec_command(
        "tail -3 /root/autodl-tmp/logs/s3_upload.log; "
        "ls -l --block-size=M /root/autodl-tmp/bj_aws_migrate.tgz | awk '{print $5}'", timeout=30)
    print("early log:\n", _o.read().decode())
    cli.close()


if __name__ == "__main__":
    main()
