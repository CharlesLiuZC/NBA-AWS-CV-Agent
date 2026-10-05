---
name: pro-annotate
description: 专业解说级画面标注——以"解说员+战术大师"双身份对比赛帧产出 kb.pro.v1 六槽位标注(球员识别/空间场与高斯引力/生物力学视线锥/胜率影响计算/反事实隐藏贡献归因/冠军叙事解说)。当需要"深度赛场级标注/反事实归因/引力与空间/胜率影响/专业解说生成"时使用。
---

# Pro-Annotate: 冠军级画面标注体系

对齐 BROADCAST CODE 12 官方三数据(xFG/Gravity/Leverage) + 冠军手册 P1 核心(Attention Cone/Gravity Proxy/Counterfactual/Hidden Contribution HCV) + `world_model` 词汇表。

## 口径

`docs/PRO_ANNOTATE_SCHEMA.md` = kb.pro.v1(kb.framefeat.v1 超集 + 六槽位):
1. **identify** — 记分牌读数 + 球员识别(号码→人→体型→风格提示, 注入两队数据卡)
2. **space_field** — 空间=无球无人之地; 每球员=高斯影响源; **动量方向丢失身后影响力**
3. **gaze_biomech** — 骨骼生物力学: 身体朝向/头部注视/注意力锥(±35/60/90, 非eye tracking)/负荷
4. **win_context** — 确定性计算: 剩余回合数=剩余秒/14.6, 分差≤5+末5分钟=clutch, 3分跨越2回合时间账
5. **counterfactual_pro** — 冠军核心: hidden_contributor 隐藏贡献者(引力吸引/空间制造/调度)+归因链
6. **commentary_pro** — 冠军叙事模板(§25): 冻结→三条路→弱侧无球者→空间打开→实际选择→"真正创造者"

## 使用

```bash
cd skills/pro-annotate/scripts
export PYTHONPATH="D:/Tools/py_pkgs/rag_pkgs"
PY=/c/Users/刘智楚/AppData/Local/Programs/Python/Python312/python.exe
$PY pro_run.py "D:/Desktop/NBA AWS/videos/houdal_0201_frames" identify,counterfactual_pro 8 1 0
# 参数: 帧目录, job列表(或all), 帧数, 步长, 起始偏移
```

- 每帧每 job 一次 GLM-5.3-flash 视觉调用, 输出 `processed/pro_annotate/<目录>/<帧>__<job>.json`
- 断点: 输出文件存在即跳过; `identify` 结果自动注入后续 job 作上下文(链式)
- 知识库上下文自动注入: 两队号码表+数据卡+风格画像+规则术语(pro_common.kb_ctx)
- win_impact 的回合数/leverage 为确定性计算(不靠模型猜)

## 双身份 Prompt 设计

- **解说员**: 冠军手册 §25 叙事模板——"暂停。持球人面前有三条路……真正创造这个进球的不只是投篮人"
- **战术大师**: Gravity=实际防守关注−预期关注(勿用防守距离冒名); Attention Cone=Probabilistic(勿称 eye tracking); 动作空间=持球8类/无球7类/防守7类

## 批量策略

- 优先 02/01 火箭vs独行侠真实交锋(298 帧 35s 间隔, `videos/houdal_0201_frames/`)
- 顺序: identify → counterfactual_pro → commentary_pro(链式注入) → space_gravity → gaze_biomech → win_impact
- 断点续跑; 429 退避; 每帧每 job 一次调用控成本
