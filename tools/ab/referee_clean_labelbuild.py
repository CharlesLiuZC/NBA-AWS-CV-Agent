# -*- coding: utf-8 -*-
"""referee_clean 标签重建器(2026-10-10)。

数据源: artifacts/gold/agent_annot_1008/referee_219_review_part{A,B,C}.json
  结构 = {"frames": {帧名: [{action: DEL|KEEP|FIX|ADD, label: player|referee,
                             bbox: [x1,y1,x2,y2] 像素, reason: str}]}}
  最终框规则(与 10-09 子代理组装口径一致): KEEP 保留 / FIX 用复核 bbox 替换 /
  ADD 新增 / DEL 剔除。所有复核条目均自带 bbox,不依赖已丢失的伪标签源。

图片: artifacts/audits/referee_clean/dataset/{train,valid}/images(沿用磁盘既有
  197/22 切分,同帧不跨集);按每张图真实尺寸归一化为 YOLO txt。

产物: dataset/{train,valid}/labels/*.txt + rebuild_manifest.json
"""
import glob
import hashlib
import json
import os

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BASE = os.path.join(ROOT, 'artifacts', 'audits', 'referee_clean')
DATASET = os.path.join(BASE, 'dataset')
REVIEWS = sorted(glob.glob(os.path.join(
    ROOT, 'artifacts', 'gold', 'agent_annot_1008', 'referee_219_review_part*.json')))


def main():
    frames = {}
    src_md5 = {}
    for p in REVIEWS:
        d = json.load(open(p, encoding='utf-8'))
        frames.update(d['frames'])
        src_md5[os.path.basename(p)] = hashlib.md5(open(p, 'rb').read()).hexdigest()
    print('reviewed frames:', len(frames))

    # 收集磁盘切分
    split_of = {}
    for split in ('train', 'valid'):
        img_dir = os.path.join(DATASET, split, 'images')
        for fn in os.listdir(img_dir):
            split_of[fn] = split
    print('dataset images:', len(split_of),
          {s: sum(1 for v in split_of.values() if v == s) for s in ('train', 'valid')})

    missing = [fn for fn in split_of if fn not in frames]
    extra = [fn for fn in frames if fn not in split_of]
    assert not missing, 'dataset frames not reviewed: %s' % missing[:5]
    assert not extra, 'reviewed frames not in dataset: %s' % extra[:5]

    stats = {'train': {'player': 0, 'referee': 0, 'frames': 0, 'dropped': 0},
             'valid': {'player': 0, 'referee': 0, 'frames': 0, 'dropped': 0}}
    for fn, split in sorted(split_of.items()):
        img = Image.open(os.path.join(DATASET, split, 'images', fn))
        W, H = img.size
        lines = []
        for e in frames[fn]:
            if e['action'] == 'DEL':
                continue
            x1, y1, x2, y2 = e['bbox']
            x1, x2 = max(0.0, min(x1, x2)), min(float(W), max(x1, x2))
            y1, y2 = max(0.0, min(y1, y2)), min(float(H), max(y1, y2))
            w, h = x2 - x1, y2 - y1
            if w < 2 or h < 2:  # 退化框剔除(留痕)
                stats[split]['dropped'] += 1
                continue
            cls = '0' if e['label'] == 'player' else '1'  # 与 best_rf960.names 对齐(已实证)
            xc, yc = (x1 + x2) / 2 / W, (y1 + y2) / 2 / H
            # pose 格式: 17 个关键点全部 v=0(未标注) -> ultralytics 关键点损失为零,
            # 退火只训框, best_rf960 的 pose 头不经受直接梯度
            kpts = ' '.join(['0.000000 0.000000 0'] * 17)
            lines.append('%s %.6f %.6f %.6f %.6f %s' % (cls, xc, yc, w / W, h / H, kpts))
            stats[split][e['label']] += 1
        lab_dir = os.path.join(DATASET, split, 'labels')
        os.makedirs(lab_dir, exist_ok=True)
        with open(os.path.join(lab_dir, os.path.splitext(fn)[0] + '.txt'), 'w') as f:
            f.write('\n'.join(lines) + ('\n' if lines else ''))
        stats[split]['frames'] += 1

    manifest = {
        'built_at': '2026-10-10',
        'rule': 'final boxes = KEEP + FIX + ADD (DEL dropped); bbox px xyxy -> YOLO norm by true img size',
        'class_ids_note': '0=player,1=referee 占位;发车前必须与 best_rf960.pt 的 names 对齐,不一致则翻转',
        'sources': src_md5,
        'stats': stats,
        'total_final_boxes': {s: stats[s]['player'] + stats[s]['referee'] for s in stats},
    }
    with open(os.path.join(BASE, 'rebuild_manifest.json'), 'w', encoding='utf-8') as f:
        json.dump(manifest, f, ensure_ascii=False, indent=1)
    print(json.dumps(manifest, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
