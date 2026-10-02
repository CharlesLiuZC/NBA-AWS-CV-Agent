# -*- coding: utf-8 -*-
"""L2 空间层标定器：M2 关键点检测 → M3 映射 → M4 RANSAC 单应 → M6 残差监控 → M7 门控，
M5 ECC 帧间传播（热启动 + 周期锚定）。

对齐口径：
- v3.0/TECH_STACK §2.1 管线 M0-M7；门禁 D3：重投影 ≤8px 可用 / ≤15px 边缘 / >15 invalid；
  段级 coverage ≥0.90（GATES_ACCEPTANCE D3 / DATA_CONTRACT segments.validity）；
- v3.0 死守项：自动运动标定为主路径；manual 只能显式 `origin=manual` fallback，
  不得是唯一主路径（本模块提供 manual_homography 显式入口，管线层面禁默认走 manual）；
- GSR 论文（CVPR.pdf, p3）思想：关键点→最小化重投影，离群点剔除后重估；
- DATA_CONTRACT segments 契约：H(pixel→court) / reproj_err_px / conf / calib_origin /
  valid / validity{coverage, ...}。

用法（逐帧）：
    calib = CourtCalibrator()
    for frame in video:
        res = calib.process_frame(frame)   # CalibrationResult
        # res.h 可把 foot 像素点投到 court_xy_ft
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Optional

import cv2
import numpy as np

from .keypoint_map import load_map, usable_points

# M7 门控阈值（D3；【待取证-v3.0原文】数值出处，落地以 GATES_ACCEPTANCE 为准）
REPROJ_OK_PX = 8.0
REPROJ_EDGE_PX = 15.0
MIN_POINTS_H = 4          # 单应最少对应点
# RANSAC 阈值单位 = dst 空间（世界英尺）！非像素。
# 1.0ft：允许半场坐标轻微畸变下的对应噪声，剔除错配（此前误设 5 = 5 英尺全成内点）
RANSAC_THRESH_FT = 1.0


@dataclass
class CalibrationResult:
    """单帧标定结果（对应 DATA_CONTRACT segments 字段的帧级形态）。"""
    ok: bool                       # 本帧是否得到有效 H
    h: Optional[np.ndarray]        # 3x3, pixel→court(英尺)
    reproj_err_px: Optional[float]
    conf: Optional[float]
    n_detected: int = 0            # 检测到的关键点数（conf>阈值）
    n_mapped: int = 0              # 映射到世界坐标的点数
    n_inliers: int = 0             # RANSAC 内点数
    origin: str = "auto_motion"    # auto_motion | ecc_propagate | manual
    method: str = "-"              # keypoints | ecc | failed
    detect_ms: float = 0.0
    ecc_age: int = 0               # ECC 传播帧距上次关键帧锚定的帧龄
    err_px_per_point: dict = field(default_factory=dict)   # 点级残差（调试/M6）

    @property
    def quality(self) -> str:
        """M7 分级：ok / edge / invalid。
        关键帧按重投影误差 + 内点数冗余（防 4 点假完美拟合）；
        carry/ecc 传播帧按帧龄（漂移随帧龄增长）。"""
        if not self.ok:
            return "invalid"
        if self.method in ("ecc", "carry"):
            if self.ecc_age < 5:
                return "ok"
            if self.ecc_age < self._ecc_age_edge():
                return "edge"
            return "invalid"
        err = self.reproj_err_px
        if err is None:
            return "invalid"
        thin = self.n_inliers < MIN_POINTS_H + 2   # 内点 <6：几何冗余不足
        if err <= REPROJ_OK_PX and not thin:
            return "ok"
        if err <= REPROJ_EDGE_PX or (err <= REPROJ_OK_PX and thin):
            return "edge"
        return "invalid"

    def _ecc_age_edge(self) -> int:
        return 30


class CourtCalibrator:
    """48 关键点自动标定（逐帧 keypoints 模式；ECC 已实测停用，保留待重评）。

    单实例绑定单路视频（内部状态）。imgsz 默认 960——但注意目标域实测
    尺度敏感（部分帧 960 零检出而 640 检出 6 点），比赛日应双档实测选优。
    """

    def __init__(self, model_path: str, imgsz: int = 640, device: str = "cpu",
                 kpt_conf: float = 0.15, keyframe_interval: int = 30,
                 map_threshold: str = "mid", fallback_imgsz: int = 960,
                 fallback_min_mapped: int = 6):
        """map_threshold 默认 mid：RANSAC(1.0ft) 已能剔除 mid 点错配
        （实测 high-only 检出不足 → coverage 崩；mid+严格 RANSAC 达标 seg12）。

        多尺度回退：主尺度检出映射点 < fallback_min_mapped 时，用
        fallback_imgsz 重试一次（实测 court 模型尺度敏感：部分帧 960 零检出
        而 640 检出 6 点，反之亦然——并集显著提升 coverage）。"""
        from ultralytics import YOLO
        self.model = YOLO(model_path)
        self.imgsz = imgsz
        self.fallback_imgsz = fallback_imgsz
        self.fallback_min_mapped = fallback_min_mapped
        self.device = device
        self.kpt_conf = kpt_conf
        self.keyframe_interval = int(keyframe_interval)
        self.kmap = load_map()
        self.usable = usable_points(map_threshold)
        # ECC 状态（热启动）
        self._prev_gray: Optional[np.ndarray] = None
        self._h_prev: Optional[np.ndarray] = None
        self._frame_idx = 0
        self._since_keyframe = 10 ** 9   # 开局强制关键帧
        # 时序前向填充（carry）：零星检出失败帧复用最近有效 H
        self._h_carry: Optional[np.ndarray] = None
        self._carry_age = 10 ** 9
        self.carry_max_frames = 10       # 10Hz 网格下 ≈1.0s 相机近似静止窗

    # ------------------------------------------------------- M2+M3+M4+M6
    def calibrate_keypoints(self, frame_bgr: np.ndarray) -> CalibrationResult:
        """关键帧标定：检测 48 点 → 映射世界坐标 → RANSAC 单应 → 残差门控。
        重试链：主尺度 → 备尺度 → 低置信第三档（仅失败帧，RANSAC 兜底噪声）。"""
        t0 = time.perf_counter()
        res = self._detect_and_fit(frame_bgr, self.imgsz, self.kpt_conf)
        if res.n_mapped < self.fallback_min_mapped and self.fallback_imgsz != self.imgsz:
            retry = self._detect_and_fit(frame_bgr, self.fallback_imgsz, self.kpt_conf)
            if retry.n_mapped > res.n_mapped or (retry.ok and not res.ok):
                res = retry
        if res.n_mapped < MIN_POINTS_H:   # 仍不足 → 低 conf 最后一次
            retry = self._detect_and_fit(frame_bgr, self.imgsz,
                                         round(self.kpt_conf * 0.66, 3))
            if retry.n_mapped > res.n_mapped or (retry.ok and not res.ok):
                res = retry
        res.detect_ms = (time.perf_counter() - t0) * 1000
        return res

    def _detect_and_fit(self, frame_bgr: np.ndarray, imgsz: int,
                        kpt_conf: float) -> CalibrationResult:
        """单尺度：检测 → 映射 → RANSAC 拟合 → 残差。"""
        res = CalibrationResult(ok=False, h=None, reproj_err_px=None, conf=None)
        pred = self.model.predict(frame_bgr, imgsz=imgsz, conf=kpt_conf,
                                  verbose=False, device=self.device)[0]
        if pred.keypoints is None or pred.boxes is None or len(pred.boxes) == 0:
            return res
        kpts = pred.keypoints.data.cpu().numpy()          # [N,48,3]
        boxes = pred.boxes.conf.cpu().numpy()             # [N]
        order = np.argsort(-boxes)                        # 取置信最高的目标
        k = kpts[order[0]]                                # [48,3]

        # M3 映射：可见且在映射表中的点
        src, dst, used = [], [], []
        per_pt = {}
        for i, (x, y, c) in enumerate(k):
            if c < kpt_conf:
                continue
            res.n_detected += 1
            world = self.kmap.get(i, (None, "low", ""))[0]
            if world is None:
                continue
            src.append([float(x), float(y)])
            dst.append(world)
            used.append(i)
        res.n_mapped = len(src)
        if len(src) < MIN_POINTS_H:
            return res

        # M4 RANSAC 单应（pixel→court）+ 内点重估（GSR 式离群剔除）
        # 注意：findHomography 的 RANSAC 阈值作用于 dst（世界英尺）空间
        src_np = np.asarray(src, np.float64)
        dst_np = np.asarray(dst, np.float64)
        h, mask = cv2.findHomography(src_np, dst_np, cv2.RANSAC, RANSAC_THRESH_FT)
        if h is None:
            return res
        inl = mask.ravel().astype(bool)
        if inl.sum() >= MIN_POINTS_H:
            h, _ = cv2.findHomography(src_np[inl], dst_np[inl], 0)
        if h is None:
            return res

        # M6 残差：内点重投影误差（世界经 H⁻¹ 投回像素 vs 观测）+ 内点率门控
        h_inv = np.linalg.inv(h)
        proj = cv2.perspectiveTransform(dst_np[inl].reshape(-1, 1, 2), h_inv).reshape(-1, 2)
        errs = np.linalg.norm(proj - src_np[inl], axis=1)
        mean_err = float(np.mean(errs))
        for i, e in zip(np.asarray(used)[inl], errs):
            per_pt[int(i)] = round(float(e), 1)

        res.ok = True
        res.h = h
        res.reproj_err_px = mean_err
        res.n_inliers = int(inl.sum())
        res.err_px_per_point = per_pt
        res.method = "keypoints"
        res.conf = self._conf(res)
        return res

    @staticmethod
    def _conf(r: CalibrationResult) -> float:
        """置信 = 内点率 × 误差衰减 × 内点数冗余（上限 1.0）。
        内点少（如恰好 4 点）时单应过定、误差必为 0——用内点数压制假高置信。"""
        inlier_ratio = (r.n_inliers / r.n_mapped) if r.n_mapped else 0.0
        err = r.reproj_err_px or 99.0
        decay = max(0.2, 1.0 - err / 20.0)
        redundancy = min(1.0, (r.n_inliers - MIN_POINTS_H + 1) / 5.0)  # 4点=0.2, ≥9点=1.0
        return round(min(1.0, inlier_ratio * decay * (0.3 + 0.7 * redundancy)), 2)

    # ------------------------------------------------------------- M5 ECC
    @staticmethod
    def _prep_gray(frame_bgr: np.ndarray) -> np.ndarray:
        """ECC 用灰度预处理（640px 均衡化——速度与鲁棒性折中）。"""
        gray = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY)
        return cv2.equalizeHist(
            cv2.resize(gray, (640, int(640 * gray.shape[0] / gray.shape[1]))))

    def propagate_ecc(self, frame_bgr: np.ndarray) -> CalibrationResult:
        """ECC 帧间传播：热启动 = 上一帧 H；失败/超时返回失败（触发关键帧重检）。"""
        res = CalibrationResult(ok=False, h=None, reproj_err_px=None, conf=None)
        if self._prev_gray is None or self._h_prev is None:
            return res
        gray = self._prep_gray(frame_bgr)
        try:
            # OpenCV ≥4.x 返回 (correlation, warpMatrix)
            _cc, warp = cv2.findTransformECC(
                self._prev_gray, gray, np.eye(3, 3, dtype=np.float32),
                cv2.MOTION_HOMOGRAPHY,
                (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 30, 1e-4),
                None, 5)
        except cv2.error:
            return res
        h = self._h_prev @ warp.astype(np.float64)   # px_curr → px_prev → world
        res.ok = True
        res.h = h
        res.method = "ecc"
        res.origin = "ecc_propagate"
        res.ecc_age = self._since_keyframe
        res.conf = round(max(0.3, 0.7 - 0.01 * self._since_keyframe), 2)  # 帧龄衰减
        return res

    # --------------------------------------------------------- 逐帧主入口
    def process_frame(self, frame_bgr: np.ndarray,
                      use_ecc: bool = False) -> CalibrationResult:
        """逐帧标定主入口。

        默认 keypoints-only（每帧检测）+ 时序前向填充（carry）：
        - 2026-10-02 实测 ECC 不可靠（cc≈0.19/1s 不收敛）已停用，代码保留；
        - 检出失败帧复用最近有效 H（≤carry_max_frames 帧，≈0.8s 相机近似静止窗），
          method="carry" + ecc_age 标记帧龄；切镜必须调 reset_carry() 使填充失效
          （防跨段污染——契约不变量 I-4 的标定层对应物）。

        离线批处理口径（比赛日 18:00-20:00）：640 CPU ≈124ms/帧 → 48s 视频全帧
        检测约 93s，端到端 30min 预算内完全可行。"""
        self._frame_idx += 1
        res = self.calibrate_keypoints(frame_bgr)
        if res.ok:
            res.origin = "auto_motion"
            self._h_carry = res.h
            self._carry_age = 0
        else:
            # carry 前向填充（零星失败帧）
            if self._h_carry is not None and self._carry_age < self.carry_max_frames:
                res = CalibrationResult(ok=True, h=self._h_carry,
                                         reproj_err_px=None, conf=None,
                                         method="carry", origin="auto_motion",
                                         ecc_age=self._carry_age + 1,
                                         n_detected=0, n_mapped=0, n_inliers=0)
                self._carry_age += 1
            else:
                res.method = "failed"
                self._carry_age = 10 ** 9
                self._h_carry = None
        return res

    def reset_carry(self) -> None:
        """切镜时调用：清空 carry 状态（防跨段污染）。"""
        self._h_carry = None
        self._carry_age = 10 ** 9

    # --------------------------------------------------- manual fallback
    @staticmethod
    def manual_homography(px_pts, world_pts) -> CalibrationResult:
        """显式人工标定（origin=manual，v3.0 死守项：不得作为唯一主路径）。
        例：px_pts=[(555,385),(760,385),(880,612),(450,622)]（禁区四角），
            world_pts=[(17,0),(33,0),(33,19),(17,19)]。"""
        src = np.asarray(px_pts, np.float64)
        dst = np.asarray(world_pts, np.float64)
        h, _ = cv2.findHomography(src, dst, 0)
        h_inv = np.linalg.inv(h)
        proj = cv2.perspectiveTransform(dst.reshape(-1, 1, 2), h_inv).reshape(-1, 2)
        err = float(np.mean(np.linalg.norm(proj - src, axis=1)))
        return CalibrationResult(ok=True, h=h, reproj_err_px=err, conf=0.90,
                                 n_mapped=len(src), n_inliers=len(src),
                                 origin="manual", method="manual")


def court_to_metrics_xy(x_ft: float, y_ft: float, offense_side: str = "left") -> tuple:
    """半场英尺坐标 → 指标层用的方向化坐标（offense_side: 进攻篮筐所在侧）。
    DATA_CONTRACT：offense_direction=null 时调用方不得使用本函数（置空规则）。"""
    if offense_side == "right":
        x_ft = 50.0 - x_ft
    return x_ft, y_ft
