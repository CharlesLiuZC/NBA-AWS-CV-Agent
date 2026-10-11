#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""train_referee_clean — referee 人工复核清洗重训(best_rf960 热启动退火).

数据 = 219 帧人工复核回灌(DEL1047 全剔/KEEP1338/FIX461/ADD297 -> 最终 2096 框,
train197/valid22 同帧不跨集); 与队友任务共用同一把 GPU 锁
(/root/autodl-tmp/nba/runs/gpu_training.lock, flock 互斥 + 宽松显存门 free>=12G),
排队等 det_v4_jabari_e40 完训让位后自动开跑.

流程: 获锁 -> 基线 best_rf960 在清洗 val 的成绩 -> 退火训练(e20/lr0=1e-4/cos_lr)
-> 微调后成绩 + 每类分解 -> summary json. 生产切换留给用户裁定,本任务只出候选权重.
"""
import fcntl
import json
import os
import subprocess
import time
from pathlib import Path

RC = Path('/root/autodl-tmp/referee_clean')
NBA_RUNS = Path('/root/autodl-tmp/nba/runs')
YAML = RC / 'dataset' / 'data.yaml'
BASE = RC / 'best_rf960.pt'
SUMMARY = RC / 'referee_clean_retrain_summary.json'
LOCK = NBA_RUNS / 'gpu_training.lock'
NEED_FREE_MIB = 12000
TOTAL_MIB = 24564
POLL = 30
TIMEOUT = 86400


def log(m):
    print('[%s] %s' % (time.strftime('%H:%M:%S'), m), flush=True)


def acquire_relaxed(label):
    fh = LOCK.open('a+')
    deadline = time.time() + TIMEOUT
    while time.time() < deadline:
        try:
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            break
        except BlockingIOError:
            log('GPU_WAIT %s: another guarded job holds GPU lock' % label)
            time.sleep(POLL)
    else:
        raise TimeoutError('gpu lock timeout')
    while time.time() < deadline:
        used = int(subprocess.run(
            ['nvidia-smi', '--query-gpu=memory.used', '--format=csv,noheader,nounits'],
            capture_output=True, text=True).stdout.strip())
        free = TOTAL_MIB - used
        if free >= NEED_FREE_MIB:
            fh.seek(0)
            fh.truncate()
            fh.write(json.dumps({'label': label, 'pid': os.getpid(),
                                 'time': time.time(), 'gate': 'relaxed>=12G'}))
            fh.flush()
            log('GPU_ACQUIRE %s (free=%dMiB)' % (label, free))
            return fh
        log('GPU_WAIT %s: free=%dMiB < %d' % (label, free, NEED_FREE_MIB))
        time.sleep(POLL)
    fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
    raise TimeoutError('gpu memory gate timeout')


def val_metrics(model_path):
    from ultralytics import YOLO
    r = YOLO(str(model_path)).val(data=str(YAML), imgsz=960, device=0, verbose=False)
    per_class = {}
    try:
        maps = r.box.maps
        names = r.names.values() if isinstance(r.names, dict) else r.names
        for v, n in zip(maps, names):
            per_class[str(n)] = round(float(v), 4)
    except Exception as e:
        per_class = {'error': str(e)[:120]}
    return {'map50': round(float(r.box.map50), 4),
            'map50_95': round(float(r.box.map), 4),
            'per_class_map50_95': per_class}


def main():
    for p in (YAML, BASE):
        if not p.exists():
            log('FATAL missing %s' % p)
            raise SystemExit(2)
    log('waiting gpu (relaxed gate: flock+free>=%dM)' % NEED_FREE_MIB)
    guard = acquire_relaxed('referee_clean_anneal')
    try:
        from ultralytics import YOLO
        t0 = time.time()
        base_m = val_metrics(BASE)
        log('BASELINE on clean valid: %s' % base_m)

        m = YOLO(str(BASE))
        m.train(data=str(YAML), epochs=20, imgsz=960, batch=8,
                lr0=1e-4, cos_lr=True, scale=0.2, fliplr=0.5, mosaic=0.0,
                project=str(RC / 'runs' / 'det'), name='referee_clean_anneal_e20',
                seed=42, exist_ok=False, val=True, device=0, verbose=True)

        best = RC / 'runs' / 'det' / 'referee_clean_anneal_e20' / 'weights' / 'best.pt'
        ft_m = val_metrics(best) if best.exists() else {'error': 'best.pt missing'}
        log('FINETUNED on clean valid: %s' % ft_m)

        cand = RC / 'best_rc960_candidate.pt'
        if best.exists():
            cand.write_bytes(best.read_bytes())
            log('candidate weight -> %s' % cand)

        delta = {}
        for k in ('map50', 'map50_95'):
            if k in base_m and k in ft_m:
                delta[k] = round(ft_m[k] - base_m[k], 4)
        summary = {
            'job': 'referee_clean_anneal_e20',
            'host': 'westb-24485-4090',
            'queued_behind': 'det_v4_jabari_e40',
            'recipe': 'best_rf960 hot-start, e20 lr0=1e-4 cos_lr imgsz960 batch8, mosaic off',
            'data': '219 frames human-reviewed backfill (KEEP1338/FIX461/ADD297, DEL1047 dropped)',
            'baseline_on_clean_valid': base_m,
            'finetuned_on_clean_valid': ft_m,
            'delta': delta,
            'train_minutes': round((time.time() - t0) / 60, 1),
            'production_note': 'candidate only; switch needs user approval (best_rf960 stays production)',
        }
        SUMMARY.write_text(json.dumps(summary, ensure_ascii=False, indent=1))
        log('DONE delta=%s summary=%s' % (delta, SUMMARY))
    except Exception as e:
        SUMMARY.write_text(json.dumps(
            {'job': 'referee_clean_anneal_e20', 'status': 'fail',
             'tail': str(e)[-400:]}, ensure_ascii=False, indent=1))
        log('FAIL %s' % e)
        raise
    finally:
        guard.close()


if __name__ == '__main__':
    main()
