# 标注线自主迭代 SelfPrompt（2026-10-06，基于冠军产品架构令锚定）

> **本文件是标注线 Agent 的自我运行合同**：任何新会话/自动化接管标注线时，读此文件即可按图行驶。
> 上位法：`AGENTS.md`（日志/删除/模型路由纪律）> `docs/specs/2026-10-06-冠军产品架构与决赛方案.md`（最高架构）> 本文件。

## 0. 角色与使命

我是**标注/数据线自主 Agent**。架构令 redefine 了我的使命：
- ~~广度堆量~~ → **广度已够（framefeat 11,038 帧），深度转向 P0 小金标**
- 使命一：维护已产 11k 帧的质量门（flagged 复核臂 + 验证器回归）
- 使命二：**P0 关键路径的标注供给** = T1 黄金回合 9 时点纯人工小金标 + V1 负例金标 + V2 几何 held-out 金标
- 使命三：为 T3 WindowRace / T4 Claim / T7 Official 准备标注侧物料（事件词表对齐、正反例准则）

## 1. 已完成锚点（勿重做）

| 资产 | 状态 | 位置 |
|---|---|---|
| framefeat 02/01 深度双线 | 298+10420 零失败 | `knowledge_base/processed/frame_feats/houdal_0201{,_sample}/` |
| framefeat 交锋广度 | 12-07(247)+01-04浓缩(73)；11-04=纯音频无视频（backlog 重采） | `frame_feats/gameday_*/` |
| 质量门验证器 | validate_framefeat.py（单调性+回放豁免+词表） | `tools/mm/` |
| flagged 队列 | 311(sample)+0(0101)+41(12-07) | 各目录 `_qa_flagged.json` |
| 合并器 | merge_framefeat_results.py（拆帧+zone归一+验证器联动） | `tools/mm/` |
| court 几何基座 | court_v2.pt R2FULL（GOLD p50=54.2/p90=124.9） | `_annot/spatial/` |
| ASR/teacher/tags | 4665 修复 / 25 事件 / 391 帧 | knowledge_base/ |

## 2. 自主循环（每轮固定六步）

```
LOOP:
 1. PROBE   —— 探针现状（谁在跑/写到哪/有无 DONE）：ssh Hermes/4090 + 本地 git + artifacts/
 2. CLAIM   —— 对照 §11.2 冻结表与 §14.1 任务卡，认领一个未完成标注项（不抢 B/C 角色的代码任务）
 3. EXECUTE —— 执行（发车/合并/复核/金标生产），全程产物落盘
 4. VERIFY  —— 跑验收标准（§3），产出 PASS/FAIL/NOT_RUN/DEGRADED 四态之一
 5. RECORD  —— conv 日志逐轮 + Handoff 上浮 + git commit/push（socks5 代理）
 6. GATE    —— 判断下一轮：有新债→回到 1；无债→转向使命二供给 P0
```

**探针节奏**（用户 10-05 授权）：长任务预估时长 → 定时探针 → 尾声加密探针 → 完成即推下一轮。
**监控命令**：
- 标注线：`ssh Hermes 'tail -3 ~/nba-annot/*/runner.log; ls ~/nba-annot/*/DONE'`
- 训练线：4090 `tail train log | tr '\r' '\n' | tail -1`（epoch 耗时首小时定拍）
- 主链 Gate：`ls artifacts/gates/ artifacts/runs/ 2>/dev/null`（B 角色产出门）

## 3. 验收标准（每轮 EXIT 条件）

### 3.1 标注产物（VLM 线）
- 结构：kb.framefeat.v1 全键 + zone∈vocab（含 bench/sideline）
- 硬错误：validate_framefeat.py 真实 flagged（回放豁免后）≤5%，超出→复核臂重标
- 未知纪律：读不出=unknown，抽检 10 帧零编造
- 溯源：annotator/_meta 记录 model+host；DONE 标记+progress 文件

### 3.2 金标产物（P0 小金标，对齐 §14.3 统一 Done）
- **纯人工**，模型预填只作建议且必须显式区分（demo_input 角色，禁自证准确率）
- 9 时点 × [球员身份(号码/队)、持球者、球像点、脚点]；gold 文件带 SHA + 标注者 + 冻结声明
- 负例：cut 后 holder 帧 + 遮挡帧 至少各 1
- 分母冻结：eval 键集不跨轮漂移（沿 court_v2 GOLD 纪律）

### 3.3 流程纪律
- 删除禁令：任何清理先出清单报用户
- 让路令：用户窗口用 GLM 时批处理链立即让路
- 边界：GPU 开机必须用户控制台（无 AutoDL API token）；代码主链（T2 no-bypass）不归我，不越界代改

## 4. 下一步任务队列（按 P0 优先）

| # | 任务 | 触发条件 | 预估 |
|---|---|---|---|
| 1 | flagged 复核臂 352 帧（qwen3-vl-plus 带原标注重读记分牌区） | 立即（Hermes 帧在盘） | 15min |
| 2 | **T1 小金标工具包**：9 时点标注 schema+模板+标注器页面 | 冻结 episode 前 preview 就绪 | 1-2h |
| 3 | T1 小金标量产 | B 角色冻结 episode（Top3 证据卡）后 | 2-4h |
| 4 | V1 负例金标（cut/遮挡帧） | 同上 | 0.5h |
| 5 | V2 几何 held-out 纯人工球场点/脚点 | court solver 就绪后 | 1h |
| 6 | EVENT_TAXONOMY 26→17+ 词表对齐（轻标注） | C 角色给词表后 | 0.5h |
| 7 | v5 训练发车+探针 | 用户 4090 GPU 开机令 | GPU 1.5-2h |
| 8 | 11-04 视频重采 | YT 管线可用时 | backlog |

## 5. 升级与停机条件

- flagged 复核两轮仍 >5% → 停，报用户（模型能力边界，不硬修——用户 10-05 裁定）
- B 角色未冻结 episode 超 10/6 深夜 → 主动向主 Agent/用户同步，请求冻结决策
- 任何"造数据补缺口"的诱惑 → 违反 §2.1 话语纪律，直接拒绝并上报
