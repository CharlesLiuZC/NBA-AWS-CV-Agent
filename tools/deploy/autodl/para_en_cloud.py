# -*- coding: utf-8 -*-
"""英文副语言抽取(云端): en_archive mp4 × en_asr 分段 → SenseVoice情绪+F0/能量/语速/停顿
输出 /root/autodl-tmp/datasets/pairs/en_para/<id>_para.jsonl (v5 混合数据原料)
"""
import json
import os
import pathlib
import subprocess
import time

BASE = pathlib.Path('/root/autodl-tmp')
VID = BASE / 'data' / 'en_archive'
ASR = BASE / 'datasets' / 'pairs' / 'en_asr'
OUT = BASE / 'datasets' / 'pairs' / 'en_para'
ST = BASE / 'logs' / 'para_en_status.json'
OUT.mkdir(parents=True, exist_ok=True)

def beat(**kw):
    ST.write_text(json.dumps({'track': 'para_en', 'ts': time.time(), **kw}, ensure_ascii=False))

import librosa
import numpy as np
from funasr import AutoModel

m = AutoModel(model='iic/SenseVoiceSmall', device='cuda:0', disable_pbar=True)
beat(stage='model_ready')

items = [(p, ASR / (p.stem + '.jsonl')) for p in sorted(VID.glob('*.mp4'))
         if (ASR / (p.stem + '.jsonl')).exists()]
beat(stage='start', total=len(items))
for mp4, seg_f in items:
    wav = mp4.with_suffix('.16k.wav')
    if not wav.exists():
        subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', str(mp4),
                        '-vn', '-ac', '1', '-ar', '16000', str(wav)], check=True)
    y, sr = librosa.load(str(wav), sr=16000, mono=True)
    segs = [json.loads(l) for l in seg_f.open(encoding='utf-8')]
    out = OUT / (mp4.stem + '_para.jsonl')
    prev_end = None
    with out.open('w', encoding='utf-8') as w:
        for s in segs:
            a, b = int(s['start'] * sr), int(min(s['end'], len(y) / sr) * sr)
            if b <= a:
                continue
            chunk = y[a:b]
            try:
                r = m.generate(input=chunk.astype(np.float32), cache={}, use_itn=False)
                raw = r[0]['text'] if r and r[0] else ''
            except Exception:
                raw = ''
            emo = ''
            for tag in ['HAPPY', 'SAD', 'ANGRY', 'EXCITED', 'NEUTRAL']:
                if f'<|{tag}|>' in raw:
                    emo = tag.lower()
                    break
            try:
                f0 = librosa.yin(chunk, fmin=60, fmax=400, sr=sr, frame_length=1024)
                fv = f0[np.isfinite(f0)]
                f0m, f0s = float(np.mean(fv)), float(np.std(fv))
            except Exception:
                f0m = f0s = 0.0
            dur = s['end'] - s['start']
            w.write(json.dumps({
                'start': s['start'], 'end': s['end'], 'text': s['text'],
                'emotion': emo, 'rate_wps': round(len(s['text'].split()) / dur, 2) if dur > 0 else 0,
                'pause_before': round(max(0.0, s['start'] - prev_end) if prev_end else 0.0, 2),
                'f0_mean': round(f0m, 1), 'f0_std': round(f0s, 1),
                'energy_rms': round(float(np.mean(librosa.feature.rms(y=chunk))), 4),
            }, ensure_ascii=False) + '\n')
            prev_end = s['end']
    wav.unlink(missing_ok=True)
    beat(stage='ok', vid=mp4.stem)
beat(stage='done', total=len(items))
print('EN-PARA DONE', len(items))
