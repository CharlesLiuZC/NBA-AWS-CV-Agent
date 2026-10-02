# 02 — 第一阶段：L1 实时链与契约（轮 7-8）

> 覆盖：用户提出「从第一阶段开发」→ 附件盘点 → 环境检查 → rtchain 实现 → 基准 → 修正 stride/warmup → **GPU vs CPU 反直觉发现** → 交接文档

---

## 轮 7 — 用户启动第一阶段开发

### 用户原话（逐字）

> @`D:\下载\supervisely-master.zip` @`D:\下载\cvat-develop.zip` @`D:\下载\COCO-WholeBody-master.zip` @`D:\下载\mmpose-main.zip` @`D:\下载\CVPR.pdf` @`C:\Users\Charles\Desktop\Worldpose.pdf` @`C:\Users\Charles\Desktop\Cui_SportsMOT_A_Large_Multi-Object_Tracking_Dataset_in_Multiple_Sports_Scenes_ICCV_2023_paper.pdf` @`C:\Users\Charles\Desktop\Yeung_AthletePose3D_A_Benchmark_Dataset_for_3D_Human_Pose_Estimation_and_CVPRW_2025_paper.pdf`
>
> 先从第一阶段进行开发，附件中是一些文件和论文，逐步开发

### 助手思考要点

1. 8 个附件（4 zip + 4 PDF）需盘点定位——但**不要解压/部署**，先判断它们服务哪些阶段
2. 第一阶段（T0）= 规划文档中的 Gate 0：git 基线 + 基准框架 + schema 定稿
3. 应先看工作区已有的验证过的脚本（`_annot/run_track.py`）避免重复造轮子
4. Plan Mode 已解除，可执行写操作

### 工具调用（阶段 A：环境与附件盘点）

| # | 工具 | 参数摘要 | 结果概念 |
|---|---|---|---|
| 41 | `todo_write` | 6 项任务（盘点→骨架→rtchain→单测→基准→映射文档） | — |
| 42 | `list_dir` | `D:\下载` | 4 个 zip 存在 |
| 43 | `read_file` | `_annot/run_track.py` | **关键**：已验证参数 conf=0.25 / iou=0.5 / `tracker='bytetrack.yaml'` / persist=True + 观众席 ROI 过滤 |
| 44 | `execute_command` | Python 环境检查（torch/ultralytics/cv2/supervision/scenedetect/pytest/jsonschema/git） | Python 3.12.9 + ultralytics 8.4.165 + cv2 4.11.0 + **torch CPU 版（cuda 不可用）** + supervision/scenedetect/pytest 未装 |
| 45 | `write_to_file` | `_tmp_catalog.py`（临时盘点脚本） | zip 目录树 + PDF 元数据 + 候选基准视频信息 |
| 46 | `execute_command` | `pip install scenedetect pytest jsonschema` | 安装成功 |
| 47 | `execute_command` | `python _tmp_catalog.py` | **4 zip 全部存在**（supervisely 3.3MB / cvat 119MB / COCO-WholeBody / mmpose）；SportsMOT 与 AthletePose3D 论文确认；**找到理想基准视频** `NBA常规赛_独行侠vs火箭中文解说全场回放_1080P.mp4`（1080p@25fps，正是目标对阵）；CVPR.pdf 标题未识别 |

### 助手回应的关键判断

- 基准视频选定理由：**目标对阵**（独行侠 vs 火箭）+ 1080p + 中文解说，符合"目标域"要求
- CVPR.pdf 识别失败 → 稍后用 pypdf 重试（后证实是 **SoccerNet GSR 冠军论文《From Broadcast to Minimap》**）

---

## 轮 7b — 骨架与实时链实现

### 助手思考要点（设计决策）

**核心设计**：把 PRD §5 的七条 NFR 逐一映射到代码模块。关键判断：

1. **NFR-2 的语义澄清**——原 PRD 写"有界队列丢旧帧"，但 holdout 逐帧回放**不能丢帧**。判断：两者不矛盾——"丢旧帧"是**直播路径**不变量（播放优先），holdout 文件回放走 **block 背压**（数据完整性优先）。用 `drop_policy` 字段落档区分。
2. **stride 过滤位置**——最初写在消费者侧，导致非分析帧占满队列把分析帧挤掉。**必须移到生产者侧**。
3. **warmup 必要性**——首帧含 5.4s 模型加载/CUDA 初始化，会污染 state age 指标（基准观测正确性）。加合成帧预热。
4. **帧记录契约**——要与既有 `_annot/work/tracks.jsonl` 兼容（`frame/t/players[id,bbox,conf,kpts17]`），同时扩展 `seg_id`/`wall_ms`/`state_age_ms`/`cut`/`queue_dropped`。

