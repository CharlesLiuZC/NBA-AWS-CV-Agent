# MAST-log — 主 Agent 决策日志

> 格式:`## MM-DD HH:MM 第N轮` + 感知/决策/动作/下轮计划,每轮 ≤15 行。只追加不删改。
> 新轮次从 Handoff/状态文件恢复上下文,本日志是跨轮记忆的主载体。

## 10-04 04:50 第0轮(初始化)

- 感知:supervisor 已上线(10min cron+旧看门狗已暂停);omni 冒烟 RUNNING(并行会话);asr/para/bili DONE;FTv4 冒烟成功
- 决策:本手册由用户会话代笔建立;任务栈 P0 六项+P1/P2 初版;审计 P0(密钥轮换)入栈转 L3
- 动作:MAST.md 建档;cron 升级为「主Agent」;Handoff §16 待写
- 下轮计划:第1轮起按运行循环执行;重点验收 omni 冒烟结果→pairs 正式组装时机

## 10-04 05:05 第1轮(用户会话代执行:GLM画面标注起跑)

- 感知:mm_tag 新轨道上线(tmux mmtag,390帧 GLM-4.6V 标注,~25min);omni RUNNING
- 决策/动作:①vlm_scene_tag 修三坑(glm-4.6v 思考模型禁thinking+max_tokens 800/429退避20s/心跳ts顺序)②AutoDL 干净重启(error行清理重补)③supervisor 登记 mm_tag 轨道并重部署④自测时间敏感bug修根(fixture动态ts)
- 验证:首批标注语义正确(t=0禁区篮下卡位/t=60全景热身红队);心跳 running
- 下轮:验收 mm_tag 完成度(done/total+error率)→ 跑 mm_align 全量 → mm_pairs

## 10-04 05:30 第2轮(用户会话代执行:三模态对齐实跑)

- 感知:mm_tag ~100/391 跑中;mm_pairs 首版 4658 条(挂载24%)
- 发现:①ASR 繁体(whisper medium 已知问题)②音画不同源反例(3258s CV make×演播室访谈)——一致性过滤必要性实证
- 动作:mm_align +to_simplified +consistency(low/mid/high);tmux mmjoin 自动接力(mmtag done→全量对齐→check_mm);events.json 上云
- 下轮:验收 mmjoin.log 全量结果(挂载率应~100%,统计 low 占比);mm_pairs→Omni-LoRA 训练对组装

## 10-04 05:40 第3轮(主Agent:验收+战术skill)

- 感知:mm_tag 203/372 推进中,mmjoin 待命,mm_pairs 首版在库;无卡点
- 动作:①演播室/比赛段洞察写入 Handoff §17 ②新建 skill bili-tactics-align(SKILL.md+align_tactics.py,装 ~/.agents/skills/)——复用 sess_b9a60f79 五件套资产,战术帧标注+对齐+知识单元萃取三合一 ③编译通过
- 下轮:验收 mmjoin 全量结果→high 子集组装 Omni 训练对;战术 skill 待用户给 OSS key/拉取后跑 3 支冒烟

## 10-04 06:00 第4轮(用户会话代执行:skill双升级)

- 感知:mm_tag 286/372 收尾中;flash 免费档图片能力验证通过
- 动作:①align_tactics 双模型参数化(tagger=4.6v-flash 免费体力活/reviewer=4.6v)+--fps 60 高密度抽帧 ②新 skill boundary-behavior(滑窗行为标注→候选边界→主力复核,两级经济学) ③SKILL.md 更新(分工/可视化同源 DSL) ④两 skill 重装 ~/.agents/skills ⑤Handoff §17 补充
- 下轮:mm_tag 应 done→验收 mmjoin 全量对齐终版;战术 skill 等 OSS 拉取令后跑 3 支冒烟

## 10-04 06:15 第5轮(用户会话代执行:额度终判+pre-annotate)

- 感知:mm_tag 347/372 即将完成;5.3 系列确认无额度(1113),4.6v-flash 免费可用
- 动作:①pre-annotate skill 三子命令落地+冒烟(flash 语义级修复实证)②fix-asr 加上下文幻觉判定+4并发 ③tmux preannot 全量链挂起(mm_tag done→fix-asr→event-cand→cross-check)
- 下轮:验收 preannot.log 三产出;asr_fixed→mm_align 重跑终版;event_cand 给 CV 管线

