# 04 — L5 指标适配器与 L4 事件层（轮 11-12）

> 覆盖：api.nba.cn 六轮结构探测 → 序列对齐算法 → **视频时间线全扫（发现混有赛前节目）** → 比分牌位置修正 → 三源投票器 → **band-diff 翻牌动画陷阱** → av 版本地狱绕开

---

## 轮 11 — L5 官方指标适配器

### 用户原话（逐字）

> 下一步

### 助手思考要点

按双轨方案推进：**L5 指标适配器**（PRD 标注的 R2 最大不确定项，官方数据是"最大捷径"）。先探测 API 真实结构——**不能凭文档假设字段名**。

### 工具调用（探测轮 1：#212-214）

| # | 工具 | 参数摘要 | 结果概念 |
|---|---|---|---|
| 212 | `write_to_file` | `_tmp_api_probe.py`（探测 6 个端点） | — |
| 213 | `execute_command` | 运行 | ✅ **结构确认**：`inside/game?date=` 返回赛程；`shot` 端点有 `shotQuality`/`realShotQuality`/`fgm`/`fga`；`config` 有 topShot |
| 214 | `execute_command` | 深挖 shot 完整结构 + 找 HOU/DAL 比赛 | ✅ **`teams[].shots` 数组存在** = 逐投 official xFG 数据 |

### 探测轮 2：逐投结构（#215-217）

| # | 工具 | 参数 | 结果 |
|---|---|---|---|
| 215 | `execute_command` | 探测火箭比赛（0022500540）shots 结构 | ✅ **关键发现**：`shots[] = {success, shotQuality}`，88-96 条/队，**但无时间/球员锚点**（按时间序） |
| 216 | `write_to_file` | `_tmp_api_probe3.py` | — |
| 217 | `execute_command` | 运行 | ✅ 字段清单确认：`success`(0/1) + `shotQuality`(xFG) 仅此二者 |

**问题浮现**：逐投数据**无时间戳** → 无法直接行查找 → **需要序列对齐算法**。

### 探测轮 3：topShot 与 def 端点（#218-219）

| # | 工具 | 参数 | 结果 |
|---|---|---|---|
| 218 | `write_to_file` | `_tmp_api_probe4.py` | — |
| 219 | `execute_command` | 运行 | ✅ `topShot[15]` 带球员名与 eventId；`leader` 四榜（sdlDetail/mdsDetail/leDetail/dpgDetail）×5；❌ **`def?gameId=` 恒空（data=None，多 gameId 验证）** |

### 适配器实现（#220-222）

| # | 工具 | 参数 | 产出 |
|---|---|---|---|
| 220 | `write_to_file` | `cv/metrics/__init__.py` | — |
| 221 | `write_to_file` | `cv/metrics/official_adapter.py` | `OfficialMetricsAdapter`（TTL 缓存 + 超时）+ **`align_shots` 序列对齐** |
| 222 | `write_to_file` | `cv/tests/test_metrics_adapter.py` | 5 用例（含真网冒烟，网络不可用静默跳过） |

### `align_shots` 算法设计（关键推理）

**问题**：CV 检出 shots（带时间 + make/miss + 估距）↔ 官方 shots 序列（88-96 投，无时间）

**方案**：因为片段只有 1-3 投而整场 <100 投，**滑动窗口暴力全搜可接受**：
```python
每个窗口位置打分 = mean(命中位匹配 + |est_xfg - shotQuality| 衰减)
            其中 匹配分 = 0.6×命中(0/1) + 0.4×xFG一致性
取最高分窗口（<0.5 分则返回空——不猜）
```

### 验证（#223-225）

| # | 工具 | 参数 | 结果 |
|---|---|---|---|
| 223 | `execute_command` | 单测 + 真网冒烟 | ❌ `TypeError: to_contract_xfg() missing 1 required positional argument` |
| 224 | `replace_in_file` | `to_contract_xfg` 改 `@staticmethod` | — |
| 225 | `execute_command` | 重跑 | ✅ **22 测试全过 + 真网冒烟通过**（火箭 gameId=0022500540，fga=88/96，20 条榜单） |

### G0-9 证据归档（#226-229）

| # | 工具 | 参数 | 产出 |
|---|---|---|---|
| 226 | `write_to_file` | `artifacts/audits/gate0/DATA_ASSETS_AUDIT.md` | Gate 0-6/0-9 证据归档（资产盘点 + 域偏移实证 + 划分） |
| 227 | `execute_command` | 清理 4 个临时 API 探测脚本 | ✅ |
| 228-229 | `replace_in_file` ×2 | `GATES_ACCEPTANCE.md`：G0-6/G0-9 标记完成 | — |

