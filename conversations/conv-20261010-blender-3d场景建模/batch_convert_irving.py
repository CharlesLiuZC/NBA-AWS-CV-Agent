# -*- coding: utf-8 -*-
"""Blender 批处理: 欧文FBX→GLB转换 + 动作画像 + 缩略图 + 篮筐测量归一"""
import bpy, os, json, math, glob
from mathutils import Vector

WORK = r"C:\Users\Charles\Desktop\irving_work"
OUT = r"C:\Users\Charles\Desktop\NBA-WebGL-Complete-20261010\artifacts\irving_v1"
HOOP_OUT = r"C:\Users\Charles\Desktop\NBA-WebGL-Complete-20261010\artifacts\hoop_v1"
THUMBS = os.path.join(OUT, "thumbs")
os.makedirs(THUMBS, exist_ok=True)
os.makedirs(HOOP_OUT, exist_ok=True)


def v3d():
    import contextlib
    try:
        win = bpy.context.window or bpy.context.window_manager.windows[0]
    except Exception:
        return contextlib.nullcontext()
    for area in win.screen.areas:
        if area.type == 'VIEW_3D':
            region = next(r for r in area.regions if r.type == 'WINDOW')
            return bpy.context.temp_override(window=win, screen=win.screen, area=area, region=region)
    return contextlib.nullcontext()

report = {"clips": [], "errors": []}
TARGET_H = 1.88  # 欧文真实身高

# ---------- 干净场景 ----------
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.engine = "CYCLES"
try:
    sc.cycles.samples = 24
    sc.cycles.device = "CPU"
except Exception:
    pass
world = bpy.data.worlds.new("ThumbWorld"); sc.world = world
world.use_nodes = True
bg = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND")
bg.inputs["Color"].default_value = (0.85, 0.87, 0.9, 1.0)
bg.inputs["Strength"].default_value = 1.0
sc.render.resolution_x = 480; sc.render.resolution_y = 360

# 缩略图相机+灯(一次建好)
cam_data = bpy.data.cameras.new("ThumbCam"); cam_data.lens = 50
cam = bpy.data.objects.new("ThumbCam", cam_data); cam.location = (2.3, -2.7, 1.5)
sc.collection.objects.link(cam)
aim = bpy.data.objects.new("ThumbAim", None); aim.location = (0, 1.0, 0)
sc.collection.objects.link(aim)
con = cam.constraints.new("TRACK_TO"); con.target = aim
con.track_axis = "TRACK_NEGATIVE_Z"; con.up_axis = "UP_Y"
sun = bpy.data.lights.new("ThumbSun", "SUN"); sun.energy = 3.0
suno = bpy.data.objects.new("ThumbSun", sun); suno.location = (3, -2, 5)
sc.collection.objects.link(suno)
sc.camera = cam

def world_height():
    mn, mx = 1e9, -1e9
    for o in bpy.context.scene.objects:
        if o.type == "MESH":
            for c in o.bound_box:
                w = o.matrix_world @ Vector(c)
                mn = min(mn, w.z); mx = max(mx, w.z)
    return mx - mn, mx

THUMB_KEEP = ("ThumbCam", "ThumbSun", "ThumbAim")
def clean_all():
    for o in list(bpy.context.scene.objects):
        if o.name.split(".")[0] in THUMB_KEEP:
            continue
        bpy.data.objects.remove(o, do_unlink=True)
    for a in list(bpy.data.actions):
        bpy.data.actions.remove(a)
    for m in list(bpy.data.materials):
        if not m.users:
            bpy.data.materials.remove(m)

def find_armature():
    for o in bpy.context.scene.objects:
        if o.type == "ARMATURE":
            return o

def hand_bone_name(arm):
    for b in arm.data.bones:
        if "hand" in b.name.lower() and ("right" in b.name.lower() or b.name.lower().endswith(".r")):
            return b.name
    for b in arm.data.bones:
        if "hand" in b.name.lower():
            return b.name
    return None

def export_selection(fname, animations):
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.export_scene.gltf(
        filepath=fname, export_format="GLB", use_selection=True,
        export_animations=animations, export_skins=True, export_morph=True)

def thumbnail(fname):
    sc.render.filepath = fname
    bpy.ops.render.render(write_still=True)

# ---------- 1. rest 模型 ----------
model_fbx = os.path.join(WORK, "model", "tripo_rigging_4d7a15de-5ca8-4c3c-9b10-cfcdbb6c44f5.fbx")
with v3d(): bpy.ops.import_scene.fbx(filepath=model_fbx)
arm = find_armature()
h, top = world_height()
report["rest"] = {"armature": arm.name if arm else None,
                  "bones": len(arm.data.bones) if arm else 0,
                  "sample_bones": [b.name for b in arm.data.bones][:10] if arm else [],
                  "height_raw": round(h, 3),
                  "texture_materials": [m.name for m in bpy.data.materials]}
