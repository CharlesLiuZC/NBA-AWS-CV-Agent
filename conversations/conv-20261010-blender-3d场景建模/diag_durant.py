# -*- coding: utf-8 -*-
"""诊断: 色彩变换/杜兰特原点近观/HOU_04状态"""
import bpy, json, math, os
from mathutils import Vector

sc = bpy.context.scene
report = {}

# 1) 色彩变换: AgX -> Standard (转播感饱和红蓝)
try:
    sc.view_settings.view_transform = "Standard"
    report["view_transform"] = sc.view_settings.view_transform
except Exception as e:
    report["view_transform_err"] = str(e)

# 2) HOU_04 状态
h4 = bpy.data.objects.get("HOU_04_rig")
if h4:
    report["HOU_04"] = {
        "location": [round(v,2) for v in h4.location],
        "rotation_z_deg": round(math.degrees(h4.rotation_euler.z),1),
        "action": h4.animation_data.action.name if h4.animation_data and h4.animation_data.action else None,
        "upper_arm_L": [round(math.degrees(a),1) for a in h4.pose.bones["upper_arm.L"].rotation_euler],
        "visible": h4.visible_get(),
    }

# 3) 杜兰特对象盘点
durant_objs = []
for col in bpy.data.collections:
    if col.name == "Durant":
        for o in col.objects:
            durant_objs.append(o.name)
report["durant_collection"] = durant_objs
rig = bpy.data.objects.get("Durant_rig")
if rig:
    report["durant_rig"] = {
        "location": [round(v,2) for v in rig.location],
        "scale": [round(v,3) for v in rig.scale],
        "action": rig.animation_data.action.name if rig.animation_data and rig.animation_data.action else None,
        "visible": rig.visible_get(),
    }

# 4) 调试机位: 近距离看原点
dbg = bpy.data.objects.get("Debug_Origin_Cam")
if dbg:
    bpy.data.objects.remove(dbg, do_unlink=True)
tgt = bpy.data.objects.get("Debug_Origin_Target")
if tgt:
    bpy.data.objects.remove(tgt, do_unlink=True)

cd = bpy.data.cameras.new("Debug_Origin_Cam")
cd.lens = 50
cam = bpy.data.objects.new("Debug_Origin_Cam", cd)
cam.location = (5.5, -4.5, 2.4)
sc.collection.objects.link(cam)
t = bpy.data.objects.new("Debug_Origin_Target", None)
t.location = (0, 0, 1.3)
sc.collection.objects.link(t)
con = cam.constraints.new("TRACK_TO")
con.target = t; con.track_axis = "TRACK_NEGATIVE_Z"; con.up_axis = "UP_Y"

sc.camera = cam
sc.frame_set(80)
sc.render.filepath = r"C:\Users\Charles\Desktop\nba_freeze_renders\v3_durant_origin.png"
bpy.ops.render.render(write_still=True)

# 5) 恢复英雄机位再渲一张 (色彩变换修复后)
sc.camera = bpy.data.objects["Hero_Freeze_Camera"]
sc.render.filepath = r"C:\Users\Charles\Desktop\nba_freeze_renders\v4_hero_after_fix.png"
bpy.ops.render.render(write_still=True)

print(json.dumps(report, ensure_ascii=False))
