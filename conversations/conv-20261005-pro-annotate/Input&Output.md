# Input&Output — conv-20261005-pro-annotate（知识库/RAG Agent 认领卡2）

> 创建：2026-10-05（自动标注+知识库建设窗口，压缩后接续）

## 宣告

- **我** = 卡2 Owner（知识库/RAG Agent）——T7 Official Adapter + C 线词表（A/C 线）
- **上游** = T0 Input Manifest（主Agent 已交付 run_manifest.json）+ packet 到场（未到，G5=NOT_RUN）
- **下游** = C 线解说支撑（三 verdict 模板+claim 词表）+ KB 语料/向量/KG/标注
- **第一个断点** = pro-annotate Q4 决胜段 GLM-5.3-flash 视觉响应空 text（模型格式变化，需修 glm_client.py 提取逻辑或降级）

## 本窗口已完成（压缩前累计）

- 知识库 6,837+ 篇 / 向量 85,730 / KG 2,092 节点+18,117 边
- 标注管线：glm-kb-annotate + pro-annotate 两个 skill
- framefeat 298 帧 houdal_0201 全量 + 153 帧 other dirs + 97 条 Teacher 八字段
- style_tags 4,677 段 / 38 文件（style/emotion/rate/event_hint）
- HOU/DAL 纯度过滤 3,780 篇
- 训练供数 kb_train_v2.jsonl 18,163 条
- OSS 交锋 5 场 + CCTV 全场 + 战术五件套 26.4GB
- 中文 ASR 39 篇 / 16.5h
- 英文 MP4 归档 47 场 / 31GB / 97h
- 交接文档：SELF_PROMPT_HOUDAL.md / PROGRESS.md / HANDOFF_ANNOTATE_FINAL.md / HANDOFF_FRAMEFEAT.md / AGENT_SELF_PROMPT_V2.md

## 卡2 对齐 T7 Official Adapter

DISPATCH 卡2 要求：
1. packet 到场 24h 内只读落盘 + mapping manifest —— **packet 未到，G5=NOT_RUN，此处无阻塞**
2. C 线解说支撑：三 verdict 模板（robust_open/robust_closed/indeterminate）语料与 claim 词表 —— **这是本卡的断点**

但本窗口在知识库建设上的实际积累远超卡2 定义——本窗口已建成：
- 6,837+ 篇多渠道语料（含 ESPN 1330 场 PBP/houdal 专搜/enwiki/规则书/历史数据）
- 298 帧真实交锋标注（framefeat.v1 含 material_type 甄别/号码纠错/比分链闭环）
- 结构化 KG（2057 节点，含 arena/home_venue/player alias_cn）
- 训练供数 18,163 条（kb_train_v2 下一句预测+条件标签）

**结论**：本窗口已经在做卡2 的实质工作，且产出远超 T7 的"词表+模板"范围。继续沿本方向推进，不切换。

## 逐轮记录

### 2026-10-06 接续：Q4 阻断诊断与修复

**动作**：
1. 统计 pro_annotate 现状：identify 37 / gaze 14 / space_gravity 11 / commentary_pro 3 / counterfactual_pro 1
2. 活体探测（probe_flash_vision.py，frame_004271）：**GLM-5.3-flash 视觉完全正常**——thinking(空)+text 块结构，max_tokens 2048/8192 都通，thinking disabled 也通。**结论：10-05 的"空 text"是瞬时服务故障，非格式变化**
3. 管线冒烟（3 帧）：commentary_pro 3/3 绿；counterfactual_pro 1/3，且 frame_000001 产物是坏碎片（只有 alternatives 子对象，顶层槽位丢失）
4. **修复 glm_client.py**：新增 `find_json_objects()`（括号配平扫描，容忍噪声/JSONL/截断碎片）；extract_json 失败时取键最多的完整对象
5. **修复 pro_run.py**：①EXPECTED 槽位校验（顶层缺期望键=拒绝入库，回退到碎片扫描）②FAIL 时原始响应写 `.raw.txt` 留痕 ③链式 job 无 identify 前置=skip 不算 FAIL（保持批次范围=已识别帧）
6. 坏产物 frame_000001__counterfactual_pro.json → 移入 `_quarantine/`（移动不删除，符合删除禁令）
7. 发车补跑批次：win_impact+counterfactual_pro+commentary_pro+space_gravity+gaze_biomech，every=1 全量扫描+skip 过滤 → 覆盖 37 个已识别帧的缺口（≈150 次调用），日志 `processed/pro_annotate/backfill_q4.log`

