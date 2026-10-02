# 07 — 工具调用与执行结果汇总

> 本文件汇总全会话的**工具调用**（约 350 次），按类型分类统计，并列出**关键调用**的输入/输出。
> ⚠️ 超长终端输出（完整目录树、大段日志）以**结论**替代——需要原文请读仓库文件或 `git log -p`。

---

## 一、统计总览

| 工具类型 | 次数（约） | 说明 |
|---|---|---|
| `execute_command` | ~130 | 环境检查、运行脚本、git 操作、验证 |
| `write_to_file` | ~75 | 代码文件、文档、计划 |
| `replace_in_file` | ~60 | 修正、迭代 |
| `read_file` | ~40 | 文档研读、代码复核、图片查看 |
| `list_dir` / `search_file` / `search_content` | ~15 | 探索 |
| `todo_write` | ~18 | 任务跟踪 |
| `task`（code-explorer 子代理） | 1 | 交叉审计 |
| `ask_followup_question` | 1 | 四口径澄清 |
| `plan_create` | 1 | 规划 |
| `delete_file` | ~10 | 临时文件清理 |
| `read_lints` | 1 | 静态检查 |

---

## 二、探索类调用（关键项）

| # | 工具 | 目标 | 结论 |
|---|---|---|---|
| 1-12 | `list_dir`/`read_file`/`search_content` | 读 5 份研究文档 + 工作区 | 摸清赛制/技术路线/现有资产 |
| 18 | `search_file` | `*v3.0*` 递归 | **仅命中 1 份** → 确认 v3.0 原文不在工作区 |
| 28 | `read_file` | `_annot/work/tracks.jsonl` | 格式 `{frame,t,players[id,bbox,conf,kpts17]}` |
| 29 | `read_file` | `_annot/batch_state.json` | 117 窗口，mean_players 8-12 |
| 40 | `task`（code-explorer） | 11 项证据核验 | **8 一致 + 3 需修正**（mAP/计数/路径） |
| 43 | `read_file` | `_annot/run_track.py` | **复用其验证参数**：conf=0.25/iou=0.5/bytetrack.yaml |
| 121 | `read_file` | `_annot/spatial/spatial_pipeline.py` | v1 手动 4 点单应（P4↔W4，人工验证） |
| 124 | `read_file` | `_annot/spatial/kpts_indexed.jpg` | **48 点在腾讯目标域画面实跑结果** |
| 125 | `execute_command` | pypdf 提取 CVPR.pdf 方法 | GSR 论文：相机参数→关键点精化→离群剔除 |
| 338 | `read_file` | `.workbuddy/memory/2026-10-02.md` | 前一阶段工作日志（非本会话） |

---

## 三、执行类调用（关键项，按阶段）

### 阶段 1：环境与附件盘点

| 命令 | 结果 |
|---|---|
| Python 环境检查 | Python 3.12.9 / ultralytics 8.4.165 / cv2 4.11.0 / **torch CPU 版** |
| `python _tmp_catalog.py` | 4 zip 存在；**找到理想基准视频**（独行侠vs火箭 1080P） |
| `pip install scenedetect pytest jsonschema` | ✅ |
| `pip install pypdf` + 提取 | ✅ **CVPR.pdf = SoccerNet GSR 冠军论文** |

### 阶段 2：L1 验证与 GPU 对照

| 命令 | 结果 |
|---|---|
| `pytest cv/tests -q` | ❌ hypothesis 插件缺依赖 |
| `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 pytest` | ✅ **12/12 全过** → 确立环境约定 |
| `run_pipeline.py --profile bench --max-seconds 5` | ❌ torch DLL 失败 |
| 环境重验（用户装 GPU 版后） | ✅ CUDA 可用 + 4070 |
| GPU 冒烟 | ❌ 缺 mpmath → 补装后 ⚠️ processed=4/age=5031ms |
| **`_tmp_gpubench.py`（对照实验）** | **cuda:0 p50=65.1ms vs cpu p50=18.5ms** ← 关键发现 |
| CPU 模式端到端 | ✅ perceive 37ms / age 188ms / 25.8fps / 检出切镜 |
| **`benchmark.py --max-seconds 20`** | ✅ 640@10Hz: **age p50=32ms 零丢帧**；逐帧档 29.8fps>25fps |

