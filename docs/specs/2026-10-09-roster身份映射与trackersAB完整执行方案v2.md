# Roster 身份映射 + Trackers A/B 完整执行方案 v2（GLM5.3-Lead + Flash 编排）

版本 v2.0 ｜ 2026-10-09 04:5x ｜ 承接：`2026-10-09-roster身份映射与trackersAB执行方案.md`（v1 技术设计）+ `2026-10-09-开源CV清单评估与Astra建议整合.md`（裁定链）
主执行模型：glm-5.3（RID-Lead）｜ 并行子 Agent：glm-5.3-flash（S1-S5）
**数据拉取已发车**（2026-10-09 04:5x，H800 nohup `data_pull.sh`：trackers clone + 主素材 4090 直连拉取 + supervision + SportsMOT 试探）

---

## 1. 目标：要做什么结果

**一句话：在不动任何主链的前提下，交付两项决赛加分资产——球员真名化身份映射（identity_map.json）与 trackers 受控 A/B 报告——且全程"换视频即可跑"（抽签后 10 分钟完成换场适配）。**

必须同时满足：
1. **identity_map.json**：本场每条球员轨迹 track_id → {team, jersey_number, player_name, confidence, evidence}，人工抽检 50 轨正确率 ≥90%、阵容外幻觉名=0、abstention 合理（号码可读但 name=null 比例 <20%）；供解说真名化+telestrator 标注消费。
2. **trackers A/B 报告**：同一 detector 转储下，现链 ByteTrack(control) vs roboflow/trackers 四候选（ByteTrack 重实现/OC-SORT/BoT-SORT/C-BIoU）的 IDF1/HOTA/轨迹断裂度/切镜 reset 对比——**默认结论=不换**，报告本身是答辩证据（我们做过受控 A/B）。
3. **换场 runbook**：10-10 抽签后 5-10 分钟完成 roster.json 替换+颜色校准+重跑映射的标准化流程（决赛现场可直接执行）。
4. **零主链污染**：不写 WorldState、不动感知链拓扑、不碰 current pointer、冻结合同零触碰；全部产物=旁路资产（Observation 级附件+离线报告）。
5. **资源纪律**：让位于⑥彩排与夜链（P0）；H800 作业只占 GPU 空窗（≤1h 推理）+ CPU 回放（1-2h）。

**"完成"的定义**：上述五条各有命令+文件+抽检证据；"prompt 写好了""数据拉了一半"不算完成。

## 2. 不可违反的约束

- 冻结令（七步令⑦）：产品链（cv/world_model/agent/aws）零代码触碰；新脚本全部落 `tools/ab/` 与 `_staging/`（旁路域）。
- unknown 不猜纪律（BasketEvent 血缘的 prompt 铁律）：读不出=null；阵容外名字=强制 null；两队同号必须颜色+号码联合定名。
- 许可红线：roboflow/trackers=Apache-2.0（可装可跑）；SportsMOT 数据仅内部评测不再分发不入训练；BasketEvent 本体不引入（思想级已吸收）。
- GLM 调用纪律：glm-5.3-flash 走 Anthropic 兼容端点（复用 `skills/pre-annotate/pre_annotate.py` 的 `call()` 双通道路由）；只读 ZHIPU_API_KEY；并发 6-7 峰值 ≤10；429 指数退避；用户窗口请求优先让路。
- H800 纪律：夜链/7 模型链优先，本方案 GPU 作业排队等空窗；远程长任务 nohup 自持；kill 用独立 ssh 调用按 PID。
- 密钥脱敏：ZHIPU_API_KEY/密码不写任何 git 文件与日志。
- 与彩排冲突：全线让位（彩排=P0，本方案可整体后移）。

## 3. Agent 拓扑与职责

### 3.1 主 Agent：RID-Lead（glm-5.3）
- 维护任务 DAG 与共享状态；给子 Agent 分配只读或明确文件范围；审核证据、处理冲突；唯一有权宣布 PASS；最终合并与上报。
- 写入范围：`tools/ab/` 跨模块接口、最终报告、任务状态。

