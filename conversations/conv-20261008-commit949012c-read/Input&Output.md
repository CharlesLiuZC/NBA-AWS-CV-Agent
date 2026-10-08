# Input & Output

## 用户输入

读取Github仓库中Commit 949012c里面的汇报

## 关键工具动作

- 只读核对根目录 `AGENTS.md`。
- 只读核对固定提交 `949012c1ea67535840da16bb68f03a133a748bdb` 的元数据与文件清单。
- 确认当前工作树存在大量无关改动，因此后续仅使用 `git show <SHA>:<path>` 读取固定提交快照。
- 本轮可调用工具中没有 AOCI 工具；按任务约束仅做 source-bound 提交阅读，不执行认知重建或系统级决策。

## 助手输出

已完成对固定提交 `949012c1ea67535840da16bb68f03a133a748bdb` 的 source-bound 阅读。

核心结论：该提交完成的是传球目标泄漏的人工抽检工具链，包括 H800 导出脚本、纯本地审阅 UI、操作手册，以及 6 条明确标注为 demo 的占位数据；没有提交 50 条真实模型样本、人工裁定结果或比例统计，因此不能据此认定模型泄漏已排除，也不能把起始帧 100% / 提前 0.5 秒 92.4% 定性为已验证预测能力。

固定提交证据：

- `tools/target_audit/audit_samples.json:1`：`n=6`，实际也是 6 条；`model="demo"`、`how_to_read="demo"`，ID 为 `demo_000` 至 `demo_005`，每条 note 均要求开机后替换为真实数据，没有 verdict。
- `tools/target_audit/操作手册.md:14-22`：真实流程仍需 H800 开机、用最新 checkpoint 导出 50 条并回传；`49-54` 才规定裁定后的阈值。
- `tools/target_audit/index.html:65-68,156-177`：UI 支持 inferable / unsure / label_wrong / leak_suspect 四档、localStorage 与 JSON 导出，但提交中没有真实导出结果。
- `basketjev/eval/export_audit_samples.py:47-54`：计算了 `inds=game_sample_indices(... split["test"])`，实际 `DataLoader(ds)` 未使用 `inds`。手册指定的 `decision_mm_test` 按同提交脚本设计应已是 test-only，因此严格照手册路径运行可规避混入非测试样本；但导出器本身并未执行或验证 split 约束。
- `basketjev/eval/export_audit_samples.py:73-86`：`conf` 被计算后未用于抽样；实际仅随机打乱后按正确/错误各取约一半，不存在提交说明所称的“正确/错误 × 高/低分”四象限分层。
- `tools/target_audit/操作手册.md:39-43` 把“球已飞向接球人”和“球仍在传球人手上但存在唯一合理路线”都归为 inferable；`index.html:65-68` 也只有一个 inferable 按钮。因此导出的 verdict 无法保存“识别语义”和“真正预测”子类，后续若要分口径引用，必须增加子类或二次人工标注。

阈值：inferable ≥80% 且 leak_suspect ≤5% 才可称可信，并仍需区分识别与预测；leak_suspect >15% 冻结指标并回查 `ball_rel` T0 与 `has_ball` 抖动；label_wrong >20% 修标签器；unsure 必须如实报告。5% < leak_suspect ≤15% 等中间区间没有给出明确最终裁定规则。

另一个会直接影响人工判断的静态风险：`export_audit_samples.py:108-110` 用传球人 T0 位置加上每一历史帧的 `ball_rel` 来还原整段球轨迹，而同提交的 `canonicalize.py:137-138` 表明 `ball_rel` 是相对“该帧球员位置”的偏移；传球人移动时历史球轨迹会被错画。依赖球飞行方向裁定前应修正为每帧球员位置加该帧相对偏移，并重新导出。

尚需完成：修正/明确抽样和测试集约束；导出 50 条真实样本；人工逐例裁定并导出 verdict；保留识别/预测子类；计算各档比例并按阈值决定可信、冻结回查或修标签。固定提交版 `agent/REPORT_BOARD.md` 未找到该工作项的对应汇报，故提交说明与这四个文件就是本次可核查材料。

AOCI 限制：本轮没有 AOCI 工具可调用，按任务约束仅做指定提交源码阅读，没有进行仓库全貌认知或系统级判断。