scale = TARGET_H / h if h > 0 else 1.0
if arm:
    arm.scale = tuple(v * scale for v in arm.scale)
bpy.context.view_layer.update()
h2, _ = world_height()
report["rest"]["height_norm"] = round(h2, 3)
export_selection(os.path.join(OUT, "irving_rest.glb"), False)
clean_all()

# ---------- 2. 7 段动作 ----------
clip_fbxs = sorted(glob.glob(os.path.join(WORK, "anims", "*.fbx")))
for idx, fbx in enumerate(clip_fbxs, 1):
    try:
        with v3d(): bpy.ops.import_scene.fbx(filepath=fbx)
        arm = find_armature()
        if not arm:
            report["errors"].append(f"{os.path.basename(fbx)}: no armature"); clean_all(); continue
        h, _ = world_height()
        s = TARGET_H / h if h > 0 else 1.0
        arm.scale = tuple(v * s for v in arm.scale)
        ad = arm.animation_data or arm.animation_data_create()
        act = ad.action
        if not act:
            report["errors"].append(f"{os.path.basename(fbx)}: no action"); clean_all(); continue
        if hasattr(ad, "action_slot") and ad.action_slot is None:
            try: ad.action_slot = act.slots[0]
            except Exception: pass
        f0, f1 = [int(v) for v in act.frame_range]
        # 动作画像: 6采样点 手高/髋XY
        hbn = hand_bone_name(arm)
        prof = []
        for fr in range(f0, f1 + 1, max(1, (f1 - f0) // 6)):
            sc.frame_set(fr); bpy.context.view_layer.update()
            hips = arm.pose.bones.get("mixamorig:Hips") or arm.pose.bones[1] if len(arm.pose.bones) > 1 else None
            hp = arm.matrix_world @ hips.head if hips else None
            hb = arm.pose.bones.get(hbn) if hbn else None
            hw = arm.matrix_world @ hb.head if hb else None
            prof.append({"f": fr, "hand_z": round(hw.z, 2) if hw else None,
                         "hips_xy": [round(hp.x, 2), round(hp.y, 2)] if hp else None})
        sc.frame_set((f0 + f1) // 2)
        entry = {"idx": idx, "file": os.path.basename(fbx), "action": act.name,
                 "frames": [f0, f1], "profile": prof}
        report["clips"].append(entry)
        export_selection(os.path.join(OUT, f"irving_clip_{idx:02d}.glb"), True)
    except Exception as e:
        report["errors"].append(f"{os.path.basename(fbx)}: {e}")
    finally:
        clean_all()

# ---------- 3. 篮筐: 导入+测量+缩略图(不导出, 待定朝向) ----------
with v3d(): bpy.ops.import_scene.gltf(filepath=os.path.join(WORK, "hoop", "篮筐.glb"))
mn = Vector((1e9,)*3); mx = Vector((-1e9,)*3)
objs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
for o in objs:
    for c in o.bound_box:
        w = o.matrix_world @ Vector(c)
        mn.x = min(mn.x, w.x); mn.y = min(mn.y, w.y); mn.z = min(mn.z, w.z)
        mx.x = max(mx.x, w.x); mx.y = max(mx.y, w.y); mx.z = max(mx.z, w.z)
report["hoop"] = {"bbox_min": [round(v, 3) for v in mn], "bbox_max": [round(v, 3) for v in mx],
                  "size": [round(mx.x - mn.x, 3), round(mx.y - mn.y, 3), round(mx.z - mn.z, 3)]}
# 环绕四视角缩略图定朝向
for i, (px, py) in enumerate(((3.5, -3.5), (3.5, 3.5), (-3.5, 3.5), (-3.5, -3.5)), 1):
    cam.location = (px, py, 2.6)
    aim.location = ((mn.x + mx.x) / 2, (mn.y + mx.y) / 2, (mn.z + mx.z) / 2)
    thumbnail(os.path.join(HOOP_OUT, f"hoop_view{i}.png"))
# 顶视图看篮筐环在哪个方向
cam.location = (0.01, 0.01, 5.5); cam.rotation_euler = (0, 0, 0)
aim.location = (0, 0, 1)
con.track_axis = "TRACK_NEGATIVE_Z"
thumbnail(os.path.join(HOOP_OUT, "hoop_top.png"))

with open(os.path.join(OUT, "irving_manifest.json"), "w", encoding="utf-8") as f:
    json.dump(report, f, ensure_ascii=False, indent=1)
print(json.dumps(report, ensure_ascii=False))
