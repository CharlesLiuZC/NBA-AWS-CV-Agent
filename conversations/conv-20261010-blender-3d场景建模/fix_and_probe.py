# -*- coding: utf-8 -*-
"""修复 slotted action 绑定 + 程序化扫帧找出手时刻"""
import bpy, json
from mathutils import Vector

sc = bpy.context.scene
rig = bpy.data.objects["Durant_rig"]
shot = bpy.data.actions["durant_shot"]
report = {}

# action 结构
report["fcurves"] = len(shot.fcurves)
report["slots"] = [s.name for s in shot.slots] if hasattr(shot, "slots") else "no-slots-attr"
report["layers"] = len(shot.layers) if hasattr(shot, "layers") else None

# 正确绑定: action + action_slot
ad = rig.animation_data or rig.animation_data_create()
ad.action = shot
if hasattr(ad, "action_slot"):
    if ad.action_slot is None and len(shot.slots) > 0:
        ad.action_slot = shot.slots[0]
    report["action_slot"] = ad.action_slot.name if ad.action_slot else None

# 扫帧: 右手/头/双脚世界高度
rows = []
for f in range(1, 160, 5):
    sc.frame_set(f)
    bpy.context.view_layer.update()
    def W(bn):
        pb = rig.pose.bones.get(bn)
        return rig.matrix_world @ pb.head if pb else None
    rh, lf, rf, hips = W("mixamorig:RightHand"), W("mixamorig:LeftFoot"), W("mixamorig:RightFoot"), W("mixamorig:Hips")
    rows.append({"f": f,
                 "rh_z": round(rh.z,2), "rh_x": round(rh.x,2), "rh_y": round(rh.y,2),
                 "lf_z": round(lf.z,2), "rf_z": round(rf.z,2), "hips_z": round(hips.z,2)})
report["sweep"] = rows

# 出手帧 = 右手高度峰值(球离手瞬间手在最高点)
best = max(rows, key=lambda r: r["rh_z"])
report["peak_hand_frame"] = best
print(json.dumps(report, ensure_ascii=False))