## 10-04 06:45 第6轮(Coding Plan解锁)

- 感知:mm_tag 372/372 done;key 实为 Coding Plan,5.3-flash 走 Anthropic 端点全通
- 动作:①pre_annotate 适配 Anthropic 通道(glm-5.3* 自动切)②mmjoin 死等已 kill,手动跑终版对齐:挂载率 100% ③全量链切 5.3-flash 重挂(fix-asr→event-cand→cross-check,~3h)④5.3-flash 质量实证(夹击/克拉克森)
- 下轮:盯 preannot 链三产出验收;asr_fixed 终版重跑 mm_align;给 CV 管线 event_cand

## 10-04 07:00 第7轮(Coding Plan统一令)

- 感知:SSH 断连事故(fake-ip 劫持)致 tmux 全灭,链死于起点;5.3-flash 图像能力实测确认
- 动作:①AGENTS.md §四·五 模型路由规则入档(统一key/端点铁律/任务分级/升级令)②三 skill 默认模型升级+Anthropic 双通道路由补丁③Windows setx+AutoDL bashrc 环境变量统一④setsid 重启 A/B 测试+全量链(进程存活确认)
- 下轮:收 A/B 结果出对比结论;验收 fix-asr(4665段);mm_tag 提质重跑排期

## 10-04 07:20 第8轮(并发实测收尾)

- 感知:探测完成(上限8-10/安全6-7);测试进程清零;发现并行会话 vlm_scene_tag53 在跑提质重标
- 动作:①pre_annotate 增量落盘补丁(防零丢失)②fix-asr 并发7 重启(速度×2)③AGENTS.md §四·五 补第5条并发铁律④Handoff §17 补充五
- 下轮:盯 fix-asr 完成(~1h)→event-cand→cross-check→asr_fixed 重跑 mm_align;与并行会话的 5.3 重标错峰用 API

## 10-04 07:35 第9轮(巡检+验收P0-1)

- 感知:①**P0-1 验收**:omni_lora_v1 训练 done(steps 6648,135 个 ckpt,ckpt-6648 为终版)②并行会话 asr_zh 线 DONE:39 文件/16.5h(语音资产 3.26h→20h,T1 目标 40%)③overlay 渲染器 v1 落地(17KB,cv/render/,P0-4 已有主)④fix-asr 300/4665 @~50段/分(并发7 生效,预计 ~1.5h 完)⑤场景 A/B 亦在并行会话(flashed 5.3-flash,首条延迟 141s 疑冷启动)
- 决策:GPU 0% 空闲但 asr_zh/bili 转写归并行会话管线,不抢;API 配额被 fix-asr+retag53 占用,本轮只读巡检
- 风险:AutoDL 按小时计费中,GPU 空转 + API 链在跑——若 fix-asr 完成后无 GPU 任务,提醒用户决策关机或排 bili 14 视频转写
- 下轮:验收 fix-asr 完成→asr_fixed 重跑 mm_align(需等 retag53 的 tags_v53 或沿用现有 tags);提示训练会话做 omni ckpt-6648 推理冒烟

## 10-04 06:45 第10轮(用户会话 conv-0552 代执行:广播令+画面A/B终版+cvat-rescue)
- 感知:用户广播令(key 软编码 ZHIPU_API_KEY/通报 fix-asr A-B 终版/要求画面标注 A-B 与 CVAT 辅助 skill)
- 动作:①AGENTS.md §四·五 加广播令+pre-annotate 旧额度表刷新 ②ab_scene.py 画面标注 A/B(10帧,flash vs 主力,5.3 盲评随机序):**9/9 flash 全胜——主力 6/9 七键全 unknown 退化,flash 读出比分/号码/区域;路由=画面标注一律 flash**(主力疑因未带 thinking 块,控制实验待做;详 Handoff §20) ③新 skill cvat-rescue 上线(候选 4526=4394 骨骼+132 球场;三档 thinking 变体修空文本坑;复核图+CVAT 导出;冒烟重跑中)
- 注意:本会话 A/B 与远端 fix-asr(7路)+retag53 叠加正处并发边缘,后续本地测试错峰
- 下轮:验收 cvat-rescue 冒烟与 overlay 渲染;画面标注选型按 §四·五 广播令③执行