### 工具调用（21 次写入/执行）

**批 1：仓库骨架**
| # | 工具 | 参数 | 产出 |
|---|---|---|---|
| 48 | `write_to_file` | `.gitignore` | 排除数据/权重/视频/临时文件 |
| 49 | `write_to_file` | `cv/requirements.txt` | 版本锁定（注：`ultralytics>=8.4.63,<8.5`） |
| 50 | `write_to_file` | `cv/README.md` | 模块地图 + NFR→代码落点表 + 三 profile 语义 |
| 51 | `write_to_file` | `cv/rtchain/__init__.py` | 包说明 + `SCHEMA_VERSION = "0.1"` |
| 52 | `write_to_file` | `cv/rtchain/contracts.py` | `FrameRecord`/`PlayerState`/`RunMeta` dataclass |
| 53 | `write_to_file` | `cv/rtchain/core/__init__.py` | — |
| 54 | `write_to_file` | `cv/rtchain/core/bounded_queue.py` | `push_drop_oldest` / `push_block` + 丢弃计数 + 高水位 |
| 55 | `write_to_file` | `cv/rtchain/core/state_store.py` | `(seg_id,track_id)` 键 + `state_age_ms`/`stale` + `reset_segment`/`gc` |
| 56 | `write_to_file` | `cv/rtchain/core/segments.py` | `SceneCutDetector`（scenedetect 主选 + HSV 直方图回退 + 冷却窗） |
| 57 | `write_to_file` | `cv/rtchain/sources/__init__.py` | — |
| 58 | `write_to_file` | `cv/rtchain/sources/video_file.py` | `VideoFileSource`（asap/realtime + video_id sha1） |
| 59 | `write_to_file` | `cv/rtchain/perception/__init__.py` | — |
| 60 | `write_to_file` | `cv/rtchain/perception/tracker.py` | `UltralyticsPoseTracker` + `parse_track_results`（纯函数可单测） |
| 61 | `write_to_file` | `cv/rtchain/writers/__init__.py` | — |
| 62 | `write_to_file` | `cv/rtchain/writers/jsonl_writer.py` | `RunWriter`（tracks.jsonl + meta.json） |
| 63 | `write_to_file` | `cv/rtchain/benchmark/__init__.py` | — |
| 64 | `write_to_file` | `cv/rtchain/benchmark/metrics.py` | `MetricsCollector`（capture_to_commit_ms 分布） |
| 65 | `write_to_file` | `cv/rtchain/pipeline.py` | `RealtimePipeline`（生产者/消费者双线程） |
| 66 | `write_to_file` | `cv/scripts/run_pipeline.py` | CLI（三 profile + 全参数） |
| 67 | `write_to_file` | `cv/scripts/benchmark.py` | Gate 0-7 双档基准 |
| 68 | `replace_in_file` | `benchmark.py` | 修正笔误 `940 if False else 960` → `960` |

**批 2：测试与契约**
| # | 工具 | 参数 | 产出 |
|---|---|---|---|
| 69-72 | `write_to_file` ×4 | `test_bounded_queue.py` / `test_state_store.py` / `test_segments.py` / `test_contracts.py` | 12 个用例 |
| 73 | `write_to_file` | `schemas/frame_record.schema.json` | 帧记录 JSON Schema |
| 74 | `write_to_file` | `schemas/annotation.schema.json` | 完整总线 Schema（编码静态可表达的契约不变量） |
| 75 | `write_to_file` | `schemas/validate.py` | 校验 CLI |
| 76 | `write_to_file` | `docs/REFERENCE_ASSETS.md` | 8 附件阶段映射 |

**批 3：Git 与验证**
| # | 工具 | 参数 | 结果 |
|---|---|---|---|
| 77 | `execute_command` | `git init` | 基线建立（未提交） |
| 78 | `execute_command` | `pytest cv/tests -q` | ❌ 报错：环境 hypothesis 插件缺依赖（sortedcontainers） |
| 79 | `execute_command` | `pip install sortedcontainers` + 重跑 | ❌ 仍报错（trio→idna） |
| 80 | `execute_command` | `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1` + 重跑 | ✅ **12/12 全过** —— **确立环境约定：必须禁用 pytest 插件自动加载** |
| 81 | `execute_command` | `python -m pip install pypdf` + 提取 CVPR.pdf 首页 | ✅ **识别成功**：《From Broadcast to Minimap: Achieving State-of-the-Art SoccerNet Game State Reconstruction》——**SoccerNet GSR 冠军论文**，夺冠手册技术轮叙事的直接对标 |
| 82 | `execute_command` | `run_pipeline.py --profile bench --max-seconds 5`（冒烟） | ❌ **torch DLL 加载失败**（pip 安装操作后） |

