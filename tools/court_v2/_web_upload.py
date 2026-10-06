import sys, time
sys.path.insert(0, r'D:\Desktop\NBA AWS\tools\court_v2')
from _remote import cli
c = cli()
c.exec_command("mkdir -p /root/autodl-tmp/web")
t0=time.time()
s=c.open_sftp()
s.put(r'D:\Desktop\NBA AWS\tools\web_data\webdata.tar','/root/autodl-tmp/web/webdata.tar')
s.close()
_,o,_=c.exec_command("cd /root/autodl-tmp/web && tar xf webdata.tar && echo EXTRACT-OK && du -sh hf_* nba-movement.tar.gz 2>/dev/null")
print(o.read().decode(), f'{time.time()-t0:.0f}s')
c.close()
