import bpy, json
from mathutils import Vector
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=r"C:\Users\Charles\Desktop\irving_work\hoop\篮筐.glb")
obj = next(o for o in bpy.context.scene.objects if o.type == "MESH")
bpy.context.view_layer.update()
mesh = obj.evaluated_get(bpy.context.view_layer.depsgraph).to_mesh()
verts = [obj.matrix_world @ Vector(v.co) for v in mesh.vertices]
step = max(1, len(verts) // 200000)
verts = verts[::step]
zs = [v.z for v in verts]
minz, maxz = min(zs), max(zs)
width = max(v.x for v in verts) - min(v.x for v in verts)
print(f"H={maxz-minz:.4f} W={width:.4f}")
rows = []
frac = 1.0
while frac >= 0.05:
    z = minz + frac * (maxz - minz)
    pts = [v for v in verts if abs(v.z - z) <= 0.012]
    if len(pts) >= 15:
        n = len(pts)
        cx = sum(p.x for p in pts)/n; cy = sum(p.y for p in pts)/n
        rs = sorted(((p.x-cx)**2+(p.y-cy)**2)**0.5 for p in pts)
        r95 = rs[int(n*0.95)]
        hollow = sum(1 for r in rs if r < 0.35*r95)/n
        bx = max(p.x for p in pts)-min(p.x for p in pts)
        by = max(p.y for p in pts)-min(p.y for p in pts)
        rows.append(f"z%={frac*100:4.0f} n={n:5d} bx={bx:.3f} by={by:.3f} r95={r95:.3f} hollow={hollow:.2f}")
    frac -= 0.02
print("\n".join(rows))
