# -*- coding: utf-8 -*-
"""L8 叠加渲染器 v1：tracks.jsonl + events.json + 源视频 → 带 telestrator 叠加的成片。

设计依据 docs/research/{01_叠加渲染,04_B站案例与设计语言}.md：
  · 渲染=纯函数：draw(frame, world, t) → frame，数据驱动，换视频只换 run 目录（10.10 红线）
  · 图层：L-tail 轨迹尾迹 / L-marker 球员标记 / L-arrow 速度箭头 / L-event 事件金框
          / L-card 中文数据卡(PIL, cv2.putText 不支持中文)
  · 节奏语法（B站案例）：常速 → 事件点定格 0.9s（图层逐层浮现）→ 0.5x 步进 → 常速至结果揭晓
  · 音轨：VideoWriter 无音频，最后 ffmpeg 找回原声

用法：
  python cv/render/overlay.py --run-dir artifacts/runs/<id> [--t0 3250 --t1 3270]
      [--freeze-top 2]  # 对置信度最高的 N 个事件做定格回放
输出：artifacts/demos/demo_<runid>[_t<t0>].mp4
"""
from __future__ import annotations

import argparse
import subprocess
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[2]

# 队色（L3 分队前的占位：按 trackId 轮换调色板；L3 落地后换真实队色）
TEAM_HOU = (206, 17, 65)      # BGR 火箭红
TEAM_DAL = (140, 83, 0)       # BGR 独行侠蓝（00538C）
PALETTE = [TEAM_HOU, TEAM_DAL, (250, 200, 60), (60, 170, 250), (150, 120, 240),
           (120, 220, 120), (200, 120, 200), (100, 100, 100), (30, 200, 180), (0, 140, 255)]
EVENT_GOLD = (30, 215, 255)   # BGR 金
TAIL_SEC = 2.5                # 轨迹尾迹时长
TAIL_MAXPTS = 32

_FONT_CACHE: dict[int, "ImageFont.FreeTypeFont"] = {}


def pil_font(size: int):
    from PIL import ImageFont
    if size not in _FONT_CACHE:
        for cand in ("msyh.ttc", "msyhbd.ttc", "simhei.ttf"):
            try:
                _FONT_CACHE[size] = ImageFont.truetype(f"C:/Windows/Fonts/{cand}", size)
                break
            except OSError:
                continue
        else:
            _FONT_CACHE[size] = ImageFont.load_default()
    return _FONT_CACHE[size]


def put_cn(frame: np.ndarray, text: str, org: tuple[int, int], size: int = 22,
           color=(255, 255, 255), bg=None, alpha: float = 0.55):
    """PIL 中文绘制贴回 BGR 帧（cv2.putText 中文乱码的正规解法）。"""
    from PIL import Image, ImageDraw
    h, w = frame.shape[:2]
    x, y = org
    w_px = min(int(len(text) * size * 1.05) + 8, w - x)
    if w_px <= 0 or y >= h - 4:
        return frame
    img = Image.new("RGBA", (w_px, size + 12), (0, 0, 0, 0))
    dr = ImageDraw.Draw(img)
    if bg is not None:
        dr.rectangle([0, 0, w_px - 1, size + 11], fill=bg + (int(255 * alpha),))
    dr.text((4, 4), text, font=pil_font(size), fill=color + (255,))
    sub = np.array(img)[..., :3][..., ::-1].copy()
    hh = min(size + 12, h - y)
    sub = sub[:hh]
    roi = frame[y:y + hh, x:x + w_px]
    frame[y:y + hh, x:x + w_px] = cv2.addWeighted(sub, 0.9, roi, 0.1, 0)
    return frame


def _hip(p: dict):
    k = p.get("kpts17") or []
    return (k[8][0], k[8][1]) if len(k) > 8 and k[8][:2] != [0, 0] else None


