import bpy, json
from mathutils import Vector
sc = bpy.context.scene
sc.frame_set(80)
bpy.context.view_layer.update()
res = {}
# 人物网格(排除棱角球)
for o in bpy.data.collections["Durant"].objects:
    if o.type == "MESH":
        mn = Vector((1e9,)*3); mx = Vector((-1e9,)*3)
        for c in o.bound_box:
            w = o.matrix_world @ Vector(c)
            mn.x=min(mn.x,w.x); mn.y=min(mn.y,w.y); mn.z=min(mn.z,w.z)
            mx.x=max(mx.x,w.x); mx.y=max(mx.y,w.y); mx.z=max(mx.z,w.z)
        res[o.name] = {"bbox_min":[round(v,2) for v in mn], "bbox_max":[round(v,2) for v in mx],
                       "size":[round(mx.x-mn.x,2), round(mx.y-mn.y,2), round(mx.z-mn.z,2)]}
# 头顶骨骼世界位置
rig = bpy.data.objects["Durant_rig"]
for bn in ("mixamorig:Head", "mixamorig:HeadTop_End", "mixamorig:LeftFoot", "mixamorig:RightFoot", "mixamorig:Hips"):
    pb = rig.pose.bones.get(bn)
    if pb:
        w = rig.matrix_world @ pb.head
        res["bone_"+bn] = [round(v,2) for v in w]
print(json.dumps(res, ensure_ascii=False))
