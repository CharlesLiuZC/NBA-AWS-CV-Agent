import bpy, json, os
sc = bpy.context.scene
# f1 球位保持(运球起始位)
ball = bpy.data.objects["Freeze_Ball"]
sc.frame_set(1)
ball.location = (-2.95, -4.9, 0.9)
ball.keyframe_insert(data_path="location", frame=1)
ball.keyframe_insert(data_path="rotation_euler", frame=1)
# FFMPEG 视频输出
sc.camera = bpy.data.objects["Hero_Freeze_Camera"]
sc.render.image_settings.file_format = "FFMPEG"
sc.render.ffmpeg.format = "MPEG4"
sc.render.ffmpeg.codec = "H264"
try: sc.render.ffmpeg.constant_rate_factor = "HIGH"
except Exception: pass
sc.render.fps = 24
sc.frame_start = 1; sc.frame_end = 120
OUT = r"D:\Desktop\NBA AWS\tools\blender_pipeline\artifacts\freeze_hero_v1"
os.makedirs(OUT, exist_ok=True)
sc.render.filepath = os.path.join(OUT, "durant_3pt_freeze_anim")
bpy.ops.render.render(animation=True)
print(json.dumps({"video": os.path.join(OUT, "durant_3pt_freeze_anim.mp4")}))