### 3.2 子 Agent 分工（全部 glm-5.3-flash）

| 角色 | 职责 | 写入范围 |
|---|---|---|
| **S1 Flash-DataEngineer** | H800 数据/环境：确认 data_pull 结果（trackers commit/主素材 SHA/supervision）、crop 生成（detector@5fps→ByteTrack→每轨 12-16 候选帧挑 10 张清晰裁剪）、det 转储（6 评测段全 tracker 共用） | H800 `_staging` 远端 + 本地 `tools/ab/det_dump.py` |
| **S2 Flash-PromptRunner** | roster.json 组装（官方 API 取阵容+颜色校准）、GLM-flash 批量调用（v1 prompt 全文）、解析容错、后处理一致性校验、identity_map.json 产出 | `tools/ab/roster_id.py`、`_staging/roster_id/` |
| **S3 Flash-ReplayEngineer** | trackers 四候选+control 的离线回放（supervision.Detections 统一接口）、切镜 reset 合同沿用、逐 tracker 产物 jsonl | `tools/ab/track_replay.py`、`_staging/ab/tracks/` |
| **S4 Flash-Evaluator** | 3 段小金标人工协议支撑+IDF1/HOTA 计算+断裂度/ID switch proxy+报告成文 | `tools/ab/eval.py`、`docs/specs/2026-10-09-trackersAB报告.md` |
| **S5 Flash-QA** | 模 A 50 轨人工抽检协议、模 B 结果复核、消费接线验证（narrator/telestrator 读 identity_map 冒烟）、换场 runbook 演练计时 | 验收清单+`docs/roster_runbook.md` |

并行规则：S1 先行（数据是两模块共同前置）→ S2∥S3 并行 → S4 等 S3 → S5 收尾。同一文件唯一写入者；JSON 产物交接，不共享临时文件。

## 4. 步骤（先后）与时间线

```text
T0 数据确认(≤20min) ──── data_pull 结果核验: trackers HEAD/主素材字节/supervision import
        │
        ├──→ T1 crop生成(S1, H800 GPU空窗≤1h) ──→ T2 roster+GLM映射(S2, 本地+API ~1h) ──→ T6 模A验收(S5)
        │
        └──→ T3 det转储(S1, 同GPU窗口) ──→ T4 tracker回放(S3, CPU 1-2h) ──→ T5 评测报告(S4) ──→ T7 模B复核(S5)
        │
T8 收尾: 换场runbook+总报告+上卷(Led)   [全程让位彩排; 总预算≈半个工作日]
```

## 5. 每一步的 Prompt

### T0 · RID-Lead 数据确认（立即，20min）

```text
你是 RID-Lead。工作目录 D:\Desktop\NBA AWS。先读本方案 v2 与 v1 技术设计。
核验 H800 数据拉取（data_pull.log，nohup 已于 04:5x 发车）：
1) ssh -i ~/.ssh/id_h800_basketjev -p 42877 root@connect.westb.seetacloud.com "tail -20 /root/autodl-tmp/logs/night2/data_pull.log"
2) 必须确认：trackers clone 成功且记录 HEAD commit（目标钉死 e38b17a 或记录实际）；主素材 main_video.mp4 字节数>2GB 且 ffprobe 可读；supervision import OK。
3) SportsMOT 若 SSLEOF（预期内）：标记 Tier1=ABANDONED，Tier2 独立支撑，不重试。
4) 同时确认夜链/7模型链状态（GPU 是否有空窗给 T1/T3）。
产出 artifacts/quality/rid/t0_data_status.json（各源 MEASURED/NOT_RUN）；异常→按预案处置并记录，不猜。
任何一项不就绪→S1 顺延，S2 的 roster.json 组装（纯本地）可先行。
```

### T1 · S1 Flash-DataEngineer crop 生成（H800 GPU 空窗，≤1h）