class OverlayRenderer:
    """纯函数式：所有绘制只依赖 (frame, world, t)。"""

    def __init__(self, run_dir: Path):
        import json
        self.run = run_dir
        self.meta = json.loads((run_dir / "meta.json").read_text(encoding="utf-8"))
        self.events = json.loads((run_dir / "events.json").read_text(encoding="utf-8"))["events"]
        # tracks: t(ms int) → players
        self.tracks: dict[int, list] = {}
        with open(run_dir / "tracks.jsonl", encoding="utf-8") as f:
            for line in f:
                d = json.loads(line)
                self.tracks[int(d["t"] * 1000)] = d.get("players", [])
        self.ts_sorted = sorted(self.tracks)
        # L3 分队（cv/identity/team_assign.py 产出；缺省回退调色板）
        tm = run_dir / "team_map.json"
        self.team = {int(k): v["team"] for k, v in
                     json.loads(tm.read_text(encoding="utf-8"))["tracks"].items()} if tm.exists() else {}
        # 解说词（make_demo --narrate 产出，经数字守门）
        ng = run_dir / "narration_guarded.json"
        self.narration = json.loads(ng.read_text(encoding="utf-8"))["narration"] if ng.exists() else []

    def draw_narration(self, frame, t: float):
        h, w = frame.shape[:2]
        for n in self.narration:
            nt = float(n.get("t", 0))
            if nt - 0.2 <= t <= nt + 4.0:
                import re as _re
                txt = _re.sub(r"^\d+秒，", "", n['text'])
                put_cn(frame, f"🎙 {txt}", (24, h - 130), 26, (255, 255, 255),
                       bg=(8, 8, 40))
                break
        return frame

    def color_of(self, tid: int):
        t = self.team.get(tid)
        if t == "HOU":
            return TEAM_HOU
        if t == "DAL":
            return TEAM_DAL
        if t == "REF":
            return (90, 90, 90)
        return PALETTE[tid % len(PALETTE)]

    def label_of(self, tid: int) -> str:
        t = self.team.get(tid)
        return f"#{tid}·{t}" if t in ("HOU", "DAL") else f"#{tid}"

    # —— 查询 ——
    def players_at(self, t: float) -> list[dict]:
        ms = int(t * 1000)
        i = np.searchsorted(self.ts_sorted, ms)
        for j in (min(i, len(self.ts_sorted) - 1), max(i - 1, 0)):
            if abs(self.ts_sorted[j] - ms) <= 200:  # 200ms 容差
                return self.tracks[self.ts_sorted[j]]
        return []

    def active_event(self, t: float, win: float = 1.8):
        best, bd = None, 9e9
        for e in self.events:
            c = abs(e["t"][0] - t)
            if c < win and c < bd:
                best, bd = e, c
        return best

    # —— 焦点模式(MVP v0.1 用户反馈:标注太多找不到重点)——
    focus_mode = True  # 类属性开关;CLI --no-focus 关闭(全量标注模式)

    def focus_ids(self, t: float, win: float = 3.0) -> set:
        """t±win 内最近事件的 actors;无事件时空集(=全部淡化)"""
        e = self.active_event(t, win=win)
        if not e or not e.get("actors"):
            return set()
        return {a[-1] for a in e["actors"]}

    # —— 图层 ——
    def draw_tail(self, frame, t: float):
        h, w = frame.shape[:2]
        now_ms = int(t * 1000)
        live = {p["id"] for p in self.players_at(t)}
        keep = self.focus_ids(t) if self.focus_mode else live  # 焦点模式:只画 actors 尾迹
        hist = {p["id"]: [] for p in self.players_at(t) if p["id"] in keep}
        for ms in self.ts_sorted[::-1]:
            if now_ms - ms > TAIL_SEC * 1000:
                break
            for p in self.tracks[ms]:
                if p["id"] in hist:
                    hp = _hip(p)
                    if hp:
                        hist[p["id"]].append(hp)
        for pid, pts in hist.items():
            if len(pts) < 3:
                continue
            pts = pts[::-1][-TAIL_MAXPTS:]
            col = self.color_of(pid)
            for k in range(1, len(pts)):
                c = tuple(int(v * (1 - k / len(pts) * 0.65)) for v in col)
                cv2.line(frame, tuple(map(int, pts[k - 1])), tuple(map(int, pts[k])), c, 2, cv2.LINE_AA)
            if len(pts) >= 2:  # 末端箭头=移动方向（速度矢量）
                d = np.array(pts[-1]) - np.array(pts[-3] if len(pts) > 3 else pts[-2])
                n = np.linalg.norm(d)
                if n > 6:
                    u = d / n
                    tip = np.array(pts[-1]) + u * 46
                    cv2.arrowedLine(frame, tuple(map(int, pts[-1])), tuple(map(int, tip)), col, 3,
                                    cv2.LINE_AA, tipLength=0.35)
        return frame

    def draw_markers(self, frame, t: float):
        focus = self.focus_ids(t) if self.focus_mode else None
        for p in self.players_at(t):
            x1, y1, x2, y2 = [int(v) for v in p["bbox"]]
            col = self.color_of(p["id"])
            if focus is not None and p["id"] not in focus:
                # 非焦点:4px 淡色圆点,无标签——保留"场上有人"的最低信息量
                cv2.circle(frame, ((x1 + x2) // 2, y2), 4, tuple(int(v * 0.55) for v in col), 1, cv2.LINE_AA)
                continue
            cv2.circle(frame, ((x1 + x2) // 2, y2), 7, col, 2, cv2.LINE_AA)
            put_cn(frame, self.label_of(p["id"]), (x1, max(0, y1 - 30)), 20,
                   (255, 255, 255), bg=(20, 20, 20))
        return frame

    def draw_event(self, frame, t: float, phase: str):
        e = self.active_event(t)
        if not e:
            return frame
        et = e["t"][0]
        age = t - et
        # 金框脉冲（事件前后 1.8s）
        for act in e.get("actors", [])[:1]:
            p = next((x for x in self.players_at(et) if x["id"] == act[-1]), None)
            if p:
                x1, y1, x2, y2 = [int(v) for v in p["bbox"]]
                pad = 6 + int(4 * abs(np.sin(age * 6)))
                cv2.rectangle(frame, (x1 - pad, y1 - pad), (x2 + pad, y2 + pad), EVENT_GOLD, 3)
        # 中文事件卡（lower-third）
        name = "命中!" if e.get("make") else "出手"
        card = f"{name}  conf={e.get('conf', 0):.2f}  {e.get('verify', '')}"
        if e.get("zone"):
            card += f"  {e['zone']}"
        h, w = frame.shape[:2]
        put_cn(frame, card, (24, h - 190), 26, EVENT_GOLD if e.get("make") else (255, 255, 255),
               bg=(10, 10, 10))
        if phase == "freeze":
            put_cn(frame, "⏸ 战术定格 · 轨迹=近2.5秒跑位", (24, h - 235), 22, (180, 220, 255),
                   bg=(10, 10, 10))
        return frame

    def render(self, frame: np.ndarray, t: float, phase: str = "normal") -> np.ndarray:
        f = frame.copy()
        if phase == "normal":
            self.draw_tail(f, t)
            self.draw_markers(f, t)
            self.draw_event(f, t, phase)
        else:  # freeze/slow：分层浮现（轨迹→标记→卡片→弹道扇形）
            self.draw_tail(f, t)
            self.draw_markers(f, t)
            self.draw_event(f, t, phase)
            self.draw_shot_fan(f, frame, t)
        self.draw_narration(f, t)
        return f

    # —— P1-3 物理弹道定格（世界模型创意的物理引擎落地，见 docs/research/02）——
    def _calib(self):
        if getattr(self, "_calibr", None) is None:
            import sys
            sys.path.insert(0, str(ROOT / "cv"))
            from spatial.calibrator import CourtCalibrator
            self._calibr = CourtCalibrator(
                str(ROOT / "_annot" / "spatial" / "court_kpt.pt"), imgsz=1280, device="cpu")
        return self._calibr

    def fan_geometry(self, raw_frame: np.ndarray, t: float):
        """返回 (release_px, hoop_px, dist_ft, H) 或 None（任一质量门不过）。

        结果按 t 缓存：RANSAC 随机性会让边缘帧（n_mapped≈5-6）两次标定一过一败，
        预检（选定格事件）与渲染必须用同一次结果——预检即权威。
        """
        key = round(t, 2)
        if not hasattr(self, "_fan_cache"):
            self._fan_cache: dict[float, object] = {}
        if key in self._fan_cache:
            return self._fan_cache[key]
        geo = self._fan_geometry_uncached(raw_frame, t)
        self._fan_cache[key] = geo
        return geo

    def _fan_geometry_uncached(self, raw_frame: np.ndarray, t: float):
        e = self.active_event(t)
        if not e or not e.get("actors"):
            return None
        res = self._calib().calibrate_keypoints(raw_frame)
        # 质量门：ok 且 n_mapped≥6（4-5 点 RANSAC 易"假完美"，远端外推崩——实测案例篮筐投到画面外 7700px）
        if not res.ok or res.h is None or res.n_mapped < 6:
            return None
        H = np.array(res.h, dtype=np.float64)
        Hi = np.linalg.inv(H)
        hoop_w = np.array([25.0, 5.25, 1.0])
        v = Hi @ hoop_w
        hoop_px = v[:2] / v[2]
        h_img, w_img = raw_frame.shape[:2]
        if not (0 < hoop_px[0] < w_img and 0 < hoop_px[1] < h_img):
            return None
        p = next((x for x in self.players_at(e["t"][0]) if x["id"] == e["actors"][0][-1]), None)
        if p is None:
            return None
        x1, y1, x2, y2 = p["bbox"]
        foot = np.array([(x1 + x2) / 2, y2, 1.0])
        fw = H @ foot
        fw = fw[:2] / fw[2]
        dist_ft = float(np.hypot(*(fw - hoop_w[:2])))
        if not (3 < dist_ft < 36):
            return None
        rel = np.array([(x1 + x2) / 2, y1 + (y2 - y1) * 0.18])
        return rel, hoop_px, dist_ft, H

    def draw_shot_fan(self, f: np.ndarray, raw_frame: np.ndarray, t: float):
        """定格帧上：出手点→近端篮筐(25,5.25) 蒙特卡洛抛物线扇形 + 联盟基线命中率条。

        诚实边界（SOUL）：扇形为物理示意（抛物线族），概率取联盟基线均值非本场 xFG；
        标定质量不过/出手者不在画面 → 静默跳过（无证据不画）。
        """
        e = self.active_event(t)
        geo = self.fan_geometry(raw_frame, e["t"][0]) if e else None
        if geo is None:
            return f
        rel, hoop_px, dist_ft, H = geo
        h_img, w_img = f.shape[:2]
        # 蒙特卡洛抛物线扇形（控制点=中点上方+横向扰动）
        mid = (rel + hoop_px) / 2
        base_h = np.hypot(*(hoop_px - rel)) * 0.55 + 60
        rng = np.random.default_rng(7)
        for i in range(16):
            dx = rng.normal(0, np.hypot(*(hoop_px - rel)) * 0.045)
            apex = (mid[0] + dx, mid[1] - base_h * rng.normal(1.0, 0.06))
            pts = []
            for a in np.linspace(0, 1, 24):
                x = (1 - a) ** 2 * rel[0] + 2 * (1 - a) * a * apex[0] + a ** 2 * hoop_px[0]
                y = (1 - a) ** 2 * rel[1] + 2 * (1 - a) * a * apex[1] + a ** 2 * hoop_px[1]
                pts.append((int(x), int(y)))
            col = (255, 235, 160) if i < 3 else (200, 200, 200)
            cv2.polylines(f, [np.array(pts)], False, col, 1, cv2.LINE_AA)
        cv2.circle(f, tuple(int(v) for v in hoop_px), 6, EVENT_GOLD, 2, cv2.LINE_AA)
        # 联盟基线命中率（公开常识值，非本场 xFG——标签明示）
        base = 0.36 if e.get("zone") == "three_out" or dist_ft > 23.7 else (
            0.65 if dist_ft < 4 else 0.45 if dist_ft < 14 else 0.42)
        bar_w = 220
        put_cn(f, f"轨迹预测扇形·物理示意 ｜ 出手距离≈{dist_ft:.0f}英尺 联盟基线≈{base:.0%}",
               (24, h_img - 140), 22, (255, 255, 255), bg=(10, 10, 10))
        cv2.rectangle(f, (24, h_img - 112), (24 + bar_w, h_img - 98), (60, 60, 60), -1)
        cv2.rectangle(f, (24, h_img - 112), (24 + int(bar_w * base), h_img - 98), EVENT_GOLD, -1)
        return f


def build_timeline(t0: float, t1: float, events: list[dict], fps: float,
                   freeze_events: list[dict]) -> list[tuple[float, str]]:
    """输出帧序列 [(src_t, phase)]。定格节奏：e-1.6s 常速 → e 定格0.9s → 0.5x 至 e+1.2s → 常速。"""
    out, t, step = [], t0, 1.0 / fps
    freezes = sorted((e["t"][0] for e in freeze_events))
    while t < t1:
        out.append((t, "normal"))
        nxt = next((f for f in freezes if t < f - 1.6 <= t + step), None)
        if nxt:
            for k in range(1, int(0.9 * fps) + 1):        # 定格 0.9s
                out.append((nxt, "freeze"))
            s = nxt
            while s < nxt + 1.2:                          # 0.5x 慢放
                s += step * 0.5
                out.append((s, "slow"))
            t = nxt + 1.2
        t += step
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--t0", type=float, default=None)
    ap.add_argument("--t1", type=float, default=None)
    ap.add_argument("--freeze-top", type=int, default=2, help="对置信度最高 N 个事件做定格回放")
    ap.add_argument("--out", default=None)
    a = ap.parse_args()

    run = Path(a.run_dir)
    R = OverlayRenderer(run)
    evs = [e for e in R.events if e.get("conf", 0) >= 0.6]
    t0 = a.t0 if a.t0 is not None else max(0.0, min(e["t"][0] for e in evs) - 4) if evs else R.ts_sorted[0] / 1000
    t1 = a.t1 if a.t1 is not None else t0 + 20
    # 冻结候选：窗口内 conf 降序；逐个预检弹道几何（标定 n≥6+篮筐在画面内），
    # 不通过的自动让位次优——防"4 点假完美拟合把篮筐外推到画面外"的困难案例毁掉定格效果
    freeze = []
    if a.freeze_top:
        cands = sorted([e for e in evs if t0 <= e["t"][0] <= t1], key=lambda e: -e["conf"])
        probe = cv2.VideoCapture(R.meta["video_path"])
        for e in cands:
            if len(freeze) >= a.freeze_top:
                break
            probe.set(cv2.CAP_PROP_POS_MSEC, e["t"][0] * 1000)
            ok, fr = probe.read()
            if ok and R.fan_geometry(fr, e["t"][0]) is not None:
                freeze.append(e)
        probe.release()
        if not freeze:  # 几何门全灭 → 按 conf 兜底定格（扇形层自动不画）
            freeze = cands[:a.freeze_top]

    cap = cv2.VideoCapture(R.meta["video_path"])
    fps = cap.get(cv2.CAP_PROP_FPS) or 25
    W, H = int(cap.get(3)), int(cap.get(4))
    out_dir = ROOT / "artifacts" / "demos"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_mp4 = Path(a.out) if a.out else out_dir / f"demo_{run.name}_t{int(t0)}.mp4"
    tmp = out_mp4.with_suffix(".silent.mp4")
    vw = cv2.VideoWriter(str(tmp), cv2.VideoWriter_fourcc(*"mp4v"), fps, (W, H))

    tl = build_timeline(t0, t1, R.events, fps, freeze)
    print(f"[render] {len(tl)} 帧 ({t0:.1f}-{t1:.1f}s) 定格事件: {[f'{f:.1f}s' for f in sorted(x['t'][0] for x in freeze)]}")
    for src_t, phase in tl:
        cap.set(cv2.CAP_PROP_POS_MSEC, src_t * 1000)
        ok, fr = cap.read()
        if not ok:
            break
        vw.write(R.render(fr, src_t, phase))
    vw.release()
    cap.release()

    # 找回原声 + 定位到片段
    a0, a1 = t0 - 0.5, t1 + 0.5
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error",
                    "-ss", str(max(0, a0)), "-to", str(a1), "-i", R.meta["video_path"],
                    "-i", str(tmp), "-map", "1:v", "-map", "0:a?",
                    "-c:v", "libx264", "-preset", "fast", "-crf", "20",
                    "-c:a", "aac", "-shortest", str(out_mp4)], check=True)
    tmp.unlink(missing_ok=True)
    print(f"[render] ✅ {out_mp4} ({out_mp4.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
