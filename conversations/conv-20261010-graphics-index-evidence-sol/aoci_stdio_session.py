from __future__ import annotations

import json
import pathlib
import subprocess
import sys
import threading


ROOT = pathlib.Path(r"C:\Users\Charles\.codex\worktrees\broadcast-graphics-release-61\NBA AWS")
OWN = pathlib.Path(r"D:\Desktop\NBA AWS\conversations\conv-20261010-graphics-index-evidence-sol")
EXE = pathlib.Path(r"D:\tools\aoci\aoci.exe")
STDERR_LOG = OWN / "aoci_c_stdio_stderr.log"
SCHEMA_OUT = OWN / "aoci_c_tools_list.json"


sys.stdout.reconfigure(encoding="utf-8", errors="strict")
sys.stdin.reconfigure(encoding="utf-8", errors="strict")


proc = subprocess.Popen(
    [str(EXE), "mcp", "--repo", str(ROOT)],
    stdin=subprocess.PIPE,
    stdout=subprocess.PIPE,
    stderr=subprocess.PIPE,
    bufsize=0,
)
assert proc.stdin is not None
assert proc.stdout is not None
assert proc.stderr is not None


def drain_stderr() -> None:
    with STDERR_LOG.open("ab") as fh:
        while True:
            chunk = proc.stderr.read(8192)
            if not chunk:
                return
            fh.write(chunk)
            fh.flush()


threading.Thread(target=drain_stderr, daemon=True).start()


def send(payload: dict) -> None:
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8") + b"\n"
    proc.stdin.write(raw)
    proc.stdin.flush()


def recv() -> dict:
    first = proc.stdout.readline()
    if not first:
        raise RuntimeError(f"AOCI MCP exited with code {proc.poll()}")
    # Current server uses JSON-lines. Keep Content-Length support so this
    # diagnostic client remains transport-correct if the server changes.
    if first.lower().startswith(b"content-length:"):
        length = int(first.split(b":", 1)[1].strip())
        while True:
            line = proc.stdout.readline()
            if line in (b"\r\n", b"\n", b""):
                break
        raw = proc.stdout.read(length)
    else:
        raw = first
    return json.loads(raw.decode("utf-8"))


next_id = 1


def request(method: str, params: dict) -> dict:
    global next_id
    req_id = next_id
    next_id += 1
    send({"jsonrpc": "2.0", "id": req_id, "method": method, "params": params})
    while True:
        msg = recv()
        if msg.get("id") == req_id:
            return msg


init = request(
    "initialize",
    {
        "protocolVersion": "2025-06-18",
        "capabilities": {},
        "clientInfo": {"name": "graphics-index-evidence-sol", "version": "1"},
    },
)
send({"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}})
tool_list = request("tools/list", {})
SCHEMA_OUT.write_text(json.dumps(tool_list, ensure_ascii=False, indent=2), encoding="utf-8")
server_info = init.get("result", {}).get("serverInfo", {})
protocol = init.get("result", {}).get("protocolVersion")
print(json.dumps({"ready": True, "root": str(ROOT), "protocol": protocol, "serverInfo": server_info, "toolsFile": str(SCHEMA_OUT)}, ensure_ascii=False), flush=True)


for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    command = json.loads(line)
    if command.get("quit"):
        break
    tool = command["tool"]
    arguments = command.get("arguments", {})
    response = request("tools/call", {"name": tool, "arguments": arguments})
    save_name = command.get("save") or f"aoci_c_call_{next_id - 1}.json"
    save_path = OWN / pathlib.Path(save_name).name
    save_path.write_text(json.dumps(response, ensure_ascii=False, indent=2), encoding="utf-8")
    result = response.get("result", {})
    content = result.get("content", []) if isinstance(result, dict) else []
    texts = [item.get("text", "") for item in content if item.get("type") == "text"]
    meta = {
        "tool": tool,
        "saved": str(save_path),
        "isError": bool(result.get("isError", False)) if isinstance(result, dict) else True,
        "contentTypes": [item.get("type") for item in content],
        "textBytes": sum(len(value.encode("utf-8")) for value in texts),
    }
    print("RESULT " + json.dumps(meta, ensure_ascii=False), flush=True)
    if command.get("emit_text"):
        for value in texts:
            print("<<<MCP_TEXT_BEGIN>>>", flush=True)
            print(value, flush=True)
            print("<<<MCP_TEXT_END>>>", flush=True)


try:
    proc.stdin.close()
except Exception:
    pass
proc.terminate()
proc.wait(timeout=5)
