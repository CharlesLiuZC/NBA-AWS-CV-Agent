import bpy, json
from mathutils import Vector
SRC = r"C:\Users\Charles\Desktop\irving_work\hoop\篮筐.glb"
OUT = r"C:\Users\Charles\Desktop\NBA-WebGL-Complete-20261010\artifacts\hoop_v1\hoop_web.glb"
RIM_H, RIM_FRAC = 3.048, 0.79
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=SRC)
obj = next(o for o in bpy.context.scene.objects if o.type == "MESH")
bpy.context.view_layer.update()
mesh = obj.evaluated_get(bpy.context.view_layer.depsgraph).to_mesh()
verts = [obj.matrix_world @ Vector(v.co) for v in mesh.vertices]
verts = verts[::max(1, len(verts)//200000)]
zs = [v.z for v in verts]
minz, maxz = min(zs), max(zs)
H = maxz - minz
z_r = minz + RIM_FRAC * H
pts = [v for v in verts if abs(v.z - z_r) <= 0.006]
n = len(pts)
cx = sum(p.x for p in pts)/n; cy = sum(p.y for p in pts)/n
bx = max(p.x for p in pts) - min(p.x for p in pts)
S = RIM_H / (z_r - minz)
dia = bx * S
info = {"rim_frac": RIM_FRAC, "band_n": n, "cx": round(cx,4), "cy": round(cy,4),
        "scale": round(S,4), "dia_check_m": round(dia,3), "total_h_m": round(H*S,3)}
info["dia_warn"] = "mixed-band estimate" if not (0.38 < dia < 0.60) else "ok"
bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
obj.scale = (S,S,S)
obj.location = (-cx*S, -cy*S, RIM_H - z_r*S)
bpy.context.view_layer.update()
info["floor_z_check"] = round(minz*S + obj.location.z, 4)
bpy.ops.object.select_all(action="SELECT")
bpy.ops.export_scene.gltf(filepath=OUT, export_format="GLB", use_selection=True, export_animations=False)
info["export"] = OUT
print(json.dumps(info, ensure_ascii=False))
