# 多平台篮球战术数据采集 · 进度总结

> 生成：2026-10-04（conv-20261004-0407 会话实拉数据）
> 任务令：B站 UP 主收割扩展为多平台（B站/YouTube/抖音）篮球战术可视化解说采集，数据严格对齐

---

## 一、任务与对齐标准

**使命**：把 B站 / YouTube / 抖音上「篮球战术分析、教学训练、战术可视化」视频批量采集落地，产出**图片↔音频↔文本严格对齐**的多模态训练数据，纳入战术向量库。范围聚焦 2026-10-10 火箭 vs 独行侠（通用战术教学为 P1 底座）。

**统一五件套标准**（三平台一致，同轴 0 基媒体秒时间轴）：

```
oss://nba-aws/kb/<域>/<id>/
├── <前缀>_<id>_<q>p.mp4    图像源视频(最高可用画质)
├── audio16k.wav             音频(16k 单声道)
├── frames.zip               图片帧包 u_XXXXX.jpg(均匀采样)/s_XXXXX.jpg(场景切换)
├── frames_index.json        图↔秒: {"uniform":[[文件,pts],…], "scene":[[文件,pts],…]}
└── transcript.jsonl         文↔秒: 每行 {"start","end","text"}
```

**对齐三验**（缺一判 fail，逐条记录 manifest）：时长差 ≤5s；ASR 末段 ≤ 视频时长+2s；最末帧时刻 ≤ 时长+1s。另有每 UP 语义抽查文件（帧↔逐字稿人工核对样本）。

## 二、实时进度总览（本报告时点实测）

| 平台/线 | 队列 | 已处理 | 对齐 pass | 状态 | 速度 |
|---|---|---|---|---|---|
| B站 UP 主（本地 GPU） | 100（5 UP 合集） | 25 | **21** | ⚙️ 跑动中 | ~6min/支 |
| YouTube 本地（CPU ASR） | 54 | 42 | **36** | ⚙️ 跑动中 | ~6min/支 |
| YouTube 云端（4090） | 同一队列倒序 | 14 | **12** | 🏁 收官退出（与本地会师） | ~2min/支 |
| 抖音（Cookie 登录态） | 12（首轮搜索） | 12 | **9+** | ⚙️ daemon 对齐中 | ~1-2min/支 |
| **合计** | **~170 支** | **~90** | **~78** | 三线收尾中 | — |

已通过三验的战术视频 **~78 支**全部五件套上 OSS（B站 ~2.4GB + YouTube 数 GB + 抖音数百 MB），本地不留大件。

## 三、各平台管线架构

### B站（`bili_up_enum.py` + `bili_up_pipeline.py`）
- 枚举：5 个战术 UP（安徒生织梦 15/防守教学 4/UP3 15/训练科学 UP 50/UP5 16）→ `bili_catalog/up_<mid>.json`
- yt-dlp 1080P（Netscape cookie）→ 帧(均匀+场景切换) → faster-whisper medium GPU int8_float16 → 三验 → 文档 `processed/bili_tactics/`（rglob 自动进语料）→ OSS → `bili_manifest.jsonl`

### YouTube（`fetch_yt_tactics.py` 本地 + `yt_asr_server.py` 云端）
- 10 组战术查询（X's and O's / pick and roll coverages / Thinking Basketball / 篮球战术分析教学…）→ 54 支去重队列
- **本地队头→队尾（CPU），云端队尾→队头（4090），向中部会师**；防撞三保险=本地 done 清单 / OSS transcript 存在性幂等检查 / done 文件断点
- 中英自动识别 ASR；云端产物直传同一 OSS 目录，manifest 由 `yt_server_manifest.jsonl`(worker=autodl) 终局合并

### 抖音（`dy_tactics_crawl.py` + `dy_asr_server.py`，AutoDL）
- DouYin_Spider 逆向库 + 用户 Cookie（`douyin_cookie.txt`，600 权限）→ 搜索→下载（无水印源）→ 帧音频 ASR（**CPU**，GPU 让给训练）→ 五件套 OSS `kb/tactics_dy/` → `douyin_manifest.jsonl`（daemon 120s 轮询增量）

