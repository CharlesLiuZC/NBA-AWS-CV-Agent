# -*- coding: utf-8 -*-
"""OSS 内容映射三合一:
1) 回填早期视频缺的机读对齐文件(frames_index.json/transcript.jsonl, 从 doc+manifest 重建)
2) 实拉 OSS kb/ 全量清单(真实映射, 非理论推断)
3) 生成 processed/bili_tactics/OSS_PULL_GUIDE.md (完整映射+AutoDL 拉取方式)
用法: python bili_oss_map.py
"""
import sys, json, re, pathlib, datetime
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from common import PROC, log
from oss_upload import get_bucket

KBASE = pathlib.Path(r"D:\Desktop\NBA AWS\knowledge_base")
OUT_D = PROC / "bili_tactics"
MANIFEST = OUT_D / "bili_manifest.jsonl"
GUIDE = OUT_D / "OSS_PULL_GUIDE.md"
PRE = "kb/bili_tactics"

def fmt(s):
    return f"{int(s//60):02d}:{int(s%60):02d}"

def parse_doc_md(bvid, mf):
    """从 doc md 重建 (transcript segments, scene_ts)"""
    doc = OUT_D / f"bili_{bvid}.md"
    if not doc.exists():
        return None, None
    txt = doc.read_text(encoding="utf-8")
    segs = []
    for m in re.finditer(r"^\[(\d+):(\d+)-(\d+):(\d+)\]\s+(.*)$", txt, re.M):
        a = int(m.group(1)) * 60 + int(m.group(2))
        b = int(m.group(3)) * 60 + int(m.group(4))
        segs.append((a, b, m.group(5)))
    scene = []
    sec = re.search(r"## 场景切换时刻.*?\n\n(.*?)\n\n", txt, re.S)
    if sec:
        for m in re.finditer(r"^- (\d+):(\d+)$", sec.group(1), re.M):
            scene.append(int(m.group(1)) * 60 + int(m.group(2)))
    return segs, scene

def backfill(bucket, recs):
    """对 pass 但缺 index/transcript 的视频, 从 doc+manifest 重建上传"""
    done = 0
    for r in recs:
        if r.get("align_status") != "pass" or r.get("status"):
            continue
        bvid = r["bvid"]
        prefix = f"{PRE}/{bvid}/"
        import oss2
        have = {o.key for o in oss2.ObjectIterator(bucket, prefix=prefix, max_keys=20)}
        if f"{prefix}frames_index.json" in have and f"{prefix}transcript.jsonl" in have:
            continue
        segs, scene = parse_doc_md(bvid, r)
        if segs is None:
            log(f"[backfill skip] {bvid} 无 doc")
            continue
        interval = (r.get("frames") or {}).get("uniform_interval", 3)
        un = (r.get("frames") or {}).get("uniform_n", 0)
        idx = {"bvid": bvid, "duration": r.get("duration_real") or r.get("duration_api"),
               "uniform_interval": interval,
               "uniform": [[f"u_{i+1:05d}.jpg", round(i * interval, 3)] for i in range(un)],
               "scene": [[f"s_{i+1:05d}.jpg", t] for i, t in enumerate(scene)],
               "note": "uniform pts 为确定性重建(k*interval); scene 为 doc 精确值"}
        bucket.put_object(f"{prefix}frames_index.json", json.dumps(idx, ensure_ascii=False).encode())
        body = "\n".join(json.dumps({"start": a, "end": b, "text": t}, ensure_ascii=False) for a, b, t in segs)
        bucket.put_object(f"{prefix}transcript.jsonl", body.encode())
        done += 1
        log(f"[backfill] {bvid} idx+transcript 上传")
    return done

def list_oss(bucket):
    import oss2
    groups = {}
    for o in oss2.ObjectIterator(bucket, prefix="kb/"):
        parts = o.key.split("/")
        if len(parts) >= 3 and parts[1] == "bili_tactics":
            groups.setdefault(("bili_tactics", parts[2]), []).append((parts[3], o.size))
        else:
            groups.setdefault(("other", parts[1] if len(parts) > 1 else "/"), []).append((o.key, o.size))
    return groups

