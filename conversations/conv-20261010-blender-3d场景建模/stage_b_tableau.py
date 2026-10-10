# -*- coding: utf-8 -*-
"""Stage B: 10人定格总装 — 杜兰特=射手(shot动画冻结帧) + 9人偶姿势库 + 棱角球隐藏 + 朝向自动计算"""
import bpy, math, json
from mathutils import Vector

FREEZE_FRAME = 51        # 扫帧定案: 右手峰值2.05m/双脚离地=出手瞬间
DURANT_SCALE = 1.12      # 追加缩放: 1.83m -> ~2.05m
SOUTH_RIM = Vector((0.0, -12.7254, 3.048))

sc = bpy.context.scene
report = {"errors": []}

def yaw_toward(src, dst):
    return math.degrees(math.atan2(dst.x - src.x, dst.y - src.y))

# ---------- 0. 棱角球隐藏 + HOU红校正 + 看台补光 ----------
b = bpy.data.objects.get("棱角球")
if b:
    b.hide_render = True; b.hide_viewport = True
    report["facet_ball"] = "hidden"

# HOU 球衣从品红调红校正为纯红 (本体 0.80,0.03,0.20 蓝通道偏高)
fixed = []
for m in bpy.data.materials:
    if "HOU" in m.name.upper():
        try:
            bsdf = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
            bsdf.inputs["Base Color"].default_value = (0.72, 0.05, 0.08, 1.0)
            fixed.append(m.name)
        except Exception:
            pass
report["hou_red_fixed"] = fixed

# 看台补光: 全场大范围柔光
if "Arena_Ambient" not in bpy.data.objects:
    ld = bpy.data.lights.new("Arena_Ambient", "AREA")
    ld.energy = 800; ld.size = 30
    ld.color = (0.75, 0.82, 1.0)
    lo = bpy.data.objects.new("Arena_Ambient", ld)
    lo.location = (0, -6, 16)
    lo.rotation_euler = (math.radians(90), 0, 0)
    sc.collection.objects.link(lo)
    report["ambient_added"] = True

# ---------- 1. 姿势库 ----------
def apply_pose(rig, pose, mirror_arms=False):
    ad = rig.animation_data
    if ad: ad.action = None
    def R(bn, x=0, y=0, z=0):
        pb = rig.pose.bones.get(bn)
        if pb is None: return
        pb.rotation_mode = "XYZ"
        pb.rotation_euler = (math.radians(x), math.radians(y), math.radians(z))
    for bn in rig.pose.bones: R(bn.name)  # 先清零
    if pose == "ready":          # 接球准备: 微蹲 手抬胸前
        for s in "LR":
            R(f"upper_leg.{s}", -15); R(f"lower_leg.{s}", 25); R(f"foot.{s}", -10)
        R("pelvis", 8)
        for sx, s in ((1,"L"), (-1,"R")):
            R(f"upper_arm.{s}", -35, 0, sx*12); R(f"lower_arm.{s}", -55)
        R("chest", 5)
    elif pose == "defense":      # 防守横移: 深蹲 张臂
        for s in "LR":
            R(f"upper_leg.{s}", -32); R(f"lower_leg.{s}", 52); R(f"foot.{s}", -20)
        R("pelvis", 14)
        for sx, s in ((1,"L"), (-1,"R")):
            R(f"upper_arm.{s}", -15, 0, sx*62); R(f"lower_arm.{s}", -18)
    elif pose == "contest":      # 封盖扑防: 右臂全力上举 左臂后摆 弓步
        R("upper_leg.L", -38); R("lower_leg.L", 32); R("foot.L", -8)
        R("upper_leg.R", 18); R("lower_leg.R", 48); R("foot.R", -28)
        R("pelvis", -6)
        R("upper_arm.R", -168, 0, -6); R("lower_arm.R", -6); R("hand.R", -15)
        R("upper_arm.L", 25, 0, 18); R("lower_arm.L", -25)
        R("head", -18)
    elif pose == "run":          # 侧身跑动
        R("upper_leg.L", -38); R("lower_leg.L", 58); R("foot.L", -18)
        R("upper_leg.R", 22); R("lower_leg.R", 14); R("foot.R", -32)
        R("pelvis", 12)
        R("upper_arm.L", -55, 0, 14); R("lower_arm.L", -50)
        R("upper_arm.R", 30, 0, -12); R("lower_arm.R", -35)
        R("chest", 6); R("head", -6)
    elif pose == "pass":         # 传球随挥: 双臂前伸
        for s in "LR":
            R(f"upper_leg.{s}", -12); R(f"lower_leg.{s}", 18); R(f"foot.{s}", -6)
        R("upper_leg.L", -25); R("lower_leg.L", 30)
        for sx, s in ((1,"L"), (-1,"R")):
            R(f"upper_arm.{s}", -78, 0, sx*8); R(f"lower_arm.{s}", -10)
        R("chest", 8)
    elif pose == "boxout":       # 卡位背身: 低位张臂
        for s in "LR":
            R(f"upper_leg.{s}", -35); R(f"lower_leg.{s}", 50); R(f"foot.{s}", -15)
        R("pelvis", 16)
        for sx, s in ((1,"L"), (-1,"R")):
            R(f"upper_arm.{s}", -8, 0, sx*78); R(f"lower_arm.{s}", -22)
    elif pose == "cutrun":       # 切入冲刺: 前倾大步
        R("upper_leg.L", -48); R("lower_leg.L", 42); R("foot.L", -10)
        R("upper_leg.R", 28); R("lower_leg.R", 62); R("foot.R", -40)
        R("pelvis", 20)
        R("upper_arm.L", -70, 0, 16); R("lower_arm.L", -65)
        R("upper_arm.R", 45, 0, -14); R("lower_arm.R", -45)
        R("chest", 10)

