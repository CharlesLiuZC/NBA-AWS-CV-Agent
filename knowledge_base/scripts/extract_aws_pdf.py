# -*- coding: utf-8 -*-
"""AWS docs PDF → aws_kb/raw/{nova-sonic,agentcore-pdf}/*.json
用法: anaconda python extract_aws_pdf.py
"""
import json
import re
from pathlib import Path

from pypdf import PdfReader

HERE = Path(__file__).resolve().parent
AWS_KB = HERE.parent / "aws_kb"
PDF = AWS_KB / "pdf"
RAW = AWS_KB / "raw"

SONIC_KW = re.compile(r"sonic|speech|voice|bidirectional|barge", re.I)


def page_url(space: str, i: int) -> str:
    if space == "nova-sonic":
        return "https://docs.aws.amazon.com/nova/latest/userguide/nova-ug.pdf#page=%d" % (i + 1)
    return "https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/bedrock-agentcore-dg.pdf#page=%d" % (i + 1)


def extract(pdf: Path, space: str, only: bool, skip_head: int = 0):
    out_dir = RAW / space
    out_dir.mkdir(parents=True, exist_ok=True)
    reader = PdfReader(str(pdf))
    n = len(reader.pages)
    print(f"{pdf.name}: {n} pages")
    saved = 0
    for i in range(skip_head, n):
        try:
            text = (reader.pages[i].extract_text() or "").strip()
        except Exception:
            continue
        text = re.sub(r"[ \t]+", " ", text)
        if len(text) < 400:
            continue
        if only and not SONIC_KW.search(text[:1500]):
            continue
        slug = re.sub(r"[^a-zA-Z0-9]+", "_", f"{space}_p{i:04d}")
        out_dir.joinpath(f"{slug}.json").write_text(json.dumps(
            {"url": page_url(space, i), "title": f"{space} PDF p{i + 1}",
             "space": space, "text": text}, ensure_ascii=False), encoding="utf-8")
        saved += 1
    print(f"  saved {saved} pages -> raw/{space}/")


if __name__ == "__main__":
    extract(PDF / "nova-ug.pdf", "nova-sonic", only=True, skip_head=2)
    extract(PDF / "agentcore-dg.pdf", "agentcore-pdf", only=False, skip_head=2)
    print("DONE")
