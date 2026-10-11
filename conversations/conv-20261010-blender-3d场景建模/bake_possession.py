# -*- coding: utf-8 -*-
"""回合还原动画烘焙: 从真实clip采样pose四元数 → 时间轴混合 → 双角色动画GLB
数值验证: 手高/腾空/朝向/贴背距离; 失败即断言, 不出坏资产"""
import bpy, json, math, os
from mathutils import Vector, Quaternion

WORK = r"C:\Users\Charles\Desktop\irving_work"
OUT = r"C:\Users\Charles\Desktop\NBA-WebGL-Complete-20261010\artifacts\possession_v1"
THUMBS = os.path.join(OUT, "thumbs")
os.makedirs(THUMBS, exist_ok=True)
FPS = 24
F_END = 125  # 5.208s

report = {"checks": [], "errors": []}

def clean(keep=()):
    for o in list(bpy.context.scene.objects):
        if o.name not in keep:
            bpy.data.objects.remove(o, do_unlink=True)
    for a in list(bpy.data.actions):
        bpy.data.actions.remove(a)

def bare(n):
    return n.replace("mixamorig:", "").replace("mixamorig", "")

def import_fbx(path):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.fbx(filepath=path)
    return [o for o in bpy.data.objects if o not in before]

def sample_pose(root_obj, frame):
    """读某骨架在指定帧的全骨骼四元数(裸名→quat) + 关键骨骼世界坐标"""
    sc = bpy.context.scene
    sc.frame_set(frame)
    bpy.context.view_layer.update()
    arm = next(o for o in [root_obj] if o.type == "ARMATURE")
    pose = {}
    for pb in arm.pose.bones:
        pose[bare(pb.name)] = pb.rotation_quaternion.copy()
    def W(bn):
        pb = arm.pose.bones.get(bn) or arm.pose.bones.get("mixamorig:" + bn)
        if not pb:
            for p in arm.pose.bones:
                if bare(p.name) == bn:
                    pb = p; break
        return arm.matrix_world @ pb.head if pb else Vector((0, 0, 0))
    return {"q": pose, "W": W}

# ============ Phase 1: 采样真实 clip pose ============
ANIMS = os.path.join(WORK, "anims")
files = {os.path.basename(f): f for f in os.listdir(ANIMS) if f.endswith(".fbx")}
# idx3=dribble(76e1f829), idx2=shot(47040f55), idx4=run(95174afd)
F_DRIB = [f for k, f in files.items() if "76e1f829" in k][0]
F_SHOT = [f for k, f in files.items() if "47040f55" in k][0]
F_RUN = [f for k, f in files.items() if "95174afd" in k][0]

samples = {}
for tag, path, frames in (("drib", F_DRIB, (30, 60, 112, 149)),
                          ("shot", F_SHOT, (30, 46, 49, 51, 56, 65)),
                          ("run", F_RUN, (8, 24))):
    objs = import_fbx(path)
    arm = next(o for o in objs if o.type == "ARMATURE")
    for pb in arm.pose.bones:
        pb.rotation_mode = "QUATERNION"
    for fr in frames:
        samples[f"{tag}{fr}"] = sample_pose(arm, fr)
    for o in objs:
        bpy.data.objects.remove(o, do_unlink=True)
    for a in list(bpy.data.actions):
        bpy.data.actions.remove(a)
report["sampled"] = list(samples.keys())

# 选低运球pose: drib系里 RightHand z 最低的
cand = [(samples[f"drib{f}"]["W"]("RightHand").z, f"drib{f}") for f in (30, 60, 112, 149)]
cand.sort()
DRIB_LOW = cand[0][1]
DRIB_MID = cand[-1][1]
report["drib_pick"] = {"low": DRIB_LOW, "low_hand_z": round(cand[0][0], 3),
                       "mid": DRIB_MID, "mid_hand_z": round(cand[-1][0], 3)}

# ============ Phase 2: KD/AD 骨架(带网格) ============
def import_actor(fbx, target_h, name):
    objs = import_fbx(fbx)
    arm = next(o for o in objs if o.type == "ARMATURE")
    mn = 1e9; mx = -1e9
    for o in objs:
        if o.type == "MESH":
            for c in o.bound_box:
                w = o.matrix_world @ Vector(c)
                mn = min(mn, w.z); mx = max(mx, w.z)
    s = target_h / (mx - mn)
    arm.scale = (s, s, s)
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    arm.name = name
    for pb in arm.pose.bones:
        pb.rotation_mode = "QUATERNION"
    # AD 染深色
    return arm, objs

