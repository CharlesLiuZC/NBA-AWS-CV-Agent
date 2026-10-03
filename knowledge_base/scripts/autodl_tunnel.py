# -*- coding: utf-8 -*-
"""SSH 反向隧道: AutoDL 服务器 127.0.0.1:17897 -> 本地 Clash 7897。
paramiko request_port_forward + 转发线程。断线自动重连。
"""
import sys, time, socket, threading, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import paramiko
from common import log

HOST, PORT, USER, PW = "connect.westc.seetacloud.com", 33115, "root", "{AUTODL_PW已抹除-见tools/autodl_env.local}"
REMOTE_PORT = 17897
LOCAL_TARGET = ("127.0.0.1", 7897)  # 本地 Clash mixed

def handler(chan, origin):
    try:
        sock = socket.create_connection(LOCAL_TARGET, timeout=10)
    except Exception as e:
        log(f"[tunnel] local connect fail: {e}")
        chan.close()
        return
    def pump(a, b):
        try:
            while True:
                d = a.recv(65536)
                if not d:
                    break
                b.sendall(d)
        except Exception:
            pass
        try:
            b.shutdown(socket.SHUT_WR)
        except Exception:
            pass
    t1 = threading.Thread(target=pump, args=(chan, sock), daemon=True)
    t2 = threading.Thread(target=pump, args=(sock, chan), daemon=True)
    t1.start(); t2.start()
    t1.join(); t2.join()
    chan.close(); sock.close()

def main():
    while True:
        try:
            c = paramiko.SSHClient()
            c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
            c.connect(HOST, port=PORT, username=USER, password=PW, timeout=20)
            tr = c.get_transport()
            tr.request_port_forward("127.0.0.1", REMOTE_PORT)
            log(f"[tunnel] remote port {REMOTE_PORT} forwarded -> local Clash {LOCAL_TARGET}")
            while True:
                chan = tr.accept(60)
                if chan is None:
                    continue
                threading.Thread(target=handler, args=(chan, None), daemon=True).start()
        except Exception as e:
            log(f"[tunnel] down: {repr(e)[:80]}, reconnect in 15s")
            time.sleep(15)

if __name__ == "__main__":
    main()
