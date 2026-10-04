# conv-20261004-0438-houdal-kb-phase2 · NBA解说知识库 HOU/DAL 二期

## Round 1 · 2026-10-04 04:38

### 用户输入（原文）

自我接力 Prompt：NBA 解说知识库 × 火箭/独行侠深度分析（新会话直接粘贴使用）
你是 NBA×AWS 黑客松项目的知识库工程师。本文件是前一会话的完整作战交接——照此执行，无需重新探索。

一、使命（最高优先级）
2026-10-10 比赛日：休斯顿火箭 @ 达拉斯独行侠，产出 48 秒现场解说（Qwen2.5-Omni 全双工实时生成）。为此构建围绕这两支球队的尽可能深入的知识库：球员数据（2020-26）、战术风格、教练执教、交锋史、多渠道解说/分析语料，并完成多模态对齐（画面↔解说文字↔音频，时间戳三方对齐）。

二、环境速查（全部已验证）
Python：一律完整路径 /c/Users/刘智楚/AppData/Local/Programs/Python/Python312/python.exe，export PYTHONPATH="D:/Tools/py_pkgs/rag_pkgs"（依赖全在 D 盘 target 目录；跑 ASR 加 ;D:/Tools/py_pkgs/torch_cu128 且 PATH 加 /d/Tools/py_pkgs/torch_cu128/torch/lib（cublas64_12.dll）），PYTHONIOENCODING=utf-8
工作目录：D:\Desktop\NBA AWS\knowledge_base\
密钥：knowledge_base/.env（智谱 ZHIPU_API_KEY，glm-4-flash）；tools/oss_env.local（OSS AK/SK，桶 nba-aws@北京）；tools/bili_cookie.txt（B站 SESSDATA，严禁入库）
网络：TUN 模式 Clash（7897；直连也通）。B站 API 412 风控：GET api.bilibili.com/x/frontend/finger/spi 匿名领 buvid3/buvid4 带 Cookie 即通；间隔要长（连发必触发）；reply ps<=20；list.so 可能 HTTP 200 但内容是 412 HTML——校验 <d p=
AutoDL：ssh -p 33115 root@connect.westc.seetacloud.com（密码见用户消息；4090 24G 正在训 Qwen2.5-Omni——严禁污染，下载用 /root/autodl-tmp/nba_dl/venv；mihomo 已部署 7890 可访问 YouTube；/root/Github项目/ 有 BilibiliApis 等逆向项目）
GitHub：github.com/CharlesLiuZC/NBA-AWS-CV-Agent，push 失败就重试/force/API 脚本（scripts/push_github_api.py，blob 缓存断点）
磁盘：D 盘常满——大文件一律 OSS（scripts/oss_upload.py），本地只留音频/低清

三、资产地图（全部现成，勿重建）
资产	位置	状态
语料 6,572 篇（13 渠道）	processed/（wikipedia_zh/espn_pbp/sina_news/hupu_tactics/nba_rules/legacy_stats/gameday_1010/hou_dal/yt_commentary/enwiki*/bing_tactics/bili_*/zhibo8/venues/teams_profile/seed）	✅
向量 85,730 chunks	vectors.npy + chunks.jsonl（重建：index_vector.py）	✅
LightRAG 图层	lightrag_data/（断点续跑 index_lightrag.py）	~200/300
结构化 KG	kg/（2057 节点/18117 边 + game_id_map.csv 1230 场 + game_commentary_map.csv 886 资产配对 + player_aliases.csv 585 对）	✅
英文解说 MP4	videos/commentary_2526_en/ 47 场 31GB + 归档清单 processed/mp4_archive_manifest.md	✅
中文 ASR	processed/asr_zh/（faster-whisper medium/CUDA，断点 logs/asr_zh_done.json，faster_whisper/audio.py 已打 PyAV 补丁）	28+ 篇
交锋档案	processed/gameday_1010/（4 场 2-2 + 两队球员卡 + README + YouTube 索引）	✅

