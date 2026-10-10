# -*- coding: utf-8 -*-
"""BlenderMCP socket client helper — 发送一条 JSON 命令并打印响应。
用法: python bmc.py scene              # get_scene_info
      python bmc.py code <pyfile>      # execute_code from file
      python bmc.py shot <pngpath> [maxsize]
      python bmc.py raw '<json>'       # 原始命令
"""
import json, socket, sys

HOST, PORT = "127.0.0.1", 9876

def send(cmd, timeout=300):
    s = socket.create_connection((HOST, PORT), timeout=5)
    s.settimeout(timeout)
    s.sendall(json.dumps(cmd).encode("utf-8"))
    buf = b""
    while True:
        data = s.recv(65536)
        if not data:
            break
        buf += data
        try:
            resp = json.loads(buf.decode("utf-8"))
            s.close()
            return resp
        except json.JSONDecodeError:
            continue
    s.close()
    return {"status": "error", "message": "no valid JSON response", "raw": buf[:500].decode("utf-8", "replace")}

def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "scene"
    if mode == "scene":
        cmd = {"type": "get_scene_info", "params": {}}
    elif mode == "code":
        with open(sys.argv[2], "r", encoding="utf-8") as f:
            code = f.read()
        cmd = {"type": "execute_code", "params": {"code": code}}
    elif mode == "shot":
        path = sys.argv[2]
        max_size = int(sys.argv[3]) if len(sys.argv) > 3 else 1200
        cmd = {"type": "get_viewport_screenshot", "params": {"filepath": path, "max_size": max_size, "format": "png"}}
    elif mode == "raw":
        cmd = json.loads(sys.argv[2])
    else:
        print("unknown mode"); sys.exit(1)
    print(json.dumps(send(cmd), ensure_ascii=False, indent=1))

if __name__ == "__main__":
    main()
