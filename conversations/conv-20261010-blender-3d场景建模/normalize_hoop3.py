# -*- coding: utf-8 -*-
"""篮筐归一化 v3: 篮板定位 → 板下窗口环检测 → 定标烘焙"""
import bpy, json
from mathutils import Vector

SRC = r"C:\Users\Charles\Desktop\irving_work\hoop\篮筐.glb"
OUT = r"C:\Users\Charles\Desktop\NBA-WebGL-Complete-20261010\artifacts\hoop_v1\hoop_web.glb"
RIM_H = 3.048

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=SRC)
obj = next(o for o in bpy.context.scene.objects if o.type == "MESH")
bpy.context.view_layer.update()
mesh = obj.evaluated_get(bpy.context.view_layer.depsgraph).to_mesh()
verts = [obj.matrix_world @ Vector(v.co) for v in mesh.vertices]
step = max(1, len(verts) // 200000)
verts = verts[::step]
zs = [v.z for v in verts]
minz, maxz = min(zs), max(zs)
H = maxz - minz
xs_all = [v.x for v in verts]
width = max(xs_all) - min(xs_all)
info = {"height_raw": round(H, 4), "width_raw": round(width, 4)}

BAND = 0.01
def band_stats(z):
    pts = [v for v in verts if abs(v.z - z) <= BAND]
    if len(pts) < 20:
        return None
    n = len(pts)
    cx = sum(p.x for p in pts) / n; cy = sum(p.y for p in pts) / n
    rs = sorted(((p.x - cx) ** 2 + (p.y - cy) ** 2) ** 0.5 for p in pts)
    r95 = rs[int(n * 0.95)]; r50 = rs[n // 2]
    hollow = sum(1 for r in rs if r < 0.35 * r95) / n
    bx = max(p.x for p in pts) - min(p.x for p in pts)
    return {"z": z, "n": n, "cx": cx, "cy": cy, "r95": r95, "r50": r50,
            "hollow": hollow, "width_x": bx}

# ---- 1) 篮板: 顶部35%内 X宽>55%模型宽 的最高实心带 ----
board_z = None
z = maxz - BAND
while z > maxz - 0.35 * H:
    st = band_stats(z)
    if st and st["width_x"] > 0.55 * width:
        board_z = z  # 持续下探找板底
        z -= BAND
        continue
    if board_z is not None and st and st["width_x"] < 0.4 * width:
        break  # 已离开板区
    z -= BAND
info["board_bottom_z"] = round(board_z, 4) if board_z else None

# ---- 2) 板底下方 0~0.3H 窗口: 空心环候选(诊断表) ----
cands = []
if board_z:
    z = board_z
    while z > board_z - 0.3 * H:
        st = band_stats(z)
        if st and st["n"] >= 24 and st["hollow"] < 0.25 and st["r50"] > 0.7 * st["r95"] \
           and 0.02 < st["r95"] < 0.25 and st["width_x"] < 0.7 * width:
            cands.append(st)
        z -= BAND * 2
info["ring_candidates"] = [
    {"z": round(c["z"], 4), "r95": round(c["r95"], 4), "n": c["n"], "hollow": round(c["hollow"], 3)}
    for c in cands[:14]]

if not cands:
    print(json.dumps({"error": "no ring candidates", **info}, ensure_ascii=False))
    raise SystemExit(1)

# 取窗口内最靠上且半径非平凡的环(过滤细杆: r95>0.03)
rim = next((c for c in cands if c["r95"] > 0.03), cands[0])
S = RIM_H / rim["z"]
info["chosen"] = {"z": round(rim["z"], 4), "r95": round(rim["r95"], 4)}
info["scale"] = round(S, 4)
info["rim_outer_dia_m"] = round(2 * rim["r95"] * S, 3)

# ---- 3) 烘焙 ----
bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
obj.scale = (S, S, S)
obj.location = (-rim["cx"] * S, -rim["cy"] * S, RIM_H - rim["z"] * S)
bpy.context.view_layer.update()
info["final_rim_z"] = round(rim["z"] * S + obj.location.z, 3)
info["floor_z"] = round(minz * S + obj.location.z, 3)
info["total_height_m"] = round(H * S, 3)

bpy.ops.object.select_all(action="SELECT")
bpy.ops.export_scene.gltf(filepath=OUT, export_format="GLB", use_selection=True, export_animations=False)
info["export"] = OUT
print(json.dumps(info, ensure_ascii=False))
