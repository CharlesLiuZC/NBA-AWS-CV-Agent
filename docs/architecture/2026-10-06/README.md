# docs/architecture/2026-10-06 — 只读架构评估产物总索引

> 快照 `HEAD f4274ee0`（2026-10-06 16:42）｜ 全程只读（未跑 pytest / CDK synth / 视频推理 / 云端 invoke）
> 本目录由**两个并行会话**在同一小时内产出，索引已合并；本 README 于 17:43 写入，若此前存在另一份 README 请以本文件为准并按需补回条目。
> 前一日产物见 `../2026-10-05/`（其"未入库"结论已被 10-06 提交推翻，修正记录在 `../2026-10-05/architecture-health-report.md`）

## A. 结构性评估（架构评估会话）

| 文件 | 内容 | 规模 |
|---|---|---|
| `01-evidence-base.md` | 读了什么、证据分级、可信度口径 | 199 行 |
| `02-drift-since-1005.md` | 距 10-05 健康报告的 20 小时 / ~180 commit 漂移：4 条已失效、1 条扩大、3 条仍成立 | 130 行 |
| **`03-structural-problems.md`** | **本轮主交付：7 个"会不会让你输"的结构性问题**（页面缺位、pass window 单一卖点与几何误差预算、降级阶梯共享地板、算力与网络未验证、official 默认关闭 vs 重点呈现、搁浅资产、治理开销） | 524 行 |
| `04-upgrade-recommendations.md` | U1-U10 升级建议（改什么/为什么/怎么做/代价/与 T 卡关系/验收判法） | 878 行 |
| **`05-decisions-pending.md`** | 四项不可逆决策 + **已裁定进度**：裁定 A1（页面为主，新增 T12+V11）、裁定 D1+D4（停 Omni v5、10/10 用 Polly、批准 BP-5 攒批）；B/C 刻意延后待实测 | 293 行 |
| `06-unverified-and-conflicts.md` | 材料矛盾、材料未提及、必须实测的假设、本轮自身的诚实账 | 22.9 KB |

## B. 代码级问题清单与架构图（架构可视化会话）

| 文件 | 回答的问题 | 建议读者 |
|---|---|---|
| `architecture-issues.md` | **本轮存在的代码级问题**：A1-A8 架构阻断 / T1-T8 真相纪律 / D1-D9 口径冲突 / R1-R10 交付风险 / S1-S6 安全 / U1-U7 未核验；末尾附与 01-06 的分工、裁定 A1/D1 生效后的重排 | 三条线 owner 派工 |
| `system-model.evidence.md` | 每个节点与边的 file:line、置信度，以及**哪些是亲手验的、哪些是子代理报告待复核** | 质疑某条结论时 |
| `lines-of-code.md` | 项目体量：自有代码 ≈3.5 万行（Python 27,457 非空非注释）vs 仓库 319 万行，按模块与语言拆分 + 复算命令 | 排期与投入判断 |
| `overall-four-planes.dot/.svg` | 系统是什么、四平面边界、现状 vs 目标态 | 第一张给人看的图 |
| `main-chain-bypass.dot/.svg` | `make_demo.py` 每一跳是否满足 no-bypass（含 guard 实跑结果与盲区） | B 线（T2/T5） |
| `module-cv.dot/.svg` | 感知层组件、全部阈值、权重依赖 | B 线 |
| `module-world-model.dot/.svg` | 14 个文件的两条链、5 个 writer、合同缺口 | B 线（A 线评审） |
| `module-intelligence-gap.dot/.svg` | 方案要求 vs 现有零件逐项对照（WindowRace/Claim/Director） | A 线 |
| `module-agent-narration.dot/.svg` | 生产 LLM 链 vs 未接线的 hero 子系统、四工具与 §9.2 的差距 | C 线 |
| `module-kb-flywheel.dot/.svg` | 双层 RAG 的离线本质、标注服务、黄金链路飞轮、运维与机器绑定 | C 线 + 运维 |
| `module-aws-delivery.dot/.svg` | CDK 3 栈、worker 真相、`bus/` 无人写、CI 区域与账号冲突 | A 线（T8） |
| `constraint-gates-vocabulary.dot/.svg` | 四类话语 → 12 claim → 5 verdict → G0-G7 → 四模式 → ADR 的宪法层 | 渲染层与答辩稿共同引用 |

## C. 阅读顺序

1. `03-structural-problems.md` 问题 1-7 —— 先知道会怎么输；
2. `overall-four-planes.svg` —— 建立边界；
3. `main-chain-bypass.svg` + `module-world-model.svg` —— 看真相链断在哪；
4. 按认领模块看 `module-*.svg`；
5. `architecture-issues.md` 取代码级待办，`04-upgrade-recommendations.md` 取处置方案；
6. 写解说/画图层前对照 `constraint-gates-vocabulary.svg`；
7. 派工引用编号时**必须带命名空间**：`05` 的 A1/D1 是裁定选项，`architecture-issues.md` 的 A1/D1 是问题编号，二者无关。

## D. 重新生成图

```bash
DOT="/c/Program Files/Graphviz/bin/dot.exe"   # Graphviz 16.1.0（winget 安装，哈希已验证）
cd "docs/architecture/2026-10-06"
for f in *.dot; do
  "$DOT" -Tcanon "$f" >/dev/null || { echo "PARSE FAIL $f"; continue; }
  "$DOT" -Tsvg "$f" -o "${f%.dot}.svg"
done
```

刷新事实基线（仓库是移动靶，绝对数字都是瞬时值）：

```bash
git log -1 --format='%h %ad' --date=iso && git ls-files | wc -l
D:/anaconda3/python.exe world_model/no_bypass_guard.py; echo "exit=$?"
grep -rn "us-east-1\|ap-southeast-1" aws/cdk/app.py .github/workflows/*.yml
```

## E. 已知限制

- 只交付 SVG（PNG 仅用于目视校验中文与版式，写在系统临时目录不入库）。
- 图内证据以节点标签文本形式给出，**没有**结构化 `sourceRefs` 字段 → 不能直接进 CI 溯源门。
- `constraint-gates-vocabulary.dot` 画的是**应然约束**（文档声明），不是已实现状态。
- 两份报告在同一目录、同一小时内产出，条目存在有意重叠（页面缺位 / official 默认关闭 / claim 未接线三处互相印证），未做去重合并。