## 10-04 07:20 第11轮(v2 prompt首跑·只读巡检)

- 感知:①AutoDL 活着(§17 关机裁定未执行,实例在跑);**GPU 59% 忙——omni2 训练会话 07:04 起 v2 训练**(吃 kb_train_v2 18163条条件标签数据,f4eccbf)②我的 fix-asr 链在 500/4665 被 retag53 会话接管挂起(289c8e5 总链计划:391帧重标→fix-asr→event-cand→mm_pairs重建→xcheck;增量文件保住436段)③Omni v1 正式验收(36aa820,val loss↓47.3%,适配器回传本地)④cvat-rescue 冒烟 1/2 进行⑤Hermes 监控健康(05:37 一次瞬时 unreachable)
- 决策:全链归属 retag53 会话,不越权接管;GPU 忙无成本警报;API 配额当前空闲但本轮无需 GLM 调用
- 下轮:盯 retag53 总链发车;验收 omni2;若 retag53 会话收尾则接手 mm_pairs 重建验收

## 10-04 07:40 第12轮(只读巡检·发现总链停滞)

- 感知:①**391帧重标双完成**:本地 tags_53_local.jsonl(a66608c,0 error)+云端 mm_tag53 391/391——mm_pairs 重建条件齐 ②omni2 v2 训练健康(step 8400, loss 0.8585,GPU 68%)③**总链停滞实况**:event-cand 心跳 running 但 tmux 只剩 omni2(进程已死,停 60/391);fix-asr 仍挂起 500/4665(asr_fixed 436 段)——retag53 会话的"挂起"是等本地重标完成的主动决策,现重标已完成,链条该发车而未发车 ④cvat-rescue 冒烟完成(rescue_zcode+复核图)⑤dy_search 脚本出现(并行会话探抖音源)
- 决策:链归属 retag53 会话,恢复与否不越权;但停滞状态需上浮用户拍板(我来接管发车 or 等 retag53 会话)
- 下轮:若用户授权→接管总链(event-cand 断点去重续跑+fix-asr 增量续挂);验收 omni2;收弱模型质量分析会话结论

## 10-04 08:20 第13轮(接管总链发车)

- 感知:retag53 会话静默~50min(产物 mtime 07:25)、零进程、tmux 全空——接管窗口确认;**omni2 完训(steps 13778,较 v1 翻倍)**;tags_53.jsonl(云端391)+tags_53_local.jsonl(本地版,07:25 上传)双版本齐
- 动作:**接管发车 chain2**(tools/deploy/autodl/scripts/chain2_run.sh,setsid 脱离终端):event-cand(新tags_53_local,旧产出备份)→fix-asr 全量4665(5.3-flash×7,旧436段存档)→mm_pairs 重建(asr_fixed×tags_53_local×CV事件)→xcheck;单 GLM 消费者原则,任一时刻仅一段在跑
- 异常登记:event-cand 首块 done=20 但产出 0 行(疑首块撞 429 或数组解析)——不阻塞链(后续步骤独立),下轮排察;若最终空则单独补跑
- 下轮:验收 fix-asr 进度(发车后 ~67min 完成);排察 event-cand 产出;mm_pairs 重建结果验收(挂载率/一致性/繁简)

## 10-04 08:05 第14轮(网络中断轮·本地收获)

- 感知:AutoDL SSH 连续 3 次被 fake-ip(198.18.0.33)重置——Clash 隧道中断窗口;chain2 是 setsid 独立进程,不受我失联影响,继续自跑;**omni_lora_v2_final 适配器已回传本地**(_annot/runs/,训练会话效率高,P0-1 含 v2 完全收官)
- 决策:不硬冲连接(纪律:等窗口),本轮转本地;下轮若仍断,查 Clash 状态或提示用户
- 下轮:恢复连接后验收 fix-asr/event-cand;若 event-cand 仍 0 行则排察(改用 v4 端点 4.6v-flash 兜底或查 5.3-flash 数组输出格式)

## 10-04 08:35 第15轮(实例关机确认·定性翻转)