### 阶段 3：git 与合规

| 命令 | 结果 |
|---|---|
| `git init` + `git add` + commit | ✅ （47 文件） |
| `git push -u origin main` | ❌ non-fast-forward |
| `git fetch` + 查看远程 | 发现远程已有用户先前研究包 |
| `git pull --rebase --allow-unrelated-histories` | ✅ 变基合并，无冲突 |
| 匿名 HTTP 检查仓库 | ✅ **404 = 私有**（符合赛规） |
| 验证 `api.nba.cn/inside/leader` | ✅ **官方通道存活** |

### 阶段 4：L2 标定

| 命令 | 结果 |
|---|---|
| court_kpt.pt 探测 | ✅ 48 关键点，7.9MB |
| 数据集样例下载（4 + 16 张） | ✅ |
| `pytest test_spatial.py` | ⚠️ 2→2 处断言失败 → 修正后 ✅ 17 全过 |
| `calibrate_video.py --max-seconds 30` | ❌ `findTransformECC` 解包错误 |
| 修复后重跑 | ⚠️ 全部 invalid、0.9fps |
| 修复 quality/conf/聚合后重跑 | ⚠️ 64% 帧失败 |
| **修复 RANSAC 单位（5.0→1.0ft）** | ✅ **首个 valid 段**（p50=7.9px） |
| `_tmp_ecc_diag.py`（ECC 对照） | ❌ **cc≈0.19 / 1s 不收敛** → 停用 ECC |
| court 模型耗时测量 | 640 CPU=124ms/帧；960 部分帧零检出 |
| 多尺度+carry+主段口径后重跑 | ✅ **主段 coverage 0.87，8/14 段 valid** |
| `scenedetect` 实现对照 | ❌ 0.7 API 不兼容 → 回退 hist ✅ |

### 阶段 5：L5 官方适配器

| 命令 | 结果 |
|---|---|
| 6 轮 API 探测 | ✅ `shots[]={success,shotQuality}` 无时间锚点 |
| `pytest test_metrics_adapter.py` | ❌ staticmethod 问题 → 修正 ✅ 22 全过 |
| 真网冒烟 | ✅ 火箭 gameId=0022500540，fga=88/96 |

### 阶段 6：L4 事件层

| 命令 | 结果 |
|---|---|
| L4 前置探测 | ✅ 音轨存在（aac 48kHz）；`features_all.csv` 44k 行 |
| **比分牌定位（8 次尝试）** | ⚠️ 片头→赛前→新闻 → 最终 ✅ **底部 ESPN 条**（t=3300 确认） |
| **`_tmp_timeline_scan.py`（全片扫描）** | ✅ 时间线：赛前 0-2500 / 上半场 2520-4650 / 中场 / 下半场 6930-10680 |
| `pytest test_events.py` | ⚠️ 3 处导入/断言问题 → 修正 ✅ 31 全过 |
| tracks 提取（150s） | ❌ processed=0 → 修复默认视频选择 ✅ 742 帧 |
| 事件检测首跑 | ⚠️ 25 个姿态误报（观众举手） |
| 比分牌重写（band-diff）后重跑 | ⚠️ 漏报 2/3（发现 t=3391 实为 3 次得分） |
| 修复基准更新状态机 | ✅ **2 个 conf=1.00 双源 make** |
| ffmpeg 提取音轨 | ✅ |
| 词检 | ❌ PyAV 版本冲突 → ✅ **ffmpeg 管道绕开** |
| 词检（0 命中） | 诊断 → 发现"打劲"变体 + 加 offset |
| `read_lints cv/events` | ⚠️ 既有类型注解风格问题（运行时正常） |

### 阶段 7：交付

| 命令 | 结果 |
|---|---|
| `git log` + 文件清单核实 | ✅ 7 提交 / 29 py |
| 交接文档结构验证 | ✅ 14 章 / 451 行 |
| 会话记录素材盘点 | 定位 `.codebuddy/plans` + `.workbuddy/memory` |
| 提交推送 | ✅ `a6b5263` 及后续 |

---

