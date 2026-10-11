# -*- coding: utf-8 -*-
"""render — 光绘(ghost light-paint)风格渲染器。

DW 光绘参考风格移植 NBA: 深蓝黑底 + 透视球场线框(锚定真实油漆区) +
原帧暗化残影 + 发光骨骼人物(队色) + 拖尾 + 球光点 + Sonnet4.6 导演 HUD。
全部几何来自 L1 追踪数据与导演 JSON, 渲染确定性可复现。
"""
from __future__ import annotations

import math

import cv2
import numpy as np

from . import court_anchor as CA

W, H = 1920, 1080

COCO_EDGES = [(0, 5), (0, 6), (5, 6), (5, 7), (7, 9), (6, 8), (8, 10),
              (5, 11), (6, 12), (11, 12), (11, 13), (13, 15), (12, 14), (14, 16)]

TEAM_STYLE = {  # BGR: core 骨骼亮芯, block 色块, 名字用于图例
    "HOU": {"core": (250, 252, 255), "block": (205, 230, 255), "label": "HOU 白/主场"},
    "DAL": {"core": (60, 120, 255), "block": (35, 75, 210), "label": "DAL 深蓝/客场"},
    "REF": {"core": (150, 150, 150), "block": (90, 90, 90), "label": "REF"},
    "unknown": {"core": (180, 200, 210), "block": (120, 130, 140), "label": "?"},
}
TRAIL_COLOR = (45.0, 110.0, 255.0)    # 暖红拖尾(参考图)
GRID_CORE = (255.0, 190.0, 0.0)       # 青
FONT_PATH = "C:/Windows/Fonts/msyh.ttc"


def _c(color, scale: float = 1.0) -> tuple:
    """ndarray/tuple 颜色 → cv2 可用的 float tuple。"""
    arr = np.array(color, np.float32) * scale
    return (float(arr[0]), float(arr[1]), float(arr[2]))


def _navy_base() -> np.ndarray:
    """深蓝黑纵向渐变 + 轻晕影。"""
    top, bot = np.array([34, 20, 9], np.float32), np.array([10, 6, 3], np.float32)
    grad = np.linspace(0, 1, H)[:, None, None]
    base = top * (1 - grad) + bot * grad                      # (H,1,3)
    yy, xx = np.mgrid[0:H, 0:W]
    r = np.sqrt(((xx - W / 2) / (W * 0.62)) ** 2 + ((yy - H * 0.55) / (H * 0.75)) ** 2)
    vig = np.clip(1.15 - 0.45 * r, 0, 1) ** 1.6
    return (base * vig[..., None]).astype(np.float32)


def _orig_residual(orig_bgr: np.ndarray, alpha: float = 0.26) -> np.ndarray:
    """原帧暗化去饱和 + 蓝调, 作为残影底(结合画面内容)。"""
    g = cv2.cvtColor(orig_bgr, cv2.COLOR_BGR2GRAY)
    g = cv2.convertScaleAbs(g, alpha=0.62, beta=-12)
    blue = np.zeros((H, W, 3), np.float32)
    blue[..., 0], blue[..., 1], blue[..., 2] = g * 0.55, g * 0.42, g * 0.34
    return blue * (alpha / 0.26)


class Scene:
    """一个机位窗口的静态资产(相机不动则复用)。"""

    def __init__(self, anchor_frames_bgr: list[np.ndarray], hoop: str = "auto",
                 style_grid: float = 0.5, quad_override: np.ndarray | None = None):
        if quad_override is not None:
            self.Hm = CA.quad_to_homography(np.array(quad_override, np.float32),
                                            "right" if hoop != "left" else "left")
            self.diag = {"hoop": hoop, "quad_px": np.array(quad_override).round(1).tolist(),
                         "source": "manual"}
        else:
            self.Hm, self.diag = CA.anchor_robust(anchor_frames_bgr, hoop)
        self.strong, self.grid = CA.court_polylines(self.Hm)
        self.court_layer = self._render_court(style_grid)      # uint8 加法层
        self.base = _navy_base()

    def _render_court(self, style_grid: float) -> np.ndarray:
        layer = np.zeros((H, W, 3), np.float32)
        for line in self.strong:
            pts = line.reshape(-1, 1, 2).astype(np.int32)
            cv2.polylines(layer, [pts], False, _c(GRID_CORE, 0.85), 2, cv2.LINE_AA)
        gv = _c(GRID_CORE, 0.26 * max(0.15, style_grid))
        for line in self.grid:
            pts = line.reshape(-1, 1, 2).astype(np.int32)
            cv2.polylines(layer, [pts], False, gv, 1, cv2.LINE_AA)
        layer = cv2.GaussianBlur(layer, (0, 0), 2.2)
        # 近处(画面下方)线更亮——透视空气感
        fade = np.linspace(0.55, 1.15, H)[:, None, None].astype(np.float32)
        return np.clip(layer * fade, 0, 255).astype(np.uint8)


