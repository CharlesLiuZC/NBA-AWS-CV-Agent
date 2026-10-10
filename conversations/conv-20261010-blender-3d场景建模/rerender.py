import bpy, os, json
OUT = r"C:\Users\Charles\Desktop\nba_freeze_renders"
sc = bpy.context.scene
sc.render.filepath = os.path.join(OUT, "stageA_test.png")
bpy.ops.render.render(write_still=True)
print(json.dumps({"ok": sc.render.filepath}))
