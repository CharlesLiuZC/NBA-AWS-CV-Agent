# -*- coding: utf-8 -*-
"""Stage E: 部件直移 — 23部件/人 × 10人 随rig平移旋转 + DAL_05封盖臂/HOU_05传球臂 + 验证渲染"""
import bpy, json, math
from mathutils import Vector, Matrix

sc = bpy.context.scene
report = {}

def rot_z(deg, origin):
    t = Matrix.Translation(-origin)
    r = Matrix.Rotation(math.radians(deg), 4, "Z")
    return Matrix.Translation(origin) @ r @ t

# ---------- 1. 全部件随 rig 归位 ----------
for team in ("HOU", "DAL"):
    for i in range(1, 6):
        pre = f"{team}_{i:02d}_"
        rig = bpy.data.objects[f"{pre}rig"]
        parts = [o for o in bpy.data.objects if o.name.startswith(pre) and not o.name.endswith("_rig")]
        torso = bpy.data.objects[f"{pre}torso"]
        origin = torso.matrix_world.translation.copy()
        M = rot_z(math.degrees(rig.rotation_euler.z), origin)
        delta = rig.matrix_world.translation - Vector((origin.x, origin.y, 0.0))
        for p in parts:
            p.matrix_world = Matrix.Translation(delta) @ M @ p.matrix_world
report["relocated"] = "10 players x 23 parts"

# ---------- 2. 关键姿势: 部件平移式 ----------
def part(pre, sfx):
    return bpy.data.objects[f"{pre}{sfx}"]

def yaw_dir(yaw_deg, local):
    a = math.radians(yaw_deg)
    return Vector((local.x * math.cos(a) - local.y * math.sin(a),
                   local.x * math.sin(a) + local.y * math.cos(a), 0.0))

# DAL_05 封盖: 右臂链竖直上举 (肩为锚, 手到 ~2.25m)
pre = "DAL_05_"
yaw = math.degrees(bpy.data.objects["DAL_05_rig"].rotation_euler.z)
sh = part(pre, "shoulder.R").matrix_world.translation
side_in = yaw_dir(yaw, Vector((-1, 0, 0)))  # 朝身体中线
for sfx, up_off, in_off in (("upper_arm.R", 0.17, 0.05), ("lower_arm.R", 0.44, 0.09), ("hand.R", 0.66, 0.11)):
    p = part(pre, sfx)
    w = p.matrix_world.translation
    p.matrix_world = Matrix.Translation(sh + Vector((0, 0, up_off)) + side_in * in_off - w) @ p.matrix_world
report["dal05_contest"] = "arm chain up"

# HOU_05 传球随挥: 双臂前伸向杜兰特 (前向=rig的+Y)
pre = "HOU_05_"
rig5 = bpy.data.objects["HOU_05_rig"]
yaw5 = math.degrees(rig5.rotation_euler.z)
fwd = yaw_dir(yaw5, Vector((0, 1, 0)))
side = yaw_dir(yaw5, Vector((1, 0, 0)))
for sfx, s_off, f_off, z in (("upper_arm.L", 0.16, 0.20, 1.46), ("upper_arm.R", -0.16, 0.20, 1.46),
                             ("lower_arm.L", 0.08, 0.48, 1.40), ("lower_arm.R", -0.08, 0.48, 1.40),
                             ("hand.L", 0.05, 0.66, 1.34), ("hand.R", -0.05, 0.66, 1.34)):
    p = part(pre, sfx)
    w = p.matrix_world.translation
    base = rig5.matrix_world.translation
    p.matrix_world = Matrix.Translation(base + side * s_off + fwd * f_off + Vector((0, 0, z)) - w) @ p.matrix_world
report["hou05_pass"] = "arms forward"

# ---------- 3. 验证 ----------
bpy.context.view_layer.update()
sc.frame_set(51)
chk = []
for name in ("HOU_01", "DAL_05", "DAL_01", "HOU_05"):
    t = bpy.data.objects[f"{name}_torso"]
    h = bpy.data.objects.get(f"{name}_hand.R")
    chk.append({"rig": name, "torso": [round(v, 2) for v in t.matrix_world.translation],
                "handR_z": round(h.matrix_world.translation.z, 2) if h else None})
report["check"] = chk

# ---------- 4. 验证渲染 ----------
import os
OUT = r"C:\Users\Charles\Desktop\nba_freeze_renders"
sc.camera = bpy.data.objects["Hero_Freeze_Camera"]
for f, fname in ((51, "v8_f051_freeze.png"), (88, "v8_f088.png")):
    sc.frame_set(f)
    sc.render.filepath = os.path.join(OUT, fname)
    bpy.ops.render.render(write_still=True)
sc.camera = bpy.data.objects["Courtside_Full_Court_Camera"]
sc.render.filepath = os.path.join(OUT, "v8_fullcourt.png")
bpy.ops.render.render(write_still=True)
print(json.dumps(report, ensure_ascii=False))
