import bpy, json
from mathutils import Vector
SRC = r"C:\Users\Charles\Desktop\irving_work\hoop\篮筐.glb"
OUT = r"C:\Users\Charles\Desktop\NBA-WebGL-Complete-20261010\artifacts\hoop_v1\hoop_web.glb"
RIM_H = 3.048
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
# 环带: [0.76,0.84]H 窗口, 半径约束 r95∈[0.045,0.095], 取 hollow*n 最大
best = None
z = minz + 0.84*H
while z > minz + 0.76*H:
    pts = [v for v in verts if abs(v.z - z) <= 0.006]
    if len(pts) >= 30:
        n = len(pts)
        cx = sum(p.x for p in pts)/n; cy = sum(p.y for p in pts)/n
        rs = sorted(((p.x-cx)**2+(p.y-cy)**2)**0.5 for p in pts)
        r95 = rs[int(n*0.95)]
        if 0.045 <= r95 <= 0.095:
            hollow = sum(1 for r in rs if r < 0.35*r95)/n
            score = hollow*n
            if best is None or score > best["score"]:
                best = {"score": score, "z": z, "cx": cx, "cy": cy, "r95": r95, "n": n, "hollow": round(hollow,3)}
    z -= 0.003
assert best, "rim band not found"
S = RIM_H / (best["z"] - minz)
info = {"rim": {k: round(v,4) if isinstance(v,float) else v for k,v in best.items()},
        "minz": round(minz,4), "scale": round(S,4),
        "rim_dia_m": round(2*best["r95"]*S,3), "total_h_m": round(H*S,3)}
bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
obj.scale = (S,S,S)
obj.location = (-best["cx"]*S, -best["cy"]*S, RIM_H - best["z"]*S)
bpy.context.view_layer.update()
info["floor_z_check"] = round(minz*S + obj.location.z, 4)
bpy.ops.object.select_all(action="SELECT")
bpy.ops.export_scene.gltf(filepath=OUT, export_format="GLB", use_selection=True, export_animations=False)
info["export"] = OUT
print(json.dumps(info, ensure_ascii=False))