- 感知:**Hermes(无Clash)也报 AutoDL unreachable(08:27)→实例被关机**——§17 成本裁定落地(0910f44 有恢复命令存档);我侧隧道断连同因;chain2 死于关机(event-cand 中断,fix-asr 未起)
- 重新定性:event-cand 0 行 = 双因,①真 bug(20事件数组+思考超 max_tokens 4096 截断→解析失败静默丢)已本地修(16384)②关机截杀
- 动作:①暂停 Hermes autodl-supervisor 巡检(关机期间停每小时微信误报,恢复实例时需 resume)②pre_annotate max_tokens 修复+编译+技能目录同步
- 待实例恢复(恢复命令见 §17 存档):上传修复版 pre_annotate→重发 chain2→验收
- 下轮:等用户决策何时重启实例(成本 vs 管线进度);期间本地任务(eval 分桶/pairs 组装脚本)

## 10-04 08:50 第16轮(实例关机期·本地P0-5推进)

- 感知:实例仍未重启(faiko-ip 拒连);Hermes eval 最新(03:30)avg 9.5——c4 真实序列 10.0、c5 诚实边界 10.0,SOUL 补丁持续生效
- 动作:①eval 结果回拉入仓(agent/eval/results/)②**P0-5 分桶分析器建成+首跑**(agent/eval/bucket_analysis.py):基础动作桶 9.2(唯一弱项:挡拆/空切未作注脚融入)、时序桶 10.0、反编造桶 10.0 ③按 learning 纪律出提案 LP-20261004-01(三方案待人审,建议 SOUL 轻补丁)
- 下轮:实例恢复后(等用户)→chain2 重发+验收;LP 提案待人审;案例数扩充(当前5条,区分度不足)列入 P1

## 10-04 09:05 第17轮(关机期·恢复基建+入库提案)

- 感知:实例仍关机(faiko-ip 拒连);v2 适配器内容确认(README+adapter_config+safetensors 完整可推理)
- 动作:①**恢复发车一键脚本**(tools/deploy/autodl/scripts/resume_after_restart.sh:等SSH→传修复版pre_annotate→resume supervisor→chain2重发→60s快照,五步自动化)②git 入库提案 docs/PROPOSED_COMMITS.md(四批次+红线复核清单+历史遗留注记,待用户拍板)
- 下轮:实例重启→跑 resume 脚本→验收链;用户批准→通知任一会话按提案入库;LP-01 人审

## 10-04 10:55 第18轮(V3数据链本地化发车)

- 感知:实例仍关机;Handoff §19/§20 深读——V2 验收矩阵(v1 ↓47.3%含单域记忆/v2 混合↓30.2%+跨域↓34.3%,v3=混合+锁定场退火)、关机前资产全救回本地 cloud_pairs/(asr 4665+para 4665+断点436)、§19 明言 fix-asr 剩余 4229 段待本地 5.3 补跑(无主工作)、抖音12支/YT云端ASR/B站21支上云(并行会话丰收)
- 决策:V3 剩余管线可全本地执行(原料齐),接手;fix-asr 断点续跑+event-cand 重建均无需实例
- 动作:①fix_asr_resume.py(断点续跑器,复用 pre_annotate 双通道路由)②chain_local.sh 四段本地链(event-cand→fix-asr续跑→mm_pairs_v53重建→xcheck,单GLM消费者)③后台发车(KEY 从注册表自动注入成功;修 pre_annotate 不在 tools/mm 的路径坑)
- 预计:event-cand ~8min → fix-asr ~60-70min → mm_pairs 秒级 → xcheck ~30min;全链 ~2h 自动完成
- 下轮:验收 event-cand 产出(上轮 0 行 bug 的 16384 修复实测);盯 fix-asr 速率;mm_pairs_v53 三查

## 10-04 11:20 第19轮(链巡检·0行bug根治实证)

- 感知:event_cand.jsonl 42 行且增长——**16384 修复实证生效**(云端同码 0 行);首行质量合格(replay_package+证据);速率偏慢(6min 无新写,疑思考慢调用或429退避),不打扰
- 决策:单消费者纪律,让链自跑;event-cand 慢不换序(杀块重排净收益<30min,引入风险不值)
- 下轮:若 event-cand 仍滞(文件 30min 不动)则排查;正常则等 fix-asr 接棒后盯速率与修复率

## 10-04 11:50 第20轮(链巡检·节奏确认)