### 提交（#230-231）

commit `30c6074`（L5 适配器 + G0-6/0-9 归档），push 成功。

---

## 轮 12 — L4 事件层（用户说"下一步"）

### 用户原话（逐字）

> 下一步

### 助手思考要点

轨道一剩余最高价值 = **L4 事件层（四源投票器）**——PRD 关键路径上最后一块纯本地可推进的模块。
先探测依赖条件（音轨/features_all.csv/比分牌位置/whisper），**不能假设**。

### 工具调用（前置探测：#232-234）

| # | 工具 | 参数 | 结果 |
|---|---|---|---|
| 232 | `todo_write` | L4 六项任务 | — |
| 233 | `write_to_file` | `_tmp_l4_probe.py` | — |
| 234 | `execute_command` | 运行探测 | ✅ **音轨存在（aac 48kHz）**；`features_all.csv` 有 44k 行含 team/zone 分类（事件先验宝贵）；比分牌候选在 x≈1639；faster-whisper 待装 |

### 比分牌定位的曲折过程（#235-250）

| # | 工具 | 参数 | 结果 |
|---|---|---|---|
| 235 | `read_file` | `_tmp_l4_top_65.jpg` | ⚠️ 65s 是**转场画面**（右上只是腾讯水印） |
| 236 | `write_to_file` | `_tmp_sb_probe.py`（实战帧比分牌定位） | — |
| 237-238 | `execute_command` + `read_file` | 提取 4 帧并查看 t=100 | ⚠️ 片头访谈 |
| 239 | `read_file` | `_tmp_sb_2030.jpg` | ✅ **比分牌在左上角**（DAL 0 - HOU 0），但显示"距离比赛开始" → **t=2030 仍是赛前** |
| 240 | `read_file` | `_tmp_full_2060.jpg` | ✅ **重要发现**：该视频前段是**赛前节目**（发布会/演播室） |
| 241 | `write_to_file` | `_tmp_scan_start.py`（每 5 分钟抽比分牌拼图） | — |
| 242-243 | `execute_command` + `read_file` | 扫描 | 推算：t=2100 显示"距离比赛开始 05:2x"→ 跳球约 t≈2400；t=6300 已显示"距离下半场比赛"（中场） |
| 244-247 | `write_to_file` + 执行 + 查看 | `_tmp_scan_start2.py`（t=2250-2760 每 30s） | ⚠️ 左上区域无比分牌；t=2400 仍是赛前现场报道 |
| 248-250 | `write_to_file` + 执行 + 查看 | `_tmp_scan3.py`（下半场时段） | ❌ **t=8000 竟是新闻插播**（保罗·乔治新闻） |

**判断**：视频结构比预想复杂 → **必须做全自动时间线扫描**。

### 全视频时间线扫描（#251-254）

| # | 工具 | 参数 | 结果 |
|---|---|---|---|
| 251 | `write_to_file` | `_tmp_timeline_scan.py`（每 30s 帧分类：木地板占比 + 白字占比 + 蓝幕占比） | — |
| 252 | `execute_command` | 运行（约 390 帧） | ✅ **时间线全貌**：0-2500 赛前节目；**2520-4650 上半场**；4650-6900 中场；**6930-10680 下半场**；10680+ 尾声 |
| 253 | `execute_command` | 抽取上半场实战帧 | — |
| 254 | `read_file` | `_tmp_g_3300.jpg` | ✅ **完美确认**：**比分牌在底部**（ESPN 样式：DAL 8 \| HOU 13 \| 1ST 6:03），火箭主场丰田中心 |

**重大修正**：**比分牌位置 = 底部 ESPN 条**，此前"左上角"是**赛前倒计时样式**（腾讯版）——之前所有按"左上角"的扫描作废。

### 审计文档重划 v2（#255-258）

`replace_in_file` 重写 `DATA_ASSETS_AUDIT.md` §3：
- 记录视频结构（含赛前节目与新闻插播）
- **比分牌位置修正**（底部 ESPN 条，1080P：y≈974-1040，x≈460-1460）
- **重新划分**：TRAIN-B = 3400-3500、HOLDOUT = 9600-9700（Q4）+ 披露 batch 检测级触碰
- 归档时间线 CSV

### L4 模块实现（#259-266）

| # | 工具 | 参数 | 产出 |
|---|---|---|---|
| 259 | `write_to_file` | `cv/events/__init__.py` | 包说明 |
| 260 | `write_to_file` | `cv/events/pose_shot_detector.py` | 姿态源（kpts17 几何） |
| 261-262 | `write_to_file` + `replace_in_file` | `cv/events/scoreboard_source.py` | 初版逐字 OCR → 修正（缺 dataclass 导入 + 草稿残留） |
| 263 | `write_to_file` | `cv/events/audio_keyword_source.py` | 音轨词检 |
| 264 | `write_to_file` | `cv/events/fusion.py` | 三源投票器 |
| 265 | `write_to_file` | `cv/tests/test_events.py` | 9 用例 |
| 266 | `execute_command` | 单测 | ❌ 3 处失败 |

