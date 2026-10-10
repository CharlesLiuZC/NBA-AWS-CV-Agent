import bpy, json
from mathutils import Matrix
report = {}
# 1) HOU_01 全部件清单+绑定
parts = [o for o in bpy.data.objects if o.name.startswith("HOU_01_") and o.name != "HOU_01_rig"]
report["part_count"] = len(parts)
sample = []
for p in parts[:4]:
    inv = p.matrix_parent_inverse
    sample.append({
        "name": p.name,
        "parent": p.parent.name if p.parent else None,
        "ptype": p.parent_type,
        "pbone": p.get("parent_bone") if hasattr(p, "get") else None,
        "parent_bone_attr": p.parent_bone if p.parent_type == "BONE" else None,
        "inv_trans": [round(v,2) for v in inv.translation],
        "basis_trans": [round(v,2) for v in p.matrix_basis.translation],
        "world": [round(v,2) for v in p.matrix_world.translation],
    })
report["sample"] = sample
# 2) 有没有重名变体(.001)
dupes = [o.name for o in bpy.data.objects if (o.name.startswith("HOU_01_torso") or o.name.startswith("DAL_05_torso"))]
report["dupes"] = dupes
# 3) rig 的 matrix_world 与 data
rig = bpy.data.objects["HOU_01_rig"]
report["rig"] = {"world": [round(v,2) for v in rig.matrix_world.translation],
                 "loc": [round(v,2) for v in rig.location],
                 "type": str(rig.parent_type if hasattr(rig,'parent_type') else ''),
                 "parent": rig.parent.name if rig.parent else None,
                 "colls": [c.name for c in rig.users_collection]}
p0 = bpy.data.objects["HOU_01_torso"]
report["torso_colls"] = [c.name for c in p0.users_collection]
# 4) 每人偶部件计数
cnt = {}
for team in ("HOU","DAL"):
    for i in range(1,6):
        pre = f"{team}_{i:02d}_"
        cnt[f"{team}_{i:02d}"] = len([o for o in bpy.data.objects if o.name.startswith(pre) and not o.name.endswith("_rig") and "_rig" not in o.name])
report["per_player_parts"] = cnt
print(json.dumps(report, ensure_ascii=False, indent=1))