```text
你是 Flash-DataEngineer。任务：为主素材生成球员轨迹裁剪图（模A）与 6 段检测转储（模B 前置）。
H800: ssh -p 42877 root@connect.westb.seetacloud.com（key ~/.ssh/id_h800_basketjev），GPU 作业必须等夜链/7模型链空窗（夜链 status 出现 m7 all_done 或 GPU util<10% 持续 10min）。
步骤（写 tools/ab/crop_gen.py 与 det_dump.py，screen 链式）：
1) detector=已迁 cv_best/ftv4_rf960_best.pt（player/referee 二类，记录 SHA）@5fps 跑主素材 main_video.mp4；
2) ByteTrack 轨迹收集→每轨均匀取 12-16 候选帧→Laplacian 方差挑 10 张→bbox pad 15% 裁剪→tar 回传本地 _staging/roster_id/crops/；
3) 评测段切分：主素材 6 段×60-120s（高位挡拆遮挡/快攻大位移/进球切镜+回放/底线发球重叠/替补干扰/随机），det 转储为 _staging/ab/dets/<seg>.jsonl（frame_idx,cls,xyxy,conf），一次转储全 tracker 复用。
manifest 必记：detector SHA/视频 SHA/fps/轨迹数/段定义。产物不清理。完成后按合同格式回报。
```

### T2 · S2 Flash-PromptRunner roster 映射（本地+API，~1h）

