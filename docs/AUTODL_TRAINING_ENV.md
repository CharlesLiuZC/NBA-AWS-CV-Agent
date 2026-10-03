# AUTODL_TRAINING_ENV.md — AutoDL 训练环境完整方案（10-10 比赛日倒排）

> 2026-10-04 ｜ 依据：AGENTS.md 范围裁定（只做火箭vs独行侠）+ VOICE_FULLDUPLEX_RESEARCH.md + golden 链路现状
> 比赛内容：**独行侠 vs 火箭 48s 视频**（10-10 18:00 现场发放）——管线必须"换视频即可跑"，AutoDL 只产权重，比赛日推理在本地 4070/AWS
> 流程：本文档 + requirements → 用户租实例给 SSH → 按 §7 runbook 执行

---

## 1. 训练轨道盘点（按比赛日价值倒排）

| 轨道 | 内容 | 服务于 | 数据现状 | 优先级 |
|---|---|---|---|---|
| **T-A 中文解说 ASR 数据生产** | 锁定场 `NBA常规赛_独行侠vs火箭中文解说全场回放_1080P.mp4`（2.25GB/11750s，DAL 110-104 HOU）faster-whisper 转写 → 带时间戳解说文本 | narrate（解说腔语料+KB）+ 事件-解说对齐锚点 | 脚本已备 `knowledge_base/scripts/asr_zh.py`（本地 4070 版，云上改路径即可） | **P0**（当天出活） |
| **T-B FTv4 骨骼微调** | golden_retrain（YOLO11-pose，FTv3 热启动）+ FTv4 全量重推理 fastprep | analyze/visualize（标注质量→叠加层准确度） | golden_data 118M（b1_smoke 就绪；b1 正式集等 CVAT 审阅+golden_harvest） | **P0**（环境先就绪，数据到位即训） |
| **T-C 解说语音 LoRA** | Qwen2.5-Omni-7B QLoRA（事件-解说对） | narrate（自研全双工底座，问答分弹药） | 英文 26 场 mp4+转写对（19GB）；中文场 T-A 产出后 TTS 扩增 | **P1**（T-A 完成后开） |
| **T-D 球场关键点**（可选） | court_kpt 模型续训 | visualize（单应标定稳定性） | trainb_valid_secs.json 存在 | P2（T-B 顺路） |

**6 天倒排**：D0(今天) 租卡+数据上传+T-A 跑完 → D1 FTv4(若 b1 审阅到位)+T-C 数据构建 → D2-4 T-C 训练+评测 → D5 导出权重+比赛日彩排（48s 换视频全链演练）→ D6(10-10) 比赛日。

## 2. 实例选型（给用户的购买清单）

**方案 C（推荐，双实例接力）**：
| 阶段 | 实例 | 用途 | 时长 | 预算 |
|---|---|---|---|---|
| D0-D1 | **RTX 4090 24G ×1**（PyTorch 2.3/CUDA 12.1 基础镜像） | T-A ASR + T-B FTv4 + 数据构建 | ~36h | ~¥70-90 |
| D2-D5 | **A100 80G ×1**（同镜像） | T-C Qwen2.5-Omni-7B QLoRA + 评测 | ~90h | ~¥500-600 |

**方案 B（简化）**：全程 A100-80G ×1（省事，约 ¥700-800）；**方案 A（最省）**：全程 2×4090（Omni-7B QLoRA 双卡 device_map 切分可跑，速度约 A100 的 60-70%，~¥250）。

- 地域选**内蒙/佛山等有货的**；**数据盘扩到 100G**（19GB mp4 + Omni-7B 权重 ~16GB + 中间产物；系统盘默认 30G 够）
- 计费选**按量**，实例**保留不释放**（关机 = 不算 GPU 费只算磁盘费），10-11 决赛后统一释放
- 学术加速：`source /etc/network_turbo`（GitHub/HF 直连加速）；HF 备用 `export HF_ENDPOINT=https://hf-mirror.com`

## 3. 磁盘布局（/root/autodl-tmp，系统盘只放环境）

```
/root/autodl-tmp/
  data/
    cctv_dal_hou.mp4          # 锁定场 2.25GB（scp 直传）
    en_archive/               # 26 场英文 mp4（OSS 中转，第二批）
  datasets/
    golden_b1/                # golden_harvest 产物（scp，~120MB）
    pairs/                    # 事件-解说训练对（T-A/C 产物）
  models/
    ftv3_best.pt              # _annot/runs/pose_finetune/weights/best.pt（scp）
    Qwen2.5-Omni-7B/          # hf download（学术加速）
    asr/                      # faster-whisper medium / FunASR 模型
  runs/                       # 训练输出（best.pt / lora-adapter/）
  logs/                       # 心跳 status.json + train_*.jsonl（监控只读这里）
```

**持久化纪律**：runs/ 产物 **每天 git push（小件）+ OSS 备份（权重）** 各一份——AutoDL 释放实例即清盘，任何东西只存在 AutoDL = 不存在。

