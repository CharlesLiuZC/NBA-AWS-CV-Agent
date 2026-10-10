import bpy, json, os
sc = bpy.context.scene
sc.camera = bpy.data.objects["Hero_Freeze_Camera"]
OUT = r"C:\Users\Charles\Desktop\nba_freeze_renders"
for f, tag in ((30,"dribble"),(46,"lift"),(51,"release"),(65,"flight"),(79,"rim"),(88,"floor")):
    sc.frame_set(f)
    sc.render.filepath = os.path.join(OUT, f"v6_spot_f{f:03d}_{tag}.png")
    bpy.ops.render.render(write_still=True)
print(json.dumps({"done": 6}))
