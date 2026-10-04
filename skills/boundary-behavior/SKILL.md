---
name: boundary-behavior
description: 篮球视频连续帧的行为边界判定——识别"从行为A到行为B"的转变时刻、触发判定的视觉证据与相关战术上下文。两级架构:flash 免费档做逐窗行为标注(体力活),主力模型只复核候选边界(省钱保质)。当需要对战术教学视频/比赛视频做行为分段、边界证据标注、行为本体标注、或为训练数据标注"行为转变边界"时使用。
---

# 边界行为判定(boundary-behavior)

## 为什么存在(用户原话)

> "尝试让模型学会边界行为的一个判定,就是当从行为A到行为B时产生了哪些边界,从而导致一些判定"

战术 UP主 视频是黄金案例,其价值不仅在内容,还在**行为结构**:讲解→画板→回放→强调→再讲解 的转换节奏。
把"边界+证据"标出来,模型才能学会"什么时候该切换叙事方式"——这对解说 Agent 的节奏控制直接有用。

## 管线(单文件 `boundary_detect.py`)

```
高密度帧(--fps 60 抽,或复用 align_tactics 的 dense_frames)
  → 滑窗(stride=6帧,窗口≈0.1-0.2s) → tagger=glm-4.6v-flash(免费)逐窗行为标注
  → 相邻窗 changed=true → 候选边界 → reviewer=glm-4.6v 复核(is_boundary/confidence/tactics_context)
  → boundaries.jsonl {t_boundary, from, to, cue, confidence, tactics_context, reason}
  心跳 /root/autodl-tmp/logs/mm_boundary_status.json(supervisor 轨道 mm_boundary)
```

**两级架构的经济学**:flash 免费跑全部窗口;主力只跑候选边界(通常 <10% 窗口)——
60fps 密度下一个 10 分钟视频 ≈ 36,000 帧/6,000 窗,主力模型只复核几百次。

## 行为本体(默认,可 --schema 换)

讲解/出镜 · 战术板绘制中 · 比赛录像回放 · 高亮单一跑位演示 · 多人落位示意 · 箭头标注强调 · 数据/表格展示 · 转场/片头片尾

比赛视频场景换用:回合进行 · 死球/罚球 · 暂停/教练 · 回放 · 演播室 · 记分牌特写。

## 用法

```bash
export ZHIPU_API_KEY=<key>
python boundary_detect.py --frames-dir dense_frames/BVxxx --stride 6 --fps 60 --out boundaries.jsonl
```

帧文件名须含时间(`<t>s`,如 `f0123_12.30s.jpg`,与 align_tactics/ffmpeg 抽帧约定一致)。

## 与其他组件的关系

- 上游:`align_tactics.py --fps 60 --dense-dir` 产出高密度帧(该参数见 bili-tactics-align skill)
- 下游:boundaries.jsonl 的 t_boundary 切段 → mm_tactics_pairs 按段组装(边界处切分,不在行为中途截断,与副语言韵律边界同级)
- 训练侧:行为边界+cue 是 Omni-LoRA 学"叙事节奏切换"的条件信号
