# -*- coding: utf-8 -*-
"""01 · SportCenter 下载（EPFL CVLab，Google Drive 三包）。

用法（AutoDL，先开学术加速 source /etc/network_turbo）:
  python 01_dl_sportcenter.py discover   # 抓 EPFL 页面提取 Drive 链接
  python 01_dl_sportcenter.py download   # gdown 下载 + 解压（--links 可手动给）
  python 01_dl_sportcenter.py status     # 盘点文件结构供 02 probe
兜底：Google Drive 慢 → 本地下载后 ossutil 上传 OSS，AutoDL 再拉（见 README）。
"""
import os
import re
import subprocess
import sys
import zipfile
from pathlib import Path

EPFL_PAGE = "https://www.epfl.ch/labs/cvlab/data/sportcenter-dataset/"
DATA = Path(os.environ.get("COURT_V2_DATA",
                           str(Path(__file__).resolve().parents[2] / "court_v2_data")))
DEST = DATA / "sportcenter"


def discover():
    import requests
    r = requests.get(EPFL_PAGE, timeout=30)
    r.raise_for_status()
    links = sorted(set(re.findall(
        r'https://drive\.google\.com/(?:file/d/|open\?id=|uc\?id=)([\w-]{20,})', r.text)))
    links += sorted(set(re.findall(r'id=([\w-]{25,})', r.text)))
    links = sorted(set(links))
    print(f"发现 {len(links)} 个 Drive 文件 ID：")
    for i in links:
        print(" ", f"https://drive.google.com/uc?id={i}")
    if links:
        DEST.mkdir(parents=True, exist_ok=True)
        (DEST / "drive_links.txt").write_text(
            "\n".join(f"https://drive.google.com/uc?id={i}" for i in links),
            encoding="utf-8")
        print("已写入", DEST / "drive_links.txt")


def download(links_file=None):
    import gdown  # pip install gdown
    DEST.mkdir(parents=True, exist_ok=True)
    lf = Path(links_file) if links_file else DEST / "drive_links.txt"
    if not lf.exists():
        raise SystemExit("先跑 discover，或 --links 手动给链接文件")
    for url in lf.read_text(encoding="utf-8").split():
        out = DEST / "zips"
        out.mkdir(exist_ok=True)
        gdown.download(url, str(out / f"pkg_{abs(hash(url)) % 9999:04d}"), resume=True)
    for z in (DEST / "zips").glob("*"):
        if zipfile.is_zipfile(z):
            print("解压", z.name)
            with zipfile.ZipFile(z) as f:
                f.extractall(DEST / z.stem)
    status()


def status():
    if not DEST.exists():
        print("无", DEST)
        return
    exts = {}
    for p in DEST.rglob("*"):
        if p.is_file():
            exts[p.suffix.lower()] = exts.get(p.suffix.lower(), 0) + 1
    print("文件类型统计:", dict(sorted(exts.items(), key=lambda x: -x[1])[:12]))
    for pat in ("*.json", "*.npz", "*.mat", "*.txt", "*.csv", "*.yaml"):
        fs = list(DEST.rglob(pat))[:3]
        for f in fs:
            print(" 样例:", f.relative_to(DEST))
    n_img = sum(1 for _ in DEST.rglob("*.jpg")) + sum(1 for _ in DEST.rglob("*.png"))
    print("图像数:", n_img)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    if cmd == "download" and len(sys.argv) > 3 and sys.argv[2] == "--links":
        download(sys.argv[3])
    else:
        {"discover": discover, "download": download, "status": status}[cmd]()