四、管线手册（每个脚本干什么）
fetch_zhwiki/arxiv/openalex/doaj/gutenberg/nbacn/espn/qiuwen/enwiki/enwiki_broadcast.py：语料抓取（espn 含 1330 场缓存；enwiki 需 TUN）
fetch_youtube.py：yt-dlp 英文字幕（QUERIES/MAX_DOCS 可扩）；fetch_youtube_mp4.py：MP4 归档（480P+磁盘守卫）
fetch_hupu/fetch_bing_tactics/fetch_zhibo8/fetch_news(--sina)/fetch_espn_search.py：中文渠道（espn 文章页 202 反爬 → curl_cffi impersonate）
wbi_bili_search.py：B站 wbi 签名 + 搜索页 SSR 正则提 BV（44 个/页）；bili_dl_oss.py：SESSDATA 1080P DASH 下载→OSS（playurl 风控需 5-10 分钟冷却）；fetch_bili_danmaku.py：弹幕/评论（指纹方案）
bili_server.py/yt_server.py/oss_upload.py/autodl_tunnel.py/sub_to_mihomo.py：AutoDL 云端管线（mihomo 7890 + OSS）
asr_zh.py：中文 ASR（分片 10min，cublas 见上）
build_kg.py/build_pairing.py/build_corpus.py/index_vector.py/index_lightrag.py/query_demo.py：知识库核心
ingest_legacy_stats.py/ingest_video_index.py/houdal_deep_local.py/gameday_1010.py：数据整合

五、已知坑（每条都真踩过）
pypi 直连卡死 → 清华镜像；pip --target 会拖 CPU torch（删 rag_pkgs/torch*）
glm-4-flash 长生成必须 stream=True；LightRAG EMBEDDING_TIMEOUT=600 + 模型预热；GPU 多进程争抢有 CPU 兜底
ESPN 文章页 202 反爬（curl_cffi impersonate 绕）；core API 名单要 seasons/2026 前缀；缩写 GS→GSW/NO→NOP/NY→NYK/SA→SAS/PHO→PHX/UTAH→UTA
save_md 重名生成 __2 副本——重跑批处理前先清目录或 rmtree（build_kg 已修，其余脚本注意）
heredoc 内 f-string 撞花括号 → 写独立脚本 SFTP；pkill -f 关键字会杀死含该关键字的启动 shell 自身
B站 playurl 风控最严（view 全通也可能 playurl 无 dash）——5-10 分钟冷却/换指纹/多轮重跑（done 文件断点收敛）
B站搜索页 SSR HTML 直接正则提 BV 号（API wbi 签名也挡不住时）
enwiki_broadcast 曾产生 __2 副本；fetch 前清目录

六、HOU/DAL 专项任务书（本会话主战场）
已完成：六季球员数据（2020-25，hou_dal/houdal_stats_* 10 份）、4 场交锋档案、球员卡（中文名+24-25 场均）、30 队风格画像（两队教练 Udoka/Kidd、战术偏好、位置需求）、B站 houdal 专搜 57 篇、CCTV 全场（01/04 交锋）OSS+ASR 中。

二期待跑（按优先级）：

enwiki 两队深挖：fetch_enwiki.py 的 CATEGORIES/TITLES 换成 Houston Rockets/Dallas Mavericks 及历年赛季页、核心球员页（KD/Sengun/阿门·汤普森/弗拉格/戴维斯/欧文/克莱·汤普森…）——TUN 已通
ESPN 文章：fetch_espn_search.py QUERIES 换 "Houston Rockets analysis"/"Dallas Mavericks analysis"/"Rockets defense breakdown"/"Mavericks Cooper Flagg" 等（curl_cffi 绕 202）
B站战术专搜：wbi_bili_search.py QUERIES 换 "火箭 战术 复盘"/"独行侠 分析"/"申京 策应"/"弗拉格 表现" 等
交锋历史：2005 季后赛 R1G1 转写已有；补 2020-26 各季 HOU-DAL 常规赛 ESPN summary（gameday_1010.py 的 GAMES 列表按赛季扩）
解说风格配对：同一场比赛 CCTV vs 英文转写的双版本样本（game_commentary_map.csv 已有映射）
48 秒解说结构（README 已设计）：0-10s 赛季语境（火箭西部前列 vs 独行侠弗拉格元年）/ 10-25s 交锋史（2-2、KD 34 分）/ 25-40s 战术看点（火箭篮板海+申京策应 vs 独行侠换防长度+双塔，Udoka vs Kidd）/ 40-48s 收尾钩子。风格槽位：Breen 式克制爆点 / Harlan 式细节拟声 / 徐静雨式人物叙事。

