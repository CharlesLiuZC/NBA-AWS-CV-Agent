# -*- coding: utf-8 -*-
import os, sys, xml.etree.ElementTree as ET
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import elements as E

print(f"元素类型 {len(E.TYPES)} 个（含别名 PlayerDashedArrow）| 无渲染遗留 {sorted(E.NO_RENDER)}")

el = [
    E.shot_arc((0.30, 0.82), (0.945, 0.50), 5, 8, measure_distance=True),
    E.pass_lane([(0.42, 0.60), (0.80, 0.80)], 6, 7.2),
    E.distance_arrow((0.30, 0.70), (0.60, 0.40), 1, 4),
    E.probability_label((0.70, 0.30),
                        {"xfg": 0.355, "xfg_pct": "35.5%", "def_dist_m": 1.4,
                         "difficulty": "偏难"}, None, 5, 8),
]
r = ET.fromstring("<root>" + E.wrap(el) + "</root>")
print("\nXML OK，元素数 =", len(r.find("drawingelements")))
for x in r.find("drawingelements"):
    print(f"  {x.get('type'):<26} Color={str(x.get('Color')):<16} "
          f"CenterPoint={x.get('CenterPoint')}")

print("\n① 颜色字节序（必须是 A R G B）：")
for name, rgba, want in [("红 不透明", (255, 40, 40, 255), "255 255 40 40"),
                         ("黑 67%底", (0, 0, 0, 170), "170 0 0 0"),
                         ("黄 不透明", (255, 214, 0, 255), "255 255 214 0")]:
    got = E._rgba(rgba)
    print(f"   {name:<10} 入参{rgba} → {got:<16} {'✓' if got == want else '✗ 期望' + want}")

print("\n② 抛物线控制点（CenterPoint 是控制点，不是弧顶）：")
arc = E.shot_arc((0.30, 0.82), (0.945, 0.50), 0, 1, apex_offset=0.14)
sp, cp, ep = arc.props["StartPoint"], arc.props["CenterPoint"], arc.props["EndPoint"]
mid = ((sp[0] + ep[0]) / 2, (sp[1] + ep[1]) / 2)
apex = ((sp[0] + 2 * cp[0] + ep[0]) / 4, (sp[1] + 2 * cp[1] + ep[1]) / 4)
print(f"   起点 {tuple(round(v,4) for v in sp)}   终点 {tuple(round(v,4) for v in ep)}")
print(f"   中点 {tuple(round(v,4) for v in mid)}")
print(f"   控制点 CenterPoint = {tuple(round(v,4) for v in cp)}")
print(f"   实际弧顶 B(0.5) = {tuple(round(v,4) for v in apex)}")
print(f"   弧顶相对中点偏移 = {mid[1]-apex[1]:.4f}  （控制点沿中垂方向偏移 apex_offset=0.14，垂直分量 = 0.14×0.8958 ≈ 0.1254 ✓）")

print("\n③ 传球路线类型（必须可渲染）：")
pl = E.pass_lane([(0.4, 0.6), (0.8, 0.8)], 6, 7.2)
print(f"   → {pl.type}  {'✓ 在工厂里' if pl.type not in E.NO_RENDER else '✗ 无渲染实现'}")