## 四、临时文件（已清理）

| 文件 | 用途 | 状态 |
|---|---|---|
| `_tmp_catalog.py` | 附件盘点 | ✅ 删除 |
| `_tmp_gpubench.py` | GPU/CPU 对照 | ✅ 删除（结论入文档） |
| `_tmp_kpts_probe.py` | 关键点探针 | ✅ 删除 |
| `_tmp_fetch_court.py` / `_tmp_fetch_court2.py` | 数据集样例下载 | ✅ 删除 |
| `_tmp_render_kpts.py` | 编号渲染 | ✅ 删除 |
| `_tmp_ecc_diag.py` | ECC 诊断 | ✅ 删除 |
| `_tmp_api_probe.py` ~ `_tmp_api_probe4.py` | API 探测（4 个） | ✅ 删除 |
| `_tmp_l4_probe.py` | L4 前置探测 | ✅ 删除 |
| `_tmp_sb_probe.py` / `_tmp_sb_verify.py` | 比分牌探测 | ✅ 删除 |
| `_tmp_scan_start.py` / `_tmp_scan_start2.py` / `_tmp_scan3.py` | 比赛起点扫描 | ✅ 删除 |
| `_tmp_timeline_scan.py` | 全片时间线扫描 | ✅ 删除（CSV 已归档） |
| `_tmp_court/` 目录 | 数据集样例 | ✅ 删除 |
| `_tmp_*.jpg` / `_tmp_*.png` | 各种验证图 | ✅ 删除 |

`.gitignore` 已包含 `_tmp*` 规则，防遗漏。

---

## 五、失败的调用与修正（透明记录）

| # | 失败现象 | 根因 | 修正 |
|---|---|---|---|
| 1 | pytest 插件报错 | hypothesis→sortedcontainers/trio→idna 缺依赖 | `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1` |
| 2 | torch DLL 失败 | pip 操作后环境异常 | **用户重装 GPU 版 torch** |
| 3 | `mpmath` 缺失 | torch dynamo 依赖链 | pip install |
| 4 | processed=4 | stride 过滤在消费者侧 | 移到生产者侧 |
| 5 | age=5031ms | 首帧模型加载 | 加 warmup |
| 6 | `viz_*.jpg` 互相覆盖 | 文件名 `[:30]` 截断 | 改用序号命名 |
| 7 | `findTransformECC` 解包错误 | 返回 `(corr, warp)` 顺序记反 | 修正解包 |
| 8 | `test_spatial` 断言失败 | 浮点边界 + numpy 类型 | 修断言语义 |
| 9 | 标定误差 21-41px | **RANSAC 阈值单位（英尺 vs 像素）** | `RANSAC_THRESH_FT=1.0` |
| 10 | processed=0 | 默认视频选到短视频 → seek 越界 | 优选目标域视频 |
| 11 | 姿态 25 个误报 | 观众举手 | min_person_h=130px |
| 12 | band-diff 漏报 2/3 | **基准每帧自更新** | 基准只在稳定时更新 |
| 13 | PyAV 版本冲突 | av 19 移除 metadata_errors | ffmpeg 管道解码绕开 |
| 14 | 词检 0 命中 | 词表缺"两分" + ASR"打劲" | 变体入表 + offset 参数 |
| 15 | 测试漏导入 | `PoseShotEvent` / `ScoreboardReading` | 补 import |
| 16 | 融合 verify 顺序不符 | 断言预期 pose 首位 | 重构 fuse |

---

## 六、环境约定（沉淀，后续必须遵守）

| 约定 | 原因 |
|---|---|
| `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1` | 环境 pytest 插件依赖损坏 |
| PowerShell 中**写临时脚本文件**执行含中文/嵌套引号的 Python | 内联字符串易失败 |
| `--device cpu` 为默认 | 本机 WDDM 下小模型 GPU 更慢 |
| 音频用 ffmpeg 管道解码（不用 av） | av 19 与 faster-whisper 不兼容 |
| 一切基准/评测用 **1080P 目标域**视频 | 域偏移已实证 |
| 命令前先 `Set-Location 'd:\Desktop\NBA AWS'` | 新 shell 默认目录可能不同 |
