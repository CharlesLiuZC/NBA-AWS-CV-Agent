# -*- coding: utf-8 -*-
"""Stage D 修复: 部件层smoke action清除(解钉) + 轨迹线出场时机 + 镜头尾段修正 + 验证渲染"""
import bpy, json
from mathutils import Vector

sc = bpy.context.scene
report = {"cleared": [], "verify": []}

# ---------- 1. 清除所有人偶部件+rig 的残留动画(部件被smoke action钉死在地基位) ----------
for team in ("HOU", "DAL"):
    for i in range(1, 6):
        prefix = f"{team}_{i:02d}"
        for obj in bpy.data.objects:
            if obj.name.startswith(prefix + "_") and obj.name != f"{prefix}_rig":
                if obj.animation_data and obj.animation_data.action:
                    report["cleared"].append(obj.name)
                    obj.animation_data.action = None
                    if hasattr(obj.animation_data, "action_slot"):
                        obj.animation_data.action_slot = None

# DAL_05 滑步动画保留(rig层, 部件解钉后会跟着rig滑动) — 不动

# ---------- 2. 轨迹线: 出手前隐藏, 出手帧点亮(证据逐层点亮的最小版) ----------
traj = bpy.data.objects["Ball_Trajectory"]
if traj.animation_data and traj.animation_data.action:
    bpy.data.actions.remove(traj.animation_data.action)
traj.animation_data_create()
sc.frame_set(50); traj.hide_render = True
traj.keyframe_insert(data_path="hide_render", frame=50)
sc.frame_set(51); traj.hide_render = False
traj.keyframe_insert(data_path="hide_render", frame=51)

# ---------- 3. 镜头轨道尾段修正: 杜兰特留在画内 ----------
cam = bpy.data.objects["Hero_Freeze_Camera"]
tgt = bpy.data.objects["Hero_Freeze_Target"]
for o in (cam, tgt):
    if o.animation_data and o.animation_data.action:
        bpy.data.actions.remove(o.animation_data.action)
cam.animation_data_create(); tgt.animation_data_create()
for f, loc in ((1,  (-8.8, -0.9, 1.65)),
               (35, (-8.4, -1.5, 1.72)),
               (51, (-7.6, -2.6, 1.95)),
               (79, (-6.8, -3.8, 2.20)),
               (95, (-6.3, -4.9, 2.35)),
               (120,(-6.0, -5.6, 2.45))):
    sc.frame_set(f)
    cam.location = loc
    cam.keyframe_insert(data_path="location", frame=f)
for f, loc in ((1, (-1.8, -5.6, 1.4)), (51, (-1.5, -8.0, 2.5)),
               (79, (0.0, -10.8, 2.9)), (120, (0.5, -11.2, 2.0))):
    sc.frame_set(f)
    tgt.location = loc
    tgt.keyframe_insert(data_path="location", frame=f)

# ---------- 4. 验证: 部件是否已跟上rig ----------
sc.frame_set(51)
bpy.context.view_layer.update()
for name, expect in (("HOU_01", (-6.9, -11.9)), ("DAL_05", (-1.7, -6.8)), ("DAL_01", (6.2, -9.3))):
    t = bpy.data.objects.get(f"{name}_torso")
    s = bpy.data.objects.get(f"{name}_shoe.L")
    report["verify"].append({
        "rig": name, "expect": expect,
        "torso": [round(v, 2) for v in t.matrix_world.translation] if t else None,
        "shoeL": [round(v, 2) for v in s.matrix_world.translation] if s else None,
    })

# ---------- 5. 验证渲染三帧 ----------
import os
OUT = r"C:\Users\Charles\Desktop\nba_freeze_renders"
sc.camera = cam
for f, fname in ((30, "v7_f030.png"), (51, "v7_f051_freeze.png"), (88, "v7_f088.png")):
    sc.frame_set(f)
    sc.render.filepath = os.path.join(OUT, fname)
    bpy.ops.render.render(write_still=True)
# 全场
sc.camera = bpy.data.objects["Courtside_Full_Court_Camera"]
sc.render.filepath = os.path.join(OUT, "v7_fullcourt.png")
bpy.ops.render.render(write_still=True)
report["cleared_count"] = len(report["cleared"])
print(json.dumps(report, ensure_ascii=False))
