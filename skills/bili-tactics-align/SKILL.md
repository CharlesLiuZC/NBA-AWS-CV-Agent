---
name: bili-tactics-align
description: B站篮球战术UP主视频的三模态对齐与战术理解萃取——基于已有"五件套"资产(mp4+audio16k+frames.zip+frames_index.json+transcript.jsonl),对战术帧做GLM-4.6V深度标注(战术板/落位/跑位箭头/战术元素),把文本-图像-音频对齐成训练对,并萃取结构化战术知识单元入知识库。当需要处理安徒生织梦等5个战术UP主的100支视频、或要求"学习UP主战术理解/战术三模态对齐/战术知识入库"时使用。
---

# B站战术UP主三模态对齐(bili-tactics-align)

## 目标与定位

普通比赛解说对齐(见 `tools/mm/` + `docs/MM_ALIGNMENT_DESIGN.md`)解决"解说↔画面"一致性;
本 skill 解决**战术深度**——5 个战术教学 UP主(无球跑位/破联防/间隙理论/球商决策/训练科学)的
100 支视频是项目最稀缺的"战术理解"语料,目标是:
1. mm_tactics_pairs.jsonl:解说×战术画面 的对齐训练对(Omni-LoRA 学"讲战术时的画面感")
2. tactics_units.jsonl:结构化战术知识单元 → 知识库(knowledge_base),供解说 Agent similar_plays/战术接地

## 已有资产(勿重建!)

| 资产 | 位置 |
|---|---|
| UP主清单(5个/100支,mid+合集号) | `knowledge_base/processed/bili_catalog/up_<mid>.json` + `UP_HARVEST_CATALOG.md` |
| 单视频五件套 | OSS `oss://nba-aws/kb/bili_tactics/<bvid>/`(mp4+audio16k.wav+frames.zip+frames_index.json+transcript.jsonl);拉取 `knowledge_base/scripts/pull_bili_oss.py`;AutoDL 快照 `/root/autodl-tmp/nba_dl/bili_up/` |
| 转写文档/台账 | `knowledge_base/processed/bili_tactics/bili_<bvid>.md` + `bili_manifest.jsonl` |
| 上游管线脚本 | `knowledge_base/scripts/bili_up_pipeline.py`(yt-dlp 下载,playurl 有 v_voucher 风控勿走) |
| 已冒烟视频 | BV1abqtBoEtR(239段)/BV1CQ6zBHEZb(188段)/BV1nEkMBhEsc(96段) 三支五件套✓ |

## 管线(本 skill 脚本 `align_tactics.py`,单文件零重依赖)

**双模型分工(2026-10-04 实测定型)**:
- 标注体力活 = `glm-4.6v-flash`(官方免费档,图片理解已实测:正确识别腾讯体育转播源画面)——`--tagger` 参数
- 质量审查/复杂判定 = `glm-4.6v`(5.3 系列无额度 429;长程任务/编程/审查由 GLM5.3 主力会话承担)

```bash
# AutoDL 上(推荐,数据与 GPU 都在):
export ZHIPU_API_KEY=<key>   # 环境注入,不落盘
python align_tactics.py --bvid-dir <五件套目录> --extract-units --tagger glm-4.6v-flash
# 珍贵案例高密度: --fps 60 --dense-dir dense(60帧/秒抽帧,供 boundary-behavior skill 消费)
# 产出: 该目录下 mm_tags.jsonl / mm_tactics_pairs.jsonl / tactics_units.jsonl
# 心跳: /root/autodl-tmp/logs/mm_tactics_status.json (supervisor mm_tactics 轨道可监控)
```

三步:①frames_index.json 的场景切换帧 → tagger 战术标注(board_type/formation/tactics_elem/arrows/key_insight/info_density,系统提示内置背切/卷曲/pindown/挡拆/间隙等术语表) ②逐字稿段×最近战术帧(±窗口)对齐 ③每 ~8 段解说+画面上下文 → reviewer 萃取战术知识单元 JSON。

## 可视化标注(与渲染栈同源,不引外部新轮子)

战术视频黄金案例的"可视化理解"落到 overlay-DSL 兼容标注(与 `cv/render/overlay.py`、
roboflow supervision 渲染栈同构,决策报告已定案):
- `arrows` 字段(画面跑位箭头)→ DSL `{type: arrow, coords, color}` 可直接回放叠加
- `formation`/`court_zone` → `{type: polygon}` 区域块
- 下游训练对里画面上下文与可视化元素一一对应,"看到的箭头"与"讲出的跑位"同源对齐
- 参考:supervision(MIT, 标注层)/mplbasketball(球场绘制)/NBA Shotmaps(SVG court);
  外部无现成篮球战术板强轮子,自研 DSL 是正确路线(调研 2026-10-04 实证)

## 与主对齐管线的关系

- 画面窗口用 `±win*4`(场景切换帧稀疏,30s 固定帧规则不适用)
- 副语言:复用主管线 para_extract(F0/语速/RMS),产出后并进 pairs(本脚本留了接入位)
- 战术单元批量入 KB:合并各视频 tactics_units.jsonl → `knowledge_base/processed/tactics_kb/` → 重建向量索引

## 已知坑(上游会话实证)

- frames_index.json 键名不定(脚本已自适应 t/time/ts;帧路径自适应 frames/ 或 frames.zip 自动解压)
- transcript.jsonl 键名不定(已自适应 start/t0 + end/t1)
- 下载勿走 playurl(v_voucher 软风控),用 yt-dlp + `tools/bili_cookie_netscape.txt`
- 本地 oss2 需 `PYTHONPATH="D:/Tools/py_pkgs/rag_pkgs"`;D 盘紧张,下载→OSS→删本地
- ASR 与 LightRAG 共享 GPU;GLM 调用记得 thinking disabled + 429 退避(脚本已内置)
- 长任务挂 tmux 并打心跳,便于 supervisor 监控

## 验收标准(第一批 3 支冒烟视频)

1. mm_tags 字段完整率>95%,人工抽 20 帧战术标注正确率>80%(formation/tactics_elem 是重点)
2. mm_tactics_pairs 挂载率>60%(战术视频画面切换密,应远高于比赛转播)
3. tactics_units 每视频≥15 条,抽检 10 条战术要点与原视频讲解一致
4. 三支冒烟验收通过后 → 全量 100 支批跑(约 6min/支下载 + 2min/支对齐)
