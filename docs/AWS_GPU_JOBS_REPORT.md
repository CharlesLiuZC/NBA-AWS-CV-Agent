# AWS GPU 作业详录与未来作业计划

> 生成:2026-10-07 02:5x,主 Agent(数据源=SageMaker API 全量描述,25 作业)
> 账号:766815611718(us-east-1)| 执行角色:NBAHackathonWorkloadRole | 费用闸:$100(累计自估 ~$15-20)

## 一、资源形态

| 实例 | 硬件 | 单价 | 我们用它做什么 |
|---|---|---|---|
| **ml.g5.xlarge** | A10G 24GB | ~$1.4/h | 视频感知主力(YOLO pose+track,吞吐 4.6-5.5× 实时) |
| **ml.g6.xlarge** | L4 24GB | ~$1.2/h | 双路并行的第二路(与 g5 各占配额 1) |
| **ml.m5.xlarge**(CPU) | 4vCPU | ~$0.23/h | Bedrock 视觉标注编排(Qwen3-VL/Sonnet 逐帧 Converse)+诊断 |
| Bedrock 模型(非 GPU) | Claude Sonnet 4.6 + Qwen3-VL-235B 白名单 | 按 token | 解说终审/视觉标注/复核(配额 10k req/min) |

并发上限实测:g5 训练 1 路+g6 训练 1 路(双路满转);ECR 镜像仓 2 个;无 EC2 GPU(边界拒绝)。

## 二、已完成作业详录(25 个,按时间正序)

### 阶段① 双通道探针(4 发,方法论奠基)
| 作业 | 实例 | 结果 | 教训/结论 |
|---|---|---|---|
| nbaws-probe-g5-131436 | g5.xlarge | ❌ 8min | 镜像 tag 404(py311 不存在)→ 锁定 py310 tag |
| nbaws-probe-g5b-132045 | g5.xlarge | ❌ | 裸 API 缺 SAGEMAKER_SUBMIT_DIRECTORY → 绝对路径入口模板 |
| nbaws-probe-g5c-133144 | g5.xlarge | ✅ 13min | 身份=WorkloadRole+GPU=A10G 实证;脚本参数 bug 暴露 |
| nbaws-probe-g5d-134429 | g5.xlarge | ✅ **四项全绿** | Claude/Qwen3-VL Converse 双 OK——Bedrock token 通道开通实证 |

### 阶段② G1 全场感知(0201 交锋 CCTV 全场,9 作业)
| 作业 | 实例 | 用时 | 结果 |
|---|---|---|---|
| nbaws-g1-smoke | g5.xlarge | 5.7min | 600s 冒烟,**吞吐 4.57× 实时**→放行主力 |
| nbaws-g1-seg0~seg7(8 个) | g5/g6 交替双路 | 各 4.4-5.3min | **97,869 帧/482,376 tracks/覆盖 99.99%**;合并 tracks_all.jsonl 229MB + stats |

### 阶段③ 感知扩容(第二场比赛)
| 作业 | 实例 | 结果 |
|---|---|---|
| nbaws-hou-lal-g1-s0~s3(4 个) | g5/g6 双路 | ✅ 全清;合并 tracks_all.jsonl 88MB(火箭 vs 湖人 G1) |

### 阶段④ Bedrock 标注批(CPU 作业+模型 token)
| 作业 | 实例 | 结果 |
|---|---|---|
| nbaws-b1-labels | m5.xlarge | ⏹ 主动停(首版参数错,转诊断) |
| nbaws-b1-diag / diag2×2 | m5.xlarge | ✅ 四探针破案:jpeg 枚举/bytes 构造/model-id 三参数 |
| nbaws-b1b-154539 | m5.xlarge | ⚠️ 状态 Failed 但**产物完整**:11,789 行标注(1,349+10,420+20)全落 S3;根因=收尾 print 未定义变量(cosmetic) |

### 阶段⑤ 在跑(2 个)
| 作业 | 实例 | 内容 |
|---|---|---|
| nbaws-hou-dal-hlor-s0/s1 | g5+g6 双路 | 🟢 **交锋浓缩场(hLOR44j)感知中** |

## 三、资源消耗结算

| 项 | 量 | 费用估 |
|---|---|---|
| g5.xlarge | ~1.2 GPU·h | ~$1.7 |
| g6.xlarge | ~0.8 GPU·h | ~$1.0 |
| m5.xlarge | ~10h(含长跑标注) | ~$2.3 |
| Bedrock token | 万帧级 | <$1 |
| **累计** | | **≈$5-6(Cost Explorer 已通,出账滞后)** |

## 四、未来作业计划(队列,按序)

| 序 | 作业 | 实例 | 估时/费 | 触发条件 |
|---|---|---|---|---|
| 1 | hou-dal-hlor-s2+(浓缩场余段) | g5+g6 双路 | ~30min/$1.5 | s0/s1 完成自动接续(在途) |
| 2 | **ZCHHFjj 交锋全场感知**(4.69GB,10-12 段) | g5+g6 双路队列 | ~2h/$3 | hLOR 场清后(**最高优先**,专注交锋场令) |
| 3 | 交锋两场合并 tracks_all+统计 | CPU/本地 | 分钟级 | 段全清 |
| 4 | 澳门帧 court_v2 拟合(若泛化<80%) | g5.xlarge | 30-60min/$1.5 | 澳门子 Agent 泛化测试报告(在途) |
| 5 | 混剪场批量抽帧(b1c 模式复制) | m5.xlarge | $0.3/场 | 扩容队列(勇士 G7/雷霆复盘等) |
| 6 | 全场 WorldState v2(events 全量后重挂) | 本地 CPU | — | event_detector 全量接入 |
| 7 | 比赛日实时端点(仅决赛考虑) | g5.xlarge endpoint | 按时 | 手动拉起,用完即关 |
| 8 | SageMaker 端点校验(可选) | — | — | 有余力再验 GPU 推理端点路径 |

**预算纪律**:累计超 **$80** 停发新车来板请示;$100 硬闸。每 $20 节点报账。

## 五、运行手册入口

- 发车模板/坑位(镜像 tag/SUBMIT_DIRECTORY/S3Prefix/容器内 boto3):`docs/AWS_TEAM_RESOURCE_GUIDE.md` §5
- 权限三层机制与 Bedrock 白名单:同文档 §2/§4
- 配额实测:g5/g6 训练各 1 路并发;详见 `docs/AWS_RESOURCE_PLAN.md` §3.5
- 作业明细原始 dump:`artifacts/awsbatch/sm_jobs_dump.json`
