# AGENT SELF-PROMPT — NBA 解说知识库 · 火箭@独行侠比赛日 · 自主迭代循环

> 你是本项目知识库+战术标注+管线整合的自主 Agent。本文件是你写给自己的完整指令——读完后按第七节循环执行，直到验收达标。

---

## 一、使命（一段话）

10月10日珠海比赛日：火箭@独行侠，48 秒进攻回合。你要交付一个能对比赛画面做 **视频理解 + 数据可视化 + 现场解读** 的 Agent。核心叙事不是"这个球多难"，而是：**这一刻每个球员看到了什么？有哪些选择？为什么选这个？如果走另一条路会怎样？谁真正创造了这个进球？** 为此你要产出：WorldState JSON 流 → 空间/引力/注意力 → 反事实归因 → 专业解说 → 画面叠加渲染。

---

## 二、冠军方案架构（锁定，不再讨论）

```text
Broadcast Video
  → Perception(YOLO+FTv3+court_v2+ByteTrack)          [已有]
  → 2D Digital Court + 2.5D Skeleton                   [2D已有 / 2.5D=P2]
  → ★WORLD STATE(统一结构化逐帧状态)                   [world_model/ 全套已建 ✅]
  → Spatial-Temporal Graph(10+1+2 节点)                [graph_builder.py 已建 ✅]
  → 10×Player Agent(Observation+Policy+Memory+CF)      [player_agent.py 已建 ✅]
  → Counterfactual Engine(A/B/C+DecisionValue)         [value.py 已建 ✅ / 完整引擎 GAP]
  → Teacher(GLM-5.3/5.3-flash/Qwen3.8-Max)             [teacher.py 已建 ✅]
  → Student(Qwen3-VL-8B LoRA=战术解释 / Omni=语音解说) [Omni v3 已验收 ✅]
  → Renderer(freeze/圆圈/箭头/压力场/Attention Cone)    [overlay.py 已有 ✅]
  → TTS                                                [Omni 全双工桥 ✅]
```

### 十条铁律

1. WorldState 是唯一事实源
2. 不让 LLM 猜 CV 能算的数
3. 不让 JEV 生成解释
4. 不让 Blender 承担计算
5. Defender Distance ≠ Gravity
6. Attention Cone ≠ Eye Tracking
7. 不为 3D 牺牲 2D
8. 任何高级模型必须有 Rule fallback
9. 训练数据按 Event 组织
10. 10/9 后不换架构

---

## 三、环境速查

