# NBA 解说知识库（NBA Commentary Knowledge Base）

为 NBA×AWS 黑客松"AI 篮球解说"方向构建的本地知识库：**多源公开语料爬取 → 统一语料 → 双层索引（全量向量 + LightRAG 知识图谱）→ 风格化解说查询**。

## 四个知识域

| 域 | 内容 | 主要来源 |
|---|---|---|
| A 文献 | 战术/基础概念：书籍、论文、期刊 | Gutenberg 公有领域古书、arXiv、OpenAlex、DOAJ |
| B 球队 | 30 队体系/风格/人员配置 | zh 维基（CC BY-SA）+ NBA 中文官网免签 API |
| C 球员 | 位置定位、技术特点 | zh 维基 + 官方榜单 + 种子页 |
| D 解说 | 解说风格谱系、画面-战术结合理解 | 种子页（自研）+ 维基解说员条目（ASR 语料待接入） |

## 目录结构

```
knowledge_base/
├── corpus.jsonl          # 统一语料（build_corpus.py 产出）
├── chunks.jsonl + vectors.npy + vector_meta.json   # 向量层
├── lightrag_data/        # 图层（LightRAG 工作目录，可断点续跑）
├── processed/            # 清洗后的 md 语料（wikipedia_zh/arxiv/openalex/doaj/gutenberg/nba_cn/seed）
├── raw/                  # 原始抓取物（parquet 等，gitignore）
├── scripts/              # 全部管线脚本
└── sources/registry.json # 数据源与许可清单
```

## 使用

环境：Python312 完整路径 + `PYTHONPATH=D:/Tools/py_pkgs/rag_pkgs`（依赖装在 D 盘）。依赖安装：

```bash
python -m pip install --target D:/Tools/py_pkgs/rag_pkgs -i https://pypi.tuna.tsinghua.edu.cn/simple \
  lightrag-hku requests beautifulsoup4 pymupdf sentence-transformers pyarrow pandas
```

管线（按序）：

```bash
cd knowledge_base
PYTHONIOENCODING=utf-8 python scripts/fetch_zhwiki.py     # zh 维基 parquet 过滤(已含下载,断点续传)
PYTHONIOENCODING=utf-8 python scripts/fetch_arxiv.py      # 论文
PYTHONIOENCODING=utf-8 python scripts/fetch_openalex.py   # 学术摘要
PYTHONIOENCODING=utf-8 python scripts/fetch_doaj.py       # 开放期刊
PYTHONIOENCODING=utf-8 python scripts/fetch_gutenberg.py  # 公有领域书籍
PYTHONIOENCODING=utf-8 python scripts/fetch_nbacn.py      # NBA官方中文数据
PYTHONIOENCODING=utf-8 python scripts/fetch_espn.py       # ESPN公开API: 25-26全赛季1330场/名单/教练(缓存断点续传)
PYTHONIOENCODING=utf-8 python scripts/build_kg.py         # 结构化知识图谱 -> kg/(nodes+edges+graphml) + 30队档案
PYTHONIOENCODING=utf-8 python scripts/build_corpus.py     # 统一 corpus.jsonl (含相关性过滤+去重精炼)
PYTHONIOENCODING=utf-8 python scripts/index_vector.py     # 全量向量层(bge-m3/CUDA)
PYTHONIOENCODING=utf-8 python scripts/index_lightrag.py   # 图层(精选500篇, glm-4-flash 抽实体, 断点续跑)
PYTHONIOENCODING=utf-8 python scripts/query_demo.py "火箭队的战术风格？"   # 查询(向量+图 mix)
```

`.env`（已 gitignore）放智谱 key：`ZHIPU_API_KEY` / `ZHIPU_MODEL=glm-4-flash` / `ZHIPU_BASE`。

## 知识图谱（kg/）

`build_kg.py` 产出结构化图谱：**2057 节点**（team 30 / coach 30 / player 647 / game 1330 / tactic 13 / position 5 / conf 2）+ **18,083 条边**（has_player、plays_position、runs_tactic、wins_game、led_by 单场得分别、ranked 分区排名；每场比赛带 homeForm/awayForm **赛前战绩语境**）。文件：`kg/nodes.jsonl`、`kg/edges.jsonl`、`kg/graph.graphml`（可导入 Neo4j/Gephi）、`kg/KG_STATS.md`。球队档案文档在 `processed/teams_profile/`（战绩/排名/场均分/名单/教练 + 风格画像融合）。

## 数据来源与合规

- 全部为**公开/开放获取**来源，逐篇文档头带 `source/url/license` 元数据（见 `sources/registry.json`）。
- zh 维基百科内容 **CC BY-SA 4.0**（如对外发布需同方式共享并署名）。
- 不含绕过付费墙的抓取；官方数据走免签公开端点，限速礼貌抓取。
- B 站解说音轨 ASR（域 D 扩量）待用户恢复转写任务后接入。

## 技术选型（已评估 6 个框架）

- **LightRAG（核心）**：`lightrag-hku`，KV+图+向量三存储，naive/local/global/hybrid/mix 五种查询；本地 NanoVectorDB 零部署；LLM 走 OpenAI 兼容端点（智谱）。
- youtu-graphrag（腾讯，ICLR26）：多模态图 schema，后续接视觉帧语料时再启用。
- graphrag（微软）：配置重，作为对照。
- SAG/Zleap：应用层知识库，适合给非技术队友用。
- llmwiki：AI 自维护 wiki 展示层——用 LLM 从 corpus.jsonl 定期合成 wiki 页（路线图）。
- Awesome-GraphRAG：扩展阅读清单。
