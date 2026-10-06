import sys, time
sys.path.insert(0, r'D:\Desktop\NBA AWS\tools\court_v2')
from _remote import cli
c = cli()
c.exec_command("mkdir -p /root/autodl-tmp/b2")
t0=time.time()
s=c.open_sftp()
s.put(r'D:\Desktop\NBA AWS\b2_imgs.tar','/root/autodl-tmp/b2/b2_imgs.tar')
s.close()
_,o,_=c.exec_command("cd /root/autodl-tmp/b2 && tar xf b2_imgs.tar && ls | head -2 && ls | wc -l")
print(o.read().decode(), f'{time.time()-t0:.0f}s')
c.close()
