# -*- coding: utf-8 -*-
"""导入杜兰特角色 + shot/dribble/run 三段动画, 绑定并试渲染"""
import bpy, json, os

D = r"C:\Users\Charles\Desktop\NBA-WebGL-Complete-20261010\artifacts\durant_web_v6\assets"
report = {}

# 先删重跑残留(按命名约定收集)
for col in list(bpy.data.collections):
    if col.name.startswith("durant_import") or col.name == "Durant":
        for ob in list(col.objects):
            bpy.data.objects.remove(ob, do_unlink=True)
        bpy.context.scene.collection.children.unlink(col)

# ---------- 1. 导入角色本体 ----------
before = set(bpy.data.objects)
bpy.ops.import_scene.gltf(filepath=os.path.join(D, "character_rest.glb"))
new_objs = [o for o in bpy.data.objects if o not in before]
durant_col = bpy.data.collections.new("Durant")
bpy.context.scene.collection.children.link(durant_col)
for o in new_objs:
    for c in o.users_collection:
        c.objects.unlink(o)
    durant_col.objects.link(o)

arms = [o for o in new_objs if o.type == "ARMATURE"]
report["armatures"] = []
for a in arms:
    a.name = "Durant_rig" if a.name != "Durant_rig" else a.name
    report["armatures"].append({
        "name": a.name,
        "bones": len(a.data.bones),
        "sample_bones": [b.name for b in a.data.bones][:18],
    })

# 世界包围盒(整个人物)
meshes = [o for o in new_objs if o.type == "MESH"]
if meshes:
    import mathutils
    mn = mathutils.Vector((1e9,)*3); mx = mathutils.Vector((-1e9,)*3)
    for o in meshes:
        for c in o.bound_box:
            w = o.matrix_world @ mathutils.Vector(c)
            mn.x = min(mn.x, w.x); mn.y = min(mn.y, w.y); mn.z = min(mn.z, w.z)
            mx.x = max(mx.x, w.x); mx.y = max(mx.y, w.y); mx.z = max(mx.z, w.z)
    report["bbox_min"] = [round(v,2) for v in mn]
    report["bbox_max"] = [round(v,2) for v in mx]
    report["height_m"] = round(mx.z - mn.z, 2)
report["mesh_count"] = len(meshes)

# ---------- 2. 导入 clip_03(shot)/11(dribble)/14(run) 并抽action ----------
for clip, label in (("clip_03", "shot"), ("clip_11", "dribble"), ("clip_14", "run")):
    acts_before = set(bpy.data.actions)
    objs_before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=os.path.join(D, f"{clip}.glb"))
    new_acts = [a for a in bpy.data.actions if a not in acts_before]
    new_obs = [o for o in bpy.data.objects if o not in objs_before]
    # 删除导入产生的对象, 只留action
    for o in new_obs:
        bpy.data.objects.remove(o, do_unlink=True)
    for a in new_acts:
        a.name = f"durant_{label}" if not a.name.startswith("durant_") else a.name
    report[label] = {"actions": [a.name for a in new_acts],
                     "frames": {a.name: [a.frame_range[0], a.frame_range[1]] for a in new_acts}}

# 清理孤立数据
bpy.ops.outliner.orphans_purge(do_recursive=True) if False else None

# ---------- 3. 绑定 shot 到杜兰特, 先摆中间帧看姿态 ----------
if arms:
    ad = arms[0].animation_data_create() if not arms[0].animation_data else arms[0].animation_data
    shot = bpy.data.actions.get("durant_shot")
    if shot:
        ad.action = shot
        bpy.context.scene.frame_set(int(shot.frame_range[1] * 0.5))

sc = bpy.context.scene
sc.render.filepath = r"C:\Users\Charles\Desktop\nba_freeze_renders\durant_import_test.png"
bpy.ops.render.render(write_still=True)
print(json.dumps(report, ensure_ascii=False))
