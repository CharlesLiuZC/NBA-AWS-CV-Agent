# cv/ — L1 感知层实时链（第一阶段 T0/T1）

> 对齐 [docs/PRD.md](../docs/PRD.md) §5 实时链不变量 与 [docs/DATA_CONTRACT.md](../docs/DATA_CONTRACT.md) 帧记录契约。

## 模块地图

```
rtchain/
  contracts.py            帧记录/RunMeta 数据契约（tracks.jsonl 单行）
  sources/video_file.py   帧源（asap=离线基准 / realtime=模拟直播节奏）
  core/bounded_queue.py   NFR-2 有界队列（drop_oldest / block 双策略）
  core/state_store.py     NFR-5 freshness（state_age_ms / stale / segment 命名空间）
  core/segments.py        NFR-3 切镜检测（PySceneDetect 主选 + HSV 直方图回退）
  perception/tracker.py   YOLO11(-pose)+ByteTrack（显式 bytetrack.yaml + reset 语义）
  pipeline.py             双线程编排（生产者/消费者解耦 = NFR-1）
  writers/jsonl_writer.py tracks.jsonl + meta.json（run 徽章随 run 落档）
  benchmark/metrics.py    state age p50/p95 与队列行为（Gate 0-7 观测重心）
scripts/
  run_pipeline.py         CLI 入口（bench / live / holdout 三 profile）
  benchmark.py            640/960 双档基准（Gate 0-7）
tests/                    纯 Python 单测（pytest 或直接 python 运行）
```

## NFR → 代码落点

| 不变量（PRD §5） | 落点 |
|---|---|
| NFR-1 播放/分析解耦 | `pipeline.py` 生产者线程 + 消费者循环 |
| NFR-2 有界队列丢旧帧 | `core/bounded_queue.py` push_drop_oldest + 丢弃计数 |
| NFR-3 转场强制 track reset | `core/segments.py` → `pipeline._consume` 调 `tracker.reset()` + `state_store.reset_segment` |
| NFR-4 空中球不映射地面 | 本层不产出球；球接入时按 DATA_CONTRACT §5 |
| NFR-5 状态超龄 stale 不展示 | `core/state_store.py`（state_age_ms/stale）；帧记录内嵌 age |
| NFR-7 holdout 逐帧在线计算 | `--profile holdout`：block 背压（零丢帧）+ stride=1 + meta.online_first_pass=true |

## 快速开始（PowerShell，工作区根目录）

```powershell
python cv/scripts/run_pipeline.py --profile bench --max-seconds 20    # 离线基准
python cv/scripts/run_pipeline.py --profile holdout --max-seconds 10  # 逐帧在线、零丢帧（NFR-7 口径）
python cv/scripts/benchmark.py --max-seconds 20                       # 640/960 双档（Gate 0-7）
python -m pytest cv/tests -q                                          # 单测
```

## 三个 profile

| profile | pacing | 丢帧策略 | stride | 用途 |
|---|---|---|---|---|
| `bench` | asap | drop_oldest | 3 | 离线基准（吞吐/队列压力/丢帧行为） |
| `live` | realtime | drop_oldest | 3 | 模拟直播节奏（soak 测试用） |
| `holdout` | asap | **block（背压，零丢帧）** | **1** | NFR-7：首次运行逐帧在线计算 |

> 说明：NFR-2「丢旧帧」是直播路径的不变量；holdout 文件回放走 block 背压（宁可慢不可丢），
> 两者都满足「真实在线计算、禁缓存冒充」。meta.json 的 `drop_policy` 字段记录本次口径，供审计。

## 与既有产物的关系

- `_annot/run_track.py`（本工作区已验证口径：conf=0.25 / iou=0.5 / `tracker='bytetrack.yaml'` / persist=True）→ 本模块 `perception/tracker.py` 的默认参数直接沿用；
- `_annot/work/tracks.jsonl`（2Hz 抽稀）是**离线标注产物，不得冒充在线采样**（DATA_CONTRACT §12）；本模块产出的每条记录带 `wall_ms`/`state_age_ms`，可审计在线性；
- 微调权重默认取 `_annot/runs/pose_finetune/weights/best.pt`（Box mAP50 0.847 / Pose 0.837），缺失时回退预训练 `yolo11n-pose.pt`。

## 已知环境事实（2026-10-02 实测）

- `torch 2.11.0+cu128`（CUDA 可用，RTX 4070 Laptop 8GB）——但**逐帧小模型场景实测 CPU 更快**
  （cuda:0 p50=65.1ms vs cpu p50=18.5ms，Windows WDDM 开销主导）→ **默认 device=cpu**，
  `--device cuda:0` 显式可覆盖；GPU 留给 960+ 档与 P2 大模型。meta.json 记录 `device` 字段。
- `ultralytics 8.4.165`（≥8.4.63，默认 tracker 已是 TrackTrack）——本模块**显式**传 `bytetrack.yaml`，不依赖默认值（HANDOFF 决策 1）。
- 首次基准（1080P 独行侠vs火箭，CPU）：640@10Hz 零丢帧、state age p50=32ms/p95=79ms；
  逐帧背压档 29.8fps 消费能力 > 25fps 源（可实时逐帧）。报告：`artifacts/benchmarks/bench-20261002-145908.json`。
- 输出目录：`artifacts/runs/<run_id>/`（tracks.jsonl + meta.json），基准汇总：`artifacts/benchmarks/`。
