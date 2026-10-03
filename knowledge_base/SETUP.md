# NBA 解说知识库 — 环境搭建与重建指南（队友交接版）

> 仓库：**https://github.com/CharlesLiuZC/NBA-AWS-CV-Agent**（本目录 `knowledge_base/`）
> 读完这一份就能从零搭好环境并重建/续跑整个知识库。有问题先查文末"已知坑"。

## 1. 项目是什么

面向"AI 篮球解说"的本地知识库，**双层 RAG + 结构化知识图谱**：

| 层 | 实现 | 覆盖 | 产物 |
|---|---|---|---|
| 向量层（全量） | bge-m3 嵌入 + numpy 余弦 | 全部语料 14,831 chunks | `vectors.npy` + `chunks.jsonl` |
| 图层（精选） | LightRAG（实体/关系抽取）+ glm-4-flash | 精选 300 篇 | `lightrag_data/`（断点续跑） |
| 结构化图谱 | 确定性构建（不依赖 LLM） | 球队/球员/比赛/排名 | `kg/nodes.jsonl` + `edges.jsonl` + `graph.graphml` |

语料 2,738 篇：中文维基 1,063（CC BY-SA）、arXiv 217、OpenAlex 964、DOAJ 450、Gutenberg 篮球古书 7、ESPN 25-26 赛季官方数据（1,330 场+605 球员名单+30 教练）、30 队风格画像与种子骨架页 5。每篇 md 头部带 `source/url/license`。

## 2. 环境要求

- **Python 3.10+**（推荐 3.12）；Windows / Linux / macOS 均可（脚本纯 Python + pathlib）
- **磁盘 ≥ 5GB**：bge-m3 模型 2.3GB + zh 维基 parquet 1.7GB + 语料与索引 ~1GB
- **GPU 可选**：有 NVIDIA 显卡（≥6GB 显存）嵌入快 10 倍；没有也能跑（脚本内置重试+CPU 兜底，只是慢）
- **网络**：以下域名需可达（**国内网络可直接连**，这是选源的原则）：`hf-mirror.com`、`open.bigmodel.cn`、`site.api.espn.com`、`sports.core.api.espn.com`、`export.arxiv.org`、`api.openalex.org`、`doaj.org`、`www.gutenberg.org`、`api.nba.cn`、`zh.wikipedia.org`（仅展示链接用，抓取走 hf-mirror）
- ⚠️ `github.com:443` 间歇性阻断不影响本知识库（模型走 hf-mirror），只影响 git push

## 3. 安装依赖（一条命令）

```bash
pip install -i https://pypi.tuna.tsinghua.edu.cn/simple \
  lightrag-hku openai requests beautifulsoup4 pymupdf sentence-transformers pyarrow pandas networkx
```

- 可选 GPU 加速：先按官网装 CUDA 版 torch（如 `pip install torch --index-url https://download.pytorch.org/whl/cu128`），再装 sentence-transformers；不装也行（自动 CPU）。
- pypi 直连会卡死，**务必带清华镜像参数**。

## 4. 配置（唯一必须的密钥）

在 `knowledge_base/.env` 写入（此文件已 gitignore，不要提交）：

```ini
ZHIPU_API_KEY=<你的智谱key>
ZHIPU_MODEL=glm-4-flash
ZHIPU_BASE=https://open.bigmodel.cn/api/paas/v4
```

- 智谱 key 在 https://open.bigmodel.cn 申请，`glm-4-flash` 免费。
- 该 key 只用于图层实体抽取与图查询生成答案；向量层、爬取、KG 构建都不需要它。

## 5. 快速跑通（5 分钟路径，语料已在仓库里）

```bash
cd knowledge_base
export PYTHONIOENCODING=utf-8        # Windows Git Bash 必须；PowerShell 用 $env:PYTHONIOENCODING="utf-8"

python scripts/build_corpus.py       # processed/*.md -> corpus.jsonl（含相关性过滤）
python scripts/index_vector.py       # 全量向量层（首次自动从 hf-mirror 下 bge-m3，~2.3GB）
python scripts/query_demo.py "火箭队的战术风格是什么？"
```

`query_demo.py` 输出两部分：向量检索 top-k（必有）+ 图层 mix 回答（需完成第 6 步后才有）。

> 注意：脚本里 `RAG_PKGS = "D:/Tools/py_pkgs/rag_pkgs"` 是原机器的依赖目录；你如果按第 3 步正常 pip install，这行是无效无害的，不用改。

## 6. 图层（LightRAG，可选但推荐）

```bash
python scripts/index_lightrag.py     # 精选300篇实体抽取, glm-4-flash, 数小时; 断点续跑(重跑同命令)
```

