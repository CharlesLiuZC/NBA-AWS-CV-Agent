# -*- coding: utf-8 -*-
"""Stage C: 动作动画 — 球运球/举球/出手/飞行/入网/弹跳 + DAL_05扑防滑步 + 镜头推轨环绕"""
import bpy, json, math
from mathutils import Vector

sc = bpy.context.scene
rig = bpy.data.objects["Durant_rig"]
ball = bpy.data.objects["Freeze_Ball"]
report = {}

SOUTH_RIM = Vector((0.0, -12.7254, 3.048))
RELEASE = Vector((-2.69, -5.72, 2.60))     # stage_b 定案出手点
FLIGHT_FRAMES = 28                          # 1.17s@24fps ≈ 真实三分飞行

# ---------- 时间线 ----------
sc.frame_start = 1
sc.frame_end = 120
sc.render.fps = 24

# ---------- 1. 清掉球的旧动画, 重建关键帧 ----------
if ball.animation_data and ball.animation_data.action:
    old = ball.animation_data.action
    ball.animation_data.action = None
    bpy.data.actions.remove(old)
ball.rotation_mode = "XYZ"
ball.animation_data_create()

def key_ball(f, loc, spin_x=0.0):
    sc.frame_set(f)
    ball.location = loc
    ball.rotation_euler = (spin_x, 0, 0)
    ball.keyframe_insert(data_path="location", frame=f)
    ball.keyframe_insert(data_path="rotation_euler", frame=f)

# 运球段 30-44: 低运两次 (杜兰特右手旁)
hand = lambda: (rig.matrix_world @ rig.pose.bones["mixamorig:RightHand"].head)
def hand_track(f):
    sc.frame_set(f)
    bpy.context.view_layer.update()
    return hand().copy()

# 运球两拍 (球在身体右侧)
sc.frame_set(30); bpy.context.view_layer.update()
h = hand()
side = Vector((h.x - 0.35, h.y, 0.0))
key_ball(30, Vector((side.x, side.y, 0.9)))
key_ball(34, Vector((side.x, side.y - 0.05, 0.13)))   # 拍地
key_ball(38, Vector((side.x, side.y - 0.05, 0.95)))   # 弹起
key_ball(42, Vector((side.x, side.y - 0.10, 0.13)))   # 第二拍
# 举球 44-51: 跟随右手逐帧
for f in range(44, 52):
    hw = hand_track(f)
    key_ball(f, hw)
# 出手点校正
key_ball(51, RELEASE, spin_x=0.0)
# 飞行 51→79: 抛物线 + 后旋
def tp(t):
    p = RELEASE.lerp(SOUTH_RIM, t)
    p.z += 4.0 * 1.25 * t * (1.0 - t)
    return p
for i in range(1, FLIGHT_FRAMES + 1):
    f = 51 + i
    t = i / FLIGHT_FRAMES
    key_ball(f, tp(t), spin_x=-2.5 * t * math.pi)
# 入网/落地/两跳/滚动
key_ball(84, Vector((0.03, -12.77, 2.30)))                       # 涮网而下
key_ball(88, Vector((0.12, -12.88, 0.121)))                      # 落地
key_ball(96, Vector((0.65, -12.45, 0.95)), spin_x=-9.0)          # 第一弹
key_ball(104, Vector((1.05, -12.05, 0.121)))
key_ball(110, Vector((1.35, -11.75, 0.42)), spin_x=-12.0)        # 第二弹
key_ball(120, Vector((2.1, -11.15, 0.121)))
report["ball_keys"] = "done"

# ---------- 2. DAL_05 扑防滑步 ----------
d5 = bpy.data.objects["DAL_05_rig"]
if d5.animation_data and d5.animation_data.action:
    d5.animation_data.action = None
d5.animation_data_create()
for f, (x, y) in ((20, (-0.55, -7.55)), (35, (-1.05, -7.15)), (51, (-1.70, -6.80)), (60, (-1.95, -6.65))):
    sc.frame_set(f)
    d5.location = (x, y, 0.0)
    d5.keyframe_insert(data_path="location", frame=f)
report["dal05_slide"] = "done"

# ---------- 3. 英雄镜头推轨环绕 (TRACK_TO 自动瞄准) ----------
cam = bpy.data.objects["Hero_Freeze_Camera"]
if cam.animation_data and cam.animation_data.action:
    cam.animation_data.action = None
cam.animation_data_create()
for f, loc in ((1,  (-8.8, -0.9, 1.65)),
               (35, (-8.4, -1.5, 1.72)),
               (51, (-7.6, -2.6, 1.95)),
               (79, (-6.4, -4.0, 2.25)),
               (95, (-5.2, -5.6, 2.45)),
               (120,(-4.6, -6.6, 2.55))):
    sc.frame_set(f)
    cam.location = loc
    cam.keyframe_insert(data_path="location", frame=f)
# 目标微调: 随球飞行下移焦点
tgt = bpy.data.objects["Hero_Freeze_Target"]
if tgt.animation_data and tgt.animation_data.action:
    tgt.animation_data.action = None
tgt.animation_data_create()
for f, loc in ((1, (-1.8, -5.6, 1.4)), (51, (-1.5, -8.0, 2.5)),
               (79, (0.0, -11.5, 2.9)), (120, (1.2, -11.6, 1.2))):
    sc.frame_set(f)
    tgt.location = loc
    tgt.keyframe_insert(data_path="location", frame=f)
report["camera_orbit"] = "done"

sc.frame_set(51)
print(json.dumps(report, ensure_ascii=False))
