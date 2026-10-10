# conv-20261009-2355-多平台采集B站抖音快手虎扑

> 规则：每轮把用户输入原文（一字不差）+ 助手输出原文 + 关键工具动作摘要当轮写入。
> 隔离：本对话只写自己的 `conv-*/` 与本任务专属工作区 `多平台采集_20261009/`。

---

## 轮 1 · 用户输入（原文）

```
我现在有一个任务，我要参参加NBA和AWS的各种比赛，然后要先要爬取10月9号关于火星人独行侠的所有相关视频。现在CCTV官方腾讯体育的视频我就爬下来了。但是在B站、抖音、快手、虎扑各种平台的一个数视频数据还没有爬下来。我希望爬的是那种解说的一些视频，它能够转文字，把音频转文字，然后结合上画面的内容。我要丢到我目前的一个模型进行一训练，最好是一个多模态的数据，当然不限于抖音、虎扑、快手、B站这些平台，只要所有相关的这些平台你都可以跑，外网的也可以跑，你现在要想办法去尽可能多爬这些数据，让我的模型进行大量的训练。
```

## 关键工具动作摘要（轮 1）

### 1. 环境与既有资产勘察
- 工作根：`D:\DSH`（DSH 会话 cwd）；项目根：`D:\Desktop\NBA AWS`。
- 既有腾讯体育管线（另一会话在跑，**不改动**）：
  - `progress.md`：42 支视频 1080P 落 `videos_2026-10-09_火箭vs独行侠/`，靠 Windows 计划任务 `frxQQDL3` 每 5 分钟触发 `work/run_batch3.bat` 常驻。
  - `ledger.md`：24 条已确认事实（matchVideoAll 接口、cKey 签名、CDN 限速规律 conc=8~12 等）。
  - 实测：`node work/qq_batch3.cjs 100000` pid 31884 存活，计划任务 `frxQQDL3` State=Running，`work/dl_s4102bhdnk8/` 正在写。
- 本场赛事锁定：`mid=100000:10012600012` = 2026-10-09 NBA中国赛 **火箭135-117独行侠**（用户口语"火星人独行侠"= 火箭 vs 独行侠）。

### 2. 目标平台连通性实测（关键）
- Windows 系统代理：`HKCU\...\Internet Settings ProxyEnable=1 ProxyServer=127.0.0.1:7897`（clash 类，fake-ip DNS 198.18.x.x）。
- 关键发现：**curl/脚本默认不走代理 → 直连全灭**；显式 `-x http://127.0.0.1:7897` 后：

| 目标 | 直连 | 代理 |
|---|---|---|
| api.bilibili.com | 000 | **200** |
| www.youtube.com | 000 | **200** |
| www.douyin.com | 000 | **200** |
| www.kuaishou.com | 000 | **302** |
| bbs.hupu.com | **200** | 200 |
| matchweb.sports.qq.com | 200 | 200 |

→ 结论：所有采集脚本必须显式注入代理 `http://127.0.0.1:7897`（HTTP）或 `socks5h://127.0.0.1:7897`；虎扑/腾讯可直连。

### 3. 可用工具盘点
- `yt-dlp 2026.08.19`（`D:\anaconda3\python.exe -m yt_dlp`），实测 `bilisearch5:火箭 独行侠 集锦` 经代理返回结果 → B站/YouTube 走 yt-dlp 可行。
- `ffmpeg`/`ffprobe` OK；`opencli v1.8.5`（带 `browser` 会话 + `network` 抓包）；`browser-use` OK；Playwright（python，chromium/firefox/webkit 已装）+ 本机 Chrome/Edge。
- 逆向 skill：`firefox-reverse`。
- ASR：本机 **RTX 4070 Laptop 8GB**，CUDA 可用；`_crawl/transcribe.py` 已实证"借 Buzz `_internal` 的 faster-whisper GPU 环境"跑通（device=cuda, int8_float16）；另有 `D:\DSH\local-stt-server`（OpenAI 兼容，端口 8000 空闲，模型 `iic/SenseVoiceSmall`(中文首选) + faster-whisper small/medium/large-v3，CPU）。
- 既有 B站资产：`_crawl/bilibili_apis/`（cv-cat/BilibiliApis）、`_crawl/bili_download.py`、`videos/manifest_bilibili.json`。

