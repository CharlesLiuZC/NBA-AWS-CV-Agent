# -*- coding: utf-8 -*-
"""pre-commit 密钥守卫：扫描 staged 新增行，命中高风险密钥模式即拒绝提交。
跳过：设环境变量 SKIP_SECRET_SCAN=1。2026-10-04 密钥修复配套（详见 docs/audit/）。"""
import os, re, subprocess, sys

PATTERNS = [
    (r"LTAI[0-9A-Za-z]{10,}", "阿里云 AccessKey ID"),
    (r"AKIA[0-9A-Z]{16}", "AWS AccessKey ID"),
    (r"\bgh[pousr]_[A-Za-z0-9]{20,}", "GitHub token"),
    (r"\bsk-[A-Za-z0-9]{16,}", "sk- API key"),
    (r"SESSDATA=[A-Za-z0-9]{10,}", "B站 cookie"),
    (r"(PWD|PASSWORD|PASSWD)\s*=\s*[\"'][^\"']{8,}[\"']", "疑似硬编码密码（请改 tools/*_env.local 读取）"),
]

def main():
    if os.environ.get("SKIP_SECRET_SCAN") == "1":
        return 0
    diff = subprocess.run(
        ["git", "diff", "--cached", "-U0", "--", ".", ":(exclude)conversations/*"],
        capture_output=True, text=True, encoding="utf-8", errors="replace").stdout
    hits = []
    for line in diff.splitlines():
        if not line.startswith("+") or line.startswith("+++"):
            continue
        for pat, label in PATTERNS:
            m = re.search(pat, line)
            if m:
                hits.append(f"  [{label}] {m.group(0)[:24]}... <- {line[1:100].strip()}")
    if hits:
        print("✗ pre-commit 密钥扫描命中，禁止提交（确认误报可 SKIP_SECRET_SCAN=1 git commit ...）：")
        print("\n".join(sorted(set(hits))[:20]))
        return 1
    return 0

if __name__ == "__main__":
    sys.exit(main())
