import bpy, json, os
sc = bpy.context.scene
sc.camera = bpy.data.objects["Hero_Freeze_Camera"]
sc.render.image_settings.file_format = "PNG"
sc.render.fps = 24
sc.frame_start = 1; sc.frame_end = 120
OUT = r"D:\Desktop\NBA AWS\tools\blender_pipeline\artifacts\freeze_hero_v1\seq"
os.makedirs(OUT, exist_ok=True)
sc.render.filepath = os.path.join(OUT, "f_")
bpy.ops.render.render(animation=True)
print(json.dumps({"seq_dir": OUT, "frames": 120}))
