import bpy, json
sc = bpy.context.scene
sc.frame_set(51)
bpy.context.view_layer.update()
from mathutils import Vector
report = []
for team in ("HOU","DAL"):
    for i in range(1,6):
        name = f"{team}_{i:02d}_rig"
        rig = bpy.data.objects.get(name)
        if not rig:
            report.append({"name": name, "MISSING": True}); continue
        ad = rig.animation_data
        nla = 0
        if ad and ad.nla_tracks:
            nla = sum(len(t.strips) for t in ad.nla_tracks)
        entry = {
            "name": name,
            "action": ad.action.name if (ad and ad.action) else None,
            "nla_strips": nla,
            "rig_loc": [round(v,2) for v in rig.matrix_world.translation],
        }
        for part_sfx in ("torso","upper_arm.L","shoe.L"):
            p = bpy.data.objects.get(f"{team}_{i:02d}_{part_sfx}")
            if p:
                w = p.matrix_world.translation
                entry[part_sfx] = [round(v,2) for v in w]
        report.append(entry)
# Durant + 全场景游离对象筛查(高度>0.5且不在相机附近的人偶部件)
d = bpy.data.objects.get("Durant_rig")
if d:
    report.append({"name":"Durant_rig","action": d.animation_data.action.name if d.animation_data and d.animation_data.action else None,
                   "rig_loc":[round(v,2) for v in d.matrix_world.translation]})
print(json.dumps(report, ensure_ascii=False))
