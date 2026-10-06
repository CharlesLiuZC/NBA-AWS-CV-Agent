# -*- coding: utf-8 -*-
"""referee 增样本挖矿(P0-C② 前缀, 本地 4070) — 用 FTv4-50ep 在锁定场比赛段
采帧推理, 收集含 referee(cls=1) 的帧 → 伪标签 YOLO pose 数据集(referee_boost)
诚实边界: 伪标签=模型自产(标准增广实践), 文件名带 pseudo_ 前缀+README 声明;
         合并进 pose_v4 时由 Owner 决定(或下次 GPU 开机 20ep 重训)。
输出: tools/golden_data/referee_boost/{images/,labels/,README.md}
"""
import json
import subprocess
from pathlib import Path

ROOT = Path(r"D:\Desktop\NBA AWS")
MP4 = ROOT / "videos" / "NBA常规赛_独行侠vs火箭中文解说全场回放_1080P.mp4"
TAGS = ROOT / "tools" / "mm" / "tags_53_local.jsonl"
OUT = ROOT / "tools" / "golden_data" / "referee_boost"
MODEL = ROOT / "_annot" / "runs" / "pose_ftv4_cls" / "best_50ep.pt"
TMP = OUT / "_frames"

GAME_SHOTS = {"wide全景", "wide", "closeup特写", "closeup", "follow"}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "images").mkdir(exist_ok=True)
    (OUT / "labels").mkdir(exist_ok=True)
    TMP.mkdir(exist_ok=True)

    # 1. 比赛段时间戳(tags_53: 非演播室 + 有球场区域)
    ts = []
    for line in TAGS.open(encoding="utf-8"):
        r = json.loads(line)
        if r["shot_type"] in GAME_SHOTS and r.get("court_zone") not in (None, "off-court", ""):
            ts.append(r["t"])
    print(f"比赛段锚点 {len(ts)} 个")

    # 2. 抽帧(每锚点 2 帧: t / t+0.6)
    frames = []
    for t in ts:
        for off in (0.0, 0.6):
            fp = TMP / f"g{int((t+off)*10):07d}.jpg"
            frames.append((t + off, fp))
    n_ext = 0
    for sec, fp in frames:
        if not fp.exists():
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", str(sec), "-i", str(MP4),
                            "-frames:v", "1", "-q:v", "3", str(fp)],
                           capture_output=True, timeout=60)
        n_ext += fp.exists()
    print(f"抽帧 {n_ext}/{len(frames)}")

    # 3. 推理 + 收集含 referee 的帧
    from ultralytics import YOLO
    model = YOLO(str(MODEL))
    results = model.predict([str(fp) for _, fp in frames if fp.exists()],
                            conf=0.55, imgsz=640, device=0, verbose=False, stream=True)
    n_ref_frames = n_ref_boxes = n_kept = 0
    for (sec, fp), r in zip([x for x in frames if x[1].exists()], results):
        names = r.names  # {0: player, 1: referee}
        cls = r.boxes.cls.tolist() if r.boxes is not None else []
        if 1 in cls:
            n_ref_frames += 1
            n_ref_boxes += cls.count(1)
            stem = f"pseudo_{fp.stem}"
            r.save_txt(str(OUT / "labels" / f"{stem}.txt"))  # YOLO pose 格式(全检测)
            (OUT / "images" / f"{stem}.jpg").write_bytes(fp.read_bytes())
            n_kept += 1
    print(f"含 referee 帧: {n_ref_frames} (boxes {n_ref_boxes}); 收录 {n_kept} 帧为伪标签")

    (OUT / "README.md").write_text(f"""# referee_boost（伪标签增广集）
- 来源: 锁定场比赛段 {len(ts)} 锚点×2 帧, FTv4-50ep 推理 conf=0.25
- 含 referee 帧 {n_ref_frames} / referee boxes {n_ref_boxes}; 收录 {n_kept} 帧
- **诚实声明**: pseudo_ 前缀=模型自产伪标签(非人工), 合并 pose_v4 重训时
  由 Owner 裁量; 建议合并后训练时混淆矩阵单独观察 referee 召回变化。
- 生成: tools/mm/mine_referee.py (2026-10-06)
""", encoding="utf-8")
    print("DONE →", OUT)


if __name__ == "__main__":
    main()
