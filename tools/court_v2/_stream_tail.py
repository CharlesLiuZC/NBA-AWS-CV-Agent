import sys, tarfile, io, time
sys.path.insert(0, r'D:\Desktop\NBA AWS\tools\court_v2')
from _remote import cli, run

# 1) 服务器已有清单
c = cli()
_, o, _ = run(c, "cd /root/autodl-tmp/sportcenter && find . -type f | sort")
have = set(l.strip().lstrip('./') for l in o.splitlines() if l.strip())

# 2) 本地 tar 找缺失
t = tarfile.open(r'D:\Desktop\NBA AWS\tools\court_v2\court_v2_data\sportcenter\zips\pkg2', 'r:gz')
missing = [m for m in t.getmembers() if m.isfile() and m.name.lstrip('./') not in have]
print(f"缺失 {len(missing)} 个文件 {sum(m.size for m in missing)/1e6:.0f}MB", flush=True)

# 3) 流式补传（内存组 tar 分片，每 200MB 一管道）
tr = c.get_transport()
batch, batch_sz = [], 0
sent = 0
def flush(batch):
    global sent
    if not batch: return
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode='w') as ot:
        for m in batch:
            data = t.extractfile(m).read()
            ti = tarfile.TarInfo(m.name); ti.size = len(data)
            ot.addfile(ti, io.BytesIO(data))
    buf.seek(0)
    ch = tr.open_session()
    ch.exec_command("tar xf - -C /root/autodl-tmp/sportcenter && echo OK")
    while True:
        b = buf.read(1 << 20)
        if not b: break
        ch.sendall(b)
    ch.shutdown_write()
    code = ch.recv_exit_status()
    sent += len(batch)
    print(f"分片完成 code={code} 累计{sent}", flush=True)

for m in missing:
    batch.append(m); batch_sz += m.size
    if batch_sz > 200_000_000:
        flush(batch); batch, batch_sz = [], 0
flush(batch)
print("TAIL-DONE")
c.close()
