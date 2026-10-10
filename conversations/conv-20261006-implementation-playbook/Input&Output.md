# Input & Output

## 2026-10-06 · 输入

> 你是本轮主文 sole author，写完整中文技术实现路径与三人团队 2 小时颗粒度作战手册。用户明确：基于刚完成架构冲击冠军，完整技术实现路径、具体到2小时推进节点、各模块分工；实际3人团队。现在2026-10-06 Asia/Shanghai约22:45，不能从已过去的10/5开始。只写文档不实现不部署。唯一主文输出 C:/Users/Charles/.codex/worktrees/dac6/NBA AWS/docs/specs/2026-10-06-三人团队技术实现与两小时冲刺手册.md；自己的日志 conversations/conv-20261006-implementation-playbook/Input&Output.md。不要改Handoff/CONTEXT/ADR/其他文件或D目录，不删除，不读密钥，不运行业务/训练/云API，不commit/push。先完整读C mandatory docs/CHAMPION_ROADMAP.md、docs/champion_plan/NBA_AWS_10月5日至10月9日_冠军路线研发作战手册.md、docs/champion_plan/NBA_AWS_CV_Agent_本次对话完整逐字稿.md、docs/WORLDSTATE_INTEGRATION_GAPS_AND_GATES.md、CONTEXT.md、docs/adr/相关文件及Handoff最后2节。然后主基线 docs/specs/2026-10-06-P0复核与赛事服务架构升级方案.md（SHA15349403F7A2805CE72EC056BDC946FBB4C4DC9DF19B8179F0ADECA38C2564B7），配套P0复核与服务化现状核验、技术评分与AWS服务证据核验。D:/Desktop/NBA AWS较新只读源码，旧C outdated状态不能当新事实。其它支持Agent将写工时/依赖审查和fresh源码映射，root转交可读路径。
>
> 核心要求：三位人类A系统事实/API/集成owner，B感知/分析/校准/评测，C产品页面/renderer/narrator/证据体验；任务按时间动态换手可合理调整，AWS/Agent必须明确唯一owner且不可压爆A。可使用各自执行Agent但并行容量不能凭空=额外人类；一个人同一2h槽最多1项主任务+少量review，跨模块集成10-20min要计入。先排10/7、10/8各六个2h有效工作槽（建议08-10/10-12/13-15/15-17/18-20/20-22，标12h高强度假设），10/9全天功能冻结仅修P0/彩排/签到交通，不能10/9加新功能；当前晚间只写可选无关键依赖准备，不默认通宵。单列休息和弹性/交通，对10/9不明确交通窗口不得既算工时又算路途。10/10全天细到2h（官方活动优先），18-20细到105+15min，确保19:45之前有效code+CloudFront URL提交回执，不等20:00。10/11决赛13:30-15:30，上午通关交通未定只相对时段/条件计划，不假设可随意改10/10提交物。会议源 C:/Users/Charles/Desktop/BroadcastCode「深度赛场」赛事 · 赛前培训直播 会议纪要.md 与 D:/下载/BROADCAST-CODE-12.md。不能虚构官方子权重，35/55/4/6材料总桶，CloudFront/CDK/AWS Agent硬要求，us-east-1 no bootstrap Boundary。
>
> 技术主链：4逻辑部署单元 Viewer/ControlPlane/Worker/EvidenceAgent；WorldState builder sole canonical writer，perception Observations可准入，derived sidecar不可回写；StateRef vs ArtifactRef vs EntityRef vs occurrence；unknown、单位、cut/future负例、source PTS；ClaimGate在渲染/字幕/Agent同出口，最低降级也不能跳。OfficialContextRecord聚合可见、event overlay exact锚；AgentCore本地真实只读工具有效，Gateway条件可选；fixture不能冒充。S3 immutable release先objects+QA后单current指针CAS，DDB状态镜像；输入模型promptconfigupstream语义幂等。保留现有SFN若realworker验证，否则samecontractasync runner，FargateCPU/GPU可选SageMaker; page直接VLM解释不是truth。WindowRace经heldout误差才P1，具体关键变化三时刻叙事为P0; baselineinput/analyze/visualize/narrate+Agenttool必须真。放弃临赛10人LLM、3D、新Student、大训练/大RAG。不得新增脚手架后声称现有。
>
> 请产出：开头决策和完成标准；代码级模块清单已有/改造/新增路径（拟新增明确标记），职责/输入输出/关键实现步骤/单owner与验收人；依赖DAG/关键路径；冻结的最小接口JSON示例；三人每2h时间表含TaskID、依赖、具体提交物、pass证据/失败动作；任务卡可派给Agent，非空泛“完善优化”；不把整条CV或全stack一2h完成当确定承诺；72人时预算与集成/缓冲明确，若压缩要给8h/day或落后4h减项顺序但不再改团队数。先mock可开发但最终验收必须realrun，以source_run版本保留。独立QA、tinygold训练泄漏，正负例矩阵与至少两种未见片段；阈值区分硬合同和建议实测目标，不发明概率/精度；2次彩排不估p95。比赛现场humanintheloop预算可并行但不可把GT/修正冒充自动能力；核心准入限制不能砍。105+15流程source/packet/运行trace/code+URL双提交，失败只是Inspector不可宣称完成analyze。可复述的3min/5min演示和答辩问题、证据包、未知/风险/停止条件。
>
> 验收主文内容具体可执行、三人无超额分配、2h槽前后依赖可行、10/9不feature、source links本地可解析，fencesUnicode验证、gitdiffcheck。不要将本轮提议写成已通过Gate或执行许可。不要修改其他作者文件，不写主root日志。每完成实质阶段向root报告。

## 2026-10-06 · 工具动作摘要

- 已确认强制阅读文档、ADR 与目标输出路径存在；尚未执行实现、部署、训练、云 API 或密钥读取。

## 2026-10-06 · 助手输出

（任务完成后补录。）
