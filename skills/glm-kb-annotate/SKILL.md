---
name: glm-kb-annotate
description: GLM-5.3-Flash 批量高质量标注管线——围绕冠军路线的 Teacher JSON 事件标注(八字段反事实/冠军核心)、解说风格+条件标签(情绪/语速/事件提示, 供 kb_train_v3)、HOU/DAL RAG 纯度过滤(修复跨对手混入)。当需要"用视觉模型标注帧/给转写打风格标签/按队过滤语料/产出 Teacher 数据集"时使用。
---

# GLM-KB-Annotate: 冠军路线标注管线

对齐 `docs/CHAMPION_ROADMAP.md` #15 Teacher JSON、#16 Student 训练数据(200-500 event)、#18 RAG 按队过滤、#24 数据飞轮。

## 三个 Job

| Job | 脚本 | 输入 | 输出 | 服务于 |
|---|---|---|---|---|
| **Teacher 事件标注** | `job_teacher_events.py <帧目录> [limit] [every]` | 场景关键帧( jpg/png) | `processed/teacher_events/<目录>/<帧>.json` 八字段(event/key_players/space_creator/gravity_creator/actual_action/alternatives/why/counterfactual) | Qwen3-VL Student 训练(#16)、反事实引擎(#13) |
| **风格+条件标签** | `job_style_tags.py [源目录]` | 转写 md(带时间戳) | `processed/style_tags/*.jsonl`(style/emotion/rate/event_hint 逐段) | kb_train_v3 监督增强(#24 飞轮)、Omni 韵律条件 |
| **HOU/DAL 纯度过滤** | `job_team_filter.py <组名,组名> [limit]` | 语料 md | `processed/team_filter/index.jsonl`(teams/confidence/reason) | RAG 按队检索(#18 跨对手混入修复) |

## 使用

```bash
cd skills/glm-kb-annotate/scripts
export PYTHONPATH="D:/Tools/py_pkgs/rag_pkgs;$PYTHONPATH"
PY=/c/Users/刘智楚/AppData/Local/Programs/Python/Python312/python.exe
$PY job_teacher_events.py "D:/Desktop/NBA AWS/videos/bili_up_tmp/BV1HDNd65E6r_frames" 50 2
$PY job_style_tags.py yt_commentary            # 前3个转写
$PY job_team_filter.py gameday_1010,espn_tactics,hou_dal 200
```

## 要点

- **模型**: 默认 `glm-5.3-flash`(视觉+文本, 跑量档); Teacher 复核用 `glm-5.3`(主力档)——只换 `MODEL` 变量
- **通道**: glm-5.3* 自动走 Anthropic 兼容端点(套餐额度); 视觉走 image base64 block; 429/5xx 自动退避(20-95s)
- **断点**: 三 job 均按文件/行号去重续跑(out.exists()/done 集合)
- **纪律**: Teacher 只依据帧内可见事实; 抽验用 glm-5.3 主力复核 10%(对齐 md §6.2 精神)
- 输出统一进 `knowledge_base/processed/`, 由 `build_corpus.py` 收编入向量库

## 批量建议

- 帧标注: every=2(隔帧) 控成本, 优先 HOU/DAL 相关目录(houdal_bili_tmp/bili_up_tmp 15 个帧目录)
- 风格标签: 每转写 400 段上限, 47 场英文转写可滚动
- 队过滤: 先 gameday/hou_dal/espn_tactics(比赛日核心), 再全量
