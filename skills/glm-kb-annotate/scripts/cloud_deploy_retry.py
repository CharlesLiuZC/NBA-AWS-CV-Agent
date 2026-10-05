# -*- coding: utf-8 -*-
"""云端部署重试: SSH 可用时部署 annot_worker 并启动, 成功即退出(写状态文件)。"""
import sys, time, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent))
sys.path.insert(0, r'D:/Desktop/NBA AWS/knowledge_base/scripts')
import paramiko
from common import log

B = "/root/autodl-tmp/nba_dl"
FLAG = pathlib.Path(r"D:\Desktop\NBA AWS\knowledge_base\logs\cloud_deploy_ok.txt")

def try_once():
    c = paramiko.SSHClient(); c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect("connect.westc.seetacloud.com", port=33115, username="root",
              password=open(r"D:/Desktop/NBA AWS/tools/autodl_pw.txt", encoding="utf-8").read().strip(),
              timeout=30, banner_timeout=30)
    sftp = c.open_sftp()
    sftp.put(r"D:\Desktop\NBA AWS\skills\glm-kb-annotate\scripts\annot_worker.py", f"{B}/annot_worker.py")
    sftp.put(r"D:\Desktop\NBA AWS\knowledge_base\.env", f"{B}/glm.env")
    sftp.close()
    _, o, e = c.exec_command(f"chmod 600 {B}/glm.env; cd {B} && (setsid nohup ./venv/bin/python annot_worker.py --side cloud --server --limit 50 >> {B}/annot.log 2>&1 &) && sleep 5; tail -2 {B}/annot.log", timeout=60)
    out = o.read().decode(errors="replace")[:300]
    c.close()
    return out

for i in range(60):
    try:
        out = try_once()
        FLAG.write_text(f"{time.strftime('%H:%M:%S')} deployed\n{out}")
        log(f"[deployed] {out[:150]}")
        sys.exit(0)
    except Exception as e:
        log(f"[retry {i}] {repr(e)[:70]}")
        time.sleep(180)
log("[GIVE UP] 60 次未成功")
