# LP-20261004-01 · narrate=false 战术注脚融入

> 来源:主Agent eval 分桶分析(P0-5)首跑 · 基础动作桶 9.2 分(2026-10-04 03:30 run)
> 失败项:『narrate=false 事件(挡拆/空切)至少一处作为战术注脚融入』——c1-c3 中某案例扣分点

## 现象

解说只覆盖 narrate=true 的事件;无球端战术性事件(挡拆/空切/无球掩护)被完全略过,
评委 rubric 期待它们以**注脚形式**融入(不必独立成句,但要体现战术视野)。

## 提案(三选一,建议 A)

- **A. SOUL 补丁(轻)**:身份守则加一条——"narrate=false 的事件若具战术意义(挡拆/空切/无球掩护),
  以半句注脚融入相邻解说条目(如'格林借挡拆直插…'),不新增独立条目、不编造细节"
- B. kernel 层强化(重):narration 生成前显式注入 narrate=false 事件清单到 prompt 上下文
- C. 忽略(若评委判定该 rubric 项过于苛刻)

## 影响面

仅动 personality/SOUL.md(+2 行),不动内核;需回归 c1-c3 + c4/c5(全桶 10 分不回退)。
本地 fixtures: agent/eval/fixtures/;评测: Hermes `run_eval.py` 或本地 run_eval。

## 状态

- [x] 失败挖掘(分桶分析自动产出)
- [ ] 人审拍板(A/B/C)
- [ ] 固化+回归