### 4. 本轮建立的工作区（不与腾讯会话重叠）
`D:\Desktop\NBA AWS\多平台采集_20261009\` = `pipelines/{common,platforms}`、`tools/asr`、`state/`、`manifests/`、`videos/`、`asr/`、`pairs/`、`logs/`、`docs/`。
统一记录 schema（供所有平台适配器 + ASR + 对齐器共用）与代码见后续轮次。

## 助手输出（第 1 轮摘要）
- 认领任务：多平台解说视频采集 → ASR 转写 → 音视频多模态对齐 → 训练用多模态数据。
- 施工范围隔离：只写 `多平台采集_20261009/` 与本对话日志；不动腾讯 `work/`、`videos_2026-10-09_火箭vs独行侠/`（另一会话在跑）。
- 启动代码落地（见轮 2 起）。

---

## 轮 1 · 执行明细（当轮回写）

### (1) 传输层攻坚（本机最硬的坑，全部实测）
| 现象 | 根因 | 解法（已落代码） |
|---|---|---|
| `curl` 直连 api.bilibili.com 返 000 | Clash Verge TUN+fake-ip，**连 53 端口都被劫持**（`Resolve-DnsName -Server 223.5.5.5` 也返 198.18.0.94） | DoH（alidns，经代理）取真实 IP + `curl --resolve` |
| requests/httpx/urllib 直连境内 API `SSL: UNEXPECTED_EOF_WHILE_READING` | 同上，Python 走系统 DNS=fake-ip | 统一走 `net.fetch/net.download`（curl 通道） |
| B站 CDN 段下载恒失败 `curl: (35) CRYPT_E_REVOCATION_OFFLINE` | Windows Schannel 吊销检查离线 | curl 一律加 `--ssl-no-revoke` |
| 全站偶发 000/502 | Clash url-test 组停在死节点（global-harvester 从 mihomo 日志定位） | `net.proxy_alive()` 探测 + 短超时重试；境外域改为**不 `--resolve`**（Clash 侧解析，避免 DoH 污染） |
| yt-dlp 搜 B站 412 | 默认 UA 被拒 | `bili_api.search` 带桌面 Chrome UA + Referer（已通） |

产出：`pipelines/net.py`（统一传输层）、`pipelines/bili_api.py`（B站直连客户端）、`tools/diag_net.py`、`tools/diag_transport.py`、`tools/diag_bili_cdn.py`、`tools/probe_hupu.py`、`tools/probe_corpus_format.py`。

### (2) B站端到端打通（证据）
`tests_bili_selftest.py` → `search OK 20 条 → view OK cid=... → playurl OK kind=dash → fetch OK 0.9MB 480x852` → **`BILI_SELFTEST_OK`**。
匿名态只给 480p；`tools/bili_cookie.txt`（10-04）**已过期**（`nav` → `code=-101`）。已写 `tools/login_qr.py` 支持扫码刷新（B站/抖音/快手，`--check` 可验）。

### (3) 多模态装配管线打通（核心交付）
`pipelines/build_multimodal.py`：视频 → ffprobe 元数据 + 16k 单声道音频 + 关键帧(2s/640w) + ASR(faster-whisper GPU) + 训练对。
实测（60s 中文语音样例）：`OK frames=30 segs=26 asr=7.3s` → 产出 `pairs/pairs_*.jsonl`(26) / `pairs/av_*.jsonl`(26) / `manifests/multimodal_manifest.jsonl` / 26 个 ≤12s 片段。
ASR 环境：`D:\python\Lib\site-packages` 的完整 ctranslate2 必须 **append** 进 sys.path（insert 会 shadow 标准库 logging）；Buzz `_internal` 的 ctranslate2 包**不完整**（缺 `models`）→ 已弃用。small 模型 8.2× 实时（RTX 4070 Laptop）。

### (4) 四路并行采集（Agent Teams）
建立 4 个 durable teammate 并各自划死写入范围（互不重叠）：
- `bili-harvester`：B站/YouTube/AcFun（只写 `videos/{bilibili,youtube,acfun}`、`state/{bilibili,youtube,acfun}.jsonl`）
- `douyin-kuaishou-harvester`：抖音/快手（已报里程碑①：未登录检索被登录墙挡，`/discover` 可用；我裁决 **B 先行 + A 备好**，并把 `tools/douyin_cookie.txt` 转成 `state/douyin_cookies_legacy.json` 供其试）
- `hupu-social-harvester`：虎扑/微博/小红书/头条·西瓜（虎扑可直连已实测 200）
- `global-harvester`：YouTube/IG/X（已报里程碑①：检索通道通 + 定位 url-test 死节点 + DoH 污染两个根因）

### (5) 文档与账本
`多平台采集_20261009/docs/README.md`（架构/交付物/一条命令跑通/坑表）、`docs/LEDGER.md`（15 条实测事实 + 6 条已否决，含命令级证据）。

### 下一步（轮 2）
1. 四路采集产出 → 跑 `build_multimodal.py` 批量转换；
2. 用户在线时用 `tools/login_qr.py` 刷新 B站/抖音登录态（解锁 1080p + 定向检索）；
3. 汇总 `manifests/multimodal_manifest.jsonl` + 训练配比建议，交付给用户模型训练。

---

## 轮 1-cont · 续跑明细（01:00 前后）

### (6) 四个 teammate 全部 inactive（基础设施原因，非任务失败）
`list_agents` 显示 bili/douyin/hupu/global 四人全部 inactive；期间多次出现
"Background subagent ... failed before it finished"。其中 global-harvester 的
`p_youtube_global.py --limit 2` 进程仍在跑（PID 51132），产出 `state/youtube_global.jsonl` 38 条候选。
**处置：Lead 接管关键路径，自己跑采集**，teammate 产物（`p_douyin.py` 370 行、`p_hupu.py` 449 行）
按现状复用。

### (7) 腾讯回放接入多模态管线（覆盖面最大的一招）
- 新增 `tools/seed_tencent_replay.py`：把另一会话已落盘的 **19 支 1080P 回放**（13.8GB，含中文解说
  全场、徐静雨/狂言二路、各节中英文原声）登记为 `state/tencent_replay.jsonl`（**只读引用，不动原文件**）。
- 跑 `build_multimodal.py --platform tencent_replay_batch1 --interval 4.0 --width 512`：
  → 3h15m 中文解说全场：音频抽取 ✅、**关键帧 2938 张** ✅、meta.json ✅；
  → ASR 首次失败：`MemoryError: Unable to allocate 3.05 GiB for shape (1, 1025013, 400)`
    （faster-whisper 把 3 小时音频一次转成 float64 特征）。

### (8) ASR 长音频分块（关键修复，已落代码）
`pipelines/asr.py` 的 `transcribe()` 增加 `chunk_s=900`（15 分钟/块）+ `overlap_s=1.0`：
ffmpeg 切块 → 逐块转写 → 时间戳平移回全局 → 按 `start` 排序并去重；
同时加 `max_no_speech=0.9` 过滤静音/幻觉段。CLI 与 `build_multimodal` 均沿用。
当前正在跑（3h15m，13 块，small 模型 ≈8× 实时 → 约 25 分钟）。

### (9) 剪辑片段批量化（性能修复，已落代码）
新增 `pipelines/clip_extract.py`：一次 ffmpeg 进程出多个片段（`-ss` 定位 + `split→trim` 多输出）。
途中踩到并记录：**被 concat 消费过的 label 不能再被 `-map` 引用**（报
`Output with label 'v0' does not exist ... or was already used elsewhere`），
故改为"单解码 + 多编码输出"方案；实测 3 段 3.0-3.5s 片段一次出片、时长/音轨正确。
`build_multimodal.py` 已改用它（失败自动回落逐段）。

### (10) 虎扑结论反转：bbs 已被阿里云 WAF 封（实测）
- `bbs.hupu.com/*` → WAF"滑动验证页面；`<tid>.html` → 405；Playwright headless 亦被拦。
  → teammate 的 `p_hupu.py`（依赖 `window.$$data`）当前 **0 命中**（已实测复现）。
- 可达替代：`www.hupu.com`（SSR，含 bbs 链接）+ `m.hupu.com/bbs/<tid>`（`__NEXT_DATA__`）。
  新增 `pipelines/p_hupu_m.py`：扫 48 帖 → 命中本场相关 14 帖 / 含外链视频 4 个，落 `state/hupu.jsonl`
  （`status=candidate`，`note=cross:<url>` 或 `text-only`）。
- 报告：`docs/PLATFORM_STATUS.md`（含可达矩阵与复现命令）。

### (11) 真实采集产出（当前）
| 来源 | 数量 | 体积 | 路径 |
|---|---|---|---|
| 腾讯回放（登记复用） | 19 支 1080P | 13.8 GB | `videos_2026-10-09_火箭vs独行侠/` + `videos/`（只读引用） |
| B站（直连 API，匿名 480p） | 11 支 mp4（解说/复盘/前瞻） | 421.8 MB | `videos/bilibili/` + `state/bilibili.jsonl` |
| 抖音（Playwright 代签） | 检索 12 条命中，下载进行中 | — | `videos/douyin/` + `state/douyin.jsonl` |
| 虎扑 | 14 帖元数据（含 4 条外链视频索引） | — | `state/hupu.jsonl` |
| YouTube | 38 条候选元数据 | — | `state/youtube_global.jsonl` |

### 轮 2 待办（下一步立刻做）
1. 等 ASR（3h15m 中文解说）出 `transcript.jsonl` → 重跑 `build_multimodal.py --platform tencent_replay`
   生成 `pairs/pairs_tencent_replay.jsonl` + `pairs/av_tencent_replay.jsonl`。
2. 等 B站/抖音批量下载收敛 → 对 `videos/{bilibili,douyin}` 跑装配管线。
3. 用户在线时：`tools/login_qr.py --platform bilibili` 扫码 → **批量重下 1080p**（`fetch(qn=120)` 已就绪）。
4. 汇总 `manifests/multimodal_manifest.jsonl` + `docs/TRAINING_USAGE.md` 交付。

---

## 轮 2 · 执行明细（01:35-02:00）

### (12) 真实采集量（已落盘）
| 平台 | 下载成功 | 体积 | 备注 |
|---|---:|---:|---|
| B站（直连 API，匿名 480p） | **13 支** | 985 MB | 含徐静雨/孔祥宇杨鸣杨毅柯凡苏群/前瞻/精华纯享 |
| 抖音（Playwright 代签） | **28 支** | 712 MB | 竖屏为主，全部有音轨；命中过滤已加本场强词 + 排除台球/足球/2K 等噪音 |
| 腾讯回放（只读引用） | 19 支登记（11 支高价值） | 12.2 GB | 另一条采集线落盘 |
| YouTube | 1 支（65MB） | — | 代理节点频繁掉线，其余 6 支 SSL EOF 失败 |
| 虎扑 | 14 条元数据 | — | bbs 被 WAF；含 4 条外链视频索引 |

### (13) 多模态装配产出（进行中，可续跑）
- `pairs/pairs_bilibili.jsonl` **1419** 行 / `pairs/av_bilibili.jsonl` 1419 行（13 支 B站）
- `pairs/pairs_tencent_replay.jsonl` **2026** 行 / `av_tencent_replay.jsonl` 2026 行（4/18 支腾讯回放）
- `manifests/multimodal_manifest.jsonl` 18 行；关键帧合计 4000+ 张
- 进度快照：`docs/PROGRESS_SNAPSHOT.md`；数据集卡片：`manifests/DATASET_CARD.md`（可随时重生成）

### (14) 新增工具/修复（本轮）
- `tools/status.py`：一条命令看全链进度。
- `pipelines/make_dataset_card.py`：出 `DATASET_CARD.md` + `dataset_stats.json`。
- `tools/pick_tencent_priority.py`：从 19 支里挑出 11 支高价值唯一素材。
- `pipelines/p_bilibili_api.py`：B站正式采集器（直连 API + 断点 + 命中过滤 + 时长门槛）。
- `pipelines/p_hupu_m.py`：虎扑可达路线（www+m 站）。
- `p_douyin.py`：补 `OFFTOPIC_MARK` 本场强词过滤（台球/足球/2K/无关球队）。
- `build_multimodal.py`：接入 `clip_extract` 批量切片；`--no-clips` 省盘。
- `asr.py`：长音频分块 + 幻觉段过滤（`max_no_speech`）。

### (15) 环境限制（写进报告，避免重复踩）
- Clash 节点组 url-test 会停在死节点 → 境外采集随机失败（YouTube 6/6 失败）；
- 虎扑 bbs 已上阿里云 WAF（curl/Playwright 均被拦）；
- B站 1080p 需登录 cookie（现有已过期，`login_qr.py` 待用户扫码）；
- D 盘 13.8GB：原始视频不复制，只做音频/帧/转写衍生物。

---

## 轮 3 · 收官（03:40-04:10）

### (16) 腾讯回放批次跑完（19/19 支，ok=19 fail=0，用时 9068s）
全部 19 支回放（中文各节+英文原声+全场合计约 7.2 小时音频）完成音频抽取 / 关键帧 / ASR / 训练对。
最长一支（英文原声全场 2h20m）ASR 分 10 块、1997 段、用时 1494s。

### (17) manifest 加固：去重 + 质量标签
`build_multimodal.py` 改为按 `platform:video_id` **去重写回**（重复构建只保留最新一行），
并给每条加：
- `segs_per_min`（语音密度）、`usable_pairs`（有无图文对）、
- `flags`：`no_speech`（无解说）/`low_speech`（<1 段/分钟）/`low_res`（≤480p）/`vertical`（竖屏）/`no_audio`。
清理脚本 `tools/clean_manifest.py`（幂等）。
最终 manifest **61 条**（bilibili 13 / douyin 28 / tencent_replay 19 / demo 1），
标签分布：`no_speech` 6、`vertical` 18、`low_res` 11、`low_speech` 1；**有可用图文对 55/61**。

### (18) 导出训练就绪数据集 `dataset/`
`pipelines/export_dataset.py`：按**视频**切分（防同源泄漏）+ 去重 + 幻觉/低置信过滤。
| 文件 | 行数 |
|---|---:|
| `train.jsonl` / `val.jsonl` / `test.jsonl` | **15398 / 463 / 505** |
| `av_train.jsonl` / `av_val.jsonl` / `av_test.jsonl` | 15398 / 463 / 505 |
过滤统计（可审计，写在 `split_stats.json`）：
raw 20405 → 丢弃 过短/纯标点 1648、**ASR 幻觉重复句 1356**（同句出现在 ≥2 个视频且 ≤24 字）、
重复文本 276、低置信 759 → **保留 16366**。
语言分布按**段文本**判定（修正了"英文原声回放标题是中文→整条被判 zh"的 bug）：**zh 13489 / en 2877**。

### (19) 最终规模
| 指标 | 数值 |
|---|---:|
| 入库视频 | 61 条（55 条有可用图文对） |
| 覆盖时长 | **19.88 小时** |
| 关键帧 | **21,595** 张 |
| 转写段 | **20,405** |
| 训练对（去重过滤后） | **16,366** 对 |
| 文本 | **224,695** 字 |
| 采集落盘视频 | B站 12 / 抖音 29 / YouTube 1 支（1.71 GB）+ 腾讯回放 19 支只读引用 |

### (20) 交付物
- 代码：`pipelines/` 14 个 + `tools/` 11 个（含 `final_check.py` 一键自检、`export_dataset.py`、`clean_manifest.py`）
- 文档：`docs/{README,TRAINING_USAGE,PLATFORM_STATUS,LEDGER,PROGRESS_SNAPSHOT}.md`、
  `manifests/{DATASET_CARD.md,dataset_stats.json}`、`dataset/README.md`
- 数据：`videos/`、`media/`、`pairs/`、`dataset/`、`manifests/`、`state/`

### 未完成 / 待用户决策
1. **B站 1080p**：需用户扫一次码（`tools/login_qr.py --platform bilibili`）→ 可批量重下高清；
2. **快手/微博/小红书**：未跑通（登录态+签名+风控），已给出替代路线与证据；
3. **虎扑自有视频**：bbs WAF 需人工过滑块一次；
4. **YouTube 英文侧**：代理节点不稳（6/6 SSL EOF），仅 1 支成功 + 80 条候选元数据；
5. **质量增强**：可用项目既有 `pre-annotate`（ZHIPU_API_KEY）对 20,405 段转写做繁简/人名/幻觉修复，
   或换 `medium`/`large-v3` 重跑 ASR。**用户未表态是否执行**。
