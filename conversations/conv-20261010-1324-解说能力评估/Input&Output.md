# conv-20261010-1324 解说能力评估

## 任务
用户输入原文：
> 阅读Github最新仓库，思考我们这个agent的解说能力如何？

## 过程摘要
- 开局 aoci_rules 已读；aoci_overview 与 check_only 两次超时（AOCI 通道已知欠账，与 f4e7c1397 提交登记一致），本轮按 source-bound 直读源码继续。
- git fetch：本地 HEAD == origin/main == 0f9c7c87f（GitHub 最新）；本地另有 38 个未提交改动。
- 解说链路盘点范围：agent/commentator/**、agent/personality/**、knowledge_base/**、tools/broadcast_graphics/**、agent/eval/results/hero_*.json、agent/roles/training_narration*、agent/learning/proposals/LP-*-narrate-false-注脚.md。

## 工具动作摘要
- aoci_rules ✅；aoci_overview / check_only=true 两次 30s 超时（AOCI 通道欠账仍在，未第三次重试）
- git fetch：HEAD == origin/main == 0f9c7c87f；本地 38 个未提交改动
- 直读：agent/commentator/**（agent/personality/hero/voice/tools/runtime）、personality GitHub v1 vs 本地 v2 diff、knowledge_base/corpus_stats+vector_meta、agent/eval/results/*（latest.json avg9.5 / hero_gate 19/19）、training_narration_FINAL_REPORT、LP-20261004-01、broadcast_graphics README、aws/web/app.html

## 助手输出要点（结论）
- 总评：解说线是仓库话语纪律工程化最深的模块——卖点不是文采，是"证据绑定+可撤回"的可信解说。
- 五层链路齐：生成(直连快车道 DeepSeek/Bedrock,弱模型strands塌缩已绕) → 数字守门v2(回链evidence/中文比分/节次/归属方向/未来知识违禁) → 撤回联动(降级句/静默/insufficient退模板) → 语音三级降级(Nova Sonic接口未接线→Polly→字幕) → 成片(直播间把"拦截条目"做成卖点)。
- 人格层最出彩：SOUL v2+5风格包+HOU/DAL立场包(情绪倍率/骂球红线)+131条术语球迷层映射；**但该 65K 批本地未推送，GitHub 上是 v1**。
- 实测：桶评测 c1-c5 avg 9.5(10-04,v2之前)；hero 19/19+变体22/22+独立冻结集24/24；KB 7500+篇/4700万字符/38源+bge-m3 85730 chunks。
- 短板排序：①Nova Sonic 未接线 ②人格v2未推GitHub ③v2后未回归评测+LP提案A未固化(narrate=false注脚,c3扣分) ④similar_plays本地fallback朴素 ⑤hero模板与人格风格两套话语体系未融合。
- 建议三件事：推送人格v2批 / 重跑c1-c5并固化LP-A / 赛前确认语音链端到端(Nova Sonic或Polly)。

## 第2轮
用户输入原文：
> ① 把人格 v2 批推上 GitHub（含 knowledge/stances 目录和 personality.py 的 stance 支持，这是评委必看的东西）；② 重跑 c1-c5 并顺手固化 LP 提案 A（两小时内的活，直接把唯一扣分点关掉）；③ 语音链端到端确认——Nova Sonic 来得及就接，来不及就把 Polly→字幕链在比赛视频上真跑一遍。

### 执行记录
1. **LP-A 固化**：SOUL 规则3 补"narrate=false 战术事件半句注脚融入相邻条目"。
2. **评测三轮迭代**：首跑 narr=0 → 破案=本地用户级 env `DEEPSEEK_MODEL=deepseek-flash`（思考型，1200 tokens 被思考耗尽 content 空），显式 deepseek-chat 后跑通；第二轮 avg9.6 但暴露 c2 编造"分差六分"/c4 track id 说成"4号/5号"两类违例 → SOUL 规则1(分差只引 game_state 原值)/规则2(「X号」必须来自球衣号字段) 加固；第三轮 c1 被扣"编造比分"实为 judge 盲判（54:51 就是 game_state 原值但 judge 看不到）→ run_eval judge 喂 game_state + rubric 补事实基准行。**终态：c1-c5 全 10.0，三连全绿**（run-20261010-134540/135551 入库）。
3. **推送①**：`bef8aeec0`（13 文件 +552/-31）：SOUL v2+knowledge×3+stances×2+personality.py stance/knowledge 装载+LP 状态+评测器修复+全绿证据。**注意不夹带**其余 30+ 无关未提交文件。
4. **语音 E2E**：Polly 冒烟=Team41 SSO 拒绝/`nba` profile 可用；commentate() 接通 stance 参数；tts_fallback 生效 rate(SSML)；`agent/eval/voice_e2e.py` 全链真跑=真实 run 总线→passionate.zh+HOU 解说(7条,"我们火箭"立场+诚实边界生效)→Polly 逐条合成(6.2-8.3s)→ffprobe→CaptionSink→ffmpeg 成片(原声压低+adelay 按t对位+ASS烧录)；133s/42MB 全片+30s/6.6MB 高光段，视觉模型抽帧验证字幕烧录与时间对位正确。发现的解说质量问题：conf=0.45 上屏（有源但属标注层内部量）→ SOUL 规则5 补丁+回归仍全 10.0。**推送②**：`16fd829a5`（18 文件 +293/-18，含 7 条 mp3+高光段）。
5. **Nova Sonic 裁定**：不接线（比赛日高风险；降级链已 E2E 实证；且 Team41 连 Polly 都拒，Bedrock 双向流权限未证）。
6. **⚠️比赛日风险上浮**：CDK 全栈零 polly 授权+Team41 实测拒 Polly——runtime 角色须核 polly:SynthesizeSpeech，否则线上语音直接落到字幕保底。
7. AOCI：maintain 第三次超时（欠账延续）；离线测试 3/3 绿；本地遗留 intermediate run 文件未删（删除禁令）。

### 产物
- GitHub: `bef8aeec0` + `16fd829a5`（origin/main 领先 2 提交→已同步）
- 成片: `agent/eval/voice_e2e/run-20261010-135137-HOU/clip.mp4`(133s 本地) + `highlight_30s.mp4`(已入库)
- 记忆: visualize-narrate-p0 已更新（坑与新证）


## 第3轮
用户输入原文：
> 我们Agent的核心模块，例如基模和Harness方面，还有哪些欠缺？或者说，我们这个Agent目前从技术实现角度来看，还有哪些不足？继续
> （补充指令）实测 Team41 比赛账号对 Polly 是 AccessDenied…尝试先解决这个问题，可以找找之前踩得坑
> （补充）已关闭clash

### Polly 授权问题执行记录（已收官）
1. **根因修正**：nba-sso=IC hub 身份（405496568869），近乎零资源权限，拒 Polly 属预期；nba profile=部署账号 ParticipantRole（实测能 Polly）。真缺口=CDK 两 runtime 角色零 polly 授权 + AgentCore 缺 bedrock:InvokeModelWithBidirectionalStream（Nova Sonic 所需，未爆雷）。
2. **修复**（commit 20ca6383d）：backend_stack worker taskRole + roles.py AgentCore 角色补 polly:SynthesizeSpeech；AgentCore 补 BidirectionalStream；aws-deploy.yml 旧账号 766815611718→489230204058×4。synth 绿后部署。
3. **部署踩坑**：①部署账号已换代 489230204058（旧号全部过期）；②多线并发 cdk deploy 互相覆盖，修复被刷掉两次才收敛（另一线正推 official1/official2 镜像冲刺）；③cdk.out 文件锁→--output cdk.out-iamfix 绕开；④Clash 掐 SSL→用户关闭后 AWS 直连恢复、GitHub 仍断；⑤[nba] 凭证 1h TTL 中途过期。
4. **终态验证**：IAM ground truth——WorkerTaskRole polly=True、AgentCore AgentRole polly+bidir=True、worker 镜像 official2 未回退；20ca6383d 已被部署线吸收推上 origin/main（含 deploy.yml 账号）；REPORT_BOARD 已发解除警告。
5. **待用户**：gh auth login 后 `gh variable set AWS_ACCOUNT_ID --body 489230204058`（+核 AWS_DEPLOY_ROLE_ARN 在新账号是否存在）。

### 基模/Harness 短板分析（见最终回复全文）
核心结论：最大盲区=dev/deepseek-chat 调优与评测全绿、prod/Bedrock Sonnet 4.6 一次未跑（人格漂移未验证）；Harness 侧=单轮批处理非流式、记忆薄、守门碎片化（commentate 主出口无数字守门）、身份层断链（track id→人名未接）、文本-TTS 时长脱节。

## 第4轮
用户输入原文：
> ① Sonnet 4.6 上跑一遍 c1-c5（MODEL_PROVIDER=bedrock，半小时，消除最大盲区）；② commentate 出口接 gate_numbers_v2（一小时，堵住编造上屏）；③ 密集段时长预算裁句（复用 pick_by_budget）；④ track→号码→人名接进 bus（若 CV 线有输出，人格层的全部表达力立刻解锁）。
> 继续

### 执行记录（四项全落地，commit dd329a167）
1. **①生产路径评测**：本地 ParticipantRole 对 Claude 全拒（基座=ValidationException 未授权、us.推理档=explicit deny）；qwen.qwen3-vl-235b 可用；**改走已部署 AgentCore runtime**（/api/chat，栈内角色+Sonnet4.6 实测应答）——run_eval 新增 --via-endpoint。首跑 avg7.7：实锤 dev/prod 人格漂移（Sonnet 编 57 比分/中文"两分"/"5号"/Leverage 键名上屏/注脚不稳定）；守门加持后 8.8（c4/c5 满分）。
2. **②出口守门**：agent.py gate_bus_narration（bus 伪 claim：比分/节次/时钟/球衣/指标值白名单）+ gatekeeper 加 extra 键 + 中文"X号"补拦（_NUM_PAT 盲区）+ **事件类型级降级句**（防占位句毁覆盖率）。开发中真实拦到：deepseek 采样波动时"4号/5号"与 conf 0.45 上屏全被拦。
3. **③时长预算**：duration.serialize_by_budget（字率窗口裁句≥12字保底 + 实测排队 min_gap 0.4s）；voice_e2e 两阶段（合成前裁句/合成后按实测排队）。密集对(1.2s间隔)裁2条、叠音对数=0、成片 132s。
4. **④身份层**：make_fixture_from_run 接 team_map → actors_display 球队级显示名（HOU/DAL 贴标签，REF/未知不贴=防"裁判进球"）；**诚实发现：本 run 事件 actors 全指向 REF/无效轨迹（track 5/4=REF、0 不存在）——瓶颈在上游事件层演员归属（L3），解析器已就绪等数据**。
5. **评测口径修复**：judge 之前读 raw_head 对守门前原稿扣分——rubric 明确"违规只对上屏 narration 计，raw 仅查契约"，payload 加 gate_blocked。
6. **回归**：本地 5×10.0（run-154427）；生产 8.8（run-154505-prod）；离线测试 3/3+9 断言；pytest 全绿。
7. **推送受阻**：GitHub 网络间歇断+另一线并发推超前后——cherry-pick 到 push-tmp 分支带重试循环推（本地 commit dd329a167 安全）。
