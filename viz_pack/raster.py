# -*- coding: utf-8 -*-
"""viz_pack 栅格层 — 渲染计划 → RGBA 透明图层 PNG(视频叠加器的直接输入)。

纯 PIL 实现(cv2.putText 中文乱码的正规解法同样是 PIL;此处统一 PIL,构图零 cv2 依赖)。
所有几何来自 plan(px),本文件零事实读取。输出逐字节确定(无时间戳元数据)。
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

TEAM_RGB = {"HOU": (206, 17, 65), "DAL": (0, 83, 140), "REF": (90, 90, 90),
            "unknown": (200, 200, 200)}
PALETTE = [(206, 17, 65), (0, 83, 140), (60, 170, 250), (250, 200, 60),
           (150, 120, 240), (120, 220, 120), (200, 120, 200), (30, 200, 180)]
EVENT_GOLD = (30, 215, 255)
WHITE = (245, 245, 245)

# I-5: 徽标形状+颜色双编码,视觉不可混淆
BADGE_RGB = {"O": (46, 204, 113), "D": (52, 152, 219), "S": (230, 126, 34),
             "F": (155, 89, 182)}

_FONT_CACHE: dict[tuple, object] = {}


def pil_font(size: int, bold: bool = False):
    key = (size, bold)
    if key not in _FONT_CACHE:
        for cand in (("msyhbd.ttc", "msyh.ttc") if bold else ("msyh.ttc", "msyhbd.ttc", "simhei.ttf")):
            try:
                _FONT_CACHE[key] = ImageFont.truetype(f"C:/Windows/Fonts/{cand}", size)
                break
            except OSError:
                continue
        else:
            _FONT_CACHE[key] = ImageFont.load_default()
    return _FONT_CACHE[key]


def team_color(team: str | None, pid: str = "") -> tuple:
    if team in TEAM_RGB and team not in ("unknown",):
        return TEAM_RGB[team]
    try:
        idx = int(pid.split("_")[-1])
    except ValueError:
        idx = 0
    return PALETTE[idx % len(PALETTE)]


def badge_style(badge: str | None) -> tuple[tuple, str]:
    return BADGE_RGB.get(badge, (200, 200, 200)), {
        "O": "ellipse", "D": "rect", "S": "tri", "F": "diamond"}.get(badge, "ellipse")


# ── 基元(全部写 RGBA 直出,不做画布混合) ────────────────────────────────────

def _chip(dr: ImageDraw.ImageDraw, text: str, org: tuple, size: int = 20,
          fg=WHITE, bg=(15, 15, 15, 200), pad=6):
    x, y = org
    f = pil_font(size)
    w = int(f.getlength(text)) + pad * 2
    h = size + pad * 2 - 2
    dr.rectangle([x, y, x + w, y + h], fill=bg)
    dr.text((x + pad, y + pad - 3), text, font=f, fill=fg + (255,))
    return x + w, y + h


def _badge_mark(dr: ImageDraw.ImageDraw, badge: str | None, xy: tuple, r: int = 7):
    """徽标形状标记(I-5):O=圆 D=方 S=三角 F=菱。"""
    color, shape = badge_style(badge)
    x, y = xy
    fill = color + (255,)
    if shape == "ellipse":
        dr.ellipse([x - r, y - r, x + r, y + r], outline=fill, width=3)
    elif shape == "rect":
        dr.rectangle([x - r, y - r, x + r, y + r], outline=fill, width=3)
    elif shape == "tri":
        dr.polygon([(x, y - r), (x - r, y + r), (x + r, y + r)], outline=color, width=3)
    else:
        dr.polygon([(x, y - r), (x + r, y), (x, y + r), (x - r, y)], outline=fill, width=3)


def _banner(dr: ImageDraw.ImageDraw, w: int, badge: str):
    """I-5:REHEARSAL 常驻横幅(每张图层都带,合成后仍可辨)。"""
    if badge != "REHEARSAL":
        return
    dr.rectangle([0, 0, w, 34], fill=(240, 190, 20, 215))
    dr.text((14, 5), "REHEARSAL · 排练数据 · 非正式验收", font=pil_font(20, True),
            fill=(40, 30, 0, 255))


# ── 单状态 → RGBA 图层 ──────────────────────────────────────────────────────

def raster_state(state: dict, size: tuple[int, int], run_badge: str = "REHEARSAL") -> Image.Image:
    w, h = size
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    dr = ImageDraw.Draw(img, "RGBA")
    kinds = []
    cap_lines: dict[int, str] = {}

    for l in state.get("layers") or []:
        kind = l["kind"]
        if kind not in kinds:
            kinds.append(kind)
        badge = l.get("badge")
        if kind == "tail":
            pts = [tuple(p) for p in l.get("points_px") or []]
            if len(pts) >= 2:
                n = len(pts)
                for k in range(1, n):
                    fade = int(255 * (0.35 + 0.65 * k / n))
                    dr.line([pts[k - 1], pts[k]], fill=EVENT_GOLD + (fade,), width=3)
                for a in pts[:: max(1, n // 8)]:
                    dr.ellipse([a[0] - 2, a[1] - 2, a[0] + 2, a[1] + 2], fill=EVENT_GOLD + (200,))
        elif kind == "marker":
            x, y = l["xy"]
            col = team_color(l.get("team"), l.get("pid", ""))
            r = 8
            dr.ellipse([x - r, y - r, x + r, y + r], outline=col + (255,), width=4)
            if l.get("possessor_ring"):
                dr.ellipse([x - r - 7, y - r - 7, x + r + 7, y + r + 7],
                           outline=EVENT_GOLD + (255,), width=3)
            chip_org = (x + r + 4, max(0, y - 30))
            _chip(dr, f"{l.get('label', '')}", chip_org, 18,
                  fg=WHITE, bg=(15, 15, 15, 190))
            if badge:
                # 徽标挂在标签右侧(I-5 双编码),不遮脚点队伍环
                fx = pil_font(18)
                chip_w = int(fx.getlength(str(l.get('label', '')))) + 12
                _badge_mark(dr, badge, (chip_org[0] + chip_w + 10, chip_org[1] + 12), r=5)
        elif kind == "event":
            x, y = l["xy"]
            pad = 10
            dr.ellipse([x - pad, y - pad, x + pad, y + pad], outline=EVENT_GOLD + (255,), width=4)
        elif kind == "corridor":
            pts = [tuple(p) for p in l.get("points_px") or []]
            if len(pts) >= 2:
                hw = float(l.get("half_width_px") or 40)
                for off in (-hw, hw):
                    dr.line([(p[0], p[1] + off) for p in pts], fill=(230, 126, 34, 180), width=3)
                dr.line(pts, fill=(230, 126, 34, 230), width=4)
                for p in pts:
                    dr.ellipse([p[0] - 4, p[1] - 4, p[0] + 4, p[1] + 4],
                               fill=(230, 126, 34, 255))
        elif kind == "time_band":
            _raster_time_band(dr, l, w, h)
        elif kind == "caption":
            cap_lines[int(l.get("line", 1))] = l.get("text", "")
        elif kind == "end_card":
            _raster_end_card(dr, l, w, h)

    # 字幕统一画底部(≤2 行,V8)
    y0 = h - 100
    for line_no in sorted(cap_lines)[:2]:
        text = cap_lines[line_no]
        f = pil_font(26)
        tw = int(f.getlength(text)) + 20
        x0 = 24
        dr.rectangle([x0, y0 - 6, x0 + tw, y0 + 38], fill=(10, 10, 10, 200))
        dr.text((x0 + 10, y0), text, font=f, fill=WHITE + (255,))
        y0 += 48

    _banner(dr, w, run_badge)
    return img


def _raster_time_band(dr: ImageDraw.ImageDraw, l: dict, w: int, h: int):
    """中性区间带:横条 widget,区间端点按 [-2s,2s] 映射;零线标出;不画先后结论。"""
    rng = l.get("range_s") or [0, 0]
    lo, hi = float(rng[0]), float(rng[1])
    x0, x1 = int(w * 0.28), int(w * 0.72)
    y = h - 150

    def tx(v: float) -> float:
        return x0 + (x1 - x0) * (v + 2.0) / 4.0

    dr.rectangle([x0 - 2, y - 8, x1 + 2, y + 8], fill=(60, 60, 60, 180))
    bx0, bx1 = sorted((tx(lo), tx(hi)))
    dr.rectangle([bx0, y - 8, bx1, y + 8], fill=(230, 126, 34, 220))
    zx = tx(0.0)
    dr.line([(zx, y - 16), (zx, y + 16)], fill=WHITE + (230,), width=2)
    label = f"{l.get('band_kind', 'band')} [{lo:g}, {hi:g}]s" + (" 跨零" if l.get("zero_cross") else "")
    _chip(dr, label, (x0, y - 44), 18, fg=(230, 126, 34), bg=(15, 15, 15, 190))


def _raster_end_card(dr: ImageDraw.ImageDraw, l: dict, w: int, h: int):
    dr.rectangle([0, 0, w, h], fill=(8, 10, 18, 235))
    f1 = pil_font(44, True)
    msg = l.get("product_line") or ""
    dr.text((w / 2 - f1.getlength(msg) / 2, h * 0.36), msg, font=f1, fill=WHITE + (255,))
    badges = l.get("badges") or {}
    legend = "  ".join(f"{k}:{v}" for k, v in sorted(badges.items()) if v)
    _chip(dr, f"来源徽标  {legend}", (w / 2 - 140, h * 0.52), 22, fg=(160, 160, 160))
    _chip(dr, "O=观测 D=派生 S=情景 F=官方", (w / 2 - 140, h * 0.52 + 40), 18, fg=(120, 120, 120))


# ── 整包落盘 ────────────────────────────────────────────────────────────────

def rasterize(plan: dict, pack_dir: Path, size: tuple[int, int],
              run_badge: str = "REHEARSAL") -> list[Path]:
    """states → overlay/f%05d.png + overlay/playlist.ffconcat + overlay/index.csv。"""
    overlay_dir = Path(pack_dir) / "overlay"
    overlay_dir.mkdir(parents=True, exist_ok=True)
    files: list[Path] = []
    lines = ["ffconcat version 1.0"]
    csv = ["seq,state_id,source_t_s,duration_s,file"]
    for i, st in enumerate(plan["states"]):
        img = raster_state(st, size, run_badge)
        name = f"f{i:05d}.png"
        p = overlay_dir / name
        img.save(p, compress_level=6)
        files.append(p)
        dur = max(float(st.get("duration_s") or 0.2), 0.04)
        lines.append(f"file '{name}'")
        lines.append(f"duration {dur:.3f}")
        csv.append(f"{i},{st['state_id']},{st.get('source_t', 0)},{dur:.3f},{name}")
    # ffconcat 末行重复最后一个 file(concat demuxer 要求,末 duration 才生效)
    if plan["states"]:
        lines.append(f"file 'f{len(plan['states']) - 1:05d}.png'")
    (overlay_dir / "playlist.ffconcat").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (overlay_dir / "index.csv").write_text("\n".join(csv) + "\n", encoding="utf-8")
    return files


def write_filter_graph(pack_dir: Path, src_name: str = "SRC.mp4"):
    """给视频叠加器/剪辑软件的现成合成配方(ffmpeg 双出口之一)。"""
    overlay_dir = Path(pack_dir) / "overlay"
    recipe = f"""# viz_pack 叠加合成配方(FFmpeg;OBS/Resolve 亦可将 overlay/ 作为媒体轨道直接载入)
# 方式A:图层序列整段合成(透明 PNG 由 ffconcat 按源时间驻留)
ffmpeg -y -i "{src_name}" -f concat -safe 0 -i overlay/playlist.ffconcat ^
  -filter_complex "[0:v][1:v]overlay=0:0:shortest=0" -map 0:a? -c:v libx264 -crf 20 -c:a aac packed.mp4
# 方式B:直播叠加器(OBS)→ 添加"图像序列"媒体源指向 overlay/playlist.ffconcat,时基即 index.csv
# 图层时间轴见 overlay/index.csv(seq,state_id,source_t_s,duration_s,file)
"""
    (overlay_dir / "filter_graph.txt").write_text(recipe, encoding="utf-8")
