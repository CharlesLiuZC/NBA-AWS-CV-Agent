# AWS 训练完整手册(交接文档)

> 生成:2026-10-07 23:0x,主Agent(数据源=SageMaker API 全量 70 作业)
> 目的:交接给开发同事的**训练地图+手册+清单**,覆盖全部已执行的 AWS 训练/感知/标注/爬取作业
> 账号:766815611718(us-east-1)| 角色:NBAHackathonWorkloadRole | 费用闸:$100(实际 ~$13)

---

## 一、总览

| 指标 | 数值 |
|---|---|
| **总作业数** | **70** |
| 成功 / 失败 / 停止 / 进行中 | 54 / 11 / 3 / 2 |
| g5.xlarge(A10G 24GB)用量 | 5.4 小时 |
| g6.xlarge(L4 24GB)用量 | 3.8 小时 |
| m5.xlarge(CPU)用量 | 5.5 小时 |
| **总费用估算** | **~$13.3** |
| 成功率 | 77%(含调试轮) |
| S3 数据底盘 | 71.5GB+ / 39,000+ 对象 |

**核心架构**:双 GPU 路(g5+g6 各配额 1)+CPU 标注路(m5),三路并行满转。

---

## 二、已完成的训练/检测能力(按识别对象)

### 1. 球场边界检测(Court Detection)

| 模型 | 数据集 | 关键指标 | 权重位置 | 备注 |
|---|---|---|---|---|
| **court_v2(现役基线)** | GOLD-200 人工标注 | IoU mean=0.625/IoU@0.5=87.5%/27 点 keypoint | `_annot/spatial/court_v2.pt` | 唯一有 27 点 keypoint 的模型 |
| **RF-DETR(v22)** | basketball-court-detection-2(850 张) | **IoU mean=0.842**/IoU@0.5=100%/检出率 100% | S3 `awsbatch/datasets/rf_det_pk/` | ⚠️ 仅 bbox,无 keypoint |
| **YOLO(v19)** | 同上 | IoU mean=0.788/IoU@0.5=95.7%/检出率 100% | 同上 | 与 RF-DETR 同数据 |
| **court_best(澳门拟合)** | 澳门 16 帧 + GOLD | 检出率 0%(域外)/澳门本地有效 | S3 `awsbatch/model/court_best.pt` | 澳门地板专用 |
| **court_v3(合并训练)** | Roboflow A(2,292 张)+澳门 480 | pose mAP50=0.804/box mAP50=0.992 | S3 `awsbatch/datasets/court_v3/` | 33 点体系 |

**PK 结论**:RF-DETR > YOLO >> court_v2 >> court_best。推荐 RF-DETR 替换 bbox 环节,keypoint 保留 court_v2 链。

### 2. 球检测(Ball Detection)

| 模型 | 数据集 | 指标 | 权重 | 作业 |
|---|---|---|---|---|
| **ball_det best.pt** | Roboflow 篮球集+yolo11n | **mAP50=0.923** | S3 `awsbatch/model/` + `_annot/runs/ball_det/` | nbaws-court-v4-train(g6,45min) |
| **bfoot(球脚点)** | RF 六集 nbaball | 训练完成,验收待出 | S3 `awsbatch/model/ball_foot_v1/` | nbaws-bfoot-v1(g5,15.8min) |

### 3. 球员检测(Player Detection)

| 模型 | 数据集 | 指标 | 权重 | 备注 |
|---|---|---|---|---|
| **FTv4(player/referee)** | golden 标注+Roboflow | **player Box=0.856 / Pose=0.799** | `_annot/runs/pose_ftv4_cls/best_50ep.pt` | 原在 4090 训练 |
| **FTv4 + RF 增强** | +22,438 图(6 集) | **referee=0.723**(+Roboflow imgsz960) | `test_rf960.pt` | Roboflow 数据显著提升 referee |
| **p25i(身份层 v1)** | AWS 侧训练 | 训练完成 12.8min | S3 `awsbatch/model/players_v25i_v1/` | nbaws-p25i-v1(g6) |
| **pose-s / pose-n** | 姿态训练轮 | **InProgress** | — | 双路在跑 |

