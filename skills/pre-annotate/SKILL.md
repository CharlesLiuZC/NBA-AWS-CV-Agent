---
name: pre-annotate
description: 围绕 NBA×AWS 赛题四环节的高质量预标注器——ASR文本修复(繁简/人名/幻觉)、解说-画面一致性L2交叉审查、事件候选段落预标注(给CV管线缩小检测范围)。flash 免费档跑量+主力复核的两级经济学。当需要修复解说转写质量、审查训练对一致性、或为 CV 事件检测做预筛时使用。
---

# 高质量预标注器(pre-annotate)

## 模型路由实况(2026-10-04 06:45 起 Coding Plan 走 Anthropic 端点全通,旧"4.6v-flash 免费档"表作废)

| 模型 | 状态 | 用途 |
|---|---|---|
| glm-5.3-flash | ✅ Anthropic 端点全通(文本+图像) | 默认跑量模型(fix-asr/event-cand/cross-check) |
| glm-5.3 | ✅ Anthropic 端点全通 | 抽检 10% 复核/终审(--model 覆盖) |
| glm-4.6v | ✅ 有额度(v4 按量端点) | fallback |
| glm-4.6v-flash | ⚠️ 已退役 | 仅脚本兜底保留 |

统一读 `ZHIPU_API_KEY` 环境变量;端点铁律与 A/B 结论见 AGENTS.md §四·五广播令。

## 三个子命令(对应赛题环节)

### 1. fix-asr → narrate 环节数据质量
修 ASR 三坑:繁→简(whisper medium 对 CCTV 产出繁体)、人名热词纠错(内置两队 roster)、
幻觉废段标记(junk=true,后续 mm_align 直接跳过)。产出 asr_fixed.jsonl 替代原 asr 重跑对齐。

### 2. cross-check → narrate"解说与画面准确同步"的量化保障
对 mm_pairs 挂画面子集做 L2 交叉审查(设计文档 §三):文字 vs 画面标注,
verdict ∈ consistent/weak/contradict + reason。**contradict 子集训练时剔除**——
这是把"确保解说内容和画面高度一致"从启发式升级为模型判定。

### 3. event-cand → analyze 环节预筛
从 30s 画面标签序列推断事件段落(game_start/halftime/timeout/replay/studio_segment/game_action),
game_action 段交给 CV 管线精细检测——**演播室:比赛≈2:1 的洞察产品化**,CV 检测范围缩 3-5 倍。

## 用法(AutoDL)

```bash
export ZHIPU_API_KEY=<key>
python pre_annotate.py fix-asr --asr datasets/pairs/cctv_dal_hou_asr.jsonl --out datasets/pairs/asr_fixed.jsonl
python pre_annotate.py cross-check --pairs datasets/pairs/mm_pairs.jsonl --out datasets/pairs/xcheck.jsonl
python pre_annotate.py event-cand --tags mm/tags.jsonl --out datasets/pairs/event_cand.jsonl
# 心跳 /root/autodl-tmp/logs/preannot_<sub>_status.json(supervisor 轨道)
```

## 与其他 skill 的关系
- 上游:`bili-tactics-align`(画面标注)/ `tools/mm/vlm_scene_tag.py`(比赛画面标注)
- 下游:asr_fixed → mm_align 重跑;xcheck verdict → 训练对过滤;event_cand → CV 管线(ftv4/事件检测)范围裁剪
- 5.3 系列充值后:`--model glm-5.3 --thinking '{"type":"low"}'` 直接替换(接口兼容,thinking 不可 disabled)