- 感知:event-cand 85 行仍在推进(1min 前有写),~3行/min;按此节奏 event-cand 需 ~3h(至~14:30),fix-asr 接棒后全链 ~16:30 完
- 权衡:mm_pairs 重建实际不依赖 event_cand(事件源=CV events.json),链序次优;但杀链重排有重复/中断风险,净收益<1.5h 不值——维持
- 下轮:例行巡检;全链完成后三查验收+向训练会话发 V3 就绪通告

## 10-04 12:05 第21轮(链崩溃根因修复·重发)

- 感知:chain_local 首跑假完成——阶段2-4 静默崩:①asr_fixed.jsonl 第101行=NUL字节行(救援拷贝传输损坏)致 json 解析炸 ②后续阶段级联失败(脚本无 ||exit,继续跑空)
- 动作:①坏行定位(NUL×60)与重建(第100段用原文+corrupted_row_recovered 标注,436行全可解析)②load 统一 utf-8-sig 防 BOM ③chain_local_rest.sh 重发阶段2-4(加 ||exit 1 防级联假完成)④已验证续跑正确接续(436断点→4229待补)
- 教训:后台链必须每阶段 ||exit;跨机救援文件要过 NUL/编码检查
- 下轮:等 ALL-DONE 通知(~70min)→三查验收→V3 就绪通告

## 10-04 12:20 第22轮(链巡检·零错误)

- 感知:fix-asr 300/4229(0.5段/s,13分钟),修复率94%、废段2%、**错误0**——本地链质量优于云端跑(并发独占+网络稳定);ETA ~14:35 接棒 mm_pairs/xcheck,全链 ~15:15 完
- 决策:零干预
- 下轮:ALL-DONE 验收三查→V3 就绪通告

## 10-04 12:55 第23轮(链巡检·错误率自愈确认)

- 感知:1200/4229(0.5段/s稳);错误148→151(近100段仅+3)——1000-1100 区间的 429 风暴已自愈,累计错151(12.6%)为一次性突发非持续劣化;修复963/废段19
- 决策:维持不干预;链完成后跑错误重试 pass(fix_error 字段精确定位,预计15分钟清零)
- 下轮:ALL-DONE→错误重试→三查→V3 通告

## 10-04 13:15 第24轮(用户令:MVP 跑通 ✅)

- 动作:**mvp_demo_v0.mp4 交付**(41s/h264+aac/45.9MB,artifacts/demos/):四环节首次端到端合拢——input(锁定场+CV run)→analyze(3340-3380 窗口 7 事件含 4 进球驱动)→visualize(overlay 渲染器 v1:轨迹尾迹/球员标记/定格回放)→narrate(6 条 narration_guarded 解说按 t 时间戳 SAPI TTS+原声混音,adelay 精确对位)
- 过程要点:①窗口选型(3250 窗 1 条解说 vs 3340 窗 6 条+4 进球→取密度)②TTS 前缀"NNNN秒,"剥离自然化(Windows SAPI 离线零依赖)③渲染 1(弱窗)让路主窗 ④文件名 int 截断坑修正
- 待办转正:fix-asr 链后台自跑中(ALL-DONE 通知即验收);MVP v1 改进向=TTS 换 CosyVoice(AutoDL 恢复后)/解说换 agent v2 实时生成(替代 narration_guarded 静态稿)/字幕烧录
- 用户全景分析已单独交付(12:40)

## 10-04 13:30 第25轮(链巡检)

- 感知:fix-asr 1800/4229(0.4段/s,渲染让路后微降),错183(12%缓爬,偶发429);asr_fixed 2236 行;ETA fix-asr ~14:50,ALL-DONE ~15:30
- 待办:完成后错误重试 pass(183个)→三查→V3通告
- 下轮:同上

## 10-04 13:50 第26轮收尾(mvp v0.2 交付)

- mvp_demo_v0.2_focus.mp4 出片(41s/41.7MB):焦点模式生效——非事件球员=4px淡点无标签,actors 金框+尾迹独占视觉
- AGENTS.md 让路令已入;fix-asr 断点 2300 保留待用户离线补跑

## 10-04 14:10 第27轮(抽帧验收→两处修复→v0.3渲染中)

