# -*- coding: utf-8 -*-
"""按官方尺寸渲染球场标注模板: 全景标注图(HD) + 30队地板配色变体 -> annotation/
坐标: court_spec.json (origin=左底线外角, X 0->94 ft, Y 0->50 ft), 50 px/ft
"""
import sys, json, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from common import ROOT, log

SPEC = json.loads((ROOT / "annotation" / "court_spec.json").read_text(encoding="utf-8"))
OUT = ROOT / "annotation"
PX = 50  # px per ft

TEAM_COLORS = {
    "ATL": ("#C8102E", "#002B5C"), "BOS": ("#007A33", "#BA9653"), "BKN": ("#111111", "#FFFFFF"),
    "CHA": ("#1D1160", "#00788C"), "CHI": ("#CE1141", "#111111"), "CLE": ("#860038", "#FDBB30"),
    "DAL": ("#00538C", "#002B5E"), "DEN": ("#0E2240", "#FEC524"), "DET": ("#C8102E", "#1D42BA"),
    "GSW": ("#1D428A", "#FFC72C"), "HOU": ("#CE1141", "#111111"), "IND": ("#002D62", "#FDBB30"),
    "LAC": ("#C8102E", "#1D428A"), "LAL": ("#552583", "#FDB927"), "MEM": ("#5D76A9", "#12173F"),
    "MIA": ("#98002E", "#F9A01B"), "MIL": ("#00471B", "#EEE1C6"), "MIN": ("#0C2340", "#236192"),
    "NOP": ("#0C2340", "#C8102E"), "NYK": ("#006BB6", "#F58426"), "OKC": ("#007AC1", "#EF3B24"),
    "ORL": ("#0077C0", "#C4CED4"), "PHI": ("#006BB6", "#ED174C"), "PHX": ("#1D1160", "#E56020"),
    "POR": ("#E03A3E", "#111111"), "SAC": ("#5A2D81", "#63727A"), "SAS": ("#000000", "#C4CED4"),
    "TOR": ("#CE1141", "#111111"), "UTA": ("#002B5C", "#00471B"), "WAS": ("#002B5C", "#E31837"),
}

def draw(ax, floor, secondary, with_dims=False):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle, Circle, Arc
    e = SPEC["elements"]
    ax.set_facecolor("#202020")
    ax.add_patch(Rectangle((0, 0), 94, 50, facecolor=floor, edgecolor="white", lw=3))
    lw = 2
    import math
    theta_3pt = math.degrees(math.atan2(22, math.sqrt(23.75**2 - 22**2)))  # 67.9°: 弧与底角直线交点
    for side in ("left", "right"):
        m = (lambda x: x) if side == "left" else (lambda x: 94 - x)
        sgn = 1 if side == "left" else -1
        ax.add_patch(Rectangle((m(0), 17), m(19) - m(0) if side == "right" else 19, 16,
                     fill=False, edgecolor="white", lw=lw))
        bx = m(5.25)
        ax.add_patch(Circle((bx, 25), 0.75, fill=False, edgecolor="#FF8C00", lw=lw + 1))
        ax.plot([m(4), m(4)], [22, 28], color="white", lw=lw + 1)
        ax.plot([m(19), m(19)], [22, 28], color="white", lw=lw)
        ax.add_patch(Circle((m(19), 25), 6, fill=False, edgecolor="white", lw=lw))
        # 合理冲撞区: 朝场内 4ft 半圆
        ax.add_patch(Arc((bx, 25), 8, 8, theta1=-90 if side == "left" else 90,
                         theta2=90 if side == "left" else 270, edgecolor="white", lw=lw))
        # 三分弧: 与底角直线相接 (±67.9°)
        if side == "left":
            ax.add_patch(Arc((bx, 25), 23.75 * 2, 23.75 * 2, theta1=-theta_3pt, theta2=theta_3pt,
                             edgecolor="white", lw=lw))
            ax.plot([0, 14], [3, 3], color="white", lw=lw)
            ax.plot([0, 14], [47, 47], color="white", lw=lw)
        else:
            ax.add_patch(Arc((bx, 25), 23.75 * 2, 23.75 * 2, theta1=180 - theta_3pt,
                             theta2=180 + theta_3pt, edgecolor="white", lw=lw))
            ax.plot([94, 80], [3, 3], color="white", lw=lw)
            ax.plot([94, 80], [47, 47], color="white", lw=lw)
        # 罚球格(禁区沿空位格): x=7,9,12,14,17,19 处 2ft 格
        for gx in (7, 9, 12, 14, 17, 19):
            ax.plot([m(gx), m(gx)], [17, 19], color="white", lw=lw - 1)
            ax.plot([m(gx), m(gx)], [31, 33], color="white", lw=lw - 1)
    ax.plot([47, 47], [0, 50], color="white", lw=lw)
    ax.add_patch(Circle((47, 25), 6, fill=False, edgecolor="white", lw=lw))
    if with_dims:
        ax.annotate("94 ft", (47, -3), ha="center", color="yellow", fontsize=16)
        ax.annotate("50 ft", (-4, 25), rotation=90, va="center", color="yellow", fontsize=16)
        ax.annotate("paint 16x19ft", (9.5, 14), ha="center", color="yellow", fontsize=10)
        ax.annotate("3PT 23.75ft\n(corner 22ft, 14ft long)", (24, 6), color="yellow", fontsize=10)
        ax.annotate("restricted 4ft", (12, 25), ha="center", color="yellow", fontsize=9)
        ax.annotate("midcourt", (47, 52), ha="center", color="yellow", fontsize=12)
        ax.annotate("basket @5.25ft", (5.25, 38), ha="center", color="yellow", fontsize=9)
        ax.annotate("FT circle r=6", (19, 33), ha="center", color="yellow", fontsize=9)
    ax.set_xlim(-8, 102)
    ax.set_ylim(-6, 56)
    ax.set_aspect("equal")
    ax.axis("off")

def main():
    (OUT / "courts").mkdir(parents=True, exist_ok=True)
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(19, 11), dpi=140)
    draw(ax, "#C9A15A", "#FFFFFF", with_dims=True)
    fig.savefig(OUT / "court_template_hd.png", bbox_inches="tight", facecolor="#202020")
    plt.close(fig)
    log("[ok] court_template_hd.png")
    for abbr, (primary, second) in TEAM_COLORS.items():
        fig, ax = plt.subplots(figsize=(12.6, 7.4), dpi=110)
        draw(ax, primary, second)
        fig.savefig(OUT / "courts" / f"court_{abbr}.png", bbox_inches="tight", facecolor="#202020")
        plt.close(fig)
    log(f"[ok] 30 team courts -> {OUT / 'courts'}")

if __name__ == "__main__":
    main()