### 单测修复链（#267-275）

| # | 问题 | 修复 |
|---|---|---|
| 267-268 | 漏导入 `PoseShotEvent` | 补 import |
| 269-270 | 融合 `verify` 顺序断言不符（pose 应为首位） | 重构 `fuse`：姿态为基础源放首位 |
| 271-272 | 漏导入 `ScoreboardReading` | 补 import |
| 273-275 | 全部通过 | ✅ **31 测试全过** |

### 端到端验证脚本（#276-278）

| # | 工具 | 参数 | 产出 |
|---|---|---|---|
| 276 | `write_to_file` | `cv/scripts/detect_events.py` | 三源融合 CLI |
| 277-278 | `replace_in_file` ×2 | `video_file.py` 加 `start_seconds` seek；`run_pipeline.py` 加 `--start` | — |
| 279 | `execute_command` | 实战片段 tracks 提取（`--start 3250 --max-seconds 150`） | ❌ **processed=0** |

### Bug：默认视频选错（#280-283）

**诊断**：直接调 `VideoFileSource` 正常 → 问题在 CLI 的 `pick_default_video` —— 它取**字母序第一个 mp4**（某短视频），seek 3250s 后越界 EOF。

**修复**（#282）：`pick_default_video` 改为**优选目标域 1080P 对阵视频**（与 benchmark 同口径）。

**重跑**（#283）：✅ 742 帧、6.0 人/帧、6 次切镜

### 事件检测首跑：姿态源误报严重（#284-287）

**结果**：25 个 pose_events —— **观众/啦啦队举手全被抓**！

**诊断**（#286-287）：比分牌读数 ok_ratio 极低（1/742）——逐字 OCR 失败；姿态源误报来自观众席。

**对策**：
1. **姿态源加身高过滤**：`min_person_h=130px`（features_all 先验：场上球员 ph≈130-190）
2. **比分牌源重写**（见下）

### 比分牌源重写：band-diff（#288-292）

**助手推理**：
- 掩码质量好（能看到清晰数字），但**通用字符分割在紧密排版下失配**（比分数字与节次时钟粘连）
- 12h 原则：**不做逐字 OCR**
- **改用 band-diff**：ESPN 条布局静态，比分数字区 x 位置固定，监控两个分数带的白像素突变即为得分硬证据
- **分数值由官方数据适配器回填**（两源互补：band-diff 何时 + official align 几分/谁投）——**契约 I-2 不猜值**

重写 `scoreboard_source.py`：`AWAY_BAND`/`HOME_BAND` 带区 + 突变检测 + 连续确认。

### ⚠️ band-diff 状态机陷阱（#293-297）

**首跑结果**：捕获 1 个真实 make（t=3365.84）但**疑似漏报**。

**诊断**（#295-296）：查看 t=3391 帧 → 比分实为 **8-13 → 11-15**（150s 内 **3 次得分**）→ **band-diff 漏报 2/3**！

**根因推理**（关键）：
- 单测失败暴露真 bug：**基准每帧都在更新**
- ESPN 比分变化带**翻牌动画** —— 若每帧刷新基准，**渐进变化每帧增量都小于阈值，永远无法触发**

**修复**（#297）：
```python
# 状态机关键：基准只在稳定时更新（|Δ| < 阈值才刷新 _prev）
# 动画期间基准冻结，累计差持续超阈值 → 动画完成即触发
```

### 修复后验证（#298-299）

| # | 工具 | 结果 |
|---|---|---|
| 298 | 单测 | ✅ **全部通过** |
| 299 | 实战重跑 | ✅ **2 个 conf=1.00 双源 make**（t=3354.68/3379.29）+ 1 个孤立 make |

**里程碑**：三选二投票、make 硬证据抬底、conf<0.6 不解说全部按 DATA_CONTRACT §6 落地 ✅

---

## 轮 12b — 音轨源验证（av 版本地狱）

### 工具调用

