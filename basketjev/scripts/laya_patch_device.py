# -*- coding: utf-8 -*-
"""LAYA 0.4.0 device-alignment patch (idempotent).

Bug: laya/train.py calibration path calls _forward with device='cpu'
while model weights live on cuda:0 -> RuntimeError at tok_embeddings.
Fix: force _forward to always use the model's own device.
"""
import sys

PATH = "/root/miniconda3/envs/laya/lib/python3.10/site-packages/laya/train.py"
ANCHOR = "def _forward(model, batch, device, amp: bool, detach_encoder: bool):"
INJECT = ANCHOR + "\n    device = next(model.parameters()).device  # PATCH-DEVICE-ALIGN-20261009"

src = open(PATH, encoding="utf-8").read()
if "PATCH-DEVICE-ALIGN" in src:
    print("ALREADY_PATCHED")
    sys.exit(0)
if ANCHOR not in src:
    print("ANCHOR_NOT_FOUND")  # laya version drift -> caller must NOT proceed silently
    sys.exit(2)
open(PATH, "w", encoding="utf-8").write(src.replace(ANCHOR, INJECT, 1))
print("PATCHED")
