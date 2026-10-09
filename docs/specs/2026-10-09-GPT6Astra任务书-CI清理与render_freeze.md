# GPT6Astra 任务书 — CI 本地清理 + render_freeze.py（指令级）

> 收件：GPT6Astra 那台电脑（协作开发机）
> 发件：主Agent（2026-10-09 深夜）
> 时间预算：Part A/B 约 30 分钟；Part C 冒烟版今晚~明午，质感版决赛（10-11）前
> 上游文档（先读，按序）：① `docs/specs/2026-10-09-CI修复记录与GPT6Astra本地处理清单.md` ② `docs/specs/2026-10-09-3D定格可视化方案-架构合同与实施路径.md` ③ `tools/blender_pipeline/README.md`

## 0. 当前仓库状态（开工前你要知道的）

- main 最新 = `8f2ea6e5d`（你的 broadcast_graphics 已通过 PR #1 合并，main CI 全绿 run 37942972300，9 分钟）；
- 测试收集面已从 589 → **600 项**（你的图形测试 +11）；分支保护已开：**Block force pushes + Restrict deletions**——禁止 force push，正常 push 不受影响；
- 你的 16.9MB 成片在 `docs/assets/broadcast_graphics/` 与 `aws/web/assets/` 双份存在（GitHub 限内可接受，暂不处理，勿再增第三份）。

---

## Part A：拉取最新 main + 环境同步

```bash
cd <你的仓库路径>
git fetch origin
git status                # 预期: 干净,或仅有你自己的未跟踪工作文件
git log --oneline -3      # 预期第一行: 8f2ea6e5d merge: FFmpeg广播图形引擎全量版(PR#1)...
git checkout main
git pull origin main
```

**若你本地有未推的提交**：正常 `git push origin main`（保护规则不拦普通推送）。

**网络坑（主Agent 本台实测三次）**：`schannel: failed to receive handshake` = Clash 间歇掐 TLS。两个修法：

```bash
git -c http.version=HTTP/1.1 push origin main        # 降级 HTTP/1.1
HTTPS_PROXY=http://127.0.0.1:7897 git push origin main  # 显式走 Clash 7897(本台一推即过)
```

**共享工作树注意**：主Agent 本台 merge 你的分支时，用 `git stash push -u` 收走过本地中间版（16 个 untracked + `__init__.py` 修改，stash 名 `pre-merge-ffbranch`）。**不要 pop 它**——合并后的 main 版本是你的正式版，stash 只是恢复点。

---

## Part B：CI 本地面清理（30 分钟）

照 `docs/specs/2026-10-09-CI修复记录与GPT6Astra本地处理清单.md` §五 执行。命令与预期（以你本台实测为准）：

```powershell
# 1) Stage(生成被断言的 http_server.py 等)
pwsh aws/sync-code.ps1

# 2) 编译面(把你自己的 tools/broadcast_graphics 也编进去)
python -m compileall cv world_model basketjev viz_pack agent aws tools/broadcast_graphics -q
# 预期: 零输出零报错

# 3) 收集面(推送前必做的 10 秒保险)
python -m pytest tests --collect-only -q
# 预期: ~600 collected, 0 error
# 主Agent 合并后实测 600 项——你本台若数字略差±2 属环境 skip 差异,零 error 是硬标准

# 4) 完整测试面
python -m pytest tests cv/tests aws/tests -q
# 预期: 590±10 passed / 47-50 skipped / 0 error; playwright/basketjev-pandas 等 skip 属预期
# 数字基准: 你的分支 CI=579p/49s/2x + main 侧 11 项;最终以实际为准,零 fail 零 error 为硬标准

# 5) aws 单测
python -m unittest discover -s aws/tests -v
# 预期: 17 OK
```

**若本地 synth 遇 `Cannot find module '@aws-cdk/asset-awscli-v1'`**：那是环境问题不是代码问题（CI synth 绿是证据），修法 `pip install --force-reinstall aws-cdk-asset-awscli-v1`，仍崩查杀软/TEMP，**不要改代码去"修"它**。

**完成后回执**：`agent/REPORT_BOARD.md` 追加一行（日期|GPT6Astra|CI 本地面清理结果:各命令实际数字|状态），有 FAIL 列文件:行号，然后 commit+push。

---

## Part C：render_freeze.py（3D 定格渲染脚本）

### C0. 目标与架构红线

写一个 **Blender headless 渲染脚本**：消费 freeze_scene spec JSON → 输出 mp4 片段（供 `tools/broadcast_graphics/video_export.py` 拼进主成片）。

