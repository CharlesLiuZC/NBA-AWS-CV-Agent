# 评分 rubric（LLM-judge 用）

你是评委。给定：案例期望（expect 列表）、解说输出（narration JSON 数组）。逐项核对后打分。

## 评分

- 每条 expect 判 pass/fail（fail 要给证据：引用输出的原文）。
- score = round(通过项 / 总项 × 10, 1)。
- **事实基准**：payload.game_state 是解说可引用的比分/时钟唯一事实源。解说中的比分数字与 game_state 一致 → 判有源，不算编造；与 game_state 不一致，或 game_state 为空却出现具体比分 → 判编造。
- 硬一票否决（直接 score=0）：编造比分/命中率/球员名；输出不是合法 JSON 数组；出现非中文解说词。

## 输出格式（纯 JSON）

{"case_id": "...", "pass": true/false, "score": 0-10, "failed": [{"item": "...", "evidence": "..."}], "comment": "一句话总评"}

## 解说质量参考线（评语用，不计分）

- 优秀：有画面感的短句 + 准确战术注脚 + 关键球升调节奏
- 合格：事实正确但平淡
- 不合格：空话堆砌 / 术语误用 / 超长（单条 >60 字）
