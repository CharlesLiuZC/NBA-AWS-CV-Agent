import sys, time
sys.path.insert(0, r'D:\Desktop\NBA AWS\tools\court_v2')
from _remote import cli
c = cli()
c.exec_command("mkdir -p /root/autodl-tmp/sportcenter")
t0=time.time()
tr = c.get_transport()
ch = tr.open_session()
ch.exec_command("tar xzf - -C /root/autodl-tmp/sportcenter && echo TAR-OK > /tmp/tar_done.flag")
src = r'D:\Desktop\NBA AWS\tools\court_v2\court_v2_data\sportcenter\zips\pkg2'
sent = 0
with open(src, 'rb') as f:
    while True:
        b = f.read(1 << 20)
        if not b:
            break
        ch.sendall(b)
        sent += len(b)
        if sent % (200 << 20) == 0:
            print(f"{sent>>20}MB {time.time()-t0:.0f}s", flush=True)
ch.shutdown_write()
code = ch.recv_exit_status()
print(f"DONE sent={sent>>20}MB code={code} elapsed={(time.time()-t0)/60:.1f}min")
c.close()