def main():
    bucket = get_bucket()
    recs = []
    if MANIFEST.exists():
        for line in MANIFEST.read_text(encoding="utf-8").splitlines():
            try:
                recs.append(json.loads(line))
            except Exception:
                pass
    nb = backfill(bucket, recs)
    groups = list_oss(bucket)
    bt = {k: v for k, v in groups.items() if k[0] == "bili_tactics"}
    other = {k: v for k, v in groups.items() if k[0] == "other"}

    # 映射表行: 以 OSS 实际存在为准
    rows, tot_mb = [], 0.0
    for (_, bvid), files in sorted(bt.items()):
        d = {f: s for f, s in files}
        mb = sum(d.values()) / 1e6
        tot_mb += mb
        meta = next((r for r in recs if r.get("bvid") == bvid and r.get("align_status") == "pass"), {})
        five = all(k in d for k in ("audio16k.wav", "frames.zip", "frames_index.json", "transcript.jsonl")) \
               and any(f.startswith("bili_") and f.endswith(".mp4") for f in d)
        rows.append((bvid, (meta.get("up") or "?").split("(")[0],
                     (meta.get("title") or "?")[:30], meta.get("segs", "?"),
                     f"{meta.get('duration_real', '?')}s", f"{mb:.0f}MB", "五件套✓" if five else "部分(处理中)"))
    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    L = [f"# OSS 数据映射与 AutoDL 拉取指南 (生成于 {now})", "",
         "## 1. 多模态对齐模型(图片/音频/文本)",
         "",
         "每个视频一个 OSS 目录, 五件套同轴于 **0 基媒体秒时间轴**:",
         "",
         "```",
         f"oss://nba-aws/{PRE}/<bvid>/",
         "├── bili_<bvid>_<q>p.mp4      图像源视频(1080P/最高可用画质)",
         "├── audio16k.wav               音频(16k 单声道, 与视频同轴)",
         "├── frames.zip                 图片帧包 u_XXXXX.jpg(均匀)/s_XXXXX.jpg(场景切换)",
         "├── frames_index.json          图↔时间: {uniform:[[文件,pts],...], scene:[[文件,pts],...]}",
         "└── transcript.jsonl           文↔时间: 每行 {start,end,text}(秒)",
         "```",
         "",
         "**对齐方式**: 任意时刻 t 的三模态样本 = (最近帧 frames_index.uniform/scene, audio[t0:t1], transcript 中 start≤t<end 的句)。",
         "训练样本构造示例(Omni/多模态): 解码 frames.zip → 按 index 取帧 + wav 切片 + jsonl 文本, 三者键都是秒。",
         "",
         "## 2. 当前 OSS 实际清单(实拉, 非推断)",
         "",
         f"- `kb/bili_tactics/` 共 **{len(bt)} 个视频目录 / {tot_mb:.0f} MB**(流水线持续增量中, 重跑本脚本或服务器 --list 刷新)",
         "- 其他 kb/ 内容见第 5 节", "",
         "| bvid | UP | 标题 | 段数 | 时长 | 体积 | 完整度 |", "|---|---|---|---|---|---|---|"]
    L += [f"| {b} | {u} | {t} | {s} | {d} | {m} | {c} |" for b, u, t, s, d, m, c in rows]
    L += ["", "## 3. AutoDL 拉取方式(脚本已部署服务器)", "",
          "```bash",
          "# 凭据已在服务器 /root/autodl-tmp/nba_dl/oss_env.local (桶 nba-aws@北京)",
          "PY=/root/autodl-tmp/nba_dl/venv/bin/python",
          "$PY /root/autodl-tmp/nba_dl/pull_bili_oss.py --list                 # 列已有视频",
          "$PY /root/autodl-tmp/nba_dl/pull_bili_oss.py --pull <bvid>          # 拉单视频五件套",
          "$PY /root/autodl-tmp/nba_dl/pull_bili_oss.py --pull-audio <bvid>    # 只拉 音频+文本+帧索引(轻量对齐)",
          "$PY /root/autodl-tmp/nba_dl/pull_bili_oss.py --pull-all --audio-only --limit 20",
          "$PY /root/autodl-tmp/nba_dl/pull_bili_oss.py --sync-docs            # 拉全部逐字稿+索引(不拉大件)",
          "```",
          "落盘位置: `/root/autodl-tmp/nba_dl/bili_up/oss/<bvid>/`(隔离区, 不碰 venv_omni/训练)。",
          "脚本支持重复执行(已存在且同体积跳过), 流水线增量后重跑即补差量。", "",
          "## 4. 原生 oss2 等价写法(供自定义)",
          "",
          "```python",
          "import oss2, json",
          "env = dict(l.split('=',1) for l in open('/root/autodl-tmp/nba_dl/oss_env.local') if '=' in l)",
          "b = oss2.Bucket(oss2.Auth(env['OSS_AK'].strip(), env['OSS_SK'].strip()),",
          "                env['OSS_ENDPOINT'].strip(), env['OSS_BUCKET'].strip())",
          "for o in oss2.ObjectIterator(b, prefix='kb/bili_tactics/'):",
          "    print(o.key, o.size)  # 或 b.get_object_to_file(o.key, local)",
          "```",
          "", "## 5. kb/ 下其他相关视频内容"]
    for (_, g), files in sorted(other.items()):
        tot = sum(s for _, s in files) / 1e6
        L.append(f"- `kb/{g}/` {len(files)} 个对象 / {tot:.0f} MB  例: `{files[0][0][:70]}`")
    L += ["", "## 6. 台账与断点",
          "",
          "- 本地/仓库: `processed/bili_tactics/bili_manifest.jsonl`(一行一视频, align_status=pass 才算三验过)",
          "- 语义抽查: `processed/bili_catalog/spotcheck_up_<mid>.md`(人工核对帧↔逐字稿)",
          "- 全量 100 视频清单: `processed/bili_catalog/up_<mid>.json` + `UP_HARVEST_CATALOG.md`"]
    GUIDE.write_text("\n".join(L), encoding="utf-8")
    log(f"[guide] {GUIDE.name}: bili_tactics={len(bt)} videos {tot_mb:.0f}MB, backfilled={nb}, other_groups={len(other)}")

if __name__ == "__main__":
    main()