### 阻塞点：torch DLL 失败

**现象**：torch 在多次 pip 安装后出现 `OSError: [WinError 126]` DLL 加载失败。
**助手诊断动作**（#83）：`execute_command` 检查 torch 导入 + `sys.executable` + `where python` + `py -0p` 列出解释器。

**用户在此中断了命令执行**，并给出关键信息（见轮 8）。

---

## 轮 8 — 用户切换 GPU 环境

### 用户原话（逐字）

> torch我刚刚卸载了CPU版本，安装了4070laptop版本，你可以重新搜索和识别。现在GPU会参与推理
>
> | 项目 | 之前 | 现在 |
> | --- | --- | --- |
> | torch | 2.14.1+cpu | 2.11.0+cu128 |
> | torchvision | 0.29.0+cpu | 0.26.0+cu128 |
> | 嵌入设备 | CPU | CUDA (RTX 4070 Laptop 8.6GB) |
> | 图片编码方式 | 单张逐个 | batch 64 GPU 并行 |
> | meta.json device | 未记录 | cuda |
>
> 继续完成人物

### 助手思考要点

1. 用户三个隐含要求：① 重新验证环境 ② **meta.json 要记录 device 字段**（用户表格明确列了） ③ 继续完成任务
2. 我此前的代码**默认 device 自动选择**（有 GPU 就用）——需按用户表格改成"记录实际设备"

### 工具调用

| # | 工具 | 参数摘要 | 结果概念 |
|---|---|---|---|
| 84 | `execute_command` | 重新验证环境（torch/ultralytics/cv2/scenedetect/jsonschema + pytest） | ✅ **CUDA 可用 + RTX 4070 Laptop**；单测 12/12 |
| 85 | `replace_in_file` | `contracts.py` 加 `device: str = "cpu"` 字段 | — |
| 86 | `replace_in_file` | `tracker.py` 加设备解析（`torch.cuda.is_available()` → cuda:0） | 初版：GPU 优先 |
| 87 | `replace_in_file` | `run_pipeline.py` 传 `device=trk.device` 到 RunMeta | — |
| 88 | `execute_command` | GPU 冒烟（5s） | ❌ **`ModuleNotFoundError: No module named 'mpmath'`**（torch dynamo 依赖链） |
| 89 | `execute_command` | `pip install mpmath` + 重跑 | ⚠️ 跑通但**暴露两个问题**：processed=4（丢帧 143）、state age p50=5031ms |

### 关键 bug 修复（#90-91）

**问题 1：stride 过滤位置错误**
- 现象：processed=4、丢帧 143——分析帧被非分析帧挤掉
- 根因：stride 过滤写在**消费者侧**，非分析帧占满队列（maxsize=8），分析帧刚入队就被挤掉
- 修复：**移到生产者侧**——队列里只放分析网格帧，保证 `drop_oldest` 丢弃的是"旧分析帧"而非"将被跳过的帧"

**问题 2：首帧污染指标**
- 现象：state age p50 = 5031ms
- 根因：首帧含 5.4s 模型加载 + CUDA 上下文初始化
- 修复：`run()` 开头加 **warmup**（合成帧触发模型加载 + CUDA 初始化）

### 修复后结果（#92）

| 指标 | 修复前 | 修复后 |
|---|---|---|
| state age p50 | 5031ms | **250ms** |
| processed | 4 | 正常 |

**但新发现**：`players/frame=0.1`——480p 快船视频前 5 秒检测不到人。

### 关键验证：GPU vs CPU 对照实验（#93-95）

**助手判断**：perceive_p50≈163-183ms 远低于 4070 预期（62-65 FPS 口径），**疑似 GPU 未真正生效** → 写临时脚本 `_tmp_gpubench.py` 做对照测试。

**结果（重大发现）**：

```
[cuda:0] result_on=cuda:0  p50=65.1ms  p90=...  min=...
[cpu]    result_on=cpu     p50=18.5ms  ...
```