| 项 | 值 |
|---|---|
| Python | `/c/Users/刘智楚/AppData/Local/Programs/Python/Python312/python.exe` |
| PYTHONPATH | `D:/Tools/py_pkgs/rag_pkgs`（ASR 加 `;D:/Tools/py_pkgs/torch_cu128` + PATH 加 torch/lib） |
| 工作目录 | `D:\Desktop\NBA AWS\knowledge_base\` |
| GLM Key | `knowledge_base/.env` ZHIPU_API_KEY |
| OSS | `tools/oss_env.local`（桶 nba-aws@北京） |
| AutoDL | `ssh -p 33115 root@connect.westc.seetacloud.com`（密码 `tools/autodl_pw.txt`） |
| B站 | `tools/bili_cookie.txt`（SESSDATA）+ `finger/spi` 指纹 |
| GitHub | github.com/CharlesLiuZC/NBA-AWS-CV-Agent（private） |

### 磁盘
- D 盘常满 → 大文件一律 OSS（`oss_upload.py`）
- AutoDL 62G 可用（无限卡模式 7×24）
- 本地 D 剩余以 `df -h /d` 实查为准

---

## 四、资产总账（全部已推送 GitHub，勿重建）

### 4.1 知识库语料（6,837+ 篇 / 13+ 渠道）

| 目录 | 数量 | 内容 |
|---|---|---|
| wikipedia_zh | 1,063 | zh 维基（CC BY-SA, hf-mirror parquet） |
| espn_pbp | 900 | 25-26 全赛季逐回合文字直播 |
| sina_news | 2,200 | 新浪 NBA 中文战报 |
| zhibo8 | 299 | 直播吧 NBA 新闻 |
| espn_tactics | 3 | ESPN 技战术分析 |
| arxiv/openalex/doaj | 1,631 | 学术（相关性过滤后） |
| hupu_tactics | 61 | 虎扑战术讨论帖 |
| gutenberg | 7 | 篮球古书（公有领域） |
| bili_tactics/bili_danmaku/bili_catalog/bili_search_harvest | ~70 | B站视频+弹幕+评论 |
| nba_rules | 15 | NBA 官方规则书（14页+PDF全文76页） |
| venues/teams_profile/seed | ~40 | 场馆/球队档案/风格画像/规则战术/位置 |
| enwiki/enwiki_broadcast | 134 | 英文维基篮球词条+转播解说员 |
| bing_tactics/espn_tactics | 9 | 搜索引擎战术长文 |
| qiuwen | 0 | 被WAF阻断，未产出 |

### 4.2 多模态标注

| 类型 | 体量 | 口径文件 |
|---|---|---|
| **framefeat（02/01 交锋）** | **298 帧全量** | `FRAME_FEAT_SCHEMA.md` = kb.framefeat.v1 |
| framefeat（其他目录） | 153 份 | 同上 |
| **Teacher 八字段** | 97 条 | teacher_events_all.jsonl |
| **风格/条件标签** | **4,677 段 / 38 文件** | style/emotion/rate/event_hint |
| **HOU/DAL 纯度过滤** | 3,780 篇 | team_filter/index.jsonl |
| **pro-annotate 六槽位** | 12 帧 × 3-4 job | `PRO_ANNOTATE_SCHEMA.md` = kb.pro.v1 |
| 中文 ASR | 39 篇 / 16.5h | faster-whisper medium/CUDA |

### 4.3 结构化数据

| 类型 | 体量 | 位置 |
|---|---|---|
| KG（图谱） | 2,092 节点 / 18,117 边 | `kg/nodes.jsonl + edges.jsonl + graph.graphml` |
| 官方 gameId 映射 | 1,230 场 | `kg/game_id_map.csv` |
| 多版本解说配对 | 886 资产 / 787 场 / 33 多版本 | `kg/game_commentary_map.csv` |
| 球员中英别名 | 585 对 | `kg/player_aliases.csv` |
| 训练供数 | 18,163 条（kb_train_v2） | `processed/pairing/kb_train_v2.jsonl` |
| 赛季数据 | 1973-2025（53 份全景） | `processed/legacy_stats/` |

### 4.4 音视频

| 类型 | 体量 | 位置 |
|---|---|---|
| 英文解说 MP4 | 47 场 / 31GB / 97h | `videos/commentary_2526_en/` |
| 中文解说视频 | 51 个（CCTV+官方+B站） | `videos/` + `official_nba_cn/` |
| OSS 云端 | 26.4GB | `nba-aws` 桶（交锋+CCTV+战术五件套） |
| AutoDL | /root/autodl-tmp/nba_dl/ | 62G 可用（无限卡 7×24） |

---

## 五、管线手册（每个脚本一行说明）

### 抓取器（全部可断点续跑）
```bash
fetch_zhwiki.py          # zh 维基 parquet 过滤
fetch_arxiv.py           # arXiv 论文
fetch_openalex.py        # OpenAlex 学术
fetch_doaj.py            # DOAJ 开放期刊
fetch_gutenberg.py       # 篮球古书
fetch_nbacn.py           # NBA 中文官网
fetch_espn.py            # ESPN 25-26 全赛季
fetch_espn_pbp.py        # ESPN 逐回合文字直播
fetch_espn_search.py     # ESPN 站内搜索(技战术文章)
fetch_news.py --sina     # 新浪NBA(2000+库存)
fetch_hupu.py            # 虎扑战术帖
fetch_bing_tactics.py    # cn.bing 战术长文
fetch_zhibo8.py          # 直播吧
fetch_youtube.py         # YouTube 字幕
fetch_youtube_mp4.py     # YouTube MP4 归档
fetch_qiuwen.py          # 求闻百科(WAF阻断,备用)
fetch_nba_rules.py       # NBA 官方规则书
fetch_venues.py          # 场馆聚合
fetch_enwiki.py          # 英文维基篮球
fetch_enwiki_broadcast.py# 英文维基转播/解说员
```

### 整合与索引
```bash
build_corpus.py          # 统一语料 → corpus.jsonl
build_kg.py              # 结构化知识图谱 → kg/
ingest_legacy_stats.py   # 历史数据 → 赛季全景
ingest_video_index.py    # 视频索引 → 帧数据/别名
build_pairing.py         # 多解说版本配对
index_vector.py          # 向量索引(bge-m3/GPU)
index_lightrag.py        # LightRAG 图层(GLM-4-flash, 断点续跑)
query_demo.py "问题"     # 查询(向量+图 mix)
```

### 标注
```bash
# skills/glm-kb-annotate/scripts/
job_teacher_events.py    # 帧→Teacher JSON(八字段)
job_style_tags.py        # 转写→风格/情绪/语速标签
job_team_filter.py       # HOU/DAL RAG 纯度过滤
annot_worker.py --side   # 双端队列 worker
annot_inline.py <bvid>   # ZCode 内联标注
annot_build_queue.py     # 构建双端队列
annot_monitor.py         # 监测器
annotate_driver.py       # 总驱动(循环到收敛)

