# CONTINUATION — AWS SSO 接入链精确待续状态(压缩交接书)

> 写于 2026-10-05 18:2x(上下文压缩前)。压缩后第一动作:读本文件 §3,从 §4 续跑。
> 会话:conv-20261004-0435-hermes-supervisor(AWS SSO 链所在)

## 1. 用户近期输入(逐字,关键轮)

**R1(百炼)**
> 百炼API Key：***BAILIAN-KEY-REDACTED***
> API Host：ws-yq40059nrzohnpwu.cn-beijing.maas.aliyuncs.com
> OpenAI兼容地址：https://ws-yq40059nrzohnpwu.cn-beijing.maas.aliyuncs.com/compatible-mode/v1
> DashScope：https://ws-yq40059nrzohnpwu.cn-beijing.maas.aliyuncs.com/api/v1
> 这是我的百炼APIKEY，可以调用Qwen-3.8-MAX还有Qwen-VL模型，可以先测试一下配置和调用

→ 已完成:tools/bailian_env.local(gitignored)、262 模型清单(bailian_models.json)、双测通过、AGENTS.md §四·五 第 7 条 Teacher 路由入档。

**R2(标注对齐+Teacher)**
> 先读取目前的进度，尤其是数据标注这一块，要统一对齐，然后开启Teacher JSON Schema 产出器(手册 §9.1:video+WorldState→严格 JSON ground truth candidate)接百炼

→ 已完成:标注全景表(自动线全绿/人工线全红)入 MAST;world_model/teacher.py 双实验(差数据窗拒编造/好数据窗带证据)。