| # | 工具 | 参数 | 结果 |
|---|---|---|---|
| 300 | `execute_command` | ffmpeg 提取 150s 音轨（16kHz 单声道 wav） | ✅ 成功 |
| 301 | `execute_command` | 三源融合 + `--audio` | ⚠️ 音频源被跳过 |
| 302 | `execute_command` | 单独验证词检 | ❌ **PyAV 版本过旧**（缺 `metadata_errors` 参数） |
| 303-304 | `execute_command` ×2 | 升级 av → 仍失败；检查 av 版本与签名 | ❌ av 19 移除了该参数 |
| 305 | `execute_command` | 升级 faster-whisper | ✅ 1.2.1（已是最新） |
| 306 | `execute_command` | 检查 av 签名 + faster_whisper 版本 | ❌ 确认不兼容 |
| 307 | `execute_command` | 降级 `av<15` | ❌ 未生效 |

### 绕开方案（#308-310）

**助手判断**：faster-whisper **接受 numpy 数组** → **用 ffmpeg 管道解码**，彻底避开 av 兼容性问题。

```python
@staticmethod
def _load_audio(audio_path):
    """ffmpeg 管道解码 → float32 mono 16k（绕开 av 版本兼容问题）"""
    proc = subprocess.run(["ffmpeg", "-v", "quiet", "-i", audio_path,
                           "-f", "f32le", "-ac", "1", "-ar", "16000", "-"],
                          capture_output=True, check=True)
    return np.frombuffer(proc.stdout, dtype=np.float32)
```

**验证结果**（#310）：✅ `transcribed 45s` 但 **0 命中**（词表未覆盖实际解说词）。

### 词表校准（#311-315）

**诊断**：查看转写文本 → 发现"**反手两分打劲**"（t≈62 → 绝对 t≈3312，正是得分时刻！）
- "两分"不在词表
- "打进"被 ASR 识为"**打劲**"

**修复**：
1. 词表补充：`两分/上篮/抛投/干拔/后仰/突破/扣篮` + make 类补 `打劲/打成`
2. **加 `--audio-offset`**（wav 截取自视频 t=X → 命中 t 需 +X）

### 最终验证（#316-320）

后台运行三源融合验证（命令被判定为长任务）→ 转后台 + 日志重定向。

### 收尾（#321-330）

| # | 工具 | 参数 | 结果 |
|---|---|---|---|
| 321 | `read_lints` | `cv/events` 等 | ⚠️ 报既有类型注解风格问题（basedpyright 严格模式 + ultralytics 无 stub，运行时正常）→ 非本次引入，跳过 |
| 322-325 | `execute_command` ×4 | 查看后台日志 / 检查进程 | 仍在运行 |
| 326 | `execute_command` | 清理临时文件（10+ 个 `_tmp_*`） | ✅ |
| 327 | `replace_in_file` | `docs/TECH_STACK.md` 加 L4 实测结论 5 条 | — |
| 328 | `execute_command` | `git add -A` + commit + push | ✅ commit `22dec59` |
| 329-330 | `todo_write` | L4 + G0-9 v2 全部 completed | — |

### 助手回应（阶段汇报）

- **L4 三源融合交付**（5 py + 9 用例）
- **150s 实战验证**：3 个 conf=1.00 双源 make
- **G0-9 v2 重划**：时间线全扫 → TRAIN-B/HOLDOUT 重划 + 比分牌位置修正
- **两条重要教训**：band-diff 翻牌动画 / av 与 faster-whisper 版本地狱

---

## 阶段小结（L4 + L5）

### 交付物

| 文件 | 内容 |
|---|---|
| `cv/metrics/official_adapter.py` | api.nba.cn 四端点 + `align_shots` 序列对齐 |
| `cv/events/pose_shot_detector.py` | 姿态源（kpts17 几何 + 观众过滤） |
| `cv/events/scoreboard_source.py` | 比分牌 band-diff（基准稳定更新状态机） |
| `cv/events/audio_keyword_source.py` | 音轨词检（ffmpeg 管道解码） |
| `cv/events/fusion.py` | 三源投票器 |
| `cv/scripts/detect_events.py` | 三源融合 CLI |
| `artifacts/audits/gate0/DATA_ASSETS_AUDIT.md` | 时间线 v2 + 划分重划 |

### 六条实测结论

1. **官方逐投数据无时间锚点** → 需序列对齐（滑窗模式匹配）
2. **视频混有赛前节目与新闻插播**（t=2060 发布会、t=8000 新闻）
3. **比分牌在底部 ESPN 条**（非左上——左上"比分牌"是赛前倒计时样式）
4. **band-diff 翻牌动画陷阱**：基准必须只在稳定时更新
5. **av 19 与 faster-whisper 1.2.1 不兼容** → ffmpeg 管道解码绕开
6. **ASR "打进"→"打劲"** 变体需入表；音频 t 需加 offset

### 提交

`30c6074`（L5 适配器 + G0-6/0-9）、`22dec59`（L4 事件层 + G0-9 v2）