**三条红线（违者返工）**：
1. 数据**只**来自 freeze_scene spec JSON——绝不直读 tracks/CSV/原始视频（唯一 writer 纪律；spec 由上游从 WorldState 快照生成，不在本任务范围）；
2. 3D 画面元素与 2D 成片**同一证据**：spec 里的 `evidence_ref`/`discourse`（O/D/S/F）字段必须渲染成可见标签——评审在 3D 里看到的每个箭头/高亮都能对回 2D 的同一证据链；
3. 不确定性同源传递：`illustrative_parts` 列出的肢体/元素必须加**示意标注**（描边或半透明+角标"示意"），禁止把演绎伪装成观测。

### C1. 环境准备

```powershell
# Blender 4.x LTS(4.2+),winget 或官网装:
winget install BlenderFoundation.Blender
blender --version   # 预期 4.x;不在 PATH 就用完整路径,如 "C:\Program Files\Blender Foundation\Blender 4.2\blender.exe"
```

仓库工作目录：`tools/blender_pipeline/`（脚手架已在：`build_courtside_asset.py`/`retarget_map.json`/`validate_asset_pack.py`/`roster_manifest.template.json`）。

### C2. 命令行契约

```bash
blender -b --python tools/blender_pipeline/render_freeze.py -- \
  --scene <freeze_scene.json> \
  --out <out_dir> \
  --assets <asset_dir> \
  [--engine EEVEE|CYCLES] \
  [--res 1920x1080]
```

产出（`--out` 目录下）：
- `freeze.mp4`：H.264/AAC，1080p30，时长=`spec.camera.total_sec`
- `freeze_manifest.json`：`{duration_sec, fps, width, height, in_point_hint, source_scene_sha256}`——这是给 `video_export.py` 拼接的对接合同
- 日志到 stdout，退出码 0=成功，非 0=失败（CI/批处理可判）

### C3. 脚本骨架（按此结构写）

```python
# tools/blender_pipeline/render_freeze.py
# v1 冒烟版范围见 C6;质感增强(证据层动画/材质)决赛前迭代
import bpy, sys, json, hashlib, math
from pathlib import Path

def parse_argv():                     # Blender 的 -- 后参数
    argv = sys.argv[sys.argv.index("--")+1:]
    # 解析 --scene/--out/--assets/--engine/--res;缺参 exit 2

def load_scene(p):                    # json.load + 逐字段校验
    # schema_version 必须 == "freeze_scene.v1",否则 exit 3

def import_court(assets):             # bpy.ops.import_scene.gltf(filepath=<court.glb>)
    # 坐标系合同: NBA court 28.65m x 15.24m,单位米,地面 Z=0,court_xy[0]->X, court_xy[1]->Y
    # forward_axis = -Z(retarget_map 合同) -> yaw 旋转绕 Z 轴

def place_player(spec_p):             # 每球员:
    # 1) link/instance 对应球员 collection(SkeletonUtils 思路;Blender 内 link 库或直接导入 GLB)
    # 2) location=(court_xy.x, court_xy.y, 0); rotation_euler.z = radians(yaw_deg)
    # 3) drive_mode 分支:
    #    animation_clip -> NLA/Action 播放到 phase_at_t0 帧
    #    retarget_per_frame -> v1 先 rest pose + TODO 注释(pose17 驱动决赛版)
    # 4) illustrative_parts -> 材质置半透明+加描边 outline(示意为非观测)

def place_ball(spec_b):               # trajectory 抛物线插值;frozen=True 时取 t0 点

def build_camera(spec_cam):           # keyframes -> Blender camera 动画(F-曲线),easing=ease_in_out
    # 每关键帧: location+rotation(look_at)+fov(焦距换算)

def build_evidence_layers(spec_layers):
    # v1 最小版: 每层一块 3D 文本牌(TextObject)+简单几何占位(cone/curve)
    # 按 spec 顺序逐层可见性动画(层 i 在 t_i 帧后 visible)
    # 每块牌文本含 kind + discourse 角标(O观测/D派生/S情景/F官方) + evidence_ref 短id

def render(out, engine, res):         # scene.render: ffmpeg_container MPEG4, codec H264
    # bpy.context.scene.render.filepath = out/"freeze.mp4"; bpy.ops.render.render(animation=True)

def write_manifest(...):              # sha256(source_scene json bytes) + 时长/帧率/分辨率
```

### C4. 与既有资产管线的衔接

