# -*- coding: utf-8 -*-
"""篮筐归一化 v2: 环带几何检测(空心圆环截面)定环心, 以环高3.048m反解缩放, 烘焙导出"""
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
mx = obj.matrix_world
verts = [mx @ Vector(v.co) for v in mesh.vertices]
step = max(1, len(verts) // 60000)
verts = verts[::step]
zs = [v.z for v in verts]
minz, maxz = min(zs), max(zs)
H = maxz - minz

# ---- 环带检测: 自顶向下(跳过顶部8%计分牌区), 找第一个空心圆环截面 ----
BAND = 0.006
ring = None
z = maxz - 0.08 * H
bands_scanned = 0
while z > minz + 0.1 * H and ring is None and bands_scanned < 400:
    pts = [v for v in verts if abs(v.z - z) <= BAND]
    if len(pts) >= 24:
        n = len(pts)
        cx = sum(p.x for p in pts) / n; cy = sum(p.y for p in pts) / n
        rs = sorted(((p.x - cx) ** 2 + (p.y - cy) ** 2) ** 0.5 for p in pts)
        r95 = rs[int(n * 0.95)]; r50 = rs[n // 2]
        hollow = sum(1 for r in rs if r < 0.35 * r95) / n
        # 圆环: 主体在环带上(r50接近r95), 中心空(hollow低), 半径合理
        if 0.03 < r95 < 0.6 and hollow < 0.22 and r50 > 0.72 * r95:
            ring = {"z": z, "r95": r95, "cx": cx, "cy": cy, "n": n, "hollow": round(hollow, 3)}
    z -= BAND * 2; bands_scanned += 1

if ring is None:
    print(json.dumps({"error": "ring not found", "bands": bands_scanned}))
    raise SystemExit(1)

S = RIM_H / ring["z"]
info = {"ring_raw": {k: (round(v, 4) if isinstance(v, float) else v) for k, v in ring.items()},
        "scale": round(S, 4),
        "rim_outer_dia_scaled_m": round(2 * ring["r95"] * S, 3),
        "model_height_scaled_m": round(H * S, 3)}

# ---- 烘焙: 先清变换, 再缩放平移使 环心→(0,0,3.048) ----
bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
obj.scale = (S, S, S)
obj.location = (-ring["cx"] * S, -ring["cy"] * S, RIM_H - ring["z"] * S)
bpy.context.view_layer.update()
info["final_rim_z"] = round(ring["z"] * S + obj.location.z, 3)
info["floor_z"] = round(minz * S + obj.location.z, 3)

bpy.ops.object.select_all(action="SELECT")
bpy.ops.export_scene.gltf(filepath=OUT, export_format="GLB", use_selection=True, export_animations=False)
info["export"] = OUT
print(json.dumps(info, ensure_ascii=False))