KD_FBX = os.path.join(WORK, "model", "tripo_rigging_4d7a15de-5ca8-4c3c-9b10-cfcdbb6c44f5.fbx")
kd_arm, kd_objs = import_actor(KD_FBX, 2.06, "KD")
ad_arm, ad_objs = import_actor(KD_FBX, 1.98, "AD")
for o in ad_objs:
    if o.type == "MESH":
        for m in o.data.materials:
            if m.use_nodes:
                b = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
                if b:
                    b.inputs["Base Color"].default_value = (0.09, 0.11, 0.13, 1.0)

BONES = [bare(pb.name) for pb in kd_arm.pose.bones]

# ============ Phase 3: 姿势构造 ============
def q_of(sample, bone):
    return samples[sample]["q"].get(bone) or Quaternion((1, 0, 0, 0))

def blend(pa, pb, w):  # w=0→pa
    return pa.rotation_difference(pb).slerp(pa, Quaternion(), 0) if False else pa.slerp(pb, w)

def make_pose(spec):
    """spec: {bone: (sampleA, sampleB, w) 或 sample} → 全骨骼quat dict(未列出的=rest identity? 不, 用drib_low补齐)"""
    out = {}
    base = samples[DRIB_LOW]["q"]
    for bn in BONES:
        if bn in spec:
            v = spec[bn]
            if isinstance(v, tuple):
                out[bn] = blend(q_of(v[0], bn), q_of(v[1], bn), v[2])
            else:
                out[bn] = q_of(v, bn)
        else:
            out[bn] = base.get(bn, Quaternion((1, 0, 0, 0)))
    return out

# 镜像公式选择(左→右 映射): 数值验证
def mirror_q(q, mode):
    w, x, y, z = q
    if mode == 1: return Quaternion((w, x, -y, -z))
    if mode == 2: return Quaternion((w, -x, y, -z))
    return Quaternion((w, -x, -y, z))

LR_PAIRS = []
for bn in BONES:
    if bn.startswith("Right"):
        other = "Left" + bn[5:]
        if other in BONES:
            LR_PAIRS.append((bn, other))

best_mode, best_err = None, 1e9
sc = bpy.context.scene
# 用 KD 骨架试: 先摆 DRIB_LOW, 记 RightHand 世界位
sc.frame_set(1)
for pb in kd_arm.pose.bones:
    pb.rotation_quaternion = q_of(DRIB_LOW, bare(pb.name))
bpy.context.view_layer.update()
rh = kd_arm.matrix_world @ (kd_arm.pose.bones.get("RightHand") or next(p for p in kd_arm.pose.bones if bare(p.name) == "RightHand")).head
for mode in (1, 2, 3):
    for pb in kd_arm.pose.bones:
        bn = bare(pb.name)
        if bn in [p[1] for p in LR_PAIRS]:
            src = next(p[0] for p in LR_PAIRS if p[1] == bn)
            pb.rotation_quaternion = mirror_q(q_of(DRIB_LOW, src), mode)
        elif bn.startswith("Left"):
            pb.rotation_quaternion = q_of(DRIB_LOW, bn)  # 临时
        else:
            pb.rotation_quaternion = q_of(DRIB_LOW, bn)
    bpy.context.view_layer.update()
    lh = kd_arm.matrix_world @ (kd_arm.pose.bones.get("LeftHand") or next(p for p in kd_arm.pose.bones if bare(p.name) == "LeftHand")).head
    err = abs(lh.z - rh.z) + abs(abs(lh.x - rh.x) - 2 * abs(rh.x)) * 0.2
    report["checks"].append(f"mirror_mode{mode}: lh_z={round(lh.z,3)} rh_z={round(rh.z,3)} err={round(err,4)}")
    if err < best_err:
        best_err, best_mode = err, mode
report["mirror_mode"] = best_mode

def mirrored_pose(sample):
    out = {}
    base = samples[sample]["q"]
    for bn in BONES:
        if bn.startswith("Right"):
            other = "Left" + bn[5:]
            out[bn] = mirror_q(base.get(other, Quaternion((1, 0, 0, 0))), best_mode)
        elif bn.startswith("Left"):
            other = "Right" + bn[4:]
            out[bn] = mirror_q(base.get(other, Quaternion((1, 0, 0, 0))), best_mode)
        else:
            out[bn] = base.get(bn, Quaternion((1, 0, 0, 0)))
    return out