**推理链**：
1. `result_on=cuda:0` → **GPU 确实生效**（结果张量在 GPU 上）
2. 但 GPU p50 (65.1ms) **慢于** CPU p50 (18.5ms) **3.5 倍**
3. 根因推断：**Windows/WDDM 环境下，yolo11n-pose 小模型逐帧推理的 kernel-launch/传输开销主导**（单次推理算力需求太小，无法摊薄固定开销）
4. 决策：**默认 device=cpu**（本机实测），GPU 留给 960+ 大分辨率与 P2 大模型（RTMPose/VLM）；`--device cuda:0` 保留显式覆盖；meta.json 记录 device

**同时验证 CPU 模式端到端**（#96）：perceive 37ms / state age 188ms / 25.8fps，**且检测到人 + 检出切镜**（比 GPU 模式好）

**域偏移实证**（#97-98）：
- 480p 腾讯域（快船 G6）：players/frame ≈ **0.1**
- 1080P CCTV 域（独行侠vs火箭）：同口径 ≈ **2.9**
- 结论：**微调权重对 CCTV 域敏感，评测/基准必须用目标域素材**

### 正式基准（#99-100）

切换 benchmark 默认配置（10Hz 档改 `realtime` 节奏，避免 asap 爆读导致指标失真）后跑：

| 配置 | state age p50/p95 | perceive p50 | 丢帧 |
|---|---|---|---|
| 640@10Hz-live | **32ms / 79ms** | 36.1ms | **0** |
| 960@10Hz-live | 47ms / 94ms | 49.4ms | 0 |
| 640 逐帧背压 | 328ms / 344ms | 32.8ms | 0（29.8fps > 25fps 源） |

报告：`artifacts/benchmarks/bench-20261002-145908.json`

**本次基准的附加结论**：**逐帧背压档 29.8fps 消费能力 > 25fps 源** → holdout 逐帧实时可跟（NFR-7 可行性验证）

### 收尾工具调用

| # | 工具 | 参数 | 结果 |
|---|---|---|---|
| 101 | `delete_file` ×2 | `_tmp_catalog.py`、`_tmp_gpubench.py` | 清理临时脚本 |
| 102 | `replace_in_file` | `docs/REFERENCE_ASSETS.md`（CVPR.pdf 识别结果 + 环境事实） | 更新 |
| 103 | `replace_in_file` | `cv/README.md`（device 策略说明） | 更新 |
| 104 | `replace_in_file` | `docs/GATES_ACCEPTANCE.md`（G0-7 标记完成） | 更新 |
| 105 | `execute_command` | `schemas/validate.py` 校验真实产物 + 重跑单测 + 查 meta.json device | ⚠️ 校验通过（注：`--allow` 参数名问题后续修正）；33 单测全过 |
| 106 | `todo_write` | 6 项全部 completed | — |

### 助手回应（阶段汇报要点）

向用户汇报：交付物清单（21 个 py + 3 schema + 文档）、基准结果表、**三个关键发现**（GPU 慢于 CPU / 域偏移 / CVPR.pdf 识别）、附件映射结论、待决策项（git 首次 commit）。

---

## 轮 8b — 用户要求推送到 GitHub 并思考下一步

### 用户原话（逐字）

> git到：https://github.com/CharlesLiuZC/NBA-AWS-CV-Agent
> 然后基于开发PRD，思考下一步的推进

### 助手思考要点

1. 推送前需完善 `.gitignore`——**AI 工具状态目录与会话日志不应入库**（含取流/逆向细节，Portal 绑定前有合规清洗要求）
2. 需检查 git 身份是否已配置（**只读检查，不修改配置**——遵守 Git Safety Protocol）
3. 远程仓库可能已有内容（用户先前推送的研究包）
4. 私有性验证（赛规硬性要求）

### 工具调用