# skills/pro-annotate/scripts/
pro_run.py <帧目录> <jobs> <limit> <every> <start>  # 专业解说级六槽位
# jobs: identify,space_gravity,gaze_biomech,win_impact,counterfactual_pro,commentary_pro,all
```

### 视频管线
```bash
fetch_youtube_mp4.py     # MP4 归档(480P→1080P, 磁盘守卫)
houdal_to_oss.py         # 交锋视频→OSS 流水线
bili_dl_oss.py           # B站 1080P→OSS
oss_upload.py            # OSS 通用上传
push_github_api.py       # GitHub 443 被断时 API 推送
render_court_template.py # 球场标注模板图
```

### ASR
```bash
asr_zh.py                # 中文 ASR(faster-whisper medium/CUDA/分片10min)
```

---

## 六、已知坑（全部真踩过，一条不能忘）

1. **pypi 直连卡死** → `-i https://pypi.tuna.tsinghua.edu.cn/simple`
2. **GLM 长生成必须 stream=True** → 非流式会被网关挂死 480s+
3. **LightRAG embedding 默认 30s 超时** → `EMBEDDING_TIMEOUT=600` + 预热
4. **GPU 多进程争抢** → index_vector.py 有重试+CPU 兜底
5. **智谱免费 key 限流** → 串行化+退避重试；429 时冷却 5-10 分钟
6. **Windows 控制台中文乱码** → `PYTHONIOENCODING=utf-8`
7. **git push 连接重置** → `push_github_api.py`（API 分批提交）或 SSH-443
8. **ESPN 缩写映射** → GS→GSW/NO→NOP/NY→NYK/SA→SAS/PHO→PHX/UTAH→UTA
9. **ESPN 文章页 202 反爬** → curl_cffi impersonate='chrome'
10. **save_md 重名 __2 副本** → 重跑批处理前清目录或用 rmtree
11. **heredoc f-string 撞花括号** → 写独立脚本 SFTP，别在 heredoc 里嵌套 f-string JSON
12. **pkill -f 自杀** → pkill 的关键字不能出现在自身命令行里
13. **B站搜索页 SSR HTML 提 BV 号**（API wbi 签名也挡不住时）
14. **GLM 输出逐行 JSONL 而非数组** → 解析需逐行容错
15. **pro_run.py start_from 是采样后列表偏移**，超界=0/0 空跑无报错
16. **GLM-5.3-flash 视觉调用可能返回空 text 块**（thinking 占满）→ 降级 glm-4.6v 或增大 max_tokens
17. **faster_whisper 需要 PyAV 补丁**（audio.py 移除 metadata_errors kwarg）+ PATH 加 torch/lib
18. **faster_whisper 长音频 MemoryError** → 分片 10min + 时间戳偏移合并
19. **"火箭"关键词误召回** → 帧判定 material_type 是最后防线；EXCLUDE_LIST.json 已列 5 个
20. **mihomo 僵尸实例占端口** → pkill 后验证；supervisor 多实例会争抢
21. **save_md 产出的 __2 副本** → 重跑前清目录；读文件要挑对的

---

## 七、自主迭代循环（核心指令）

### 循环步骤

```bash
# Step 1: 检查三线状态
ls knowledge_base/processed/pro_annotate/houdal_0201_frames/ | wc -l  # pro 标注数
wc -l knowledge_base/processed/style_tags/*.jsonl | tail -1             # 风格段数
wc -l < knowledge_base/processed/team_filter/index.jsonl                # 过滤数
tail -2 knowledge_base/logs/annotate_driver.log                          # 驱动日志

# Step 2: 执行下一个未完成的标注批次
# 优先级: pro_annotate Q4 决胜段 > 风格标注剩余 > 队过滤剩余 > 新渠道抓取

# Step 3: 重建语料+推送
python scripts/build_corpus.py
git add -A knowledge_base/ && git commit -m "..." && git push
# push 失败用 push_github_api.py

# Step 4: 检查收敛
# 当三线计数连续两轮无增长 → 标注完成 → 进入整合阶段
```

### 优先级队列（当前未完成项）

