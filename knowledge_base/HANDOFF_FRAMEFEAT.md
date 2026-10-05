# HANDOFF — 火箭vs独行侠知识库标注战役（全量交接 2026-10-05）

> 本文件 = 本对话全量浓缩。上下文将满，**新会话/续跑读本文件即可无损接续**。配套：`SELF_PROMPT_HOUDAL.md`（环境与管线总纲）、`PROGRESS.md`（资产快照）、`docs/FRAME_FEAT_SCHEMA.md`（标注口径）、`docs/CHAMPION_ROADMAP.md`（冠军路线）。

## 一、当前战役状态

**使命**：10月10日比赛日，火箭@独行侠，48 秒现场解说（Qwen2.5-Omni 全双工，风格/语调/语速可控）。

### 画面特征标注战役（当前主战场，kb.framefeat.v1 口径）

| 波次 | 目录 | 产出 | 发现 |
|---|---|---|---|
| v1 Teacher(旧) | BV16THa65EMi/BV1HQhE6uEYk/BV1KyNLeoEFZ/BV1MuHk6XENg | 97 条 teacher_events_all.jsonl | 八字段口径(已归一) |
| 波1 | BV16THa65EMi(8)/BV1aZHr6cESz(7)/BV1ao15B6EMN(8) | 23 份 framefeat | BV16THa65EMi=**01/04交锋集锦**(与gameday对上)；BV1ao15B6EMN=**2K模拟**；BV1aZHr6cESz=火箭训练馆花絮 |
| 波2 | BV1dMHz6dEVj(8)/BV1HQhE6uEYk(8)/BV1KyNLeoEFZ(8)/BV1d4H76PEeB(7) | 31 份 framefeat | **采集污染实锤**：火箭发射模拟游戏/三角洲FPS攻略/通道花絮——EXCLUDE_LIST.json 已列 |
| 波3 | BV1iHhz6JEjg(2019勇士vs火箭经典)/BV1d4H76PEeB(已FPS) | 进行中 | BV1iHhz6JEjg 是 KD 火箭前传经典战 |

**剩余未标注目录**：见 `processed/frame_feats/WAVE3_QUEUE.txt`（19 个，预筛 NBA=Y 的 7 个优先，空标题的需帧判定）。**关键优先**：25-26 赛季真实 HOU-vs-DAL 画面 > 训练/花絮 > 历史经典 > 其他。

## 二、标注接口（统一口径，勿改）

**口径文件**：`docs/FRAME_FEAT_SCHEMA.md` = kb.framefeat.v1。核心：对齐 `world_model/WORLD_STATE_SCHEMA.md` 词汇（game/ball/players[players[].id=HOU_28式/zone/action/pressure]）+ F0-F4 定性标签（features.F2_qual/F3_hint/F4_qual）+ Teacher 八字段（event/key_players/space_creator/gravity_creator/actual_action/alternatives[{option,probability}]/why/counterfactual）+ `material_type` 甄别（real_game/2k_sim/practice/broll）。

**缺失纪律**：读不出→"unknown" 禁止编造；视角外不进 players；记分牌可见才填 game；2K 模拟照标但标 material_type=2k_sim。

**号码表**（HOU 红白/DAL 蓝深）：HOU #7杜兰特 #28申京 #12亚当斯 #10史密斯 #1阿门 #17伊森 #30卡佩拉 #8泰特 #5范弗里特 #15谢泼德 #36斯玛特 #31博格丹；DAL #32弗拉格 #11欧文 #2莱夫利 #21加福德 #25华盛顿 #3马绍尔 #16马丁 #7鲍威尔 #0克里斯蒂 #34阿尔达马。认不出→out_N。

**Agent Prompt 模板**：见 `ANNOTATION_AGENT_TEMPLATE.md`（波1-3 的 prompt 即从此模板实例化；新批次只换【目录路径/帧列表/背景】三处）。

## 三、管线与环境（已验证，照抄）

- Python：`/c/Users/刘智楚/AppData/Local/Programs/Python/Python312/python.exe` + `export PYTHONPATH="D:/Tools/py_pkgs/rag_pkgs"`（ASR 再加 `;D:/Tools/py_pkgs/torch_cu128` 且 PATH 加 torch/lib）
- B站 API：指纹 `GET api.bilibili.com/x/frontend/finger/spi` 领 buvid3/4 + SESSDATA cookie（`tools/bili_cookie.txt`）；搜索页 SSR 正则提 BV；reply ps≤20；1080P=SESSDATA（匿名仅 480P）
- 视频下载：本地 `bili_dl_oss.py`（SESSDATA→DASH→ffmpeg→OSS）；AutoDL `yt_server.py`/`bili_server.py`（mihomo 7890 代理，supervisor.sh 每 5 分钟自愈）——**supervisor 已部署，无限卡模式 7×24**
- OSS：`oss_upload.py`（tools/oss_env.local）；已有 kb/gameday_1010(交锋5场+CCTV) 7.8G + kb/tactics_yt 五件套 16.3G
- GLM：`skills/glm-kb-annotate/scripts/glm_client.py`（5.3*→Anthropic 端点+视觉 image block，429 退避）；ZHIPU_API_KEY 在 `knowledge_base/.env`
- GitHub push 失败→重试/force/`push_github_api.py`