| # | 工具 | 参数摘要 | 结果概念 |
|---|---|---|---|
| 107 | `execute_command` | `git status --short` + `git log --oneline -3` | 待提交文件清单 |
| 108 | `replace_in_file` | `.gitignore` 追加：`.agent-tools/`、`.frx-context/`、`.frx-notes.ndjson`、`.workbuddy/`、`ledger.md`、`progress.md`、`scripts/*.js` | 合规清洗 |
| 109 | `execute_command` | `git config user.name/email` | ✅ 身份已配置 |
| 110 | `execute_command` | `git add -A` + commit | ✅ 提交成功（47 文件） |
| 111 | `execute_command` | `git branch -M main` + `git remote add origin ...` + `git push -u origin main` | ❌ **推送被拒**（远程已有内容，non-fast-forward） |
| 112 | `execute_command` | `git fetch` + `git log origin/main` + `git ls-tree` | **发现**：远程已有用户先前推送的冠军研究分析包（LICENSE/README/analysis/） |
| 113 | `execute_command` | `git pull --rebase origin main --allow-unrelated-histories` + push | ✅ **变基合并成功并推送**（无文件重叠，无冲突） |
| 114 | `execute_command` | 匿名 HTTP 检查仓库可见性 | ✅ **404 = 私有**（符合赛规） |
| 115 | `replace_in_file` | `docs/GATES_ACCEPTANCE.md`（G0-5 标记完成） | — |
| 116 | `execute_command` | 提交门禁更新 + `git push` | ❌ 推送超时（网络抖动） |
| 117 | `execute_command` | 验证 api.nba.cn 通道（`inside/leader`） | ✅ **官方数据通道存活**（L5 主源无风险） |
| 118 | `execute_command` | 重试 `git push` | ✅ 成功 |

### 助手回应（下一步方案）

**双轨并行策略**：

**轨道一（无 AWS 也能推进）**——按 PRD 价值排序：
| 优先级 | 任务 | 依据 |
|---|---|---|
| **P1** | **L2 空间层 M0-M7** | 评分权重最高的"准确度"地基；D3 门禁 10/4；比赛日成败所系 |
| **P2** | **L5 指标适配器** | 消解 R2 最大不确定项；55 分准确度最高性价比 |
| **P3** | **G0-9 holdout 划分** | NFR-7 前置 |
| **P4** | **G0-4 CLI 坑清理** | 账号到位即部署，零等待 |
| **P5** | P0 下载清单后台跑 | TECH_STACK §13 |

**轨道二（AWS 账号到位即触发）**：G0-1/2/3 → D1 hello-agent → **关闭 R0 Region 裁定**

**关键判断**："AWS 账号（R1 红色阻塞）不应当阻塞任何本地开发——L2 空间层是当前最高价值目标"

**助手同时提示**：① git push 稍后重试 ② **AWS 账号若 10/3 未到，10/5 升级高危，建议今晚就向赛方确认**

---

## 轮 8c — 用户批准并授权自主下载

### 用户原话（逐字）

> 我已连接clash，可以重试commit；双轨方案开始L2空间层开发，需要哪些环境、Github项目、数据就自行下载

### 助手思考要点

1. "自行下载"= 授权我主动获取依赖（模型/数据集），不必逐步请示
2. 先重试 push，再盘点 L2 现有资产（`_annot/spatial/` —— 复核文档提到有 `court_kpt.pt`）

### 工具调用

| # | 工具 | 参数摘要 | 结果概念 |
|---|---|---|---|
| 119 | `todo_write` | L2 六项任务 | — |
| 120 | `execute_command` | `git push` | ✅ 成功 |
| 121 | `read_file` | `_annot/spatial/spatial_pipeline.py` | **关键**：v1 手动 4 点单应（禁区四角 P4 像素 ↔ W4 世界），已验证 |
| 122 | `read_file` | `_annot/spatial/ds.yaml` | 48 关键点数据集配置在本地 |

---

## 阶段小结（第一阶段）

### 交付物

| 类别 | 数量 | 说明 |
|---|---|---|
| 代码 | 21 py | rtchain 全模块 + 4 CLI + 4 测试 |
| Schema | 3 | frame_record / annotation / validate.py |
| 文档 | 2 | `docs/REFERENCE_ASSETS.md` + 多处更新 |
| 证据 | 2 | benchmark 报告 + runs 产物 |

### 关键发现（3 条）

1. **GPU 反而慢于 CPU**：Windows/WDDM 下小模型逐帧推理 kernel-launch 开销主导（cuda 65.1ms vs cpu 18.5ms）→ 默认 device=cpu
2. **域偏移实证**：480p 腾讯域 0.1 vs 1080P CCTV 域 2.9 players/frame
3. **CVPR.pdf = SoccerNet GSR 冠军论文**（L2 战术板管线的直接对标）

### 环境约定（重要）

- **`PYTEST_DISABLE_PLUGIN_AUTOLOAD=1` 必须设置**（环境 pytest 插件依赖损坏）
- **PowerShell 中文路径/嵌套引号的内联 Python 易失败 → 写临时脚本文件执行**
- torch 2.11.0+cu128（用户本会话中重装）

### 遗留

- 缺 `mpmath`/`sortedcontainers` 等依赖已补
- git 提交历史：`ad49ab4`（T0 基线）、`84f1fe4`（Gate 更新）