```text
你是 Flash-PromptRunner。任务：产出 identity_map.json。
1) roster.json：用官方 API 适配器（免签端点）取火箭/独行侠现役阵容+号码；颜色校准=取主素材 5-8 帧全景，一次 glm-5.3-flash 问两队球衣主色，人工确认后填入（0 与 00 不同号；两队同号需颜色区分）。
2) 批量调用：对 crops/<track_id>/ 10 图按 v1 方案 A4 prompt 全文调用 glm-5.3-flash（复用 skills/pre-annotate/pre_annotate.py 的 call() 双通道路由；并发6；429退避×3）。
3) 解析容错：剥```json围栏→json.loads→失败取首个{...}→仍失败记 parse_error 留原文。
4) 后处理校验（A5 全项）：名单合法性/同轨多解取高confidence/场上人数合理性/同队同号冲突/abstention率统计。
产出：_staging/roster_id/identity_map.json + report（含 abstention 率与冲突清单）。
铁律：读不出=null；阵容外=强制null；绝不猜名。
```

### T3 · S1 det 转储（与 T1 同 GPU 窗口，见 T1 步骤 3）

### T4 · S3 Flash-ReplayEngineer tracker 回放（H800 CPU，1-2h）

```text
你是 Flash-ReplayEngineer。任务：受控回放 5 个 tracker（4 候选+control）。
环境：/root/autodl-tmp/ab/trackers（commit 钉死）+ supervision 已装；写 tools/ab/track_replay.py。
固定变量（B4 矩阵）：同一份 dets/<seg>.jsonl；control=现链 ultralytics ByteTrack(bytetrack.yaml 现参数)；候选=trackers 的 ByteTrack 重实现/OC-SORT/BoT-SORT/C-BIoU 默认参数；McByte 排除。
切镜边界沿用现链 reset 合同（段内 ID 空间）；每 tracker 每段产出 tracks/<tracker>/<seg>.jsonl 并记录（tracker_name, upstream commit, config hash, det SHA, 段SHA, 耗时）。
只记录不接入；失败 tracker 标 NOT_RUN 带原因，不影响其余。
```

### T5 · S4 Flash-Evaluator 评测报告（1h）

```text
你是 Flash-Evaluator。任务：产出 A/B 报告。
1) 小金标：3 段（挡拆/切镜/发球重叠）人工打 track ID 标签协议——生成 contact-sheet 逐帧编号图（每帧一图带框号），人工 30-45min 对照填表；这是唯一人工步，提前发用户并行。
2) 指标：金标段 IDF1/HOTA（toolbox 自带）；全域 proxy=段均轨迹数/中位连续长度（断裂度）+bbox 交叠交接启发式 ID switch+吞吐延迟。
3) 报告 docs/specs/2026-10-09-trackersAB报告.md：固定变量表+逐段指标+结论三选一（不换/现状合理基线/显著优于但赛后接入）+原始数据指针。
拒绝条件自查（B6）：总体↑但切镜混乱=不换；作者 README 指标只入 upstream_reference。
```

### T6/T7 · S5 Flash-QA 双模块验收（并行收尾）

```text
你是 Flash-QA。两份验收单：
模A：抽 50 条可读号码轨迹渲染对照图（crop 原图+映射结果并排），逐条人工判对错→正确率≥90%且幻觉名=0 才 PASS；不过门→降级为号码标注并如实记录。
模B：复核 S4 报告数字可由 tracks jsonl 复算（抽 2 段重算 IDF1 对账）。
接线冒烟：narrator/telestrator 以只读方式加载 identity_map.json 跑一条样例（不改正链代码，消费侧读文件冒烟）。
换场演练：按 runbook 走一遍"改 roster.json→颜色校准→重映射"计时，≤10min 才 PASS。
```

### T8 · RID-Lead 收尾

```text
整合两模块报告+验收单 → docs/specs/2026-10-09-roster与trackersAB总报告.md；
换场 runbook 落 docs/roster_runbook.md（决赛现场直接用）；
上卷 Handoff+REPORT_BOARD（A2A）；commit（tools/ab/+docs+staging 清单，域合规）；
明确声明：主链零触碰、默认不换 tracker、BasketEvent 未训练（裁定链引用）。
```

## 6. 验收标准（怎么才算做得好）

| 维度 | 硬指标 |
|---|---|
| 模 A 质量 | 50 轨抽检正确率≥90%；幻觉名=0；abstention<20%；parse_error<3%；换场≤10min |
| 模 B 质量 | 5 tracker×6 段全量 jsonl+固定变量五元组齐；金标段 IDF1 可复算对账；结论三选一明确+拒绝条件自查过 |
| 证据链 | 每步命令+文件+时间戳；MEASURED/NOT_RUN 二态；作者指标与自测指标分列 |
| 主链安全 | git diff 产品链=零；no-bypass/回归测试不降；identity_map 为旁路附件非 FrameState 字段 |
| 资源纪律 | GPU 作业仅空窗；让位彩排有记录；H800 训练链零干扰 |
| 诚实性 | SportsMOT 失败如实标 ABANDONED；不过门如实降级；默认"不换"结论如实保留 |

## 7. H800 数据拉取清单（04:5x 已发车，data_pull.log 可查）

| 项 | 用途 | 状态通道 |
|---|---|---|
| roboflow/trackers clone（turbo） | 模 B 回放 | nohup 进行中 |
| 主素材 cctv_full.mp4（4090 直连 ~2.2G） | 模 A crop+模 B 转储 | nohup 进行中（4090 find 定位后 cat 流式） |
| supervision（basketjev env） | 回放接口依赖 | pip tuna |
| SportsMOT 篮球子集（gdown 试探 30min） | 模 B Tier1（可选） | 预期 SSLEOF，失败不阻塞 |
| ftv4_rf960/ball/ftv3 权重 | detector（已迁 mig4090/_mig/cv_best/） | ✅ 在位 |

## 8. 与既有排程的协调

- H800 GPU 轴：夜链→7 模型链（~09:35）→ **本方案 T1/T3 GPU 窗口（≤1h）** → JevOmni J1/J2；CPU 回放（T4）可与 7 模型链并行错峰。
- ⑥彩排优先级最高：彩排窗口本方案全线暂停（可中断点=每个 T 步边界）。
- BasketEvent：不训练（裁定链：功能冗余/无素材/冻结纪律）；本方案 prompt 血缘+赛后 P2-Teacher 定位已在 §1/§2 固化。