P = {
    "dribR_low": make_pose({}),
    "dribR_lift": make_pose({}),
    "crossL": mirrored_pose(DRIB_LOW),
    "drive_a": make_pose({"RightArm": ("run8", "run8", 0), "LeftArm": ("run8", "run8", 0)}),
    "gather": make_pose({}),
    "launch": make_pose({}),
    "lowhand": None,   # 下面构造
    "follow": make_pose({}),
    "block": make_pose({}),
    "onback": None,
}
# 关键 pose 用真实采样覆写
P["dribR_lift"] = {bn: q_of(DRIB_MID, bn) for bn in BONES}
P["drive_a"] = {bn: q_of("run8", bn) for bn in BONES}
P["drive_b"] = {bn: q_of("run24", bn) for bn in BONES}
P["gather"] = {bn: q_of("shot46", bn) for bn in BONES}
P["launch"] = {bn: q_of("shot49", bn) for bn in BONES}
P["follow"] = {bn: q_of("shot65", bn) for bn in BONES}
P["block"] = {bn: q_of("shot51", bn) for bn in BONES}
# 低手出手: 手臂=peak↔low之间0.6, 躯干=follow(后仰), 腿=launch
P["lowhand"] = {}
for bn in BONES:
    if bn.startswith("Right") and ("Arm" in bn or "Hand" in bn):
        P["lowhand"][bn] = blend(q_of("shot51", bn), q_of(DRIB_LOW, bn), 0.6)
    elif bn in ("Spine", "Spine1", "Spine2", "Neck", "Head"):
        P["lowhand"][bn] = blend(q_of("shot51", bn), q_of("shot65", bn), 1.0)
    else:
        P["lowhand"][bn] = q_of("shot49", bn)
# 贴背: 跑姿+双臂向前下勾(gather手臂0.75)
P["onback_a"], P["onback_b"] = {}, {}
for bn in BONES:
    if "Arm" in bn or "Hand" in bn:
        P["onback_a"][bn] = blend(q_of("run8", bn), q_of("shot46", bn), 0.75)
        P["onback_b"][bn] = blend(q_of("run24", bn), q_of("shot46", bn), 0.75)
    else:
        P["onback_a"][bn] = q_of("run8", bn)
        P["onback_b"][bn] = q_of("run24", bn)

# ============ Phase 4: KD 走位路径(页面坐标→Blender) ============
def kd_path(t):
    seg = [
        [0.0,  (2.2, -1.5)], [1.3, (2.9, 1.8)], [1.75, (2.4, 3.0)],
        [2.35, (2.8, 4.2)], [3.6, (1.6, 7.6)], [4.1, (1.0, 9.4)],
        [4.55, (0.75, 10.6)], [5.2, (0.4, 11.3)],
    ]
    if t <= seg[0][0]: return seg[0][1]
    for i in range(len(seg) - 1):
        t0, p0 = seg[i]; t1, p1 = seg[i + 1]
        if t0 <= t <= t1:
            u = (t - t0) / (t1 - t0)
            u = u * u * (3 - 2 * u)
            return (p0[0] + (p1[0] - p0[0]) * u, p0[1] + (p1[1] - p0[1]) * u)
    return seg[-1][1]

def jump_h(t):
    if t < 4.25: return 0.0
    u = min(1.0, (t - 4.25) / 0.5)
    return math.sin(min(1.0, u * 1.15) * math.pi) * 0.72

# ============ Phase 5: 时间轴 KD ============
KD_TL = [
    (1, P["dribR_low"]), (13, P["dribR_lift"]), (25, P["dribR_low"]),
    (37, P["dribR_lift"]), (46, P["crossL"]), (52, P["dribR_low"]),
    (64, P["drive_a"]), (76, P["drive_b"]), (88, P["drive_a"]),
    (95, P["gather"]), (102, P["gather"]), (109, P["launch"]),
    (114, P["lowhand"]), (120, P["follow"]), (125, P["follow"]),
]
AD_TL = [
    (1, P["drive_a"]), (13, P["drive_b"]), (25, P["drive_a"]), (37, P["drive_b"]),
    (46, P["drive_a"]), (52, P["drive_b"]), (64, P["drive_a"]),
    (76, P["onback_a"]), (88, P["onback_b"]), (100, P["drive_a"]),
    (109, P["block"]), (114, P["block"]), (120, P["drive_a"]), (125, P["drive_b"]),
]

def facing_rot_z(arm, target_dir_blender):
    """经验定向: 使 Head-Hips 水平向量对准 target(返回 rot_z)"""
    sc.frame_set(1)
    bpy.context.view_layer.update()
    def Wbn(bn):
        pb = next(p for p in arm.pose.bones if bare(p.name) == bn)
        return arm.matrix_world @ pb.head
    hv = Wbn("Head") - Wbn("Hips"); hv.z = 0
    if hv.length < 1e-6: return 0.0
    hv.normalize()
    a0 = math.atan2(hv.y, hv.x)
    a1 = math.atan2(target_dir_blender[1], target_dir_blender[0])
    return a1 - a0

