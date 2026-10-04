# API 标注产出整理报告（2026-10-04）

> 范围：本对话所有"终端调用 GLM API 分析"的产出。结论：**Teacher 事件标注 97 条合格入库**，其余两条线未产出/被中断。

## 一、产出盘点（三线）

### 1. Teacher 事件标注（job_teacher_events.py）✅ 主产出

- **合格 97 条**（口径校验通过：八字段齐全），归一至 `processed/teacher_events_all.jsonl`（`kb.annotate.v1`）
- 分布：BV16THa65EMi（21）+ BV1HQhE6uEYk（30）+ BV1KyNLeoEFZ（29）+ BV1MuHk6XENg（17）——均为火箭 vs 独行侠相关视频
- 内容质量（抽验）：event 分类（paint_attack/dead_ball_reset/transition）+ key_players 依据球衣号码/记分牌 + alternatives 概率分布 + why/counterfactual 战术因果
- 1 条坏 JSON 已剔除

### 2. 风格标签（job_style_tags.py）❌ 无产出

- 任务被中断于启动阶段（并发限制 + 后台任务被停），`processed/style_tags/` 未生成
- 价值定位：为 kb_train_v2 的 18,163 条样本补 emotion 监督（当前 emotion 全空）——**重启即可续**

### 3. 双端 OSS worker（annot_worker.py）❌ 无产出

- 本地 50 任务：仅跑出 view/队列阶段即被停，`kb/annotate/results/` 0 合格、2 视频完成标记、14 错误标记（playurl/帧下载阶段撞上风控与断流）
- 云端 50 任务：未部署成功（SSH banner 限流）
- 教训：**worker 路线(逐帧调 API)与本会话 Subagent 路线撞配额**——Subagent 路线（97 条）证明更稳

## 二、已完成的整理动作

1. 97 条合格 Teacher JSON → `processed/teacher_events_all.jsonl`（统一 schema：`kb.annotate.v1` = bvid/frame/t + 八字段）
2. 坏 JSON 1 条剔除（保留原文件备查）
3. 本报告

## 三、口径对齐状态（kb.annotate.v1）

```
{schema, annotator, bvid, frame, t, event, key_players[], space_creator[],
 gravity_creator[], actual_action, alternatives[{option,probability}], why, counterfactual}
```

- 97 条已对齐此口径；后续 Zcode Subagent / 双端 worker 产出均按此校验
- 下游：`teacher_events_all.jsonl` → `build_corpus.py` 收编入向量库 → Qwen3-VL Student 训练料（路线图 #16）+ 反事实引擎（#13）

## 四、下一步（按优先级）

1. **Subagent 标注继续**（等并发窗口）：15+ 个 houdal/bili_up 帧目录，每目录 10 帧——按本轮 5 个 prompt 模板复制，预计全量 ~150 帧/轮
2. **重启 job_style_tags**（单线程+限速，补 emotion 监督）
3. 双端 worker 修复后再上（或降级为"云端跑 B站下载、标注全走 Subagent"的分工）
4. `teacher_events_all.jsonl` 入向量库 → 语料重建 → 推送
