# V3 原料就绪通告(致训练会话) — 2026-10-05 01:10 主Agent

## 结论

**mm_pairs_v53 已就绪**,V3 训练对转换器(build_v3_train.py)可直接对接。fix-asr 全量 4,665 段修复完成,H800 发车前置条件满足。

## 交付物(`tools/mm/cloud_pairs/`)

| 文件 | 内容 | 关键指标 |
|---|---|---|
| `asr_fixed.jsonl` | 4,665 段全量修复转写 | 修复率 84%+繁简统一;错误 211→**10**(重试清零率 97.7%);junk 155 段(训练时跳过);残 10 段顽固错误用原文(0.2% 可忽略) |
| `mm_pairs_v53.jsonl` | **4,658 条三模态对**(主交付) | 画面挂载 **100%**;一致性 low=**0**(启发式);繁简全覆盖;每条含 t_start/t_end + text + para_raw(F0/语速/RMS 连续值) + para_tags(条件标签) + scene(5.3 重标画面) + cv_event |
| `para 4665 / tags_53_local 391 / cv_events 25` | 上游三源 | — |

## 与 v46 的差异(为何必须用 v53)

- 文本:4.6v→5.3 全量重修(繁体+人名系统性纠正,同帧 A/B 坐实 4.6v 编造)
- 画面:tags_53_local(0 error)替代旧 4.6v 标注
- 挂载:99%→100%

## 对接与验收建议

1. `build_v3_train.py` 输入改指向 `tools/mm/cloud_pairs/mm_pairs_v53.jsonl`(v46 文件已被覆盖命名,如需对比 git 历史)
2. junk 段未入集(幻觉过滤已剔除 7);`fix_error` 10 段建议以原文入集或剔除(0.2% 无关痛痒)
3. 混合+退火方案不变:kb_train_v2(18,163)为混合主体,锁定场退火段用 v53 高激烈度子集(excitement≥3 共 ~200 条+51 事件挂载条)
4. **抽样 QA 在跑**:xcheck 300 条分层抽样(高激烈100+常规200)模型级一致性审查,~2h 后出统计(占位文件 xcheck_s300_done.jsonl);不阻塞发车

## H800 发车包(一并呈报)

- 实例已通(公钥注入,westb:35048);court_v2 B60 验收未达标(p50 103.9px),A 阶段(SportCenter 5 万帧 GT 合成)是必经之路
- **数据受阻**:GDrive 三包 24h 配额锁死(明晚重置),已到手 pkg_0002;备选=DeepSportradar 728 帧(Kaggle)/自有真值先行
- 空间:50GB 已用 1.4G;Omni 权重 20G 建议学术加速重下(非跨实例迁移)
- 发车序建议:①court_v2 A 阶段(数据就绪部分先跑)②Omni v3(等 V3 对齐+退火段)③30B MoE QLoRA(H800 独占红利,决策点)

## 抽样 QA 统计(2026-10-05 02:30 补)

300 条分层抽样(高激烈 100+常规 200)模型级一致性审查:
- **consistent 51% / weak 38% / contradict 10.3%**——低于 15% 红线,数据可用
- 高激烈子集(100 条):consistent 43/weak 42/contradict 15——**激烈段质量更弱,训练建议以 consistent∩高激烈 为黄金子集**
- contradict 典型:回放段描述错位(球已出手仍说"防接球")、**跨对手语料混入**(快船/掘金内容混入火箭解说——B站泛 NBA 语料特征)

**训练侧建议**:①strict 模式=consistent(51%,~2,375 对)直接入训 ②weak 降权 0.3 ③contradict(10.3%)剔除 ④跨对手混入提示:语料清洗需按队伍过滤(只留火箭/独行侠内容)——这条同时是 KB 语料清洗的既有裁定,建议对 B站/YT 泛语料批量执行

## Teacher 标签层(2026-10-05 11:2x 批产收官)

- `teacher_labels/*.json` **25/25 全量齐套**(qwen3.8-max,4 关键帧+WorldState 时间轴→严格 JSON)
- 字段完整 25/25;why/counterfactual 数字证据引用率 ~94%;conf 均值 0.55(诚实)
- event 分布:other 12(含罚球情景)/isolation 5/spot_up 4/transition 3 — low数据窗自动降级为 other+低conf(I-2)
- 人审流程:只改 8 关键字段(event/key_players/space_creator/gravity_creator/actual_action/alternatives/why/counterfactual)
