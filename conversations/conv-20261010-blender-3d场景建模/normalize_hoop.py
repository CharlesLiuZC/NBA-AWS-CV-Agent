# -*- coding: utf-8 -*-
"""篮筐归一化: 定标 S(默认按篮板宽1.83m锚定) + 环心几何估计 + 导出 hoop_web.glb
最终烘焙: 环心XY=原点, 环离地3.048m, 环延伸朝 -Y(场地侧), 地板参考不强制(无立柱时)"""
import bpy, json, math
from mathutils import Vector

SRC = r"C:\Users\Charles\Desktop\irving_work\hoop\篮筐.glb"
OUT = r"C:\Users\Charles\Desktop\NBA-WebGL-Complete-20261010\artifacts\hoop_v1\hoop_web.glb"
S = 2.53          # 按篮板宽锚定: 1.83/0.723
RIM_D = 0.4572    # NBA 环内径0.4572
BOARD_W, BOARD_H, RIM_H = 1.8288, 1.0668, 3.048

bpy.ops.wm.read_factory_settings(use_empty=True)
with bpy.context.temp_override():
    bpy.ops.import_scene.gltf(filepath=SRC)

obj = next(o for o in bpy.context.scene.objects if o.type == "MESH")
obj.scale = (S, S, S)
bpy.context.view_layer.update()

# 世界顶点采样
mesh = obj.evaluated_get(bpy.context.view_layer.depsgraph).to_mesh()
mx = obj.matrix_world
verts = [mx @ Vector(v.co) for v in mesh.vertices]
step = max(1, len(verts) // 40000)
verts = verts[::step]
xs = [v.x for v in verts]; ys = [v.y for v in verts]; zs = [v.z for v in verts]
minx, maxx = min(xs), max(xs); miny, maxy = min(ys), max(ys); minz, maxz = min(zs), max(zs)
info = {"scaled_bbox": {"min": [round(minx,3),round(miny,3),round(minz,3)],
                        "max": [round(maxx,3),round(maxy,3),round(maxz,3)]}}

# 环心估计: 最前沿(maxY)回退半个环径; 环高度 = 板底+0.30 (板顶=maxZ, 板高1.0668)
board_top = maxz
board_bottom = board_top - BOARD_H
rim_front_y = maxy
rim_center = Vector(((minx + maxx) / 2, rim_front_y - RIM_D / 2, board_bottom + 0.30))
info["rim_center_est"] = [round(c, 3) for c in rim_center]
info["board_top"] = round(board_top, 3)

# 烘焙: 环心→(0,0,3.048), 前沿朝 -Y
dz = RIM_H - rim_center.z
obj.location = (-rim_center.x, -rim_center.y, dz)
obj.rotation_euler = (0, 0, 0)
bpy.context.view_layer.update()

# 验证导出后包络
info["final_bbox"] = {
    "min": [round(minx - rim_center.x, 3), round(miny - rim_center.y, 3), round(minz + dz, 3)],
    "max": [round(maxx - rim_center.x, 3), round(maxy - rim_center.y, 3), round(maxz + dz, 3)],
}

bpy.ops.object.select_all(action="SELECT")
bpy.ops.export_scene.gltf(filepath=OUT, export_format="GLB", use_selection=True,
                          export_animations=False)
info["export"] = OUT
print(json.dumps(info, ensure_ascii=False))
