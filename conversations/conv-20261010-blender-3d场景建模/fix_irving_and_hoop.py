# -*- coding: utf-8 -*-
"""修复批: 欧文clips以rigging网格为载体重导 + 篮筐按环高锚定(代理探针数据)"""
import bpy, json, glob, os
from mathutils import Vector

WORK = r"C:\Users\Charles\Desktop\irving_work"
OUT = r"C:\Users\Charles\Desktop\NBA-WebGL-Complete-20261010\artifacts\irving_v1"
HOOP_OUT = r"C:\Users\Charles\Desktop\NBA-WebGL-Complete-20261010\artifacts\hoop_v1\hoop_web.glb"
report = {"clips": [], "errors": []}

def purge_actions():
    for a in list(bpy.data.actions):
        bpy.data.actions.remove(a)

# ---------- 1. 欧文: 载体网格 + 逐段动作 ----------
bpy.ops.wm.read_factory_settings(use_empty=True)
carrier_fbx = os.path.join(WORK, "model", "tripo_rigging_4d7a15de-5ca8-4c3c-9b10-cfcdbb6c44f5.fbx")
bpy.ops.import_scene.fbx(filepath=carrier_fbx)
arm = next(o for o in bpy.context.scene.objects if o.type == "ARMATURE")
# 高度归一 1.88m
mn, mx = 1e9, -1e9
for o in bpy.context.scene.objects:
    if o.type == "MESH":
        for c in o.bound_box:
            w = o.matrix_world @ Vector(c)
            mn = min(mn, w.z); mx = max(mx, w.z)
s = 1.88 / (mx - mn)
arm.scale = tuple(v * s for v in arm.scale)
bpy.context.view_layer.update()
report["carrier_height"] = round(mx - mn, 3)
report["carrier_scale"] = round(s, 4)

for idx, fbx in enumerate(sorted(glob.glob(os.path.join(WORK, "anims", "*.fbx"))), 1):
    try:
        before_objs = set(bpy.data.objects)
        bpy.ops.import_scene.fbx(filepath=fbx)
        new_arms = [o for o in bpy.data.objects if o not in before_objs and o.type == "ARMATURE"]
        src = next((a for a in new_arms if a.animation_data and a.animation_data.action), None)
        act = src.animation_data.action if src else None
        if act:
            # 绑到载体
            ad = arm.animation_data or arm.animation_data_create()
            ad.action = act
            if hasattr(ad, "action_slot") and ad.action_slot is None:
                try: ad.action_slot = act.slots[0]
                except Exception: pass
            bpy.context.view_layer.update()
            f0, f1 = [int(v) for v in act.frame_range]
            report["clips"].append({"idx": idx, "action": act.name, "frames": [f0, f1]})
            bpy.ops.object.select_all(action="DESELECT")
            arm.select_set(True)
            for o in bpy.context.scene.objects:
                if o.name != arm.name and o.type == "MESH":
                    o.select_set(True)
            bpy.ops.export_scene.gltf(
                filepath=os.path.join(OUT, f"irving_clip_{idx:02d}.glb"),
                export_format="GLB", use_selection=True,
                export_animations=True, export_skins=True)
        else:
            report["errors"].append(f"clip{idx}: no action")
        # 删除本次导入的骨架对象, 清动作
        for o in [o for o in bpy.data.objects if o not in before_objs]:
            bpy.data.objects.remove(o, do_unlink=True)
        if arm.animation_data:
            arm.animation_data.action = None
        purge_actions()
    except Exception as e:
        report["errors"].append(f"clip{idx}: {e}")

# rest 也用同载体重导(纹理版)
bpy.ops.object.select_all(action="SELECT")
bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, "irving_rest.glb"),
                          export_format="GLB", use_selection=True,
                          export_animations=False, export_skins=True)

# ---------- 2. 篮筐: 代理探针数据 锚定环高 ----------
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=os.path.join(WORK, "hoop", "篮筐.glb"))
obj = next(o for o in bpy.context.scene.objects if o.type == "MESH")
bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
RING = {"x": -0.09, "y": 0.0, "z": 0.089, "floor": -0.489, "dia": 0.36}
S = 3.048 / (RING["z"] - RING["floor"])
obj.scale = (S, S, S)
obj.location = (-RING["x"]*S, -RING["y"]*S, 3.048 - RING["z"]*S)
bpy.context.view_layer.update()
report["hoop"] = {"scale": round(S, 4), "dia_m": round(RING["dia"]*S, 3),
                  "total_h_m": round(0.979*S, 3),
                  "floor_check": round(RING["floor"]*S + obj.location.z, 4)}
bpy.ops.object.select_all(action="SELECT")
bpy.ops.export_scene.gltf(filepath=HOOP_OUT, export_format="GLB", use_selection=True, export_animations=False)
print(json.dumps(report, ensure_ascii=False))