## 4. 环境与依赖

- 镜像：AutoDL 官方 `PyTorch 2.3.0 / Python 3.11 / CUDA 12.1`（miniconda 预装）；**每轨道独立 venv**（requirements 分文件避免依赖打架）
- 系统件：`apt install -y ffmpeg`（含 HEVC 解码，锁定场是 HEVC）+ `tmux`
- 三个 requirements 文件（同目录）：
  - `requirements-asr.txt` — faster-whisper + FunASR（中文解说转写）
  - `requirements-yolo.txt` — ultralytics（FTv4）
  - `requirements-omni.txt` — Qwen2.5-Omni QLoRA 训练链
- 同目录脚本：`scripts/`（asr_run.sh / ftv4_run.sh / omni_lora_run.sh / status_heartbeat.sh，SSH 到手后按实际路径微调）

## 5. 数据上传方案

| 数据 | 大小 | 路径 | 方式 |
|---|---|---|---|
| 锁定场中文解说 mp4 | 2.25GB | `videos/NBA常规赛_…1080P.mp4` | **scp 直传**（家宽 10-30min） |
| FTv3 权重 + golden 数据集 + events 评测件 | ~130MB | `_annot/runs/.../best.pt`、`tools/golden_data/*` | scp / tar over ssh |
| 英文 26 场归档 19GB | 19GB | `videos/commentary_2526_en/` | **OSS 中转**（local→ossutil→AutoDL 拉；AutoDL↔OSS 内网快）或 AutoDL 网盘，第二批 T-C 时传 |
| 47 场英文转写 + 训练对清单 | ~50MB | `knowledge_base/processed/` | tar over ssh |

**SSH 通路**：AutoDL 提供 `ssh -p <端口> root@<region>.autodl.com`；把本机与 **Hermes 的公钥**都写进 `~/.ssh/authorized_keys`——Hermes（7×24 常驻）承担跨会话监控。

## 6. 监控方案（持久化：不依赖任何单个 SSH 会话）

三层：
1. **AutoDL 侧**：训练全部跑在 `tmux`（会话名 asr/ftv4/omni）；训练脚本每 60s 写心跳 `logs/status.json`（阶段/步数/loss/GPU利用率/预计剩余）
2. **Hermes 侧（跨会话 7×24）**：cron 每 30min `ssh autodl "cat logs/status.json && nvidia-smi --query-gpu=utilization.gpu,memory.used --format=csv,noheader"` → 落 ~/nba-agent/autodl_status/；**心跳停止>15min 或训练完成 → `hermes send` 微信推送**
3. **ZCode 会话**：每次会话直连检查 + 决策（调参/续跑/排障）

## 7. Runbook（SSH 到手后逐条执行）

```
D0  ① 本地+Hermes 公钥注入 authorized_keys；tmux 新会话
    ② apt ffmpeg；三 venv + requirements 安装；source /etc/network_turbo
    ③ scp 传锁定场 mp4/FTv3 权重/golden 数据/转写清单；hf download Omni-7B 权重（后台）
    ④ 启 T-A：asr_run.sh（中文全场 3.26h，4090 约 30-40min）→ 产出带时间戳解说转写 → 回传仓库
    ⑤ golden_harvest 本地跑（labels 就绪时）→ scp golden_b1 → ftv4_run.sh（4090 约 30-60min）→ best.pt 回传+fastprep 重推理
D1  ⑥ T-C 数据构建：事件(G0-9)↔解说句对齐（转写时间戳×events.json 锚点）→ pairs/；CosyVoice 中文扩增
D2-4 ⑦ omni_lora_run.sh（QLoRA r=16/alpha=32，视频帧+文本+音频输入）+ 每日评测（narration LLM-judge 复用 agent/eval）
D5  ⑧ 权重导出：FTv4 best.pt → 本地/OSS；LoRA merge → int4 → 本地 4070 试推理；48s 换视频全链彩排
```

## 8. 风险与红线

1. **AutoDL 清盘**：runs/ 每日双备份（git+OSS）；实例只"关机"不"释放"直到 10-11 决赛结束
2. **24G 显存跑 Omni-7B**：必须 QLoRA（bitsandbytes 4bit）+ 视频帧数限制（frames≤2，视频输入 48s 只取关键帧）；OOM 则降 seq/帧或换 A100
3. **数据泄漏**：训练/评测按场次切分（如 26 场留 3 场做 val），评测分才可信
4. **密钥**：AutoDL 的 SSH 密码/端口不入 git；authorized_keys 管理
5. **比赛日推理边界**：AutoDL 不在比赛日链路里（现场网络不可控）；所有权重 D5 前落到本地 4070 + AWS
6. AGENTS.md 纪律照旧：anaconda python 本地训练链不用动，AutoDL 是增量不是迁移

## 9. 变更记录

| 日期 | 版本 | 变更 |
|---|---|---|
| 2026-10-04 | v1.0 | 初版：四轨道倒排 + 选型三方案 + 磁盘布局 + 上传/监控三层 + runbook |