## 四、OSS 资产布局与拉取

| 域 | 路径 | 内容 |
|---|---|---|
| B站战术 | `kb/bili_tactics/<bvid>/` | 五件套 ×21+ |
| YouTube 战术 | `kb/tactics_yt/<video_id>/` | 五件套 ×48 |
| 抖音战术 | `kb/tactics_dy/<aweme_id>/` | 五件套 ×9+ |
| 比赛日 | `kb/gameday_1010/` | CCTV 全场 1080P + 交锋视频 |

**AutoDL 拉取**（脚本已部署实测）：`/root/autodl-tmp/nba_dl/pull_bili_oss.py --list / --pull <id> / --sync-docs`；完整映射表 `knowledge_base/processed/bili_tactics/OSS_PULL_GUIDE.md`（实拉生成，随进度重跑刷新）。

## 五、踩坑清单（全部已解决并记录 memory/Handoff）

1. **playurl v_voucher 软风控**：code=0 但无 dash，wbi/SESSDATA 都无效 → 换 yt-dlp（内部处理风控）
2. **av19 删 metadata_errors**（本地+服务器双中）→ sed 补丁 faster_whisper/audio.py
3. **8GB 显存三任务挤爆** → 本地 B站 ASR 用 GPU int8_float16、YouTube 走 `ASR_FORCE_CPU`；服务器 GPU 被训练占满 → 抖音强制 CPU（CUDA OOM 实证）
4. **pkill -f 自杀坑三连**：`pkill -f <脚本名>` 会杀命令行含同字符串的自身 wrapper；命令行引用 `<名>.log` 也被 -f 正则匹配 → 精确模式 `ytasr/bin/python xxx_serve[r]`
5. **blackboxprotobuf 钉 protobuf==3.10** 与项目要 >=5.27 冲突 → 分步装 + --no-deps
6. **抖音 get_work_info 嵌套**：视频详情在 `aweme_detail` 里，顶层取 video 恒空
7. **脚本被外部回滚一次**（编辑生效跑通后盘上文件回旧版）→ 备份 `tools/bili_up_pipeline.backup.py`，长任务启动前 grep 校验

## 六、遗留与下一步

1. **B站余量**：79 支待处理（跑动中，磁盘守卫 3GB 停机保险）
2. **YouTube 本地余量**：~12 支（与云端会师后自动收尾）；两端 manifest 终局合并（按 id 去重取 pass）
3. **抖音扩量**：单轮搜索池仅 12-14（相关词同批热门）→ 下轮用 publish_time/sort_type 变体翻页 + UP 主主页全量收割（`get_user_all_work_info` 现成）
4. **TikTok 国际版**：需 Cookie/令牌，YouTube 已覆盖国际内容，暂缓
5. **GPU "No devices found" 观察项**：云端 nvidia-smi 一次报此错（实例/驱动瞬时异常），云端 YT 管线恰已完成未受影响；douyin CPU 线无关。若复现需上 AutoDL 控制台检查实例
6. **终收尾**（流水线全停后自动接手）：manifest 合并 → build_corpus（rglob 自动纳入）→ index_vector 向量重建 → GitHub 推送 → AutoDL 终同步快照 → Handoff 收口

## 七、运维命令速查

```bash
# 本地三线进度
grep -a -v "download\]" knowledge_base/logs/bili_up_full.log | tail -3
grep -a -v "download\]" knowledge_base/logs/yt_tactics_full.log | tail -3
grep -c pass knowledge_base/processed/bili_tactics/bili_manifest.jsonl
# 断点续跑（幂等）
python knowledge_base/scripts/bili_up_pipeline.py
ASR_FORCE_CPU=1 python knowledge_base/scripts/fetch_yt_tactics.py
# 云端
ssh … 'tail -3 /root/autodl-tmp/nba_dl/{yt_asr_server,dy_asr_server}.log'
# OSS 清单刷新 + AutoDL 快照推送
python knowledge_base/scripts/bili_oss_map.py && python knowledge_base/scripts/push_bili_up_autodl.py
```