- 中断随时重跑同一命令即可续传（状态在 `lightrag_data/inserted_ids.json` + LLM 响应缓存）。
- 限速观察：`logs/index_lightrag.log` 里 `[inserted] n/294` 为进度。

## 7. 从零重建语料（可选，语料已入库时可跳过）

```bash
python scripts/fetch_zhwiki.py       # 下载 zh 维基 parquet 1.7GB(hf-mirror) + 过滤 -> processed/wikipedia_zh/
python scripts/fetch_arxiv.py        # arXiv 论文摘要
python scripts/fetch_openalex.py     # OpenAlex 学术摘要
python scripts/fetch_doaj.py         # DOAJ 开放期刊
python scripts/fetch_gutenberg.py    # 公有领域篮球古书
python scripts/fetch_nbacn.py        # NBA中文官网免签端点
python scripts/fetch_espn.py         # ESPN 25-26 全赛季(1330场/名单/教练, 缓存断点续传)
python scripts/build_kg.py           # 结构化知识图谱 -> kg/ + 30队档案 processed/teams_profile/
python scripts/build_corpus.py && python scripts/index_vector.py && python scripts/index_lightrag.py
```

## 8. 技术栈一览

| 组件 | 版本参考 | 用途 |
|---|---|---|
| Python | 3.12.9 | 运行时 |
| lightrag-hku | 1.5.7 | 图谱 RAG 引擎（KV+图+向量三存储，mix 混合查询） |
| sentence-transformers / transformers | 6.1 / 5.18 | bge-m3 嵌入（1024 维） |
| torch | 2.11.0+cu128（或 CPU 版） | 推理后端 |
| openai SDK | 3.x | 智谱 OpenAI 兼容端点（流式） |
| pyarrow / pandas | — | zh 维基 parquet 过滤 |
| networkx | — | KG 导出 GraphML |
| requests / pymupdf | — | 爬虫 / PDF 备用 |
| glm-4-flash | 智谱 | 实体抽取 + 图层答案生成 |
| 数据源 API | ESPN / arXiv / OpenAlex / DOAJ / Gutenberg / NBA CN / hf-mirror | 公开/开放获取 |

## 9. 目录结构

```
knowledge_base/
├── .env                  # 智谱key(自行创建, gitignore)
├── README.md / SETUP.md  # 本文档
├── scripts/              # 全部管线脚本
├── processed/            # 语料 md(已入库): wikipedia_zh/ arxiv/ openalex/ doaj/ gutenberg/ espn?/ nba_cn/ teams_profile/ seed/
├── kg/                   # 结构化图谱: nodes.jsonl edges.jsonl graph.graphml KG_STATS.md (已入库)
├── raw/                  # 原始抓取(未入库, 爬取时自动生成)
├── lightrag_data/        # 图层存储(未入库, 建索引时生成)
├── models/bge-m3/        # 嵌入模型(未入库, 首跑自动下载)
└── logs/                 # 运行日志
```

## 10. 已知坑（都踩过，照抄避雷）

1. **pypi 直连卡死** → 一律 `-i https://pypi.tuna.tsinghua.edu.cn/simple`。
2. **GLM 非流式长生成会挂死 480s+**（实体抽取大 JSON）→ 脚本已用 `stream=True` + 客户端 90s 快失败，勿改回非流式。
3. **LightRAG 默认 embedding 超时 30s**，bge-m3 首批加载 141s 会被杀 → 脚本已设 `EMBEDDING_TIMEOUT=600` + 模型预热，勿删。
4. **GPU 多进程争抢**（向量索引与图层同时跑）→ index_vector.py 已内置重试+CPU 兜底；遇到显存不足属预期，会自动降级。
5. **智谱免费 key 限流** → 图层脚本已串行化+退避重试；图层慢是正常的（300 篇数小时）。
6. **Windows 控制台中文乱码** → `PYTHONIOENCODING=utf-8`。
7. **git push 连接重置** → 用 `knowledge_base/scripts/push_github_api.py`（Git Data API 分批提交，blob 缓存续传）；或配置 SSH key 走 `ssh.github.com:443`。
8. **ESPN 缩写**与常见叫法不同：GS=勇士(GSW)、NO=鹈鹕(NOP)、NY=尼克斯(NYK)、SA=马刺(SAS)、PHO=太阳(PHX)、UTAH=爵士(UTA)，KG 构建时已归一。

## 11. 合规边界（答辩会被问）

- 全部来源为**公开/开放获取**：维基 CC BY-SA（对外发布需署名+同方式共享）、arXiv/OpenAlex/DOAJ 开放获取、Gutenberg 公有领域、ESPN/NBA CN 官方公开接口（数据事实，内部研究用）。
- 无付费墙绕过、无签名破解；每篇文档带来源与许可元数据，`sources/registry.json` 是完整清单。
