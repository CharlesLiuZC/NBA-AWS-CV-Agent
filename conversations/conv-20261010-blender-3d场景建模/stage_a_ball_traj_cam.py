# -*- coding: utf-8 -*-
"""Stage A: 篮球 + 出手抛物线 + 英雄机位 (无 bpy.ops 建模, 只数据API)"""
import bpy, bmesh, math, json
import numpy as np
from mathutils import Vector

OUT = r"D:\Desktop\NBA AWS\conversations\conv-20261010-blender-3d场景建模\renders"
import os; os.makedirs(OUT, exist_ok=True)

report = {}

# ---------- 清理重跑残留 ----------
for name in ("Freeze_Ball", "Ball_Trajectory", "Hero_Freeze_Camera", "Hero_Freeze_Target"):
    ob = bpy.data.objects.get(name)
    if ob:
        bpy.data.objects.remove(ob, do_unlink=True)

# ---------- 场景常量 (南篮 = HOU 进攻方向) ----------
RIM_S = Vector((0.0, -12.7254, 3.048))          # 南篮筐中心
RELEASE = Vector((-2.45, -5.85, 2.95))          # 射手出手点 (HOU_04 将摆在 -2.6,-5.3)
APEX_H = 1.25

def traj_point(t):
    p = RELEASE.lerp(RIM_S, t)
    p.z += 4.0 * APEX_H * t * (1.0 - t)
    return p

# ---------- 篮球: UV球 + 程序缝线贴图 ----------
R = 0.1213
mesh = bpy.data.meshes.new("Freeze_Ball")
bm = bmesh.new()
bmesh.ops.create_uvsphere(bm, u_segments=48, v_segments=24, radius=R)
bm.to_mesh(mesh); bm.free()

# 手工生成球面 UV (equirect)
uvl = mesh.uv_layers.new(name="BallUV")
verts = [(v.co.x, v.co.y, v.co.z) for v in mesh.vertices]
for loop, uv in zip(mesh.loops, uvl.data):
    x, y, z = verts[loop.vertex_index]
    u = 0.5 + math.atan2(x, y) / (2 * math.pi)
    v = 0.5 + math.asin(max(-1.0, min(1.0, z / R))) / math.pi
    uv.uv = (u, v)

W, H = 1024, 512
u_ax = np.linspace(0.0, 1.0, W, endpoint=False)[None, :]
v_ax = np.linspace(0.0, 1.0, H, endpoint=False)[:, None]
seams = np.zeros((H, W), dtype=bool)
seams |= np.abs(v_ax - 0.5) < 0.007                                   # 赤道
seams |= (np.minimum(np.abs(u_ax - 0.0), np.abs(u_ax - 1.0)) < 0.005)  # 子午线x2
seams |= np.abs(u_ax - 0.5) < 0.005
for v0, ph in ((0.30, 0.0), (0.70, math.pi)):                        # 弯曲缝线x2
    seams |= np.abs(v_ax - (v0 + 0.10 * np.sin(2 * math.pi * u_ax + ph))) < 0.007

img = bpy.data.images.new("ball_seams", W, H, alpha=False)
base = np.zeros((H, W, 3), dtype=np.float32)
base[..., 0] = 0.88; base[..., 1] = 0.42; base[..., 2] = 0.10          # 橙
pix = np.where(seams[..., None], np.float32(0.05), base)
rgba = np.dstack([pix, np.ones((H, W), dtype=np.float32)]).ravel()
img.pixels.foreach_set(rgba.tolist())
img.pack()

mat = bpy.data.materials.new("BallMat")
mat.use_nodes = True
bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
tex = mat.node_tree.nodes.new("ShaderNodeTexImage"); tex.image = img
mat.node_tree.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
bsdf.inputs["Roughness"].default_value = 0.62

ball = bpy.data.objects.new("Freeze_Ball", mesh)
ball.data.materials.append(mat)
ball.location = traj_point(0.16)   # 冻结瞬间: 球刚离手
bpy.context.scene.collection.objects.link(ball)
for p in mesh.polygons: p.use_smooth = True

# ---------- 出手抛物线 (发光证据曲线) ----------
pts = [tuple(traj_point(i / 28.0)) for i in range(29)]
curve = bpy.data.curves.new("Ball_Trajectory", "CURVE")
curve.dimensions = "3D"; curve.bevel_depth = 0.016; curve.bevel_resolution = 3
sp = curve.splines.new("POLY"); sp.points.add(len(pts) - 1)
for p, co in zip(sp.points, pts):
    p.co = (*co, 1.0)
tmat = bpy.data.materials.new("TrajMat")
tmat.use_nodes = True
tmat.node_tree.nodes.clear()
em = tmat.node_tree.nodes.new("ShaderNodeEmission")
em.inputs["Color"].default_value = (1.0, 0.72, 0.15, 1.0)
em.inputs["Strength"].default_value = 4.0
outn = tmat.node_tree.nodes.new("ShaderNodeOutputMaterial")
tmat.node_tree.links.new(em.outputs["Emission"], outn.inputs["Surface"])
tmat.blend_method = "BLEND" if hasattr(tmat, "blend_method") else None
traj = bpy.data.objects.new("Ball_Trajectory", curve)
traj.data.materials.append(tmat)
bpy.context.scene.collection.objects.link(traj)
traj["evidence_kind"] = "ball_trajectory_illustrative"

# ---------- 英雄机位: 低角度侧线, 前景射手/中景球/背景篮筐 ----------
cam_data = bpy.data.cameras.new("Hero_Freeze_Camera")
cam_data.lens = 35
cam = bpy.data.objects.new("Hero_Freeze_Camera", cam_data)
cam.location = (-8.2, -1.8, 1.75)
bpy.context.scene.collection.objects.link(cam)

target = bpy.data.objects.new("Hero_Freeze_Target", None)
target.empty_display_type = "PLAIN_AXES"
target.location = (-0.6, -9.4, 2.65)
bpy.context.scene.collection.objects.link(target)

con = cam.constraints.new("TRACK_TO")
con.target = target
con.track_axis = "TRACK_NEGATIVE_Z"; con.up_axis = "UP_Y"

bpy.context.scene.camera = cam

# ---------- 渲染设置 + 测试帧 ----------
sc = bpy.context.scene
sc.render.resolution_x = 1280; sc.render.resolution_y = 720
sc.render.image_settings.file_format = "PNG"
report["engine"] = sc.render.engine
report["world"] = sc.world.name if sc.world else None
sc.frame_set(12)  # smoke pose 帧位, 先看人偶状态

try:
    sc.render.filepath = os.path.join(OUT, "stageA_test.png")
    bpy.ops.render.render(write_still=True)
    report["render"] = "ok: stageA_test.png"
except Exception as e:
    report["render"] = f"FAIL: {e}"

report["ball_pos"] = [round(c, 2) for c in ball.location]
report["traj_pts"] = len(pts)
print(json.dumps(report, ensure_ascii=False))
