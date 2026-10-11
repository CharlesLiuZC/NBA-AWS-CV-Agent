# -*- coding: utf-8 -*-
"""刷新 H800 上的临时 AWS 凭证(SSO 链 1h 有效)。"""
import os

import boto3
import paramiko

HOST, PORT, USER = "connect.westb.seetacloud.com", 42877, "root"
KEY = os.path.expanduser("~/.ssh/id_h800_basketjev")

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
cli.connect(HOST, port=PORT, username=USER,
            pkey=paramiko.Ed25519Key.from_private_key_file(KEY),
            timeout=25, allow_agent=False, look_for_keys=False)
sftp = cli.open_sftp()
with sftp.open("/root/.aws_bj_env", "w") as f:
    f.write(env)
sftp.chmod("/root/.aws_bj_env", 0o600)
sftp.close()
cli.close()
print("credentials refreshed")
