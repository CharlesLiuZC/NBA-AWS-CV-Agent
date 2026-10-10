import bpy, json

# 打开成品球场资产（当前场景是默认 Cube 场景，无价值，可安全替换）
BLEND = r"C:\Users\Charles\Desktop\NBA_SVG_2D_Hero_20261010\02_project_snapshot\artifacts\blender_hero_v1\courtside_foundation.blend"
bpy.ops.wm.open_mainfile(filepath=BLEND)

scene = bpy.context.scene
info = {
    "scene_name": scene.name,
    "blender_version": ".".join(map(str, bpy.app.version)),
    "object_count": len(scene.objects),
    "collection_tree": {},
    "type_counts": {},
    "armatures": [],
    "actions": [],
    "cameras": [],
    "lights": [],
    "material_count": len(bpy.data.materials),
    "image_count": len(bpy.data.images),
    "frame_range": [scene.frame_start, scene.frame_end],
}

def walk(col, depth=0):
    return {
        "objects": [o.name for o in col.objects],
        "children": {c.name: walk(c, depth+1) for c in col.children},
    }

info["collection_tree"] = {scene.collection.name: walk(scene.collection)}

for o in scene.objects:
    info["type_counts"][o.type] = info["type_counts"].get(o.type, 0) + 1
    if o.type == "ARMATURE":
        info["armatures"].append({
            "name": o.name,
            "bones": [b.name for b in o.data.bones],
            "location": [round(v, 2) for v in o.location],
        })
    elif o.type == "CAMERA":
        info["cameras"].append({"name": o.name, "location": [round(v,2) for v in o.location]})
    elif o.type == "LIGHT":
        info["lights"].append({"name": o.name, "type": o.data.type, "location": [round(v,2) for v in o.location]})

info["actions"] = [a.name for a in bpy.data.actions]
print(json.dumps(info, ensure_ascii=False))
