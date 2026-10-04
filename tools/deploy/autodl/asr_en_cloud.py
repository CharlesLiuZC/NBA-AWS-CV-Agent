# -*- coding: utf-8 -*-
"""云端英文 ASR: en_archive mp4 → yt_commentary 格式 md + jsonl
在 4090 上跑(faster-whisper medium ~10x)。断点续跑(done jsonl)。
产物: /root/autodl-tmp/datasets/pairs/en_asr/<id>.jsonl (start/end/text)
      /root/autodl-tmp/mm/en_md/yt_<id>.md (回传本地用)
"""
import json
import os
import pathlib
import subprocess
import sys
import time

BASE = pathlib.Path('/root/autodl-tmp')
VID = BASE / 'data' / 'en_archive'
OUT_J = BASE / 'datasets' / 'pairs' / 'en_asr'
OUT_M = BASE / 'mm' / 'en_md'
DONE = BASE / 'logs' / 'en_asr_done.json'
os.environ.setdefault('HF_ENDPOINT', 'https://hf-mirror.com')

IDS = sys.argv[1:] or None


def fmt(sec):
    return f"{int(sec//3600):02d}:{int(sec%3600//60):02d}:{int(sec%60):02d}"


def main():
    OUT_J.mkdir(parents=True, exist_ok=True)
    OUT_M.mkdir(parents=True, exist_ok=True)
    done = json.loads(DONE.read_text()) if DONE.exists() else {}
    from faster_whisper import WhisperModel
    model = WhisperModel('medium', device='cuda', compute_type='float16')
    mp4s = sorted(VID.glob('*.mp4'))
    if IDS:
        mp4s = [p for p in mp4s if p.stem in IDS]
    todo = [p for p in mp4s if not done.get(p.stem) and not OUT_J.joinpath(p.stem + '.jsonl').exists()]
    print(f'todo={len(todo)} (skipped {len(mp4s)-len(todo)})', flush=True)
    for mp4 in todo:
        vid = mp4.stem
        t0 = time.time()
        wav = VID / f'{vid}_16k.wav'
        if not wav.exists():
            subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', str(mp4),
                            '-vn', '-ac', '1', '-ar', '16000', str(wav)], check=True)
        segs, info = model.transcribe(str(wav), language='en', vad_filter=True, beam_size=5)
        n = 0
        with OUT_J.joinpath(vid + '.jsonl').open('w', encoding='utf-8') as w:
            lines = []
            for s in segs:
                w.write(json.dumps({'start': round(s.start, 2), 'end': round(s.end, 2),
                                    'text': s.text.strip()}, ensure_ascii=False) + '\n')
                lines.append(f'[{fmt(s.start)}] {s.text.strip()}')
                n += 1
        OUT_M.joinpath(f'yt_{vid}.md').write_text(
            '---\ndomain: D_commentary_en\n'
            f'source: YouTube 整场转播(云端4090 faster-whisper medium 转写)\n'
            f'url: https://www.youtube.com/watch?v={vid}\n'
            'license: 内部研究引用\ntitle: ' + vid + '\n---\n\n# ' + vid + '\n\n'
            f'- 时长: {fmt(info.duration)} | 转写行: {n}\n\n' + '\n'.join(lines) + '\n',
            encoding='utf-8')
        done[vid] = {'lines': n, 'dur': fmt(info.duration)}
        DONE.write_text(json.dumps(done, ensure_ascii=False, indent=1))
        wav.unlink(missing_ok=True)
        print(f'[ok] {vid} lines={n} {time.time()-t0:.0f}s', flush=True)
    print('EN-ASR DONE', flush=True)


if __name__ == '__main__':
    main()