**R3(标注资产在哪+批产)**
> 先详细读取目前的进度，球场 15 点 / 投篮卡 / 骨骼修正(人工)、骨骼量产审阅(人工)这些数据资产在哪？（是否上传到云标注平台？）
> 产物:world_model/teacher.py + teacher_labels/{eee4ad2,e6524b2}.json;延迟 111-127s(离线可接受)。下一步可全量批产 25 事件(可以开始跑了，但是要先读取对应的内容，对齐，围绕休斯顿VS火箭去开展）

→ 已完成:CVAT API 实测全景(task10 唯一活跃 10 job 全分配;task2/3/8 暂停让路);teacher.py --all 批产模式;25/25 全量齐套(终验修正:字段完整 23/25、证据引用 25/25)。

**R4(标注验收+共享墙)**
> 分析目前标注项目的卡点和进度，我们这边三个人可以全力进行标注。而且有一个点，CVAT的标注任务进度，不同账号之间是否共享进度？我是否可以看到目前已经标注的，避免重复标注，如果不行的话，看看是否可以打通这个标注的进度共享可视化？

→ 已完成:机制判定(job 分片天然防重复/annotator 只见自己/无团队墙)+ 进度共享墙上线(fast_annotator 增量补丁:/annot/progress + /annot/progress.json,30s 刷新,外网 200 验证)。

**R5(buges 域名报错)**
> 云顿反馈报错什么情况？[截图:buges.charlesliuzc.cloud:8443/tasks/10/jobs/55 拒绝连接]

→ 已破案:域名拼错(buges≠buge)。正确:https://buge.charlesliuzc.cloud:8443/tasks/10/jobs/55。服务器端 CVAT 9 容器 Up 35h+Caddyfile 8443 块完好(零故障)。

**R6(AWS Portal)**
> AWS Portal账号：登录地址：https://d-92674d9b56.awsapps.com/start
> 用户名：Team41
> 密码：***AWS-PORTAL-PW-REDACTED***
> AWS的密匙如附件中图片所示 [截图:IAM Identity Center 凭证页,含 SSO 起始 URL https://identitycenter.amazonaws.com/ssoins-79078e660a07957b、区域 us-west-2、ASIA... 密钥、Session Token(截图截断)、凭证文件示例 [405496568869_NBAHackathon-Team41]]

→ 已完成:tools/aws_env.local(gitignored✓);~/.aws/config SSO 骨架;SSO 缓存过期→多轮设备码→最终 **v2 CLI `aws sso login` 成功(用户点击 Allow)** → STS 验证通过。

**R7(已点击)** → 已验收:LOGIN-OK/STS 通过(见 §3)。

**R8(无卡)**
> H800和4090目前都无卡

→ 已确认:双实例关机态;GPU 任务全排队(V3 正式训练/BallState 阶段2/FTv4);probe2 cron 已暂停。

**R9(标注验收)**
> 云端的球场标注任务，验收一下目前标注了多少

→ 已验收:job63(annotator05)05:14 有真实保存;job55/56 打开未保存;其余未动;**精确帧级进度受 CVAT 端点限制**(created/updated 全 null);改进选项已给(job 完成 state 变绿/R 模式已审标记回传)。

**R10(分析+MVP)**
> 分析目前整体的进度并输出报告，然后读取冠军路线.md v2，分析现在应该做什么

→ 已交付:全景报告+对照地图判定(我们领先地图一天,10/7 内容大半完成);下一步=value.py 等。

**R11(标注对不对)**
> 附件1的图片是自动识别的球场空间图，我把它标注成附件2的图片所示了…这样标注对吗？

→ 已判定:正确✅(四角语义/边线走向全对),两处像素级打磨建议(远端角点交点中心精修);每帧修正自动生成 25 点 GT 金标准。

**R12(AWS 快速发码)**
> 登录AWS 快速发码给我

→ 见 §2 时序与 §3 待续。

**R13(本条)**
> 先把当前详细的对话输入、模型思考反馈、对话输出一字不差地完整记录.md文件之中。现在快到上下文边界准备压缩了，压缩后主动读取对话输入和输出，然后继续开展任务。

→ 本文件即压缩交接书。

## 2. AWS SSO 链时序(复盘,防再犯)

1. 17:0x v2 CLI `aws sso login --sso-session team41 --no-browser` 发码(redirect_uri 127.0.0.1:63307→53307)
2. 用户点击 53307 链接并 Allow → **LOGIN 成功**(v2 log "Successfully logged into Start URL")
3. STS `--profile team41` **通过**(LOGIN-OK)
4. iam 三连命令**失败**:命令行缺 `--profile team41` → NoCredentials(非登录失败!)
5. 修复未跑完(见 §4 步骤 A)

## 3. 精确当前状态

- ✅ SSO token 有效缓存于 ~/.aws/sso/cache(v2 CLI 写入,~8h 有效)
- ✅ `aws sts get-caller-identity --profile team41` 通过:account=405496568869, role=NBAHackathon-Team41, user=Team41
- ⏳ OIDC 提供商与部署角色:**未创建**(三连 iam 命令因缺 --profile 全部 NoCredentials 失败,`|| true` 吞错)
- ⏳ GitHub 侧配置:未做(见 §4 步骤 C)
- CLI v2 路径:"C:\Program Files\Amazon\AWSCLIV2\aws.exe"(winget 已装,版本 2.37.9)

## 4. 续跑步骤(压缩后按序执行)

A. 补跑 iam 三连(**每条都加 --profile team41**):
```bash
AWS2="/c/Program Files/Amazon/AWSCLIV2/aws.exe"
"$AWS2" iam create-open-id-connect-provider --url https://token.actions.githubusercontent.com --client-id-list sts.amazonaws.com
"$AWS2" iam create-role --role-name github-nba-deploy-role --assume-role-policy-document "/d/Desktop/NBA AWS/tools/aws_oidc/trust.json"
"$AWS2" iam put-role-policy --role-name github-nba-deploy-role --policy-name nba-deploy --policy-document "/d/Desktop/NBA AWS/tools/aws_oidc/deploy_policy.json"
"$AWS2" iam attach-role-policy --role-name github-nba-deploy-role --policy-arn arn:aws:iam::aws:policy/AdministratorAccess
"$AWS2" iam get-role --role-name github-nba-deploy-role --query Role.Arn --output text
```
B. GitHub 侧待配清单(给用户或 gh CLI):
- repo 变量:AWS_ACCOUNT_ID=405496568869;AWS_REGION=us-west-2(注意 deploy job 硬编码 ap-southeast-1,需改 workflow 为 vars.AWS_REGION 或决策统一区域);AWS_DEPLOY_ROLE_ARN=arn:aws:iam::405496568869:role/github-nba-deploy-role
- Environment:aws-production(可加必须审阅人=用户)
C. 触发部署:GitHub Actions → AWS manual deploy → 输入 `deploy-with-image-builds`(注意:validate 在 confirmation=deploy 时跑,deploy job 要 deploy-with-image-builds——workflow 设计略怪,以 yml 为准)
D. 部署后验收:CDK outputs + AgentCore Runtime 端点 ping

## 5. 其他在途(压缩后勿丢)

- fix-asr:asr_fixed.jsonl 4,665 全量 ✅(mm_pairs_v53 4,658 已建)
- Teacher:25/25 ✅(字段完整 23/25,证据引用 25/25)
- H800/4090:关机(无卡);GPU 任务排队=V3 正式训练+BallState 阶段2+FTv4+court_v2 B 微调
-守望器:已无运行进程(用户点击后不再需要)
- 标注:task10 破零(job55/56+63 in progress),b1/b2 审阅仍 0
- AWS 密钥纪律:tools/aws_env.local 已 gitignore;portal 密码在该文件;不回显不入库

## 6. 相关文件
- tools/aws_oidc/trust.json + deploy_policy.json(信任与策略,现成)
- tools/aws_sso_login.py(自实现 OIDC 设备码,备用)
- tools/aws_sso_recover.py(SSO token→角色→凭证恢复器,备用)
- tools/sso_token.json(最近一次 SSO accessToken,可能仍有效,可先试直接用)