**待验收**：批次完成后抽检产物质量（counterfactual_pro 的归因链完整性/commentary_pro 的叙事结构）、统计完成率、更新 HANDOFF_ANNOTATE_FINAL.md 的 Q4 阻断记录为已解除。

### 2026-10-06 卡2 交付：C 线 claim 词表 + 三 verdict 模板

**动作**：
1. 发现**旧窗口遗留进程**（PID 20892，`pro_run.py all 50 1 200`，压缩前启动仍在跑）——解释 gaze_biomech 14→50 暴涨；旧代码无槽位校验有写坏碎片风险 + 双进程抢 API 配额。已按 PID 精确终止（避免 pkill 自匹配坑），配额独占恢复
2. **卡2 断点②交付**：`docs/specs/2026-10-06-C线claim词表与三verdict解说模板.md`（v1 冻结稿）——12 个 claim_type（C01-C12）× 四类 O/D/S/F × forbidden_phrases × 撤回触发；三 verdict 播报模板对齐 23s Hero 5-10s 槽位；claim 级图层降级路径表；六类 metamorphic 撤回对照；kb.pro.v1 → claim_type 桥接表
3. 写好 `knowledge_base/scripts/audit_pro_annotate.py`：全目录产物审计（每个 __job.json 必须含顶层期望槽位键，坏产物移 _quarantine/）——**批次完成后运行**（避免批写中审计的 TOCTOU 竞态）

**发现**：架构令 10/6 冻结表"claim 词表"就是卡2 的今日交付项，spec 已落地。

### 2026-10-06 Q4 真根因确认与最终修复

**关键发现（推翻 10-05 误诊）**：counterfactual_pro FAIL 的真实根因 = **glm-5.3-flash thinking 吃满 max_tokens 预算**（精确复现：`stop=max_tokens usage=2600 blocks=[('thinking',0,'')]`）——2600 token 全被 thinking 消耗，text 没机会生成。10-05 记录的"模型格式变化"实为此现象误诊；简单 prompt thinking 短所以看起来"正常"。

**修复**：`glm_client.chat()` 增加"空 text + stop_reason=max_tokens → 倍增预算重试"自愈逻辑（2600→5200→10400，上限 16000）。故障帧 frame_003221 端到端验证通过：两次升档后产出完整 counterfactual_pro+gravity_chain 双槽位，质量在线（华盛顿底角钉人拆弱侧收缩 + 欧文 relocation 拉走阿门注意力的隐藏贡献链）。

**过程**：win_impact 37/37 全绿完成后进入 counterfactual_pro 出现 3 FAIL，新加的 raw.txt 留痕机制让根因 5 分钟内可复现定位（探针 probe_cf_3221.py）。已修+重发车（backfill_q4_v2.log）。

**经验**：GLM-5.3 系视觉调用 budget 要按"thinking+回答"总账预留；长 system/深度任务的 max_tokens 低于 4k 迟早触发此坑。所有走 chat() 的脚本自动受益于此修复。

### 2026-10-06 Q4 补跑收官（✅ 全绿）

**过程**：v2 批次历经 ~2.5 小时（thinking 升档调用 2-3 分钟/帧），space_gravity 26/26、commentary_pro 34/34、gaze_biomech 8 补跑完成。终态补跑 4 个 cf FAIL 帧（纠偏后缀"只输出 JSON"生效，其中 007526 散文一次后转 JSON）。

**终态统计**（audit_pro_annotate.py 验证）：
- identify 37 / win_impact 37 / counterfactual_pro 37 / commentary_pro 40 / space_gravity 37 / gaze_biomech 58
- **246 产物 0 坏碎片**；7 份 raw.txt 诊断留痕
- 质量抽检 frame_008681（Q4 最晚帧）：申京"倒地拼抢+低位引力钉死双塔"归因链 + 冠军叙事模板解说（奥科吉无球站位让防守收力）——pro 级深度达成

**收尾**：HANDOFF_ANNOTATE_FINAL.md Q4 阻断记录改写为已解除+终态表；memory glm53-model-choice-feedback 追加终局修复记录（10-05 误诊更正+自愈机制+散文输出新坑）；GitHub 推送 `c4c59dbc`（251 文件/9965 行：pro_annotate 全部产物+三脚本修复+audit/probe 工具+claim 词表 spec+会话日志）。

（后续每轮追加）