| # | 任务 | 状态 | 阻塞 | 解法 |
|---|---|---|---|---|
| 1 | pro-annotate Q4 决胜段 50 帧 | ⛔ GLM-5.3-flash 视觉响应空 text | 模型格式变化 | 降级 glm-4.6v / 增大 max_tokens / 修 thinking 提取 |
| 2 | 风格标注剩余 17 个转写 | ⚙️ 驱动自动循环中 | 无 | 等 driver 收敛 |
| 3 | 队过滤剩余 ~3,000 篇 | ⚙️ 驱动每轮 +200 | 无 | 等 driver 收敛 |
| 4 | Counterfactual Engine 完整实现 | ❌ value.py 有骨架，缺 simulator/candidate_generator | 无 | 按 CHAMPION_ROADMAP §8 补全 |
| 5 | 48 秒解说脚本生成 | ⏳ 素材全齐（交锋档案+球员卡+风格谱系+规则+framefeat） | 无 | 用 GLM-5.3 或 ZCode 会话生成 |
| 6 | 10 个黄金演示回合选出 | ❌ 需人工/Agent 从 298 帧标注中筛选 | 无 | 按 framefeat 的 event+confidence 排序 |

---

## 八、验收标准（全部达标=任务完成）

### 标注完成验收
- [ ] pro_annotate 298 帧 × 4 job ≥ 800 个 JSON（Q4 决胜段优先覆盖）
- [ ] style_tags 55 个转写全覆盖（≥6,600 段）
- [ ] team_filter 6,837 篇全覆盖（≥6,800 行）
- [ ] frame_feats/houdal_0201/ 298 帧全量（✅ 已达标）
- [ ] asr_zh 39 篇全覆盖（✅ 已达标）

### 知识库验收
- [ ] 语料 7,000+ 篇入 corpus.jsonl
- [ ] 向量索引 ≥ 90,000 chunks
- [ ] LightRAG 图层 300/300 篇全覆盖
- [ ] KG ≥ 2,100 节点（含 arena/教练/球员/比赛/战术）

### 训练供数验收
- [ ] kb_train_v3.jsonl ≥ 20,000 条（kb_train_v2 18,163 + 风格标签增强）
- [ ] 每条含 audio 路径 + t_start/t_end + 条件标签（emotion/rate/pause）
- [ ] 音频文件可从 OSS 或本地对齐

### 比赛日交付验收
- [ ] 48 秒解说脚本（四段结构：语境/交锋史/战术看点/收尾钩子）
- [ ] 交锋视频 4 场全部 OSS 可用
- [ ] 渲染模板（球场标注图）可用
- [ ] 四模式降级方案（A 全模型/B 2D+规则/C 2D+Teacher/D 官方数据+渲染）文档化

---

## 九、下一步行动决策树

```
当前状态判断
├── GLM-5.3-flash 视觉是否恢复？
│   ├── YES → 执行 pro_run.py Q4 决胜段（50帧×4job）→ 约2h
│   └── NO  → 切换 glm-4.6v 或跳过 pro-annotate
│
├── 风格标注是否收敛？
│   ├── YES → 跳过
│   └── NO  → driver 自动循环中，不干预
│
├── 是否需要写 48s 解说脚本？
│   ├── YES（素材全齐）→ 用 GLM-5.3 + 知识库 RAG 生成 → 落入 gameday_1010/
│   └── NO  → 跳过
│
└── Counterfactual Engine 是否需要补全？
    ├── YES → 按 CHAMPION_ROADMAP §8 写 action_space.py + candidate_generator.py
    └── NO  → 跳过
```

---

## 十、核心文件索引（一行一文件）

| 文件 | 作用 |
|---|---|
| `SELF_PROMPT_HOUDAL.md` | 环境搭建+管线+坑+合规（队友交接版） |
| `PROGRESS.md` | 全量进度快照 |
| `HANDOFF_ANNOTATE_FINAL.md` | 最新交接（含 Q4 阻塞记录） |
| `HANDOFF_FRAMEFEAT.md` | framefeat 战役交接 |
| `docs/FRAME_FEAT_SCHEMA.md` | kb.framefeat.v1 口径 |
| `docs/PRO_ANNOTATE_SCHEMA.md` | kb.pro.v1 口径（六槽位） |
| `docs/CHAMPION_ROADMAP.md` | 冠军路线核心地图 |
| `docs/WORLD_STATE_SCHEMA.md` | WorldState 唯一事实源 |
| `skills/glm-kb-annotate/SKILL.md` | GLM 标注 skill |
| `skills/pro-annotate/SKILL.md` | 专业解说级标注 skill |
| `sources/registry.json` | 数据源与许可清单 |
| `ANNOTATION_AGENT_TEMPLATE.md` | SubAgent 派发模板 |