### 4. 裁判检测(Referee Detection)

| 模型 | 指标 | 数据集 | 权重 |
|---|---|---|---|
| **test_rf960.pt** | **mAP50=0.723** ✅ 达标(>0.70) | Roboflow 真实数据+imgsz960 | 同上 |
| FTv4 基线 | 0.611(未达标) | 原始标注 | best_50ep.pt |

**关键发现**:Roboflow 真实数据 + imgsz960 是 referee 破关的两个必要条件。

### 5. 解说语音模型(Omni/Qwen2.5-Omni-7B)

| 版本 | 训练数据 | 锁定场 delta | 干净域 delta | 训练位置 |
|---|---|---|---|---|
| v5(新王) | zh 4,089 + en 2,000 | **-44.1%** | -40.1% | 4090 |
| **v7(AWS)** | zh 4,089 + **en 8,000** | **-43.5%** | -39.4% | AWS g5(50min,$1.2) |

v7 守住 v5 水位(±0.7pp)且吃进 en 8,000 英文解说。

### 6. 全场感知(人+球 v2)

| 场次 | 帧数 | tracks | 覆盖率 | 作业链 |
|---|---|---|---|---|
| **0201 交锋 CCTV** | 97,869 | 482,376 | 99.99% | g1-smoke+seg0-7(9 发) |
| **ZCHHF 交锋 YT** | 172,865 | 1,031,829 | 100% | zchhf-s0-5(6 发) |
| **hLOR 交锋浓缩** | — | — | — | hlor-s0-1(2 发) |
| **火箭 vs 湖人** | — | 88MB tracks | — | hou-lal-g1-s0-3(4 发) |
| **火箭 vs 掘金** | — | 323MB tracks | — | hou-den-qx5-s0-4(5 发) |
| **球 v2(含球通道)** | 同 v1 | +ball | 同 | g1v2-smoke+seg0-6(7 发) |

---

## 三、环境配置(容器/依赖/版本)

### 3.1 SageMaker 训练镜像

```
✅ 763104351884.dkr.ecr.us-east-1.amazonaws.com/pytorch-training:2.1.0-gpu-py310-cu121-ubuntu20.04-sagemaker
❌ pytorch-training:2.2.0-gpu-py311-cu121(404,不存在)
```

### 3.2 容器内依赖安装(按任务类型)

| 任务 | pip 安装 | 版本锁定 | 坑 |
|---|---|---|---|
| **YOLO 感知/检测** | `pip install ultralytics` | 8.3.x | 镜像自带 torch 2.1 够用 |
| **omni 训练** | 先装 `torch==2.3.0+cu121` 三件套(pytorch 官方 index),再装 `transformers==4.57.6`+`peft` | ⚠️ 镜像 torch 2.1 与 transformers 4.5x 不兼容(pytree API) | **必须先升 torch 再装 deps** |
| **RF-DETR** | `pip install rfdetr` | 要求特定 transformers 版本 | ⚠️ BackboneConfigMixin 导入错误(r1 训练轮失败原因) |
| **Bedrock 标注** | 容器自带 boto3 | 无需装 | 容器内无 aws CLI,只有 boto3 |

### 3.3 发车模板(必须遵守)

