# 队友 unknowfish-azy 四仓库 · 数据整合清单（2026-10-10）

> 扫描方式:ZCode flash 子代理×3 并行(只读盘点)+ NBA-ASSIST 主窗直接核验。
> v1.1(2026-10-10 二轮):sentry roster 38条 source 字段原含队友微信wxid本地路径,已脱敏为 teammate-wechat-handoff/<文件名> 后重推(数据语义零变化,JSON结构校验通过);全树+双zip密钥/wxid扫描零残留。
> 整合纪律(用户裁定 2026-10-10):**只上传数据;禁止模型权重与过大的源码数据**。
> 本目录共 72 文件 / ~13MB,零权重零二进制(已 find 验证);9张smoke复核jpg+2个数据包zip+2个decode.log经 .gitignore 末尾精确白名单放行(全局*.zip/*.jpg/*.log默认拦截)。

## 来源快照(commit 锚定)

| 仓库 | 本地克隆 | commit | 快照性质 |
|---|---|---|---|
| unknowfish-azy/NBAcv-py-tools | tools/ext/NBAcv-py-tools | cd935fa | 10-08,fetch 后无新提交;最新代码在其 v032 zip(纯代码,未整合) |
| unknowfish-azy/NBA-CV-dataChanges | tools/ext/NBA-CV-dataChanges | 91a3b59 | 10-08 22:42,数据总账仓 |
| unknowfish-azy/NBAcv-supersion-sentry | tools/ext/NBAcv-supersion-sentry | de86db7 | 10-10 新增杜兰特训练三件套(evaluate_acceptance.py/train_full.py/gn_trainingREADME.md,前两者纯代码未整合) |
| unknowfish-azy/NBA-ASSIST | tools/ext/NBA-ASSIST | f74cf06 | 10-10 新克隆;**纯代码训练服务壳(51文件/152KB,零数据零权重)→仅收 2 份接口文档** |

## 各目录内容与放行理由

### NBA-CV-dataChanges/ (~12MB,数据密度最高)
- **pose17 骨骼三视图**:`jabari_pose17.json`(586帧/9,962关键点,COCO17,1920×1080原像素,schema=nba.pose17.v1)+`pose17_normalized.json`(规范化[x,y,v]三元组)+`pose17_gated.json`(时序门禁产物,review≠错误,2fps抽帧天然触发)+`README_pose17.md`(schema说明书)。小贾巴里·史密斯逐帧骨骼,yolo11x-pose@960生成+IoU≥0.25人工框关联+12帧抽检。
- **球检测GT**:`annotations.md`(2,150条球位置:manual 1,106+auto 1,044,cx/cy/r原图像素)+`frame_map.md`(10,420帧三态闭区间图 M/A/N,负样本口径权威源)。
- **球员框GT+复核队列**:`申京标注.tsv`(26帧bbox+理由)、`待人工标注_比赛段未确认帧.txt`(126行剩余队列)。
- **手动上传包 zip**(412KB,原样收):llm/entry_layer corpus 200条+**gold.jsonl 50条金标**+三轮预测+回归样本;model-meta(court_v3/ball_foot_v1/players_v25i_v1 的 args.yaml+results.csv+manifest,omni_lora_v5/v7);metadata 场景弱标签(b1v2 10,420条+分场);**audit split_audit.json=court划分泄漏FAIL实锤**(14组train/valid重叠+15组test重叠+612张未确认)。
- **court_v8s_seg 基线**:`runs_court_v8s_seg/`(results.csv 100epochs Box mAP50-95=0.894/Mask 0.865 + args.yaml + summary,自记 no test split)。**权重 best.pt 双份(各23.8MB,md5同cdd19cd6)已禁入**。
- **数据总账**:`manifest.csv`(60GB/124,965文件分目录)+`local_file_manifest.csv`(8.6MB,E盘逐文件索引124,966行,回溯重建训练集的地图)+`local_data_summary.json`+`config.json`+`stage_status.json`+`camera_scene_annotation_template.csv`。
- **docs/ 14份口径文档**:数据交接手册/data_guide/交接手册_数据指南/HANDOFF(小贾巴里869高置信+3508待复核+9043负样本)/杜兰特标注报告(7,478帧,1,322纯人工)/标注进度/二次验证(申京OCR纠错606帧)/骨骼标注报告/智谱视觉辅助续标/场景分类简报(全景72.6%/特写17.7%/广告3.6%…)/handoff_manual/README/prompt_final+report_final(进入层Prompt v3冻结,gold50分类100%/槽位F1 0.9917)。**md5重复副本 `(1)` 系列与 docx/pdf 未收**。

### NBAcv-py-tools/ (~1.8MB)
- **smoke-ocr/**(真实CCTV 2026-02-01独行侠vs火箭 t=3300s 起6帧@2fps 跑 players_v25i_v1 的完整管线输出四件套 evidence/presence/review_queue/trajectories+manifest自标ENGINEERING_ONLY)——video_identity/OCR管线 golden fixture。
- **smoke-video/**(同上 t=0 无OCR 对照组)。
- **nba-audit-toolkit/**(data_guide/handoff_manual/stage_status 等6份,含E盘数据湖盘点)。
- **nba-audit-toolkit-docs-prompts.zip**(含 player_sources.json 球员名单sha256溯源审计 + artifact_contract.json 七类审计产物schema)。
- **SCENE_GATE_CONTRACT.md**(521条场景标签分布与划分数字+场景门控合同)、SKILL.md(证据字段规范)、README.md。
- **禁入**:`outputs/pose17_normalized.json` 21.8MB(100%可由主仓 tools/pred_pose17/pose17.json 复推,137帧/7,255人完全一致)、旧版全量zip 5.8MB、v012/v020/v030/v031/v032纯代码zip。

### NBAcv-supersion-sentry/ (~53KB)
- **player_profile_manifest.json**(38名HOU/DAL球员特征卡:nba.player_profile.v2,号码/身高/体重/惯用手/位置分组/体型分档,sentinel PASS/165场计数;含KD#7在HOU——**as_of为空,2026阵容需人工核验后再当GT**)。
- **gn_trainingREADME.md**(10-10杜兰特YOLO-seg训练交接:v2按镜头划分严禁重切/无JSON=KD不可见/验收三维框架 mAP50≥0.60+mAP50-95≥0.40/负样本FPR≤2%/尺寸分层召回)。
- **audit_toolkit_docs/**(自zip抽出5份):handoff_manual(E盘~250GB逐目录盘点)、data_guide(标签分层/事实源/划分口径)、stage_status(review_queue=600)、cv_tools-README(identity管线输出合同)、agent_runbook。
- **禁入**:SentryHardener.dll、mock帧冒烟产物、zip内重复/劣质副本、全部代码。

### NBA-ASSIST/ (5KB)
- **定性:纯代码**(training-agent服务壳:HTTP /api/training 提交+CLI+Docker+web+tests,32项本地测试,零数据零权重)。**nba-assist-training.zip 未整合**(51文件源码)。
- 仅收 README.md + TRAINING-AGENT.md(训练提交接口合同:job状态机/metrics.json产物/NBA_OUTPUT_DIR/S3输出前缀)备查。

## 硬约束与坑(引用本目录数据前必读)

1. **三个数据合同不可混用**:pose_subcoco(person17点,[17,3])≠court_v3(33关键点)≠ball_foot_player_v7(ball/foot/player三类);与主仓 player/referee/ball/hoop 是两套映射,转换前必须看 data.yaml 的 task/names/kpt_shape。
2. **标注质量分层认 source 字段**:球标注 manual 1,106/auto 1,044;杜兰特7,478帧仅1,322纯人工;场景标签是Qwen3-VL弱标签(replay仅22条,无广告/转场专门类)**不可当金标**;human_pending 才是默认态。
3. **split 泄漏实锤**:split_audit FAIL——主仓重建任何评测集必须按 game_id/video_id 先分组再切,相邻帧不得跨split。
4. **真数据在队友E盘不在GitHub**:60GB交接数据+149,770标注+600张复核队列human_review.csv 在 `E:\NBA-Audit-Toolkit\runs\20261008-103426\` 与各球员标注目录;本目录只是字典+小体积证据。需要原始帧时按 local_file_manifest.csv 索引向队友索取。
5. **py-tools 顶层代码是v012旧版**:最新代码只在 nba-cv-tools-source-v032.zip(本仓未收,代码在 tools/ext 克隆内)。
6. **sentry 代码硬编码E盘路径**(train_full.py/evaluate_acceptance.py ROOT=E:\杜兰特人物标注),非E盘运行必坏。
