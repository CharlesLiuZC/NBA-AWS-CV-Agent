# -*- coding: utf-8 -*-
"""L1 感知：YOLO11(-pose) 检测 + ByteTrack 跟踪（显式 bytetrack.yaml）。

版本纪律（docs/TECH_STACK.md §1 / HANDOFF 决策 1）：
- ultralytics v8.4.63 起默认 tracker 已变为 TrackTrack；本模块**显式**传
  tracker="bytetrack.yaml"，不依赖任何默认值；版本号随 run meta 落档。
- 参数沿用本工作区已验证的 `_annot/run_track.py` 口径：conf=0.25, iou=0.5。
- NFR-3：reset() 令下一帧以 persist=False 重建跟踪器（segment 切换时由
  管线调用），保证 track_id 只在 segment 命名空间内有效（契约不变量 I-4）。
"""
from __future__ import annotations

from typing import Dict, List, Optional


class UltralyticsPoseTracker:
    """单帧 step() 接口；内部延续 ultralytics 跟踪器状态（persist=True）。"""

    def __init__(self, model_path: str = "yolo11n-pose.pt", imgsz: int = 640,
                 device: Optional[str] = None, conf: float = 0.25,
                 iou: float = 0.5, tracker: str = "bytetrack.yaml"):
        from ultralytics import YOLO
        # 设备策略（2026-10-02 本机实测，蛟龙16Pro + Win + WDDM）：
        # yolo11n-pose 640 逐帧小模型场景，CPU 18.5ms 反而快于 GPU 65.1ms
        # （Windows kernel-launch/传输开销主导）。GPU 留给 960+ 与 P2 大模型。
        # 显式指定 device 时尊重用户选择；默认 auto → cpu。
        self.device = device or "cpu"
        self.model = YOLO(model_path)
        self._kwargs = dict(imgsz=imgsz, conf=conf, iou=iou, tracker=tracker,
                            verbose=False, device=self.device, persist=False)

    @property
    def version(self) -> str:
        import ultralytics
        return ultralytics.__version__

    def step(self, frame) -> List[Dict]:
        """处理一帧 → [{id, bbox, conf, kpts17}]。"""
        results = self.model.track(frame, **self._kwargs)
        self._kwargs["persist"] = True  # 后续帧延续跟踪器
        return parse_track_results(results)

    def reset(self) -> None:
        """NFR-3：转场重建跟踪器（下一帧新 ID 空间）。"""
        self._kwargs["persist"] = False


def parse_track_results(results) -> List[Dict]:
    """把 ultralytics track 结果解析为球员字典列表（纯函数，可独立单测）。"""
    players: List[Dict] = []
    if not results:
        return players
    r = results[0]
    boxes = getattr(r, "boxes", None)
    if boxes is None or len(boxes) == 0:
        return players
    ids = None
    if boxes.id is not None:
        ids = boxes.id.cpu().numpy().astype(int)
    xyxy = boxes.xyxy.cpu().numpy()
    conf = boxes.conf.cpu().numpy()
    kpts = None
    kp = getattr(r, "keypoints", None)
    if kp is not None:
        try:
            kpts = kp.data.cpu().numpy()
        except Exception:
            kpts = None
    for i in range(len(boxes)):
        pid = int(ids[i]) if ids is not None else -1
        k17 = None
        if kpts is not None and i < len(kpts):
            k17 = [[round(float(p[0]), 1), round(float(p[1]), 1),
                    round(float(p[2]), 2)] for p in kpts[i]]
        players.append({
            "id": pid,
            "bbox": [round(float(v), 1) for v in xyxy[i]],
            "conf": round(float(conf[i]), 3),
            "kpts17": k17,
        })
    return players
