# -*- coding: utf-8 -*-
"""AutoDL: base64 订阅 -> mihomo 配置; 下载解码在服务器执行。"""
import base64, re, sys, urllib.parse

SUB = "https://c7a91e3b-84d2-4c6f-9b71-2e8d4a6f3c11.com/sabusuku?token={Clash订阅token已抹除-见tools/clash_env.local}"
OUT = "/root/autodl-tmp/nba_dl/config.yaml"

def main():
    import requests
    raw = requests.get(SUB, timeout=30).text.strip()
    dec = base64.b64decode(raw + "=" * (-len(raw) % 4)).decode("utf-8", "replace")
    nodes = []
    for line in dec.splitlines():
        line = line.strip()
        if line.startswith("trojan://"):
            u = urllib.parse.urlparse(line)
            pw = u.username or ""
            q = urllib.parse.parse_qs(u.query or "")
            sni = (q.get("peer") or q.get("sni") or [u.hostname])[0]
            name = urllib.parse.unquote(u.fragment or f"trojan-{len(nodes)}")
            nodes.append({"name": name, "type": "trojan", "server": u.hostname,
                          "port": u.port or 443, "password": pw, "sni": str(sni),
                          "skip-cert-verify": True, "udp": True})
        elif line.startswith("ss://"):
            u = urllib.parse.urlparse(line)
            nodes.append({"name": urllib.parse.unquote(u.fragment or f"ss-{len(nodes)}"),
                          "type": "ss", "server": u.hostname, "port": u.port or 443,
                          "cipher": "aes-256-gcm", "password": "", "udp": True})
    if not nodes:
        print("no nodes parsed; sample:", dec[:120]); sys.exit(1)
    names = [n["name"] for n in nodes]
    yaml = ["mixed-port: 7890", "allow-lan: false", "mode: rule", "log-level: warning",
            "dns:", "  enable: true", "  nameserver: [223.5.5.5, 119.29.29.29]", "proxies:"]
    for n in nodes:
        yaml.append(f"  - name: \"{n['name']}\"")
        yaml.append(f"    type: {n['type']}")
        yaml.append(f"    server: {n['server']}")
        yaml.append(f"    port: {n['port']}")
        if n["type"] == "trojan":
            yaml.append(f"    password: \"{n['password']}\"")
            yaml.append(f"    sni: {n['sni']}")
            yaml.append("    skip-cert-verify: true")
        yaml.append("    udp: true")
    yaml += ["proxy-groups:", "  - name: AUTO", "    type: url-test",
             "    proxies:", *[f"      - \"{x}\"" for x in names],
             "    url: http://www.gstatic.com/generate_204", "    interval: 300",
             "rules:",
             "  - DOMAIN-SUFFIX,bilibili.com,DIRECT",
             "  - DOMAIN-SUFFIX,bilibili.tv,DIRECT",
             "  - DOMAIN-SUFFIX,hdslb.com,DIRECT",
             "  - DOMAIN-SUFFIX,aliyuncs.com,DIRECT",
             "  - DOMAIN-SUFFIX,github.com,AUTO",
             "  - DOMAIN-KEYWORD,youtube,AUTO",
             "  - DOMAIN-SUFFIX,googlevideo.com,AUTO",
             "  - GEOIP,CN,DIRECT",
             "  - MATCH,AUTO"]
    open(OUT, "w").write("\n".join(yaml))
    print(f"config written: {len(nodes)} nodes -> {OUT}")

if __name__ == "__main__":
    main()
