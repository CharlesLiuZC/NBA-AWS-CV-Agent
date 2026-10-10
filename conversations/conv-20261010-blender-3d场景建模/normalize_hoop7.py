# -*- coding: utf-8 -*-
"""篮筐归一化 v7: 环平面校平 + 朝向对齐(板面正对-Z球场) + 环心枢轴烘焙"""
import bpy, json, math
from mathutils import Vector, Matrix

SRC = r"C:\Users\Charles\Desktop\irving_work\hoop\篮筐.glb"
OUT = r"C:\Users\Charles\Desktop\NBA-WebGL-Complete-20261010\artifacts\hoop_v1\hoop_web.glb"
RIM_H = 3.048

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=SRC)
obj = next(o for o in bpy.context.scene.objects if o.type == "MESH")
bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
bpy.context.view_layer.update()

mesh = obj.data
verts = [Vector(v.co) for v in mesh.vertices]  # 已烘焙, 即世界坐标
zs = [v.z for v in verts]
minz, maxz = min(zs), max(zs)
H = maxz - minz

# ---- 1) 真环带: [0.74,0.86]H 窗口内 空心度x点数 最大的水平带 (板上方框在59%区, 排除) ----
best_band = None
zt = minz + 0.86 * H
while zt > minz + 0.74 * H:
    cand = [v for v in verts if abs(v.z - zt) <= 0.008]
    if len(cand) >= 30:
        nc = len(cand)
        bx = sum(q.x for q in cand) / nc; by = sum(q.y for q in cand) / nc
        rr = sorted(((q.x - bx) ** 2 + (q.y - by) ** 2) ** 0.5 for q in cand)
        r95 = rr[int(nc * 0.95)]
        hol = sum(1 for q in rr if q < 0.35 * r95) / nc
        sc = hol * nc
        if best_band is None or sc > best_band["score"]:
            best_band = {"score": sc, "z": zt, "pts": cand}
    zt -= 0.004
band = best_band["pts"]
ring_z = best_band["z"]
n0 = len(band)
cx = sum(p.x for p in band) / n0
cy = sum(p.y for p in band) / n0
ring_pts = [p for p in band if 0.04 < ((p.x - cx) ** 2 + (p.y - cy) ** 2) ** 0.5 < 0.12]
info = {"ring_band_n": n0, "ring_pts": len(ring_pts), "ring_z_frac": round((ring_z - minz) / H, 3)}

# ---- 2) 环平面 SVD 拟合 → 法线对齐 +Z (校平) ----
import numpy as np
arr = np.array([[p.x, p.y, p.z] for p in ring_pts])
com = arr.mean(axis=0)
centered = arr - com
cov = centered.T @ centered
eigvals, eigvecs = np.linalg.eigh(cov)
normal = Vector(eigvecs[:, 0]).normalized()
if normal.z < 0:
    normal = -normal
tilt_deg = math.degrees(math.acos(max(-1, min(1, normal.z))))
info["ring_tilt_deg"] = round(tilt_deg, 2)
if tilt_deg > 0.05:
    q = normal.rotation_difference(Vector((0, 0, 1)))
    obj.rotation_euler.rotate(q)
    bpy.context.view_layer.update()

# ---- 3) 朝向: 板面法线(-X, 背离+X立柱) → 转到 +Y(导出后=页面-Z 正对球场) ----
obj.rotation_euler.rotate(Matrix.Rotation(math.radians(-90), 3, 'Z'))
bpy.context.view_layer.update()

# ---- 4) 重测环心/地板, 定标 S, 环心→(0,0,3.048), 地板→0 ----
mw = obj.matrix_world
rverts = [mw @ v for v in [Vector(v.co) for v in obj.data.vertices]]
zs2 = [v.z for v in rverts]
minz2, maxz2 = min(zs2), max(zs2)
best2 = None
zt2 = minz2 + 0.86 * (maxz2 - minz2)
while zt2 > minz2 + 0.74 * (maxz2 - minz2):
    cand = [v for v in rverts if abs(v.z - zt2) <= 0.008]
    if len(cand) >= 30:
        nc = len(cand)
        bx = sum(q.x for q in cand) / nc; by = sum(q.y for q in cand) / nc
        rr = sorted(((q.x - bx) ** 2 + (q.y - by) ** 2) ** 0.5 for q in cand)
        r95 = rr[int(nc * 0.95)]
        hol = sum(1 for q in rr if q < 0.35 * r95) / nc
        if best2 is None or hol * nc > best2[0]:
            best2 = (hol * nc, zt2, cand)
    zt2 -= 0.004
band2 = best2[2]
cx2 = sum(p.x for p in band2) / len(band2)
cy2 = sum(p.y for p in band2) / len(band2)
rz2 = sum(p.z for p in band2) / len(band2)
S = RIM_H / (rz2 - minz2)
obj.scale = (S, S, S)
bpy.context.view_layer.update()
mw = obj.matrix_world
rc = mw @ Vector((cx2, cy2, rz2))
obj.location -= Vector((rc.x, rc.y, rc.z - RIM_H))
bpy.context.view_layer.update()
info.update({"scale": round(S, 4),
             "ring_dia_m": round(2 * 0.18 * S, 3),
             "floor_check": round(minz2 * S + obj.location.z, 4)})

# ---- 5) 枢轴移到环心(页面旋转以环心为轴) ----
bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
bpy.context.scene.cursor.location = (0, 0, RIM_H)
bpy.ops.object.origin_set(type="ORIGIN_CURSOR")
info["pivot"] = [0, 0, RIM_H]

bpy.ops.object.select_all(action="SELECT")
bpy.ops.export_scene.gltf(filepath=OUT, export_format="GLB", use_selection=True, export_animations=False)
info["export"] = OUT
print(json.dumps(info, ensure_ascii=False))