七、多模态对齐（训练供数）
训练主导对话 Schema：{start, end, text, emotion, rate_char_s, pause_before, f0_mean, f0_std, energy_rms}（pairs/cctv_dal_hou_para.jsonl 4,665 段）
待做：SSH 读 train_omni_lora.py 的 train.jsonl 期望格式 → 写 kb_to_train.py 把 47 场英文转写+28 中文 ASR+多版本配对转成同格式供数
基座：Qwen2.5-Omni-7B（21G 已在服务器），视频/音频+文本原生混合输入——训练样本=(视频切片, 带时间戳逐字稿, 副语言标签, 风格槽位)，时间戳三方对齐（G0-9 事件↔转写↔MP4）

八、收尾纪律
每完成一批：build_corpus.py → 提交 → push（失败重试/API 脚本）；语料统计进 corpus_stats.json；重要结论回写项目记忆。合规底线：只公开/开放来源，无付费墙绕过，无登录态绕过（B站 SESSDATA 是用户自己的账号凭据，仅下载其有权观看的内容）。

### 助手动作摘要
- 建立本日志；核验 Python 双路径（刘智楚 Python312 + D:/anaconda3 均在）
- 确认上轮提交 beda30f 已完成 enwiki 20 词条（hou_dal_enwiki/ 20 文件）
- 二期剩余：ESPN 文章 / B站战术专搜 / 交锋历史扩季 / 解说风格配对 / kb_to_train.py

### 助手输出
（本轮继续执行中，输出见后续追加）

---

## Round 1 执行记录（04:38-05:0x，助手自主推进）

### 关键动作与结果
1. **环境核验**：刘智楚 Python312 + D:/anaconda3 双路径均在；上轮提交 beda30f 已含 enwiki 20 词条 → 二期剩余 4 项
2. **交锋历史扩季** ✅：新脚本 `fetch_houdal_history.py`，ESPN schedule API 五季（2020-21~2024-25）HOU-DAL 全部 19 场常规赛 summary 存档 → `processed/houdal_history/`（含 README 五季战绩：20-21 HOU2-1 / 21-22 0-4 / 22-23 1-3 / 23-24 1-3 / 24-25 3-1）
3. **TLS 指纹墙全局修复**：`common.py` http_get 加 curl_cffi chrome 指纹兜底（SSL 掐断立即跳出重试）——ESPN API 对裸 requests 全面 SSLEOFError
4. **ESPN 文章**：`fetch_espn_search.py` QUERIES 换 HOU/DAL 15 查询；+17 篇（DAL分析2/弗拉格5/申京6...）；发现"seen 烧链接"坑（正文抓失败前就写 seen，66 链接永久丢失）→ 修脚本（seen.add 挪到保存后）+ 回收 131 链接 + 清 `__2` 副本，重跑中
5. **B站战术专搜**：`wbi_bili_search.py` QUERIES 换两队 10 查询，后台运行（搜索词歧义混入航天/足球/股票视频 → 写好 `prune_bili_harvest.py` 待跑完剪枝）
6. **解说风格配对** ✅：新脚本 `make_style_pairing.py` → `processed/pairing/style_pair_0022500491.md`（01/04 场 CCTV 中文 ASR ↔ ESPN 英文 PBP，5 个高密度风格窗口+PBP对照+风格注记+槽位标签）；节次边界人工校定（Q1 55-70min/Q2 70-95/中场95-110/Q3 110-145/Q4 145-175）；**修正 game_commentary_map.csv 错配**（CCTV 视频行从 0022500160 改挂 0022500491，ASR 内容证实）+ 新增 cctv_asr_zh/style_pair 两行
7. **kb_to_train.py** ✅：SSH 只读探查 AutoDL `train_omni_lora.py` → v1 格式 `{"instruction": 比赛解说任务。比赛时间m:ss，前文:X。按副语言条件[emotion][rate][pause]生成下一句中文篮球解说, "output": [标签] 文本}`；产出 `kb_train_v2.jsonl` 13,776 + `kb_val_v2.jsonl` 724（英文47场6000 / 中文ASR 8,496 / 风格槽位14）已 SFTP 上传服务器 `datasets/pairs/kb_train_v2.jsonl`
8. **AutoDL 训练状态**：tmux omni 04:48 重启，step 393 loss 1.77 mem 17.1G 稳定（旧心跳 step48 是上一次死掉的 run）；只读纪律遵守

