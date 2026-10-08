"""Training commons: run manifest, optimizer, scheduler, checkpointing.

Every run writes runs/<run_id>/manifest.json binding git sha / dataset hash /
config hash / seed / env — the training-side provenance required by the
H800 训练规范 §44 and the project's Golden Contract discipline.
"""

from __future__ import annotations

import datetime as _dt
import hashlib
import json
import os
import platform
import random
import subprocess
from pathlib import Path
from typing import Optional

import numpy as np
import torch


def sha256_file(p: Path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        while True:
            b = f.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def sha256_config(cfg: dict) -> str:
    return hashlib.sha256(json.dumps(cfg, sort_keys=True).encode()).hexdigest()[:16]


def git_sha(repo: Path) -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "HEAD"],
                                       cwd=repo, stderr=subprocess.DEVNULL
                                       ).decode().strip()
    except Exception:
        return "unknown"


def set_seed(seed: int):
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)


def new_run_id(tag: str) -> str:
    now = _dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    return f"basketjev-{tag}-{now}"


def write_manifest(run_dir: Path, run_id: str, cfg: dict, repo: Path,
                   dataset_dir: Path, seed: int, extra: Optional[dict] = None):
    env = {
        "run_id": run_id,
        "git_sha": git_sha(repo),
        "config": cfg,
        "config_hash": sha256_config(cfg),
        "seed": seed,
        "python": platform.python_version(),
        "pytorch": torch.__version__,
        "cuda": torch.version.cuda,
        "gpu": torch.cuda.get_device_name(0) if torch.cuda.is_available() else None,
        "driver": _driver_version(),
        "hostname": platform.node(),
        "start_time": _dt.datetime.now().isoformat(timespec="seconds"),
        "dataset_dir": str(dataset_dir),
    }
    if extra:
        env.update(extra)
    (Path(run_dir) / "manifest.json").write_text(json.dumps(env, indent=1))
    return env


def _driver_version() -> Optional[str]:
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=driver_version", "--format=csv,noheader"],
            stderr=subprocess.DEVNULL).decode().strip()
        return out.splitlines()[0] if out else None
    except Exception:
        return None


def build_optimizer(model, cfg):
    return torch.optim.AdamW(model.parameters(),
                             lr=cfg["optimizer"]["lr"],
                             weight_decay=cfg["optimizer"]["weight_decay"],
                             betas=tuple(cfg["optimizer"].get("betas", (0.9, 0.95))))


def build_scheduler(opt, cfg, total_steps: int):
    warmup = int(cfg["scheduler"].get("warmup_ratio", 0.05) * total_steps)

    def fn(step: int) -> float:
        if step < warmup:
            return step / max(1, warmup)
        p = (step - warmup) / max(1, total_steps - warmup)
        return 0.5 * (1 + np.cos(np.pi * min(1.0, p)))

    return torch.optim.lr_scheduler.LambdaLR(opt, fn)


def save_checkpoint(model, opt, step: int, path: Path, cfg=None):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    torch.save({
        "model": model.state_dict(),
        "optimizer": opt.state_dict(),
        "step": step,
        "cfg": cfg,
    }, path)


def load_checkpoint(path: Path, model, opt=None, map_location="cpu"):
    ck = torch.load(path, map_location=map_location, weights_only=False)
    model.load_state_dict(ck["model"])
    if opt is not None and "optimizer" in ck:
        opt.load_state_dict(ck["optimizer"])
    return ck.get("step", 0)


def model_from_ckpt(path: Path, device: str = "cpu"):
    """Build a BasketJEV with the ablation/V3 flags saved in its checkpoint,
    then load weights strictly (courtesy of the flags round-tripping)."""
    from basketjev.model import BasketJEV, BasketJEVConfig
    ck = torch.load(path, map_location=device, weights_only=False)
    d = ck.get("cfg") or {}
    cfg = BasketJEVConfig(
        court_edges=bool(d.get("court_edges")),
        no_visibility=bool(d.get("no_visibility")),
        no_graph=bool(d.get("no_graph")))
    m = BasketJEV(cfg).to(device)
    m.load_state_dict(ck["model"])
    return m, ck.get("step", 0)


class RunLogger:
    def __init__(self, run_dir: Path):
        self.path = Path(run_dir) / "train_log.jsonl"
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def log(self, step: int, **kv):
        kv["step"] = step
        kv["ts"] = _dt.datetime.now().isoformat(timespec="seconds")
        with open(self.path, "a") as f:
            f.write(json.dumps(kv) + "\n")


def gpu_stats() -> dict:
    if not torch.cuda.is_available():
        return {}
    return {
        "mem_gb": round(torch.cuda.max_memory_allocated() / 2**30, 2),
        "util": None,  # sampled externally via nvidia-smi dmon
    }


def disk_guard(path: str = "/root/autodl-tmp", min_free_gb: float = 50.0):
    import shutil
    total, used, free = shutil.disk_usage(path)
    free_gb = free / 2**30
    if free_gb < min_free_gb:
        raise RuntimeError(f"Only {free_gb:.1f} GB free on {path}; aborting.")
    return free_gb