## 四、全对话关键坑（真踩过）

1. Python 路径/PATH cublas/PyAV metadata_errors 补丁（faster_whisper）
2. save_md 重名 __2 副本（批处理前清目录）
3. heredoc f-string 撞花括号；pkill -f 自杀
4. ESPN 文章页 202 反爬（curl_cffi impersonate）；core API seasons/2026；缩写 GS→GSW 等
5. B站：搜索页 SSR 提 BV；playurl 风控最严（冷却 300s）；指纹 spi 连发限流
6. 采集污染："火箭"误召回发射游戏/FPS——**帧判定 material_type 是最后防线**
7. mihomo 僵尸实例占 7890；pkill 后必须验证；supervisor 多实例会争抢
8. SSH banner 限流（服务器高载）→ 180s 重试循环
9. 严禁硬编码密钥（本战役已修一次）；凭据一律 tools/*_env.local/.env（gitignored）

## 五、全对话成果总账（截至本文件）

- 语料 6,796 篇（13+渠道）/ 向量 85,730 / KG 2,092节点+18,117边+1230场映射+886配对
- MP4 归档 47 场 31GB（英文 97h）+ 中文 ASR 39 篇 16.5h + framefeat 54 份（波1-3）
- 训练供数：kb_train_v2.jsonl 18,163 条（训练主导会话产出，pairs schema）
- 比赛 4 场交锋全档案上 OSS + CCTV 全场 OSS + 47 场英文原声本地
- GitHub 最新：`beda30f`→`70847292`→…（以实际为准）；PROGRESS.md/SELF_PROMPT/本文件均在库

## 六、接续指令（新会话逐条执行）

1. 继续 framefeat 波次：WAVE3_QUEUE 中 NBA=Y 且未标注的目录 + bili_up_tmp 未标注目录——**用 ANNOTATION_AGENT_TEMPLATE.md 模板并发派 6-10 个 SubAgent**（其他会话已停，并发余量充足；不允许中途暂停=持续派发直到 15+ 目录全部覆盖）
2. 每波完成：build_corpus.py → commit → push
3. 风格标签（job_style_tags.py）与队过滤（job_team_filter.py）恢复后台跑
4. 服务器侧：supervisor 自愈（yt_server/bili_server），OSS 清单核对
5. 供数：kb_train_v2 音频路径实配 → 对接 train_omni_lora.py
6. 48s 解说脚本生成（素材已齐：交锋档案+球员卡+风格谱系+规则+历史）


## 紧急续跑（2026-10-05 交接）：02/01 交锋 298 帧密集标注

> ⚡ **2026-10-05 20:27 倒序臂已发车（Hermes+百炼，本节下方"双向会师"为最新口径，剩余帧以两侧进度文件为准）**

**素材**：`videos/houdal_0201_frames/`（OSS nba-frames/2026-02-01_独行侠vs火箭/annotated/ 已下载本地，298 张 35s 间隔场景帧，帧号=秒数，02/01 场次 HOU 111-107 DAL @Toyota Center）。
**已完成**：frame_000001–001086 中 32 帧（四个并发 Agent，frame_feats/houdal_0201/）。
**剩余**：frame_001121.jpg 起（步长 35：1121/1156/1191/...到 frame_012921 附近共 ~266 帧）。**勘误：末帧=frame_010396（非 012921），全队列 10396→1121 共 266 帧。**
**续跑方法**：并发 4-6 个 SubAgent，每 Agent 8 帧（帧号连续步长 35），prompt 模板=ANNOTATION_AGENT_TEMPLATE.md 的 framefeat 版+号码表（HOU #7KD/#28申京/#12亚当斯/#1阿门/#17伊森/#10史密斯/#30卡佩拉/#5范弗里特；DAL #32弗拉格/#11欧文/#2莱夫利/#21加福德/#25华盛顿/#3马绍尔/#13马绍尔实穿/#7鲍威尔）。
**已知坑**：记分牌重复读数（回放帧）降置信；马绍尔实穿 13 号（号码表 3 有误，按画面记 DAL_13）；帧号≈秒。
**完成后**：266+32=298 帧全量 -> OSS results 回传 -> 语料重建 -> 推送。
sample/ 还有 10420 张 1 秒帧在 OSS（高密度轮次备用，需要 oss2 分批下载）。

## 双向会师契约（2026-10-05 20:30 定稿）：正序臂 + 倒序臂夹击 266 帧

> ✅ **20:55 会师收官：298/298 全覆盖（缺口 0）。** 倒序臂终态 107/107（0 失败）；合并=新增 101 + 重叠 6（正序优先，倒序版存 `_reverse_dups/`）。质量抽查：末帧 010291 精确读出 Q4 13.7 + 终场比分 HOU 111-107 DAL 与官方吻合。倒序产物溯源归档：Hermes `~/nba-annot/results_reverse.jsonl` + AutoDL `annotated/_reverse/`（watchdog 保留，queue_remaining=0 时 no-op）。framefeat 0201 交锋标注战役**就此完成**，后续只剩消费（语料重建/训练供数）。

## 新线（2026-10-05 21:00 发车）：sample/ 10420 张 1s 高密度帧倒序标注

> 🔁 **21:30 宿主迁移：4090 已关机，sample 线由 Hermes 接管续跑**（断点 166 帧精确续标，帧 10420 全量已落 Hermes `~/nba-annot/sample_frames/`）。下文"4090 本机"均读作 Hermes；产物路径改为 Hermes `~/nba-annot/sample_run/{results_sample.jsonl,progress.json}`；keepalive+watchdog 双守护不变。4090 侧仅留数据盘原件，可随时关机。

- **素材**：OSS nba-frames/…/sample/（1s 间隔，frame_000001→010420，3.1G，帧号≈秒）。此前仅为"高密度轮次备用"，现正式开标。
- **运行态**：`tools/mm/hermes_sample_annotate.py`（由 `autodl_sample_annotate.py` 改路径派生）在 **Hermes** 跑（tmux `annot_s3` keepalive 自愈），倒序 10420→1 先啃 Q4 关键时刻，6 workers ~4.3s/帧，**ETA 明早 ~9-10 点**。百炼 qwen3-vl-plus，kb.framefeat.v1 同口径，annotator=`autodl-qwen3-vl-plus`（线标识不变）。
- **产物**：Hermes `~/nba-annot/sample_run/{results_sample.jsonl,progress.json}`（原地，镜像 cron 已撤）；跑完拆帧入库与 298 线分开目录（建议 `frame_feats/houdal_0201_sample/`，避让 298 线文件名）。
- **纪律**：①会师第二臂：复制脚本改队列方向为正序即可，done_frames 去重自动协作，重叠帧合并时任留其一；②**号码表缺口：HOU #2 芬尼-史密斯**（010420 帧实读实证），各臂勿把 HOU_2 改 out_N；③1s 密集帧与相邻帧内容近似，按本帧独立判读，回放/演播室帧如实降置信；④Hermes 2 核 2G，workers 勿再调高（API 并发与内存余量已定）。

**拓扑**：
- **正序臂**（ZCode SubAgent，glm-5.3-flash，annotator=`zcode-glm-5.3-flash`）：frame_001121 ↑ 步长 35 向推进，产出落 `knowledge_base/processed/frame_feats/houdal_0201/frame_XXXXXX.json`（20:30 实测已到 ~6336，仍活跃）。
- **倒序臂**（Hermes 服务器 203.195.197.190，百炼 qwen3-vl-plus，annotator=`hermes-qwen3-vl-plus`）：frame_010396 ↓ 步长 35 向推，脚本 `~/nba-annot/hermes_reverse_annotate.py`（本地源码 `tools/mm/hermes_reverse_annotate.py`），结果 `~/nba-annot/results_reverse.jsonl`，每 10 帧 scp 回推 AutoDL `…/annotated/_reverse/{results_reverse.jsonl,reverse_progress.json}`；crontab */10 看门狗自愈。

**会师规则**：
1. 倒序臂建队时跳过正序已完成帧（forward_done 快照）；**中段重叠帧允许双标**，合并时同帧去重：优先正序版，倒序版移入 `_reverse/dup/` 备查（两版 annotator 字段可区分）。
2. 进度互查：正序看本地 frame_feats/houdal_0201/ 文件数；倒序看 AutoDL `_reverse/reverse_progress.json`（frontier_frame=最末完成帧，往下递减）。
3. 任一臂到达对方 frontier 即停，不越界。
4. **倒序臂产物落地**：跑完后由任一会话 `scp Hermes:~/nba-annot/results_reverse.jsonl` → 本地拆分为逐帧 JSON（跳过正序已存在文件）→ `build_corpus.py` → commit → push。
5. 冒烟质检已过（2 帧：结构合规/unknown 纪律/球员识别强；回放帧记分牌有 VLM 误读，与正序已知坑一致，confidence 已如实标注）。