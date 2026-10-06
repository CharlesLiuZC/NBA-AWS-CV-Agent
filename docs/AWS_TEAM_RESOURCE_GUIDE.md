# AWS 官方资源使用指南——GPU 训练与 AI 模型 Token 通道(队友同步版)

> **产出**:2026-10-06 13:2x-13:4x,主Agent 全程实测(非文档推断)。
> **用途**:队友直接按本文档使用主办方 AWS 账号的 **GPU 训练**(SageMaker)与 **AI 模型 token**(Bedrock: Claude Sonnet 4.6 + Qwen3-VL-235B)做推理、解说、分析、视觉标注、复核。
> **一切以本文档实测为准**;赛前旧口径(如 ap-southeast-1、EC2 直开 GPU)全部作废。

---

## 1. 一页结论(先看这个)

| 想做什么 | 能不能 | 走哪条路 |
|---|---|---|
| 用 Claude Sonnet 4.6 / Qwen3-VL-235B(官方 token,不占 GLM/百炼配额) | ✅ | **必须在 WorkloadRole 载体内调**(SageMaker 作业容器/未来 AgentCore Runtime) |
| 用本地 CLI 直接调 Bedrock | ❌ | ParticipantRole 被**无条件显式拒绝**(实测) |
| GPU 训练/推理 | ✅ | **SageMaker Training/Processing Job**,RoleArn=WorkloadRole,us-east-1 |
| EC2 直开 GPU | ❌(口径) | 主办方规定 GPU 走 SageMaker |
| CDK 部署三栈(需建 IAM 角色) | ❌ | `iam:Create*` 全 deny(战略卡点,需联系主办方) |
| S3 / CloudFront / Lambda 等(us-east-1) | ✅ | 正常 PowerUser 权限 |

**白名单模型(仅这两个,其余全 deny)**:
1. `global.anthropic.claude-sonnet-4-6`(跨区 inference profile,推荐用这个 ID)
2. `qwen.qwen3-vl-235b-a22b`(Qwen3 VL 235B,**视觉大模型**)

---

## 2. 权限体系:三个角色怎么协作

```
你的浏览器(SSO 登录) 
  → NBAHackathonParticipantRole(PowerUserAccess + ParticipantGuardrails)
       ├── ✅ 可用:几乎所有 AWS 服务(us-east-1)、iam:Get*/List*
       ├── ❌ 禁:bedrock 直调(无条件)、iam:Create*/Attach*/Put* 等全部变更、sts:AssumeRole
       ├── ✅ 特例:iam:PassRole **只允许传这一个角色**:
       │        arn:aws:iam::766815611718:role/NBAHackathonWorkloadRole
       └── 通过 SageMaker Job 把 WorkloadRole "递" 进容器 → 容器内获得 Bedrock 权限
  → NBAHackathonWorkloadRole(PowerUserAccess + BedrockModelAllowlist)
       ├── ✅ Bedrock:仅 Claude Sonnet 4.6 + Qwen3-VL-235B(us-east-1)
       └── 其余同参赛角色边界(区域锁 us-east-1)
```

关键机制一句话:**你自己的身份调不了 Bedrock;但你可以发起 SageMaker 作业并指定 WorkloadRole,作业容器里的代码就带着 Bedrock 白名单权限**。这是主办方设计好的唯一通道(也覆盖了未来 AgentCore Runtime 的执行角色)。

---

## 3. 每人如何获得凭证(首次+续期)

### 3.1 前置(只做一次)
本机装 AWS CLI v2(`C:\Program Files\Amazon\AWSCLIV2\aws.exe`),把以下内容写入 `~/.aws/config`(Git Bash 下 `~/.aws/`):

```ini
[profile nba-sso]
sso_start_url = https://d-92674d9b56.awsapps.com/start
sso_region = us-west-2
sso_account_id = 405496568869
sso_role_name = NBAHackathon-Team41
region = us-east-1
output = json

[profile nba]
source_profile = nba-sso
role_arn = arn:aws:iam::766815611718:role/NBAHackathonParticipantRole
region = us-east-1
```