### 新坑记录
- ESPN seen 烧链接坑（见上）
- ASR 节次关键词首现不可靠（"第二节"首次出现在中场休息复盘里）→ 人工校定边界硬编码
- B站"火箭"搜索词歧义 → 剪枝脚本兜底
- fetch_espn_search.py 曾被外部还原（QUERIES 回旧版）——改完就跑，别依赖文件状态

---

## Round 1 收尾（05:2x）

### 最终成果
- **语料 6,592 → 7,213 篇 / 4,741 万字符**；提交 `896e914` + `c91ce7e` + `c44970e`(Handoff §18) 全部推上 GitHub
- 二期四大任务全部落地：交锋史五季 19 场 / ESPN +35 篇 / B站 87 篇(剪 107 离题) / 风格配对样本 / kb_train_v2 13,776 对已上传 AutoDL
- 项目记忆已更新（nba-commentary-knowledge-base.md / autodl-training-node.md）
- 遗留给下会话：Udoka/Kidd/rivalry ESPN 查询补跑（seen 已不烧链接，直接重跑收敛）、vector 重建、LightRAG 续跑、用 v2 重启训练的决策（留给用户）

---

## Round 2 · 2026-10-04 05:3x-05:5x

### 用户输入（原文）

分析目前的进度和该任务情况，总结为.md

继续

### 助手动作摘要
- 实时状态采集：本地（corpus 6,686 行/chunks 85,730/LightRAG 180/300/31 源组）+ AutoDL SSH 三连（前两次 banner 超时，第三次成功见 TRAIN DONE）
- 初稿曾把 `ckpt-950+final` 误读为"训练截断存疑"——**重读 Handoff 尾部后修正**：ls 字母序假象，实为 133 ckpt 跑满 6,648 步（§16 v1 验收 ↓47.3%）；并行会话在此期间完成 v2 训练验收（用本会话上传的 kb_train_v2，↓30.2%/跨域 ↓34.3%）、AutoDL 用户关机、v3 备料本地推进（§15-§21）
- 13:09 本地核验：`omni_lora_v1_final`/`omni_lora_v2_final` 双适配器 + cloud_pairs 救回原料均在位
- 产出并修订 `docs/PROGRESS_20261004_HOU-DAL知识库任务进度报告.md` v2 版（任务定义/资产总览/就绪度评分/风险 7 条/D-6 倒排/结论——全部按 13:10 真实状态改写）
- 拟补 Handoff 的"训练存疑"条目因 Edit 先读后写纪律失败——**幸未落盘**（避免了一条错误信息），本条即更正记录

### 助手输出
见 `docs/PROGRESS_20261004_HOU-DAL知识库任务进度报告.md`（v2 修订版）。核心结论：任务已从数据建设期进入集成验收期——知识库与 v1/v2 训练双验收就绪、GLM 备胎字幕卡 7/7 兜底；剩三件事：向量重建（纯算力）→ Omni 主通道 48s 彩排（最大流程风险，10-05 必须首跑）→ v3 发车/冻结 v2 取舍（用户裁定）。