def place(name, xy, face_to, pose):
    rig = bpy.data.objects.get(name + "_rig") or bpy.data.objects.get(name)
    if not rig:
        report["errors"].append(f"missing {name}"); return
    pos = Vector((xy[0], xy[1], 0.0))
    apply_pose(rig, pose)
    rig.location = pos
    rig.rotation_euler = (0, 0, math.radians(yaw_toward(pos, Vector((face_to[0], face_to[1], 0)))))
    report[name] = f"{pose} @({xy[0]},{xy[1]}) yaw={round(yaw_toward(pos, Vector((face_to[0], face_to[1], 0))),1)}"

# ---------- 2. 9 人偶落位 (杜兰特接管射手位) ----------
DURANT_XY = (-2.6, -5.3)
place("HOU_05", (2.8, -1.8),  DURANT_XY, "pass")        # 传球手随挥
place("HOU_01", (-6.9, -11.9), (0, -12.7), "ready")     # 左底角
place("HOU_03", (5.6, -8.6),  (0, -12.7), "ready")     # 右翼
place("HOU_02", (1.4, -10.9), (0, -12.7), "cutrun")    # 空切扣篮位
place("HOU_04", (-4.4, -2.2), (0, -12.7), "ready")     # 弧顶接应(原射手位改接应)
place("DAL_05", (-1.7, -6.8), DURANT_XY, "contest")    # 扑防杜兰特
place("DAL_04", (2.2, -2.9),  (2.8, -1.8), "run")      # 追传球手
place("DAL_01", (6.2, -9.3),  (5.6, -8.6), "defense")  # 右翼防守
place("DAL_02", (0.6, -11.6), (-2.6, -5.3), "boxout")  # 护框卡位
place("DAL_03", (-6.3, -12.8), (-6.9, -11.9), "defense")  # 底角防守

# ---------- 3. 杜兰特归位: 缩放到2.05m + 站上射手位 + 面框 ----------
rig = bpy.data.objects["Durant_rig"]
rig.location = (0.0, 0.0, 0.0)
rig.rotation_euler = (0.0, 0.0, 0.0)
rig.scale = (1.835 * DURANT_SCALE,) * 3
ad = rig.animation_data or rig.animation_data_create()
ad.action = bpy.data.actions["durant_shot"]
if hasattr(ad, "action_slot") and ad.action_slot is None:
    ad.action_slot = bpy.data.actions["durant_shot"].slots[0]
sc.frame_set(FREEZE_FRAME)
bpy.context.view_layer.update()

# 冻结帧下的世界位置(动画可能带动root) → 平移到射手位
hips = rig.pose.bones["mixamorig:Hips"]
hips_w = rig.matrix_world @ hips.head
offset = Vector((DURANT_XY[0] - hips_w.x, DURANT_XY[1] - hips_w.y, 0))
rig.location += offset
# 朝向篮筐: 先读当前 Hips->Head 朝向
head_w = rig.matrix_world @ rig.pose.bones["mixamorig:Head"].head
cur_yaw = math.degrees(math.atan2(head_w.x - hips_w.x, head_w.y - hips_w.y))
want_yaw = yaw_toward(Vector((DURANT_XY[0], DURANT_XY[1], 0)), SOUTH_RIM)
rig.rotation_euler.z += math.radians(want_yaw - cur_yaw)
bpy.context.view_layer.update()
report["durant"] = {"scale": list(round(v,3) for v in rig.scale), "offset": [round(v,2) for v in offset],
                    "yaw_adjust": round(want_yaw - cur_yaw, 1)}

# ---------- 4. 球+轨迹重锚到杜兰特出手点 ----------
hand = rig.pose.bones.get("mixamorig:RightHand") or rig.pose.bones.get("mixamorig:LeftHand")
hand_w = rig.matrix_world @ hand.head
RELEASE = Vector((hand_w.x, hand_w.y, max(hand_w.z, 2.6)))
ball = bpy.data.objects["Freeze_Ball"]
traj = bpy.data.objects["Ball_Trajectory"]
APEX_H = 1.25
def tp(t):
    p = RELEASE.lerp(SOUTH_RIM, t)
    p.z += 4.0 * APEX_H * t * (1.0 - t)
    return p
sp = traj.data.splines[0]
pts = [tp(i / 28.0) for i in range(29)]
for p, co in zip(sp.points, pts):
    p.co = (*co, 1.0)
ball.location = tp(0.10)
report["release_point"] = [round(v,2) for v in RELEASE]
report["ball_pos"] = [round(v,2) for v in ball.location]

# ---------- 5. 渲染三机位验证 ----------
import os
OUT = r"C:\Users\Charles\Desktop\nba_freeze_renders"
for cam_name, fname in (("Hero_Freeze_Camera", "v5_hero_freeze.png"),
                        ("Courtside_Full_Court_Camera", "v5_fullcourt.png"),
                        ("Debug_Origin_Cam", "v5_durant_closeup.png")):
    cam = bpy.data.objects.get(cam_name)
    if not cam: continue
    if cam_name == "Debug_Origin_Cam":
        t = bpy.data.objects["Debug_Origin_Target"]
        t.location = (DURANT_XY[0], DURANT_XY[1], 1.6)
        cam.location = (DURANT_XY[0] + 3.2, DURANT_XY[1] + 2.6, 2.0)
    sc.camera = cam
    sc.render.filepath = os.path.join(OUT, fname)
    bpy.ops.render.render(write_still=True)
sc.camera = bpy.data.objects["Hero_Freeze_Camera"]
print(json.dumps(report, ensure_ascii=False))