```python
sm.create_training_job(
    TrainingJobName=f"nbaws-<task>-{timestamp}",
    RoleArn="arn:aws:iam::766815611718:role/NBAHackathonWorkloadRole",
    AlgorithmSpecification={
        "TrainingInputMode": "File",
        "TrainingImage": "763104351884.dkr.ecr.us-east-1.amazonaws.com/pytorch-training:2.1.0-gpu-py310-cu121-ubuntu20.04-sagemaker",
    },
    InputDataConfig=[{"ChannelName": "code",
        "DataSource": {"S3DataSource": {
            "S3DataType": "S3Prefix",        # ⚠️ S3Object 不存在,必须 S3Prefix
            "S3Uri": f"s3://nba-hackathon-766815611718-team41/awsbatch/<dir>/",
            "S3DataDistributionType": "FullyReplicated"}}}],
    OutputDataConfig={"S3OutputPath": f"s3://nba-hackathon-766815611718-team41/awsbatch/<dir>/out/"},
    ResourceConfig={"InstanceType": "ml.g5.xlarge",  # 或 ml.g6.xlarge / ml.m5.xlarge
                    "InstanceCount": 1, "VolumeSizeInGB": 30},
    StoppingCondition={"MaxRuntimeInSeconds": 7200},
    Environment={
        "SAGEMAKER_PROGRAM": "/opt/ml/input/data/code/<entry>.py",  # ⚠️ 绝对路径
        "SAGEMAKER_SUBMIT_DIRECTORY": "/opt/ml/input/data/code",     # ⚠️ 必须带
    },
)
```

---

## 四、遇到的坑与解决方案(工程实战手册)