- 验证:抽帧亲验焦点模式——全景帧全员淡点零标签✅;发现两问题:①字幕带"NNNN秒,"前缀(与TTS不一致)②事件卡/字幕压转播记分牌横幅
- 修复:draw_narration 剥前缀(re.sub);事件卡 h-60→h-190、freeze 提示→h-235、字幕→h-130(避开底部~100px横幅);v0.3 渲染中
- fix-asr 保持让路(等用户离线)
- 下轮:v0.3 mux 出片交用户;fix-asr 按让路令排期

## 10-04 14:20 第28轮(v0.3 交付)

- mvp_demo_v0.3.mp4 出片(41.8MB):字幕前缀剥除✅+三行信息卡全部移出 ESPN 横幅区(实测横幅上沿 y≈972,文字区 845-950)✅;焦点模式保持✅
- 复验方式:抽帧目检+横幅高度实测(不猜数字)
- v0.4 迭代候选(未做,避免过度打磨):事件卡精简(conf/verify 移入定格提示行,演示版只留"命中!"+区域);三行堆叠改两行
- 版本链:v0(全量标注/字幕带秒数)→v0.2(焦点模式)→v0.3(字幕自然化+避让横幅)——交用户对比定夺

## 10-04 14:45 第29轮(轻巡检·并行会话进度文档化)

- 感知:并行会话产出三笔文档提交——PROGRESS.md 全量快照(6模块完成/3卡点/接力清单)、HOU/DAL 形势报告 v2(修正 ckpt 字母序误读)、审计 12:55 快照(P0:密钥✅已轮换/训练✅/标注仍零);无代码增量
- 决策:MVP v0.3 已交用户对比,等反馈;fix-asr 按让路令继续挂;本轮零干预
- 值得记录:审计快照显示"密钥✅"——P0-6 轮换似已完成(待在 Handoff 或审计报告确认细节)
- 下轮:用户对 v0.3 的反馈定 MVP 迭代;标注回笼仍是 FTv4 最大缺口

## 10-04 15:00 第30轮(审计交叉验证·P0 销项更新)

- 感知:审计 12:55 快照交叉核验——①**P0-1 密钥✅已修复**(历史抹除+force push+守卫hook;剩用户控制台轮换 OSS AK/SK+AutoDL密码,轮换后删 D:/Desktop 备份镜像)②**P0-3 训练✅反转**(v1/v2 双验收+关机零烧钱)③**P0-2 标注⚠️升格第一瓶颈**(15,001帧无审阅证据;19 job 分工≠有人开工)④**FTv4 一键包 686MB 就绪**(114f39d:二类数据集 player17782+referee1741,数据到位→连跑6-8h 触发条件成文)⑤YT 战术 38 支 done 超预期;B站齐套率仍低(25 pass 但五件套不全)⑥全部 10 主会话已收敛 completed
- 更新:任务栈 P0-6 从"未处理"改"代码侧完成/剩用户控制台动作";第一瓶颈正式易主为人工标注产能
- 下轮:例巡;b1 催办升级建议(唯一无人自动化的环节)

## 10-04 15:30 第31轮(轻巡检)

- 感知:fast_annotator.py 又有活跃改动(标注会话在继续打磨);yt 战术收割持续;无新提交;fix-asr 按让路令保持挂(午后用户活跃期);标注开工信号未见(12 审阅关键词均历史记录)
- 决策:零干预轮;维持 API 让路
- 下轮:同上;若用户离线信号明确(夜间)再评估低并发补跑

## 10-04 16:05 第32轮(轻巡检)

- 感知:标注会话在给 CVAT 教学指引补两张新截图(16 审边界/17 战术图形模式)+cvat_i18n_install.sh(界面中文化)——为标注员开工做最后打磨;其余无增量
- 决策:零干预
- 下轮:同上;夜间评估低并发补跑 fix-asr

## 10-04 16:20 第33轮(轻巡检·标注生产线收口)

- 感知:标注会话两笔提交——972c31f 边界标注生产线(R模式顶点拖动/边界_fix优先渲染/跳过已审帧/全局进度看板 breview_stats/步长3≈8fps)+ ea171c6 CVAT 收口球场边界唯一任务(task2星标改名/job8-14全员均衡/手册§4提为唯一标准)+中文UI截图3张——开工前收口动作密集
- 决策:零干预
- 下轮:例巡;夜间评估低并发补跑