- 球场 proxy：`blender -b --python tools/blender_pipeline/build_courtside_asset.py -- --output-dir <asset_dir> --players-per-team 5` 生成（README 验证过的命令）——**v1 冒烟直接用它生成的程序化代理**，等用户手建资产（HOU/DAL 全队，绑骨+纹理+投篮/盖帽/运球动画）到位后替换；
- 用户手建资产进管线的门：`python tools/blender_pipeline/validate_asset_pack.py <manifest.json>`——骨骼命名必须 `nba_humanoid_v1`（`retarget_map.json` 的目标骨架）。**你写的脚本也只认这个命名**；
- 大资产（GLB>10MB）不入 git（gitignore 约束 + 仓库体积），走本地目录/后续 S3，manifest 里记 SHA256。

### C5. 测试与验收（硬标准）

```powershell
# 1) 无 Blender 也能跑的 schema 校验器(新增,CI 面):
python tools/blender_pipeline/validate_freeze_scene.py tests/fixtures/freeze_scene_smoke.json
# 预期: OK + exit 0

# 2) 契约测试(新增 tests/broadcast_graphics/test_render_freeze_contract.py):
python -m pytest tests/broadcast_graphics/test_render_freeze_contract.py -q
# 覆盖: ①schema_version 拒收 ②render_freeze.py 语法/参数契约(缺参 exit 2)③smoke fixture 过校验④不 import bpy 也能收集(CI 无 Blender)
python -m pytest tests --collect-only -q   # 预期 601+ collected 零 error

# 3) 冒烟渲染(有 Blender 的机器):
blender -b --python tools/blender_pipeline/render_freeze.py -- --scene tests/fixtures/freeze_scene_smoke.json --out artifacts/freeze_smoke --assets <asset_dir>
# 验收: exit 0 + freeze.mp4 可播(任意播放器) + 时长=spec.total_sec + freeze_manifest.json 生成
```

**smoke fixture**（`tests/fixtures/freeze_scene_smoke.json`）直接用 3D 方案 §3 的结构：10 个球员（随机站位+合法 yaw+drive_mode 混合两值）、1 球（抛物线 3 点）、2 个证据层（attention_cone/D + window_race/S）、相机 3 关键帧 7.5 秒。**合成数据即可，不需要真实比赛数据**。

### C6. v1 冒烟版范围裁定（不要过度工程）

**做**：场景组装/球员摆位（proxy）/球/相机动画/证据文本牌逐层点亮/EEVEE 1080p30/H264 输出/manifest/校验器/契约测试。
**不做（决赛版再说）**：pose17 逐帧驱动（retarget 数值实现）、视野锥体积/WindowRace 轨迹的精细建模、Cycles 质感渲染、真实球员资产接入、three.js viewer。

### C7. 已知坑（那台机器/Blender 通用）

1. `sys.argv` 在 blender --python 里含 blender 自身参数，必须 `sys.argv[sys.argv.index("--")+1:]` 截取；
2. Windows 绝对路径守卫——你自己踩过并修过的 `PureWindowsPath` 模式，跨平台路径一律 `pathlib`；
3. headless 无 GPU 时 EEVEE 可能 fallback 失败——`--engine` 参数留 CYCLES 后路（慢 10x 但必出图）；
4. `bpy.ops.import_scene.gltf` 在 4.x 的返回是 `{'FINISHED'}` 字典不是 bool；
5. 渲染输出目录不存在时 blender 静默失败——先 `Path(out).mkdir(parents=True, exist_ok=True)`；
6. GLB 里骨骼 scale 单位不一致（fbx 惯例 0.01）——导入后统一 `bpy.ops.object.transform_apply`。

### C8. 交付与回执

- commit 域：`tools/blender_pipeline/`（render_freeze.py+validate_freeze_scene.py）+ `tests/`（fixture+契约测试）——遵守冻结规则不碰产品链其他文件；
- push 前自检：`python -m pytest tests --collect-only -q` 零 error（CI 修复清单防复发第 3 条）；
- push 后确认 GitHub Actions 绿；
- 回执 `agent/REPORT_BOARD.md`：`日期|GPT6Astra|render_freeze v1 冒烟: <冒烟mp4时长+manifest sha前8> / CI run <id> 结论|状态`。

---

## 附：优先级与时间线

```
今晚     Part A+B(CI清理 30min) → C1(装 Blender) → C3 骨架+C5 fixture
明早前   v1 冒烟版跑通(smoke mp4 出片) ←—— 这是 P0 验收线
决赛前   质感版: 用户手建资产接入+证据层精细动画+Cycles
```

阻塞上报：任何一步卡住超过 40 分钟，直接 REPORT_BOARD 登记阻塞项+已试过什么，勿空转。
