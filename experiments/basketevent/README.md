# experiments/basketevent — BasketEvent/PlayNet 旁路 P0 线（已收官，封存登记）

> 本 README 为 2026-10-10 补写的**资产登记与损失交代**：该线 2026-10-09 的轻量产物（adapter 脚本/outputs/logs/会话日志/specs 归档）随已消失的 `_sync-main-20261009` 副本丢失且**从未入库**，本文以 `Handoff+对话记录.md` §2026-10-09(conv-20261009-0213 三节) 的权威记录为准重建。此前全仓对该权重零提及（2026-10-10 盘点实锤），本文件即其唯一登记。

## checkpoints/playnet.pt（唯一大件，1.81GB）

| 项 | 值 |
|---|---|
| 文件 | `experiments/basketevent/checkpoints/playnet.pt`（gitignore 覆盖，永不入 git） |
| 大小 | 1,813,273,995 字节（1.81GB / 1.69GiB） |
| sha256 | `179adc633166e435f19b75fa60625f3ff57c1ae45c7160d3b2c08a6cc96ea287`（2026-10-10 实算，与 Handoff 记录前缀 179adc63 一致） |
| 来源 | HuggingFace BasketEvent 官方仓（仓总量 7.28G = SAM3+Qwen2.5-VL+playnet；playnet.pt 为 Stage3 事件识别权重）；HF revision `85aaa3ce`；上游 github zhangyu2003/BasketEvent（BMVC 2026 官方实现，克隆于 `external_repos/BasketEvent`，上游提交 2026-08-22/sam3 gitlink 5dd401d） |
| 内部构成 | TimeSformer backbone（微调过）+ optimizer 态；加载校验 keys clean_match **330/330**（硬前置(b) PASS；证据 logs/keys_check.json 已丢失，见下） |
| 用途 | 2026-10-09 PlayNet P0：跳过 SAM3/Qwen 仅用 Stage3 对 0201 黄金片段做事件识别旁路推理（venv_playnet，transformers 4.51.3+torch 用户级 2.11.0+cu128） |
| 结果 | 4070 推理 1.67s/帧 → **6 EventCandidate（4 Foul + 2 Turnover，置信 0.36-0.70，gate 聚集 t=11.7-14.2s）**；按裁定**候选未获独立确认→不入选黄金回合**，EventCandidate 状态机正确工作，主链零污染（git 实测） |
| 状态 | **旁路封存**。P1 钩子（track3 Foul@11.7-13.6s 0.7023 优先复核→官方 PBP corroborate）未执行；本地重训不可行（无 35K 视频数据） |
| 去留 | 保留本地（删除需用户逐次确认）。如需复跑：从 HF 按 revision 85aaa3ce 可重下，故非不可再生，但 1.81G 且 license 缺失（见下） |

## 兄弟目录（均 gitignore，本地留存）

- `hf_cache/`（现仅 108K 元数据残留）/ `venv_playnet/`（78M 隔离环境）/ `adapter/`（仅剩 `__pycache__`，五脚本本体已丢失）

## ⚠️ 丢失清单（2026-10-10 盘点确认）

以下产物写入过 `_sync-main-20261009` 副本（路径根 D:/User/，该副本现已不存在）且**从未 commit 到任何分支**（`git log --all` 零命中），实际丢失：adapter 五脚本、outputs/（11 条轨迹+event_candidates/golden_clip3.json+sidecar）、logs/keys_check.json 等证据、conv-20261009-0213-basketevent-fusion-review 会话日志、`docs/specs/2026-10-09-BasketEvent与NBA-AWS融合评估-sync副本审计归档.md`。三份外部评估文档中仅附件2 原文路径 `D:\下载\BasketEvent x NBAAWS 融合评估与实施方案.md` 与附件1 分析内容摘录存活于 Handoff。

## License 红线

上游 BasketEvent **无 LICENSE**——仅限内部参考使用，不得再分发其权重/代码产物；本仓只登记不搬运其内容（外部克隆在 gitignore 的 external_repos/ 内）。

## 引用

- 权威过程记录：`Handoff+对话记录.md` 搜索 "conv-20261009-0213"（三节：技术分析→P0 就绪→发车收官→第三评估归档）
- 技术分析产物声明：同文件 §1415（`docs/specs/2026-10-09-BasketEvent仓库技术分析.md` 亦随副本丢失）
- 全局索引：`docs/DATA_MAP_20261008.md` 模型登记行
