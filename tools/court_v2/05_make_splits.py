# -*- coding: utf-8 -*-
"""05 · 数据集组装：A(公开预训练)/B(自有微调)/GOLD-200(独立验收)。

  python 05_make_splits.py
产物（court_v2/datasets/）：
  A/{images,labels}   = sportcenter + deepsportradar（按序列 9:1 train/val）
  B/{images,labels}   = gold×3 过采样 + pseudo×1 + sportcenter 10% 留存
  GOLD/images + gold.json = 人工帧抽 200（seed 固定，永不入训练）
  data_A.yaml / data_B.yaml（kpt_shape+flip_idx 已注入）
"""
import json
import random
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from kpt_spec import FLIP_IDX, N_KPT

DS = HERE / "datasets"


def _seq_of(name):
    """帧名→序列键（sportcenter/deepsportradar 多为目录序，ours 用 batch 前缀）。"""
    parts = Path(name).parts
    return "/".join(parts[:-1]) or Path(name).stem


def collect(src_dir, exts=(".txt",)):
    labs = sorted(p for p in (src_dir / "labels").rglob("*.txt"))
    items = []
    for lp in labs:
        base = (src_dir / "images" / lp.relative_to(src_dir / "labels")).with_suffix("")
        img = None
        for e in (".jpg", ".JPG", ".png", ".PNG", ".jpeg", ".JPEG"):
            c = base.with_suffix(base.suffix + e) if base.suffix else base.with_suffix(e)
            if c.exists():
                img = c
                break
        if img is not None:
            items.append((img, lp, _seq_of(lp.relative_to(src_dir / "labels"))))
    return items


def link_pair(img, lp, out_root, subset, name):
    for src, sub in ((img, "images"), (lp, "labels")):
        dst = out_root / subset / sub / name.with_suffix(src.suffix if sub == "images" else ".txt")
        dst.parent.mkdir(parents=True, exist_ok=True)
        if not dst.exists():
            try:
                dst.symlink_to(src.resolve())
            except OSError:
                shutil.copy(src, dst)


def split_by_seq(items, val_ratio=0.1, seed=42):
    seqs = sorted({s for _, _, s in items})
    rng = random.Random(seed)
    rng.shuffle(seqs)
    n_val = max(1, int(len(seqs) * val_ratio))
    val_seqs = set(seqs[:n_val])
    train = [it for it in items if it[2] not in val_seqs]
    val = [it for it in items if it[2] in val_seqs]
    return train, val


def write_yaml(path, root, subsets):
    body = [f"path: {root}", f"train: {subsets[0]}", f"val: {subsets[1]}",
            f"kpt_shape: [{N_KPT}, 3]",
            f"flip_idx: {FLIP_IDX}", "names:", "  0: court"]
    path.write_text("\n".join(body) + "\n", encoding="utf-8")


def main():
    manifest = json.load(open(DS / "ours" / "manifest.json", encoding="utf-8"))
    gold = [k for k, v in manifest.items() if v["tag"].startswith("gold")]
    existing = DS / "GOLD" / "gold.json"
    if existing.exists():
        # 飞轮轮次间评测集必须固定：沿用上一轮 gold.json 的键
        gold_eval = [k for k in json.load(open(existing, encoding="utf-8"))
                     if k in set(gold)]
        rng = random.Random(2026)
        fresh = [k for k in gold if k not in set(gold_eval)]
        rng.shuffle(fresh)
        n_eval = 200 if len(gold) >= 267 else max(10, len(gold) * 3 // 10)
        gold_eval += fresh[:max(0, n_eval - len(gold_eval))]
    else:
        rng = random.Random(2026)
        rng.shuffle(gold)
        n_eval = 200 if len(gold) >= 267 else max(10, len(gold) * 3 // 10)
        gold_eval = gold[:n_eval]
    gold_train = [k for k in gold if k not in set(gold_eval)]
    gset = set(gold_eval)

    # ---- GOLD（独立验收集，含四角真值） ----
    (DS / "GOLD").mkdir(parents=True, exist_ok=True)
    gold_json = {k: manifest[k]["quad"] for k in gold_eval}
    json.dump(gold_json, open(DS / "GOLD" / "gold.json", "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    for k in gold_eval:
        src = DS / "ours" / "images" / k
        if src.exists():
            dst = DS / "GOLD" / "images" / k
            dst.parent.mkdir(parents=True, exist_ok=True)
            if not dst.exists():
                try:
                    dst.symlink_to(src.resolve())
                except OSError:
                    shutil.copy(src, dst)
    print(f"GOLD-200: {len(gold_json)}（人工帧池 {len(gold)}，train 用 {len(gold_train)}）")

    # ---- A：公开数据 ----
    items = []
    for src in ("sportcenter", "deepsportradar"):
        d = DS / src
        if d.exists():
            its = collect(d)
            print(f"{src}: {len(its)} 帧")
            items += its
    if items:
        tr, va = split_by_seq(items)
        for img, lp, _ in tr:
            link_pair(img, lp, DS / "A", "train", Path(lp.name).with_suffix(""))
        for img, lp, _ in va:
            link_pair(img, lp, DS / "A", "val", Path(lp.name).with_suffix(""))
        write_yaml(DS / "data_A.yaml", str(DS / "A"), ["train", "val"])
        print(f"A: train {len(tr)} / val {len(va)} → data_A.yaml")

    # ---- B：自有（gold_train×3 + pseudo×1（10% 进 val）+ 公开留存防遗忘） ----
    stem_map = {Path(k).stem: k for k in manifest}
    ours = collect(DS / "ours")
    tr_b, va_b = [], []
    n_pseudo = 0
    for img, lp, seq in ours:
        stem = Path(lp.name).stem
        key = stem_map.get(stem)
        tag = manifest.get(key, {}).get("tag", "")
        if key in gset:
            continue  # 评测帧绝不入训练
        if tag.startswith("gold"):
            tr_b.append((img, lp, seq))
        else:
            n_pseudo += 1
            (va_b if n_pseudo % 10 == 0 else tr_b).append((img, lp, seq))
    for img, lp, _ in tr_b:
        name = Path(lp.name).stem
        tag = manifest.get(stem_map.get(name, ""), {}).get("tag", "")
        rep = 3 if tag.startswith("gold") else 1
        for r in range(rep):
            link_pair(img, lp, DS / "B", "train",
                      Path(name if r == 0 else f"{name}~{r}"))
    for img, lp, _ in va_b:
        link_pair(img, lp, DS / "B", "val", Path(Path(lp.name).stem))
    if items:  # 公开留存（val 序列抽一小撮混入 train）
        _, va_pub = split_by_seq(items)
        keep = va_pub[: max(50, len(tr_b) // 5)]
        for img, lp, _ in keep:
            link_pair(img, lp, DS / "B", "train", Path(f"pub_{Path(lp.name).stem}"))
    write_yaml(DS / "data_B.yaml", str(DS / "B"), ["train", "val"])
    print(f"B: train {sum(1 for _ in (DS / 'B' / 'train' / 'labels').glob('*.txt'))} "
          f"/ val {sum(1 for _ in (DS / 'B' / 'val' / 'labels').glob('*.txt'))} → data_B.yaml")


if __name__ == "__main__":
    main()
