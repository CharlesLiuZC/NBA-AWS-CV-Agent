# Input & Output

## 2026-10-10 · 输入（父 Agent 派发，原文）

> 目标：用户最新指令“对齐后，继续完成推送到Github的任务”。你负责主工程的 AOCI 对齐，直到当前 Guide/Verify/Check 实际证明 aligned，不要因遇到 stopped 就结束用户任务。模型调度遵从用户最新 AGENTS：你是 GPT-5.6 Sol max；批量低风险检查应使用独立 DeepSeek official API worker(model deepseek-flash, base https://api.deepseek.com, credentials ONLY DEEPSEEK_API_KEY，Windows未继承时仅从用户级注入不输出)。仓库 D:/Desktop/NBA AWS。你独占 AOCI 正式资产和索引写入；另一个 release Sol 独占 Git、快照和发布，你禁止 Git mutation。所有 agent fork none；不依赖历史对话。读取当前 AGENTS.md/AOCI规则与对应Guide；新的Agent Run需要普通完整Overview，根据cursor自动读取到completed，提交host confirmation+一次attestation；单块可能150-180秒，不要60秒杀掉，functions.exec yield1000+wait50000保持进度，可收到4块约26195tokens/365条。如果上下文compaction必须重新按协议完整载入。禁止程序/path/AST/模板生成 Tag/F/R/A/S 或 Curation；你须读真实绑定源码和关联证据后模型独立创作完整当前机器批次，保留 exact source_sha256/candidate_id/code_plan.batch_id。当前工具 rc18。CLI D:/tools/aoci/aoci.exe，请读 --help/Guide 命令，不臆造状态机。上轮 Root维护 JSON在 conversations/conv-20261008-2218-golden-root-review/aoci_maintenance_result.json（仅紧凑治理状态，无WholeIndex语义）；现维护block next_action explicit_orphan_remove_or_resolve_blocker。31 orphan index candidates、239missing/44stale，283logicaltargets，scope policyaligned=true但observed_review_required182。scope status --json 输出约124MB！必须捕获完整保留文件后解析紧凑字段，不能直接打印大输出。requires_human_review2060，entry_removal_count threshold25，percent25，approval inherit、managed scopeauto，recovery_pendingfalse/third_party_conflictfalse。需要具体Guide核实“对齐”已有授权是否满足实际审核，不另加审批、不改policy缩范围来伪造aligned。已有explicit exclude docs/conversations/knowledge_base/analysis/data-vendor等不随意扩大/缩小。Root刚完整收到4块/365Entry，并10/10attestation pass；governance不aligned不是没读懂。正式索引缺失/陈旧语义必须真正修订，S只写noninferable/errorpreventing的必要事实。
>
> 安全边界：绝不删除任何本地文件/缓存/失败件/源文件；孤儿删除仅索引refs，按Guide+具体证据处置，敏感路径(sso_token/cvat_admin_tmp等)不恢复、不读credential正文。绝不改业务源码/RootMeta迁移/global布局/自动部署AWS服务/商业SDK/复原商业源码。若必须业务修复先报告具体diff。严禁密钥日志/版控；不读取 env.local/token/files credentials，不打印环境变量值。真实安全审批或第三方CAS冲突按machinehalt并报告action/reason/具体reviewable结果，其他零写 stopped 检查closure后可重新Plan。
>
> 现main已15ec4a3d9c7429d380f9e706b85826db2e98d53d，业务nativegraphics已合入且CI594P/49existingSKIP/2XPASS绿；这次只对齐索引并继续publish。源文档 docs/specs/2026-10-09-广播级战术可视化引擎完整技术实现.md，SHA d76d79134ab773148fc67d30eaa36375b4259464e7bc967e6a9dcc64ec0f09fd，三proof路径不改。唯一FrameState writer world_model/state_builder.py；无bypass/unknown null/future isolation/AgentCore不阻塞基线等保持，不设计AWS服务。最新AWS黄金三文件在AGENTS，接触AWS语义前通读真实文档。最新授权日志在Root ownconv，你只写自己的 conversations/conv-20261010-aoci-align-sol/Input&Output.md；docs/CONTEXT/Handoff/REPORT业务记录改动交Root协调，不要反复改它们导致stale。
>
> 任务顺序：读取规则完整Overview/attest→ current CLI Guide/help→源绑定 orphan裁决+observed scope review→机器签发批次逐完整Apply直到债务全零→Verify/Check/Guide aligned proof。待source文件稳定后Maintain；remaining非零每个Apply后按新preimageMaintain，禁止自选prefix减少覆盖；最后稳定不要重复维护。实际字段schema可用MCP tools/list读取(只metadata)，attestation answers exact fields ordinal/object_identity/tag/core_f；一次JSON格式修正不改变语义。各阶段通过collaboration send_message向Root和release报告紧凑checkpoint，工具输出所有大json存ownconv只打印关键数据；别转发WholeIndex正文或摘要到交接，retain仅receipt metadata。交付：具体变动资产清单+original/final hashes、源语义审核/孤儿裁决证据、DeepSeek worker真实模型/成功orprovider blocker、final aligned Verify/Check/Guide证据路径/哈希，remaining/missing/stale/orphan/unbaselined/scope/recovery零或真实安全阻塞理由。不要宣称仅CDK synth等于runtime。

## 2026-10-10 · 助手输出/动作摘要

- 接受 AOCI 正式资产独占范围；禁止 Git mutation、业务源码修改与凭据读取。
- 已向 Root 发出开工 checkpoint。
- 下一步：读取仓库 AGENTS.md、AOCI rules，完成普通完整 Overview 与一次 attestation。
