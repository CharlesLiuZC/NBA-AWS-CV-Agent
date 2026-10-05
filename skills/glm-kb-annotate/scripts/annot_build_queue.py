# -*- coding: utf-8 -*-
"""双端标注任务队列: 扫 OSS 五件套(帧zip+转写) -> 任务清单 -> 云/本地对半分(云端正序, 本地倒序)。
任务单元 = 一个视频(bvid)。队列与进度存 OSS kb/annotate/ 供双端共享。
"""
import sys, json, time
sys.path.insert(0, str(pathlib_Path := __import__("pathlib").Path(__file__).parent))
sys.path.insert(0, r"D:/Desktop/NBA AWS/knowledge_base/scripts")
from oss_upload import get_bucket
import oss2
from common import ROOT, log

Q_PREFIX = "kb/annotate"

def list_video_tasks(bucket):
    """按 bvid 聚合: 需要 frames.zip; transcript.jsonl 可选。"""
    groups = {}
    for o in oss2.ObjectIterator(bucket):
        if not o.key.endswith("/frames.zip"):
            continue
        bvid_dir = o.key.rsplit("/frames.zip", 1)[0]
        bvid = bvid_dir.rsplit("/", 1)[-1]
        groups[bvid] = {"src_dir": bvid_dir, "frames_zip": o.key,
                        "transcript": bvid_dir + "/transcript.jsonl",
                        "index": bvid_dir + "/frames_index.json"}
    return groups

def main():
    b = get_bucket()
    groups = list_video_tasks(b)
    tasks = [{"bvid": k, **v} for k, v in sorted(groups.items())]
    half = len(tasks) // 2
    plan = {
        "schema": "kb.annotate.v1", "built": time.strftime("%Y-%m-%d %H:%M:%S"),
        "total": len(tasks),
        "cloud": tasks[:half],                     # 云端正序
        "local": tasks[half:][::-1],               # 本地倒序(相向而行)
    }
    body = json.dumps(plan, ensure_ascii=False).encode()
    b.put_object(f"{Q_PREFIX}/queue.json", body)
    b.put_object(f"{Q_PREFIX}/progress_cloud.json", json.dumps({"done": 0, "total": half, "current": "", "ts": time.time()}).encode())
    b.put_object(f"{Q_PREFIX}/progress_local.json", json.dumps({"done": 0, "total": len(tasks) - half, "current": "", "ts": time.time()}).encode())
    log(f"tasks={len(tasks)} cloud={half} local={len(tasks)-half} -> {Q_PREFIX}/queue.json")

if __name__ == "__main__":
    main()
