# -*- coding: utf-8 -*-
"""[AutoDL 服务器端] 从 OSS 拉取 B站 UP 主战术数据 (oss://nba-aws/kb/bili_tactics/)
用法(用 nba_dl/venv, 已含 oss2):
  /root/autodl-tmp/nba_dl/venv/bin/python pull_bili_oss.py --list
  ... --pull <bvid>            拉单视频五件套(mp4+wav+frames.zip+index+transcript)
  ... --pull-audio <bvid>      只拉 音频+transcript+frames_index(轻量三模态对齐)
  ... --pull-all [--audio-only] [--limit N]
  ... --sync-docs              只拉 manifest+全部 transcript/frames_index
落盘: /root/autodl-tmp/nba_dl/bili_up/oss/<bvid>/ (隔离区)
"""
import argparse, json, pathlib
import oss2

BASE = pathlib.Path("/root/autodl-tmp/nba_dl")
DEST = BASE / "bili_up" / "oss"
PRE = "kb/bili_tactics"

env = dict(l.split("=", 1) for l in (BASE / "oss_env.local").read_text().splitlines() if "=" in l)
bucket = oss2.Bucket(oss2.Auth(env["OSS_AK"].strip(), env["OSS_SK"].strip()),
                     env["OSS_ENDPOINT"].strip(), env["OSS_BUCKET"].strip())

def video_dirs():
    groups = {}
    for o in oss2.ObjectIterator(bucket, prefix=PRE + "/"):
        parts = o.key.split("/")
        if len(parts) >= 4:
            groups.setdefault(parts[2], {})[parts[3]] = o.size
    return groups

def get(key, dest):
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size == expect_size.get(key, -1) and expect_size.get(key):
        return False
    bucket.get_object_to_file(key, str(dest))
    return True

expect_size = {}
for bv, files in video_dirs().items():
    for f, s in files.items():
        expect_size[f"{PRE}/{bv}/{f}"] = s

def pull(bvid, audio_only=False):
    files = video_dirs().get(bvid)
    if not files:
        print(f"[skip] {bvid} 不在 OSS")
        return 0
    d = DEST / bvid
    want = [f for f in files if (audio_only and f in ("audio16k.wav", "transcript.jsonl", "frames_index.json"))
            or (not audio_only and not f.endswith(".zip")) or (not audio_only and f == "frames.zip")]
    if audio_only:
        want = [f for f in files if f in ("audio16k.wav", "transcript.jsonl", "frames_index.json")]
    n = 0
    for f in sorted(want):
        if get(f"{PRE}/{bvid}/{f}", d / f):
            print(f"  [ok] {bvid}/{f} ({files[f]/1e6:.1f}MB)")
            n += 1
    return n

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--pull")
    ap.add_argument("--pull-audio")
    ap.add_argument("--pull-all", action="store_true")
    ap.add_argument("--audio-only", action="store_true")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--sync-docs", action="store_true")
    a = ap.parse_args()
    vd = video_dirs()
    if a.list:
        print(f"{len(vd)} 个视频目录:")
        for bv, files in sorted(vd.items()):
            mb = sum(files.values()) / 1e6
            five = all(k in files for k in ("audio16k.wav", "frames.zip", "frames_index.json", "transcript.jsonl")) \
                   and any(f.startswith("bili_") and f.endswith(".mp4") for f in files)
            print(f"  {bv}  {len(files)}件 {mb:7.1f}MB {'五件套✓' if five else '部分'}")
        return
    if a.pull:
        pull(a.pull)
    elif a.pull_audio:
        pull(a.pull_audio, audio_only=True)
    elif a.pull_all:
        n = 0
        for bv in sorted(vd):
            if a.limit and n >= a.limit:
                break
            n += pull(bv, audio_only=a.audio_only)
        print(f"[pull-all] 拉取文件数={n}")
    elif a.sync_docs:
        n = 0
        for bv in sorted(vd):
            for f in ("transcript.jsonl", "frames_index.json"):
                if f in vd[bv] and get(f"{PRE}/{bv}/{f}", DEST / bv / f):
                    n += 1
        # manifest 台账
        for o in oss2.ObjectIterator(bucket, prefix="kb/"):
            if o.key.endswith("bili_manifest.jsonl"):
                get(o.key, BASE / "bili_up" / "data" / "bili_manifest.jsonl")
        print(f"[sync-docs] 拉取文件数={n}")
    else:
        print(__doc__)

if __name__ == "__main__":
    main()