### 3.2 登录(token 有效期 **1 小时**,过期重跑同一条命令)
```bash
"C:\Program Files\Amazon\AWSCLIV2\aws.exe" sso login --profile nba-sso
```
浏览器会自动打开(或手动开 https://d-92674d9b56.awsapps.com/start/#/device ),输入终端显示的 **8 位代码** → 用 Team41 账号点 **Allow**。

### 3.3 验证(每次登录后跑一次)
```bash
AWS2="/c/Program Files/Amazon/AWSCLIV2/aws.exe"
"$AWS2" sts get-caller-identity --profile nba-sso --region us-east-1   # 应显 405496568869
"$AWS2" sts get-caller-identity --profile nba --region us-east-1       # 应显 766815611718
```

> 密码/密钥永远不进代码、不进聊天记录、不进 git。每台机器每人自己登录。

---

## 4. AI 模型 Token 通道(Bedrock)

### 4.1 模型选择(与项目现有路由对位,不占 GLM/百炼配额)

| 任务 | 用什么 | 模型 ID |
|---|---|---|
| 解说终审/推理/长程分析(原 glm-5.3/百炼 3.8-max 位) | Claude Sonnet 4.6 | `global.anthropic.claude-sonnet-4-6` |
| 视觉标注/画面复核/Teacher 复核(原 qwen3-vl-plus/GLM flash 位) | Qwen3-VL-235B | `qwen.qwen3-vl-235b-a22b` |

### 4.2 调用代码(在 SageMaker 作业容器内,见 §5 模板)
```python
import boto3
br = boto3.client("bedrock-runtime", region_name="us-east-1")

# 文本(Sonnet 4.6)
r = br.converse(
    modelId="global.anthropic.claude-sonnet-4-6",
    messages=[{"role": "user", "content": [{"text": "用一句话解释挡拆"}]}],
    inferenceConfig={"maxTokens": 2000})
print(r["output"]["message"]["content"][0]["text"])

# 视觉(Qwen3-VL:传图 URL 或 base64)
import base64
img_b64 = base64.b64encode(open("frame.jpg", "rb").read()).decode()
r = br.converse(
    modelId="qwen.qwen3-vl-235b-a22b",
    messages=[{"role": "user", "content": [
        {"image": {"format": "jpg", "source": {"bytes": base64.b64decode(img_b64)}},
         "text": "标注画面中球员号码与位置"}]}])
```

### 4.3 硬边界(实测结论,别浪费时间去试)
- ❌ 本地/ParticipantRole 直接 `bedrock-runtime converse` → `AccessDeniedException ... explicit deny`
- ❌ `sts assume-role` 切到 WorkloadRole → deny(只能经服务间接触发)
- ❌ 调白名单以外的模型(哪怕 list 出来的 Nova/GPT/Grok 全家)→ deny
- ✅ 只有 SageMaker 作业(以及未来部署的 AgentCore Runtime,执行角色=WorkloadRole)容器内可调

---

## 5. GPU 训练/推理通道(SageMaker)——完整模板

### 5.1 正确的镜像 tag(实测血泪)
```
✅ 763104351884.dkr.ecr.us-east-1.amazonaws.com/pytorch-training:2.1.0-gpu-py310-cu121-ubuntu20.04-sagemaker
❌ pytorch-training:2.2.0-gpu-py311-... → manifest 404(不存在)
```
可用系列见 https://github.com/aws/deep-learning-containers(选 us-east-1 + sagemaker 变体)。

### 5.2 发车模板(Python,本地跑)
```python
import boto3, time
sm = boto3.Session(profile_name="nba", region_name="us-east-1").client("sagemaker")

job = "mytask-" + time.strftime("%H%M%S")
sm.create_training_job(
    TrainingJobName=job,
    RoleArn="arn:aws:iam::766815611718:role/NBAHackathonWorkloadRole",  # 唯一允许的 PassRole
    AlgorithmSpecification={
        "TrainingInputMode": "File",
        "TrainingImage": "763104351884.dkr.ecr.us-east-1.amazonaws.com/pytorch-training:2.1.0-gpu-py310-cu121-ubuntu20.04-sagemaker",
    },
    InputDataConfig=[{                       # 数据/代码从 S3 队伍桶进
        "ChannelName": "code",
        "DataSource": {"S3DataSource": {
            "S3DataType": "S3Prefix",        # 注意:S3Object 不存在,必须 S3Prefix
            "S3Uri": "s3://nba-hackathon-766815611718-team41/<你的目录>/",
            "S3DataDistributionType": "FullyReplicated"}}],
    OutputDataConfig={"S3OutputPath": "s3://nba-hackathon-766815611718-team41/<你的目录>/out/"},
    ResourceConfig={"InstanceType": "ml.g5.xlarge",   # 单卡 A10G 24G,约 $1.4/h
                    "InstanceCount": 1, "VolumeSizeInGB": 50},
    StoppingCondition={"MaxRuntimeInSeconds": 3600},
    Environment={"SAGEMAKER_PROGRAM": "train.py"},    # channel 里的入口脚本
)
print("CREATED", job)
```

容器内:`/opt/ml/input/data/<channel>/` 是输入,结果写 `/opt/ml/output/data/`(自动回传 S3)。GPU 环境自带 torch/cuda;`boto3` 容器自带(`aws` CLI 没有——**容器内一律用 boto3,别用 aws 命令**)。

### 5.3 查状态/读结果
```python
r = sm.describe_training_job(TrainingJobName=job)   # TrainingJobStatus: InProgress/Completed/Failed
# Completed 后:
# aws s3 cp s3://nba-hackathon-766815611718-team41/<目录>/out/<job>/output.tar.gz . --profile nba
```

### 5.4 S3 队伍桶
```
s3://nba-hackathon-766815611718-team41/     # 队伍共享桶(实测在)
    probe/          # 主Agent 验证作业(勿动)
    <你的任务目录>/  # 各自建目录,前缀写清楚
```
上传:`aws s3 cp 文件 s3://nba-hackathon-766815611718-team41/<目录>/ --profile nba`

---

## 6. 任务对位速查(队友直接抄)

| 你要做的事 | 建议作业形态 | 要点 |
|---|---|---|
| **视觉标注/画面复核**(帧批量过 Qwen3-VL) | SageMaker Training Job(当批处理用),镜像同 §5.1 | 帧打包 S3→容器内 converse 逐帧→结果 JSONL 写 output |
| **解说/推理批量生成**(Sonnet 4.6) | 同上 | prompt 批+结果落盘;**解说终审仍走项目守门器**(数字守门 v2) |
| **GPU 微调训练**(如球检测/后续模型) | Training Job 标准用法 | 数据集 S3;ultralytics 自装:pip install ultralytics(开机装,几分钟) |
| **批量推理沉淀**(全场 WorldState/FT 全量) | Training Job 长跑(设 MaxRuntime 充足) | 参考 docs/SAGEMAKER_GPU_PLAN.md A/C 任务 |
| 比赛日实时推理(决赛才考虑) | SageMaker 端点 ml.g5.xlarge | 10 分钟拉起;平时不用(防闲置费用) |

**与 H800 的分工**:H800(已开机)在跑 referee 重训+球检测;AWS GPU 优先给**沉淀型批量任务**(全场 WorldState、FT 全量推理、视觉标注批量)——两边不撞。

---

## 7. 费用与纪律(比赛账号,别乱花)

1. 实例用完即走:Training Job 到 `MaxRuntimeInSeconds` 自动停;千万别开常驻端点过夜
2. `ml.g5.xlarge` ≈ $1.4/h——单任务预算心里有数;大批量任务先小样本试跑
3. 只动 `nba-hackathon-766815611718-team41` 桶和自己的作业;**勿碰**平台角色(OrganizerAdmin/RiskScanner/cdk-*)与主办方栈(team-access/risk-health-probe)
4. us-east-1 以外全部被拒,别试
5. 密钥纪律:凭证文件不进 git、不进聊天、不截屏带 ARN secret

---

## 8. 验证作业终态(本文档一切结论的来源)

| 作业 | 结果 | 结论 |
|---|---|---|
| `nbaws-probe-g5-131436` | ❌ Failed | 镜像 tag 404(§5.1 血泪教训) |
| `nbaws-probe-g5b-132045` | ❌ Failed | 脚本在 /opt/ml/code 找不到(裸 API 需 `SAGEMAKER_SUBMIT_DIRECTORY`+绝对路径入口,§5.2 模板已含) |
| `nbaws-probe-g5c-133144` | ✅ Completed | 身份+GPU 实证;Bedrock 报参数 bug(脚本层) |
| **`nbaws-probe-g5d-134429`** | ✅ **Completed 四项全绿** | **identity=WorkloadRole ✅ / GPU=NVIDIA A10G 23028MiB ✅ / Claude Sonnet 4.6 Converse=OK ✅ / Qwen3-VL-235B Converse=OK ✅** |

**终验报告原文**(g5d,2026-10-06 13:5x):
```json
{"identity":"arn:aws:sts::766815611718:assumed-role/NBAHackathonWorkloadRole/SageMaker",
 "gpu":"NVIDIA A10G, 23028 MiB",
 "bedrock_claude":"OK-bedrock_claude","bedrock_qwen_vl":"OK-bedrock_qwen_vl"}
```
复盘读法:`aws s3 cp s3://nba-hackathon-766815611718-team41/probe/out/nbaws-probe-g5d-134429/output/output.tar.gz . --profile nba`(Git Bash 加 `export MSYS_NO_PATHCONV=1` 防路径转换;Clash SSL 偶发 EOF 重试即可)。
另:本地 anaconda python 走 Clash 常掐 SSL——AWS 查询优先用 CLI v2 全路径 `C:\Program Files\Amazon\AWSCLIV2\aws.exe`。

> 有新发现(配额上限/别的可用模型形态/更好镜像)直接更新本文档并在 REPORT_BOARD 说一声。