def _kpts(p: dict) -> np.ndarray:
    k = p.get("kpts17") or []
    return np.array(k, np.float32) if len(k) == 17 else np.zeros((0, 3), np.float32)


def _draw_player(glow: np.ndarray, p: dict, team: str, focus: bool, emph: float):
    k = _kpts(p)
    if len(k) == 0:
        return
    st = TEAM_STYLE.get(team, TEAM_STYLE["unknown"])
    core, block = st["core"], st["block"]
    b = p["bbox"]
    bh = max(b[3] - b[1], 20)
    cw = float(np.clip(bh / 30.0, 2.2, 6.5))                 # 芯线宽
    vis = k[:, 2] > 0.25

    # —— 地板落点光斑(空间色块·脚下) ——
    feet = [k[i] for i in (15, 16) if i < len(k) and vis[i]]
    hip = [k[i] for i in (11, 12) if i < len(k) and vis[i]]
    if feet:
        fc = np.mean([f[:2] for f in feet], axis=0)
        cv2.ellipse(glow, tuple(fc.astype(int)), (int(bh * 0.30), int(bh * 0.085)),
                    0, 0, 360, _c(block, 0.55), -1, cv2.LINE_AA)

    # —— 躯干色块(抽象色块表达) ——
    sho = [k[i] for i in (5, 6) if i < len(k) and vis[i]]
    if sho and hip:
        sc = np.mean([s[:2] for s in sho], axis=0)
        hc = np.mean([h[:2] for h in hip], axis=0)
        tc = (sc + hc) / 2
        sw = float(np.linalg.norm(sho[0][:2] - sho[1][:2])) if len(sho) == 2 else bh * 0.16
        tl = float(np.linalg.norm(sc - hc)) or bh * 0.3
        cv2.ellipse(glow, tuple(tc.astype(int)),
                    (max(int(sw * 0.85), 4), max(int(tl * 0.72), 6)),
                    0, 0, 360, _c(block, 0.85 + 0.5 * emph), -1, cv2.LINE_AA)

    # —— 发光骨骼(宽晕 + 亮芯双描) ——
    for a, c in COCO_EDGES:
        if not (vis[a] and vis[c]):
            continue
        pt1, pt2 = tuple(k[a, :2].astype(int)), tuple(k[c, :2].astype(int))
        cv2.line(glow, pt1, pt2, _c(core, 0.35), int(cw * 2.6 + 3), cv2.LINE_AA)
        cv2.line(glow, pt1, pt2, _c(core, 0.78 + 0.30 * emph), max(int(cw), 1), cv2.LINE_AA)

    # —— 头部亮点 ——
    if vis[0]:
        cv2.circle(glow, tuple(k[0, :2].astype(int)), max(int(cw * 1.5), 3),
                   _c(core, 1.1), -1, cv2.LINE_AA)

    # —— 焦点脉冲环 ——
    if focus:
        cc = (int((b[0] + b[2]) / 2), int((b[1] + b[3]) / 2))
        rr = int(bh * 0.58)
        cv2.ellipse(glow, cc, (rr, int(rr * 0.9)), 0, 0, 360,
                    _c((255, 245, 200), 0.5), 2, cv2.LINE_AA)


def _draw_trails(glow: np.ndarray, hist: list, seconds: float = 1.2):
    """hist: [(t, cx, foot_y)] 过去 seconds 秒; 逐段衰减暖红。"""
    if len(hist) < 2:
        return
    n = len(hist)
    for i in range(1, n):
        age = hist[-1][0] - hist[i][0]
        f = max(0.0, 1.0 - age / seconds) ** 1.8
        if f < 0.04:
            continue
        cv2.line(glow, (int(hist[i - 1][1]), int(hist[i - 1][2])),
                 (int(hist[i][1]), int(hist[i][2])),
                 _c(TRAIL_COLOR, 0.75 * f), max(int(1 + 5 * f), 1), cv2.LINE_AA)


