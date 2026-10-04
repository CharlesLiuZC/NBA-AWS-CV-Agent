# -*- coding: utf-8 -*-
"""球场 48 关键点 / COCO17 骨骼的单一事实源(供 cvat-rescue 各脚本共享)。

48 点语义源自 cv/spatial/keypoint_map.py v1(数据集 Roboflow basketball-court-detection-2;
CVAT 任务 court-kpt48-137frames 子标签序 = p0..p47,与 court_kpt.pt 对齐)。
仅下列 15 点有已定语义与世界坐标(半场坐标系:X 沿底线 [0,50],Y 纵深 [0,47],篮筐(25,5.25));
其余 33 点语义未定/歧义——VLM 只标这 15 点,其余留给人工在 CVAT 点。
schemas/court_keypoints.json 落档后以其为权威,本表同步。
"""
from __future__ import annotations

# idx -> (语义名, 世界坐标(ft) or None, 置信级)
COURT_PTS: dict[int, tuple[str, tuple[float, float] | None, str]] = {
    29: ("FT线左端 elbow L", (17.0, 19.0), "high"),
    12: ("FT线右端 elbow R", (33.0, 19.0), "high"),
    31: ("禁区左下角(底线端)", (17.0, 0.0), "high"),
    14: ("禁区右下角(底线端)", (33.0, 0.0), "high"),
    30: ("禁区左线中点", (17.0, 9.5), "mid"),
    13: ("禁区右线中点", (33.0, 9.5), "mid"),
    22: ("FT线中点(轴上)", (25.0, 19.0), "high"),
    8:  ("FT圆∩禁区顶线 左", (21.0, 19.0), "mid"),
    34: ("FT圆∩禁区顶线 右", (29.0, 19.0), "mid"),
    27: ("三分线左wing(弧∩直线)", (3.0, 14.2), "high"),
    38: ("三分线右wing(弧∩直线)", (47.0, 14.2), "high"),
    37: ("三分弧顶(轴上)", (25.0, 29.0), "high"),
    28: ("左底角三分点(∩底线)", (3.0, 0.0), "mid"),
    39: ("右底角三分点(∩底线)", (47.0, 0.0), "mid"),
    35: ("底线端∩边线(右端)", (50.0, 0.0), "mid"),
}

# 复核图连线(只在两点都有预测时画)
COURT_EDGES = [
    (29, 31), (12, 14), (29, 12), (31, 14),          # 禁区
    (31, 30), (30, 29), (14, 13), (13, 12),          # 禁区边线中点
    (8, 22), (22, 34), (8, 34),                      # FT 圆顶近似
    (28, 27), (27, 37), (37, 38), (38, 39),          # 三分线
    (14, 35),                                        # 底线延伸
]

# COCO17(与 FTv4-pose / chunk kpts 顺序一致)
COCO17 = ["nose", "left_eye", "right_eye", "left_ear", "right_ear",
          "left_shoulder", "right_shoulder", "left_elbow", "right_elbow",
          "left_wrist", "right_wrist", "left_hip", "right_hip",
          "left_knee", "right_knee", "left_ankle", "right_ankle"]

COCO17_EDGES = [(5, 7), (7, 9), (6, 8), (8, 10), (5, 6), (5, 11), (6, 12),
                (11, 12), (11, 13), (13, 15), (12, 14), (14, 16), (0, 1), (0, 2),
                (1, 3), (2, 4)]


def court_legend() -> str:
    """给 VLM prompt 用的 15 点语义表。"""
    rows = [f"p{idx} | {name} | 世界坐标≈({w:.0f},{h:.0f})ft"
            for idx, (name, (w, h), _lv) in sorted(COURT_PTS.items())]
    return "\n".join(rows)


if __name__ == "__main__":
    print(court_legend())
    print(f"\n定义点 {len(COURT_PTS)}/48,连线 {len(COURT_EDGES)} 段,COCO17 {len(COCO17)} 点")