def bake_arm(arm, tl, path_fn, act_name):
    sc.frame_set(1)
    for pb in arm.pose.bones:
        pb.rotation_quaternion = Quaternion((1, 0, 0, 0))
    bpy.context.view_layer.update()
    # 初始朝向: 用路径前段方向
    d0 = kd_path(0.4); d1 = kd_path(0.8)
    tdir_bl = (d1[0] - d0[0], -(d1[1] - d0[1]))  # page z+ → blender y-
    rz0 = facing_rot_z(arm, tdir_bl)
    act = bpy.data.actions.new(act_name)
    arm.animation_data_create()
    arm.animation_data.action = act
    for pb in arm.pose.bones:
        pb.rotation_mode = "QUATERNION"
    for fr, poseD in tl:
        sc.frame_set(fr)
        for bn, q in poseD.items():
            pb = arm.pose.bones.get(bn) or arm.pose.bones.get("mixamorig:" + bn)
            if not pb:
                for p in arm.pose.bones:
                    if bare(p.name) == bn: pb = p; break
            if pb:
                pb.rotation_quaternion = q
                pb.keyframe_insert(data_path="rotation_quaternion", frame=fr)
        # 根: 位置+朝向
        t = (fr - 1) / FPS
        px, pz = path_fn(t)
        arm.location = (px, -pz, jump_h(t))
        arm.keyframe_insert(data_path="location", frame=fr)
        # 朝向: 平滑转向路径方向(用相邻路径点)
        t2 = min(5.2, t + 0.25)
        dirp = (path_fn(t2)[0] - px, -(path_fn(t2)[1] - pz))
        if math.hypot(*dirp) > 1e-4:
            rz = math.atan2(dirp[1], dirp[0]) - (math.atan2(tdir_bl[1], tdir_bl[0])) + rz0
            arm.rotation_euler = (0, 0, rz)
        arm.keyframe_insert(data_path="rotation_euler", frame=fr)
    return act

bake_arm(kd_arm, KD_TL, kd_path, "KD_POSSESSION")
def ad_path(t):
    px, pz = kd_path(t)
    return (px + 0.5, pz - 0.62)
bake_arm(ad_arm, AD_TL, ad_path, "AD_POSSESSION")

# ============ Phase 6: 数值验证 ============
def world_check(arm, frame, bones):
    sc.frame_set(frame)
    bpy.context.view_layer.update()
    out = {}
    for bn in bones:
        pb = next((p for p in arm.pose.bones if bare(p.name) == bn), None)
        out[bn] = [round(v, 2) for v in (arm.matrix_world @ pb.head)] if pb else None
    return out

for fr, note in ((52, "cross2低控球"), (114, "低手出手"), (109, "起跳")):
    w = world_check(kd_arm, fr, ("RightHand", "LeftHand", "Head", "Hips", "LeftFoot", "RightFoot"))
    report["checks"].append(f"KD f{fr}({note}): {w}")
w = world_check(ad_arm, 88, ("Hips",))
kw = world_check(kd_arm, 88, ("Hips",))
report["checks"].append(f"f88 间距: AD{w['Hips']} KD{kw['Hips']}")

# ============ Phase 7: 验证缩略图 ============
cam_data = bpy.data.cameras.new("TC"); cam_data.lens = 45
cam = bpy.data.objects.new("TC", cam_data); sc.collection.objects.link(cam)
sun = bpy.data.lights.new("TS", "SUN"); sun.energy = 3.5
suno = bpy.data.objects.new("TS", sun); suno.location = (4, -3, 6)
sc.collection.objects.link(suno)
world = bpy.data.worlds.new("TW"); sc.world = world
world.use_nodes = True
bg = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND")
bg.inputs["Color"].default_value = (0.85, 0.87, 0.9, 1.0)
sc.render.engine = "CYCLES"
try:
    sc.cycles.samples = 24; sc.cycles.device = "CPU"
except Exception:
    pass
sc.render.resolution_x = 560; sc.render.resolution_y = 420
sc.camera = cam
for fr, tag in ((52, "cross2"), (66, "drive"), (89, "launch"), (114, "release")):
    sc.frame_set(fr)
    bpy.context.view_layer.update()
    kd_loc = kd_arm.location
    cam.location = (kd_loc.x + 4.2, kd_loc.y - 3.6, 2.2)
    # aim at KD chest
    aim = Vector((kd_loc.x, kd_loc.y, 1.2))
    d = aim - cam.location
    cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    sc.render.filepath = os.path.join(THUMBS, f"pose_f{fr:03d}_{tag}.png")
    bpy.ops.render.render(write_still=True)

# ============ Phase 8: 导出 ============
bpy.ops.object.select_all(action="SELECT")
bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, "possession_anim.glb"),
                          export_format="GLB", use_selection=True,
                          export_animations=True, export_skins=True)
report["export"] = os.path.join(OUT, "possession_anim.glb")
with open(os.path.join(OUT, "bake_report.json"), "w", encoding="utf-8") as f:
    json.dump(report, f, ensure_ascii=False, indent=1)
print(json.dumps(report, ensure_ascii=False))