def _draw_ball(glow: np.ndarray, xy, prev_xy, emph: float):
    x, y = int(xy[0]), int(xy[1])
    cv2.circle(glow, (x, y), int(13 + 6 * emph), _c((120, 150, 255)), -1)
    cv2.circle(glow, (x, y), 7, (255.0, 255.0, 255.0), -1)
    if prev_xy is not None:
        cv2.line(glow, (int(prev_xy[0]), int(prev_xy[1])), (x, y),
                 _c((140, 160, 255), 0.7), 3, cv2.LINE_AA)


def _hud(img: np.ndarray, caption: str, score: dict | None, t: float, teams_ok: bool):
    """PIL 文字层(中文), 最后叠加。"""
    from PIL import Image, ImageDraw, ImageFont
    pil = Image.fromarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
    dr = ImageDraw.Draw(pil, "RGBA")
    f_big = ImageFont.truetype(FONT_PATH, 34)
    f_sm = ImageFont.truetype(FONT_PATH, 22)
    f_mono = ImageFont.truetype("C:/Windows/Fonts/consola.ttf", 20)

    dr.rounded_rectangle((34, H - 108, 900, H - 30), 12, fill=(8, 12, 24, 165))
    dr.text((52, H - 100), caption or "光绘可视化", font=f_big, fill=(235, 242, 255, 240))
    line2 = " · ".join([s for s in [score.get("text") if score else None,
                                    score.get("clock") if score else None] if s])
    if line2:
        dr.text((54, H - 58), line2, font=f_sm, fill=(150, 205, 255, 220))

    dr.text((W - 470, 26), "AWS Bedrock · Claude Sonnet 4.6", font=f_mono,
            fill=(90, 200, 255, 210))
    dr.text((W - 470, 52), "EVIDENCE DIRECTOR / LIGHT-PAINT", font=f_mono,
            fill=(90, 200, 255, 130))
    if teams_ok:
        cv2_leg = [(255, 252, 245), (255, 120, 60)]
        for i, lab in enumerate(("HOU", "DAL")):
            r, g_, b = cv2_leg[i]
            dr.ellipse((40 + i * 150, 30, 62 + i * 150, 52), fill=(r, g_, b, 230))
            dr.text((70 + i * 150, 30), lab, font=f_sm, fill=(230, 236, 246, 230))
    dr.text((34, 30), f"t={int(t // 60):02d}:{int(t % 60):02d}", font=f_mono,
            fill=(120, 160, 200, 200))
    return cv2.cvtColor(np.array(pil), cv2.COLOR_RGB2BGR)


def render_frame(scene: Scene, orig_bgr: np.ndarray, players: list[dict],
                 team_of: dict, trails: dict[int, list], t: float,
                 dir_state: dict | None, caption: str, score: dict | None,
                 conf_min: float = 0.35) -> np.ndarray:
    """渲染一帧。players=当前 L1 记录; dir_state=导演最近关键帧结果。"""
    emph = 0.0
    focus_id = None
    ball_xy = None
    ball_prev = None
    if dir_state:
        st = dir_state.get("style") or {}
        emph = float(st.get("glow", 0.5)) * 0.6
        fo = dir_state.get("focus") or {}
        focus_id = fo.get("id")
        b = dir_state.get("ball") or {}
        ball_xy = b.get("xy")
        ball_prev = dir_state.get("_ball_prev")

    base = scene.base + _orig_residual(orig_bgr)
    base = np.clip(base + scene.court_layer.astype(np.float32) * 1.0, 0, 255)

    glow = np.zeros((H, W, 3), np.float32)
    for tid, hist in trails.items():
        _draw_trails(glow, hist)
    for p in players:
        if p.get("conf", 0) < conf_min:
            continue
        team = team_of.get(str(p["id"]), team_of.get(p["id"], "unknown"))
        _draw_player(glow, p, team, focus_id == p["id"], emph)
    if ball_xy:
        _draw_ball(glow, ball_xy, ball_prev, emph)

    g1 = cv2.GaussianBlur(glow, (0, 0), 5)
    g2 = cv2.GaussianBlur(glow, (0, 0), 15)
    out = np.clip(base + glow * 0.95 + g1 * 0.85 + g2 * 0.65, 0, 255).astype(np.uint8)
    teams_ok = all(str(k) in {str(x) for x in team_of} for k in ("0",)) and bool(team_of)
    return _hud(out, caption, score, t, teams_ok)