| # | 坑 | 症状 | 解决方案 | 影响的作业 |
|---|---|---|---|---|
| 1 | **镜像 tag 不存在** | manifest 404 | 用 py310 不用 py311 | probe-g5 |
| 2 | **SAGEMAKER_SUBMIT_DIRECTORY 缺失** | 脚本找不到(can't open file) | Environment 必须带绝对路径 | probe-g5b |
| 3 | **S3DataType=S3Object** | validation error | 改 S3Prefix | (所有) |
| 4 | **torch 2.1 vs transformers 4.5x** | `_pytree.register_pytree_node` AttributeError | 容器内先升 torch 2.3.0+cu121 | omni-v7 首发 |
| 5 | **RF-DETR BackboneConfigMixin** | ImportError from transformers | 需特定版本(未解,r2 待) | rfpk-rtrain-r1 |
| 6 | **Clash 代理 SSLEOF** | aws CLI/boto3 偶发 EOF | NO_PROXY 直连 + 重试退避 | (所有本地查询) |
| 7 | **SSO 链式凭证过期** | ExpiredTokenException | 三步恢复:NO_PROXY 直连+清过期 cache+清残留静态段 | (所有) |
| 8 | **Roboflow Cloudflare 盾** | curl/requests/boto3 全 403 | 需浏览器直下,API key 可绕 | rf-dl |
| 9 | **Git Bash 路径转换** | `/` 参数变 Windows 路径 | `export MSYS_NO_PATHCONV=1` | (所有 CLI) |
| 10 | **容器内无 aws CLI** | aws: command not found | 一律用 boto3(Python SDK) | (所有容器内) |
| 11 | **B1 万帧标注尾部崩溃** | NameError: n_violation | 收尾 print 变量未定义(产物已完整) | b1b |
| 12 | **court_best 域外零检出** | 检出率 0% | 澳门拟合≠泛化,只用于澳门场景 | (评测) |
| 13 | **镜像残留 triton 2.1.0 无 backends** | `No module named 'triton.backends'` | `pip install triton>=3.4 --upgrade` 强升(already-satisfied 会短路) | rfpk-eval 前三车 |
| 14 | **transformers 5.17 要求 torch>=2.5** | 低于门槛时**静默禁用 PyTorch**→`BackboneConfigMixin` ImportError | torch 2.4.1→≥2.5 过门槛;pip 装完打"组合冒烟" | rfpk-rtrain-r1/r1b×2 |
| 15 | ~~AutoBackbone×torch2.5.1 TypeError~~ **归因修正:实为 #18 numpy ABI** | r1c/r1d 的 TypeError 表面在 transformers,真凶见 #18(完整 traceback 实证) | 见 #18 | rfpk-rtrain-r1c/r1d |
| 16 | **Pending 容量排队不在 InProgress 判定内** | watcher 误判"空闲"发车后仍排 1.5h+ | Pending 零计费;双池(g6+g5)各发一辆,先入 Training 者留停另一辆 | r1d |
| 17 | **凭证换代瞬间批量 HeadObject 400** | 连续编号文件段 400 Bad Request | 非对象问题;断点续传重跑自动补,无损失 | 回收 1007 |
| 18 | **🥇numpy 2.2.6 × 镜像旧 scipy ABI(五车真凶)** | extras(rfdetr[train,loggers])把 numpy 顶到 2.2.6,镜像预装 scipy 按 numpy1.x ABI 编译→`scipy.interpolate` 模块级 TypeError,经 transformers→sklearn→scipy 引爆,traceback 表面死在 AutoBackbone | extras 装完后 **`pip install numpy==1.26.4` 钉回**+连坐检查 opencv(opencv 5.0 要 numpy≥2,一并钉 4.10.0.84);无 extras 的作业(纯 rfdetr==1.11.2)numpy 不动=评测车全绿的根因 | rfpk-rtrain-r1c/r1d/r1e |
| 19 | **rfdetr yolo 数据集布局 ≠ ultralytics 布局** | `model.train(dataset_file="yolo")` 找 `<root>/train/images`(legacy 规则,roboflow_map 回落),不是 `<root>/images/train` | 构建双名目录 train/valid+val,`train/images+labels`;data.yaml 写 `train: train/images` | rfpk-rtrain-r1e |
| 20 | **续跑脚本缺 import(NameError)** | `resume_pose.py` 用 shutil 未 import,排队 2h 上车 10s 即死 | 发车前本地 `py_compile`+干跑冒烟;失败浪费的是容量排队时间不是 GPU 时间 | nbaws-pose-s-r3 |
| 21 | **rfdetr yolo 数据集 containment 守卫拒 symlink** | split 目录解析后必须在数据集根内,`os.symlink` 指向 /opt/ml/input 即 ValueError("resolves outside the dataset root") | `shutil.copytree(..., dirs_exist_ok=True)` 真实拷贝(~400MB 可接受) | rfpk-rtrain-r1f |
| 22 | **A10G 22G OOM:batch8@576 微调** | `torch.OutOfMemoryError`(首 step 分配 672MiB 时仅剩 337MiB) | batch 8→4+grad_accum 2→4(有效 16 不变);ROUNDS 表加 batch/accum 键按轮覆盖 | rfpk-rtrain-r1g |

---

## 五、S3 数据底盘完整地图

```
s3://nba-hackathon-766815611718-team41/awsbatch/
├── media/                    # 源视频(8.53GB 交锋+28.8GB 解说+CCTV 主素材)
│   ├── commentary/           #   47 mp4 英文解说(28.8GB)
│   └── (交锋场 4 支)
├── frames/0201/              # 帧池(sample 10,420+annotated 298)
├── segs/                     # G1 感知切片
├── g1/merged/                # 0201 全场 tracks(229MB)+stats
├── g1v2-seg*/                # 球 v2 感知段(7 段)
├── g2-other/                 # 扩容场(湖人/掘金/ZCHHF/hLOR tracks)
├── model/                    # 全部权重
│   ├── best.pt               #   姿态(6MB)
│   ├── court_best.pt         #   澳门 court(6MB)
│   ├── ball_foot_v1/         #   球脚点(5.5MB)
│   ├── players_v25i_v1/      #   身份层(5.5MB)
│   ├── omni_lora_v5/         #   v5 adapter(39MB)
│   ├── omni_lora_v7_commentary/ # v7 adapter(40MB)
│   └── qwen25_omni_7b/       #   基座 21GB(68 文件)
├── datasets/
│   ├── court_v3/             #   4,593 文件(1.27GB)
│   ├── rf_det_pk/            #   YOLO+RF-DETR 双模型(213MB)
│   ├── rf_6sets/             #   RF 六集(866MB+315MB)
│   └── (训练集各种)
├── b1*/                      # Bedrock 标注产物
├── train_omni/               # omni 训练数据+脚本
├── repo_snapshot/            # 仓库快照(383MB)
├── runs/ep_houdal_0201/r0001/ # 第③步 RunBundle(五产物+release)
└── autodl_archive/           # AutoDL 归档(1.9GB 四卷)
```

---

## 六、训练流水线模板(换数据即跑)

### 6.1 omni 训练(全链件)

```
位置: tools/aws_train_omni/
文件: aws_train_entry.py(容器入口)/aws_train_v7.py(训练逻辑)
      /eval_v7_aws.py(评估)/submit_v7.py(发车)/monitor_v7.py(监控)
数据: S3 awsbatch/train_omni/data/(v4_anneal_train.jsonl + commentary_v1)
权重: S3 awsbatch/model/(基座 21GB 从 S3 容器内下载,330MB/s)
用法: python submit_v7.py --run-name <name>
```

### 6.2 YOLO 感知/检测训练

```
镜像: pytorch-training:2.1.0-gpu-py310-cu121
容器内: pip install ultralytics → S3 下载权重+数据 → train → val → output
参考: court_v3 训练(courtv3-train 系列)
超参: epochs=50 起,imgsz=960,patience=15
```

### 6.3 Bedrock 批量标注

```
实例: ml.m5.xlarge(CPU,不用 GPU)
模型: qwen.qwen3-vl-235b-a22b(视觉)/global.anthropic.claude-sonnet-4-6(文本)
调用: 容器内 boto3 client('bedrock-runtime') converse API
格式: 图片→base64 bytes→converse(image format='jpeg')
产物: JSONL(每行=key/labels)
```

---

## 七、在途与待办

| 项 | 状态 | 下一步 |
|---|---|---|
| pose-s/pose-n | 🟢 InProgress | 双路姿态训练(shot 类型/north 场地) |
| 球 v2 seg7 | 待发 | 最后一段,完成后合并 tracks_v2 |
| RF-DETR 训练 r2 | 🔴 环境坑待修 | transformers 版本锁定 |
| 中文语料扩量 | 待发 | B 站 16 场 audio16k→ASR→boot9 双语轮 |
| 第⑤步 AgentCore | 待派发 | 工具改读当前 run_id,弃 fixture |
| 彩排 ×2 | 10/8-10/9 | 完整+降级 |

---

## 八、交接清单(新同事必读)

### 8.1 必读文档(按优先级)

1. `docs/AWS_TEAM_RESOURCE_GUIDE.md` — AWS 权限/发车模板/Bedrock 白名单
2. `docs/AWS_GPU_JOBS_REPORT.md` — 前次作业详录
3. 本文档 — 全量训练手册
4. `agent/REPORT_BOARD.md` — 各线实时汇报板
5. `agent/DISPATCH.md` — 角色卡看板

### 8.2 关键文件路径

| 文件 | 用途 |
|---|---|
| `tools/aws_train_omni/` | omni 训练全链(换数据即跑) |
| `tools/t0_manifest.py` | T0 InputManifest 生成器 |
| `tools/push_omni_to_s3.py` | 4090→S3 权重直传 |
| `tools/aws_push_hermes.py` | 训练成果→Hermes/微信推送 |
| `tools/rf_det_pk/` | YOLO vs RF-DETR PK 包 |
| `artifacts/awsbatch/sm_all_jobs.json` | 70 作业完整 dump |

### 8.3 纪律

- 每完成一个节点立即 `git commit + push`(禁止攒批)
- `git add` 一律精确路径(禁 `-A`,会误捕 84k untracked)
- SSO 过期恢复三步:NO_PROXY 直连+清过期 cache+清残留静态段
- 发车必带 `SAGEMAKER_SUBMIT_DIRECTORY`
- Bedrock 标注用 m5(CPU),训练用 g5/g6(GPU)

---

*本手册基于 SageMaker API 70 作业全量数据自动生成,指标来自实际运行产物(非文档声称)。原始 dump: `artifacts/awsbatch/sm_all_jobs.json`*
