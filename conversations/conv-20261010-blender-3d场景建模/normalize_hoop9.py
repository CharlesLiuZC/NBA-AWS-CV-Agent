# -*- coding: utf-8 -*-
"""篮筐 v9: 顶点级矩阵直烘(校平+朝向+定标+环心归位) — 不依赖对象欧拉角语义"""
import bpy, json, math
import numpy as np
from mathutils import Vector, Matrix

SRC = r"C:\Users\Charles\Desktop\irving_work\hoop\篮筐.glb"
OUT = r"C:\Users\Charles\Desktop\NBA-WebGL-Complete-20261010\artifacts\hoop_v1\hoop_web.glb"
RIM_H = 3.048

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=SRC)
obj = next(o for o in bpy.context.scene.objects if o.type == "MESH")
bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

def verts_np():
    return np.array([list(v.co) for v in obj.data.vertices])

V = verts_np()
minz, maxz = V[:, 2].min(), V[:, 2].max()
H = maxz - minz

# ---- 1) 真环带: [0.74,0.86]H 内 空心度x点数 最大 ----
best = None
for zi in range(30):
    zt = minz + (0.86 - 0.12 * zi / 29) * H
    sel = V[np.abs(V[:, 2] - zt) <= 0.008]
    if len(sel) >= 30:
        c = sel[:, :2].mean(axis=0)
        r = np.sort(np.hypot(sel[:, 0] - c[0], sel[:, 1] - c[1]))
        hol = (r < 0.35 * r[int(len(r) * 0.95)]).mean()
        if best is None or hol * len(sel) > best[0]:
            best = (hol * len(sel), zt, sel)
_, ring_z, band = best
cx, cy = band[:, 0].mean(), band[:, 1].mean()
rp = band[(np.hypot(band[:, 0] - cx, band[:, 1] - cy) > 0.04) &
          (np.hypot(band[:, 0] - cx, band[:, 1] - cy) < 0.12)]
info = {"ring_frac": round((ring_z - minz) / H, 3), "ring_pts": len(rp)}

# ---- 2) 组合矩阵 M: 环面校平(法线→+Z) + 朝向(板面法线-X→+Y, 底座→-Y) ----
cov = (rp - rp.mean(axis=0)).T @ (rp - rp.mean(axis=0))
_, evec = np.linalg.eigh(cov)
n = Vector(evec[:, 0]).normalized()
if n.z < 0:
    n = -n
q = n.rotation_difference(Vector((0, 0, 1)))          # 校平
M = q.to_matrix().to_4x4()
M = Matrix.Rotation(math.radians(-90), 4, 'Z') @ M    # 前向→+Y(导出后页面-Z), 底座→-Y
obj.data.transform(M)
obj.data.update()

# ---- 3) 重测 + 定标 + 环心→(0,0,3.048), 底部→0 ----
V = verts_np()
mn, mx = V.min(axis=0), V.max(axis=0)
H2 = mx[2] - mn[2]
best2 = None
for zi in range(30):
    zt = mn[2] + (0.86 - 0.12 * zi / 29) * H2
    sel = V[np.abs(V[:, 2] - zt) <= 0.008]
    if len(sel) >= 30:
        c = sel[:, :2].mean(axis=0)
        r = np.sort(np.hypot(sel[:, 0] - c[0], sel[:, 1] - c[1]))
        hol = (r < 0.35 * r[int(len(r) * 0.95)]).mean()
        if best2 is None or hol * len(sel) > best2[0]:
            best2 = (hol * len(sel), zt, sel)
_, rz2, band2 = best2
cx2, cy2 = band2[:, 0].mean(), band2[:, 1].mean()
S = RIM_H / (rz2 - mn[2])
T = Matrix.Translation(Vector((-cx2 * S, -cy2 * S, RIM_H - rz2 * S))) @ Matrix.Diagonal((S, S, S, 1.0)).to_4x4()
obj.data.transform(T)
obj.data.update()

# ---- 4) 断言: 横向对称, 底座在 -Y(导出→+Z页面=底线后方), 顶点极值 ----
V = verts_np()
mn, mx = V.min(axis=0), V.max(axis=0)
info.update({"scale": round(S, 4), "total_h_m": round(mx[2] - mn[2], 3),
             "x_range": [round(mn[0], 2), round(mx[0], 2)],
             "y_range": [round(mn[1], 2), round(mx[1], 2)],   # 期望: 负多正少(底座-Y)
             "z_range": [round(mn[2], 2), round(mx[2], 2)]})
assert mx[2] - mn[2] < 4.6, "整体过高"
assert abs(mn[0]) < 1.4 and abs(mx[0]) < 1.4, "X 应横向对称(板宽~2m)"
assert mn[1] < -1.2, "底座应在 -Y 侧"

# ---- 5) 枢轴→环心, 导出 ----
bpy.context.scene.cursor.location = (0, 0, RIM_H)
bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.origin_set(type="ORIGIN_CURSOR")
obj.location = (0, 0, 0)   # 归零节点位移: 环心=局部原点, 页面单次摆放即可
bpy.ops.object.select_all(action="SELECT")
bpy.ops.export_scene.gltf(filepath=OUT, export_format="GLB", use_selection=True, export_animations=False)
info["export"] = OUT
print(json.dumps(info, ensure_ascii=False))
