# -*- coding: utf-8 -*-
"""13张缩略图 flash 视觉识别批 (欧文8 + 篮筐5)"""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from glm_flash_vision import ask
from concurrent.futures import ThreadPoolExecutor

IRV = r"C:\Users\Charles\Desktop\NBA-WebGL-Complete-20261010\artifacts\irving_v1\thumbs"
HOOP = r"C:\Users\Charles\Desktop\NBA-WebGL-Complete-20261010\artifacts\hoop_v1"

irv_prompt = """这是Blender渲染的篮球运动员3D角色动作缩略图(45度第三人称)。请简洁回答:
1) 球衣外观: 颜色/图案/号码是否可见; 纹理贴图是否正常(还是纯白/纯灰色无贴图)
2) 当前帧动作姿态(一词概括: 如 抱胸后退/运球/投篮举球/跑动/举手庆祝/挥手/施法手势/T-pose静止)
3) 人形完整度: 有无肢体崩坏/缺失"""
hoop_prompt = """这是NBA篮筐3D模型缩略图(原始尺寸约0.72x0.42x0.98米)。请简洁回答:
1) 包含哪些部件(篮板/篮筐环/篮网/连接臂/立柱/底座)?
2) 篮板与环的相对位置关系(环在板的前方哪一侧?)
3) 是完整落地式篮架还是 板+环+短臂(无立柱)?
4) 环的直径相对篮板宽度的比例约为多少(目测)?"""

jobs = []
for i in range(1, 8):
    jobs.append((f"clip_{i:02d}", os.path.join(IRV, f"clip_{i:02d}.png"), irv_prompt))
jobs.append(("rest", os.path.join(IRV, "rest.png"), irv_prompt))
for v in ("hoop_view1", "hoop_view2", "hoop_view3", "hoop_view4", "hoop_top"):
    jobs.append((v, os.path.join(HOOP, f"{v}.png"), hoop_prompt))

def run(j):
    name, path, p = j
    r = ask(path, p)
    return name, (r[:600] if r.startswith("HTTP") or r.startswith("ERROR") else r)

results = {}
with ThreadPoolExecutor(max_workers=4) as ex:
    for name, r in ex.map(run, jobs):
        results[name] = r
        print(f"== {name} ==\n{r}\n", flush=True)
json.dump(results, open("qa_thumbs_result.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("DONE")
