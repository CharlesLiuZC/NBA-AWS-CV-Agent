# -*- coding: utf-8 -*-
"""Stage B0: 单人姿态测试 — HOU_04 跳投出手 pose, 验证骨骼轴向约定"""
import bpy, math, json

arm = bpy.data.objects["HOU_04_rig"]

# 清除既有动画动作绑定, 让 pose 直接生效
if arm.animation_data:
    arm.animation_data.action = None

def rot(bone, x=0, y=0, z=0):
    pb = arm.pose.bones[bone]
    pb.rotation_mode = "XYZ"
    pb.rotation_euler = (math.radians(x), math.radians(y), math.radians(z))

# 站姿基础: 腿微蹲
rot("upper_leg.L", x=-20); rot("lower_leg.L", x=40); rot("foot.L", x=-20)
rot("upper_leg.R", x=-20); rot("lower_leg.R", x=40); rot("foot.R", x=-20)
rot("pelvis", x=8)

# 跳投出手: 双臂高举过头
rot("clavicle.L", z=25);  rot("upper_arm.L", x=-155, z=15);  rot("lower_arm.L", x=-30)
rot("clavicle.R", z=-25); rot("upper_arm.R", x=-155, z=-15); rot("lower_arm.R", x=-30)
rot("hand.L", x=-20); rot("hand.R", x=-20)
# 头看向篮筐 (-Y 方向)
rot("head", x=-15)

# 朝向南篮 (默认面向 +Y, 篮筐在 -Y → 转 180)
arm.rotation_euler = (0, 0, math.radians(180))
# 起跳空中: 整体抬升
arm.location = (-2.6, -5.3, 0.55)

bpy.context.view_layer.update()
sc = bpy.context.scene
sc.frame_set(1)
import os
sc.render.filepath = r"C:\Users\Charles\Desktop\nba_freeze_renders\pose_test.png"
bpy.ops.render.render(write_still=True)
print(json.dumps({"ok": True}))
