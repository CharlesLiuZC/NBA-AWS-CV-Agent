# AUTODL 数据采集 + 副语言管线（2026-10-04 起全部在云上执行）

> 原则：**数据直接在 AutoDL 下载/生产，不再本地上传**（mp4 直传 18 分钟/2.25GB 太慢）。
> 范围纪律：只采公开内容（无付费/DRM 绕过），训练/评测按场次切分。

---

## 1. 连通性实测结论（2026-10-04，westc 实例）

| 目标 | 结果 | 分工 |
|---|---|---|
| YouTube（含学术加速） | ❌ 不通（turbo 只保 github/hf） | **留在本地 Clash**（fetch_youtube_mp4.py 已产 26 场） |
| B站 | ✅ 200 直连 | **AutoDL**（yt-dlp bilisearch+下载已验证） |
| 抖音/快手 | ✅ 200 | AutoDL（用四个平台逆向包，见 §3） |
| GitHub/HF | ✅ turbo 加速 | 权重/工具下载 |

## 2. 爬取工作区（AutoDL）

- 爬取 venv：`/root/autodl-tmp/venv_crawl`（yt-dlp 2026.08.19 + fastapi/uvicorn/httpx）
- 采集器：`/root/autodl-tmp/crawl_zips/bili_crawl.py` —— 8 组两队查询（全场回放/集锦/中文解说/战术分析/球星集锦），每查询搜 6 条、时长过滤 3-90min、480P+最佳音质、tmux 会话 `bili`；状态 `logs/bili_status.json`，产物 `data/bilibili/<BVID>.mp4`
- **用户资料库**：`/root/Github项目/`（19 个项目已解压）：四个平台逆向包（TiktokApis/BilibiliApis/XApis/KuaiShou-Spider，纯 Python 可裸跑，无需 docker——AutoDL 容器内无 docker）+ YoutubeDownloader-prime + mmpose/COCO-WholeBody/supervisely/CVAT（CV 训练参考）+ graphrag/LightRAG/ragflow/RAG_Techniques/llmwiki/youtu-graphrag/Awesome-GraphRAG（KB 参考）+ NBA-Data-Scraping/Visualization
- **已踩坑（修复进脚本）**：① bilisearch 返回纯数字 av 号，URL 必须加 `av` 前缀 ② yt-dlp 选项是 `--no-part` 不是 `--no-parts` ③ B站分段合成后文件名是 BV 号（不是 av 号），have 去重按实际文件

## 3. 副语言管线（用户裁定：逐字稿+音频原始数据同训）

**为什么**：Omni-LoRA 只喂文本逐字稿 = 模型学会说什么，学不会怎么说。情绪/停顿/节奏/语气必须作为**条件标签**进入训练对。

**技术选型**（调研结论 2026-10-04）：
- MiniMax Speech-02/2.6 情绪训练细节**未公开**（只有产品 API 文档）——可借鉴思路：**自然语言标签做 sub-word 级韵律/情感控制**
- 开源落地：**SenseVoice-Small**（FunASR，一次前向=转写+4类情绪+音频事件，中文强）+ **librosa**（F0 均值/方差=音高起伏、RMS=能量）+ whisper 段间隙（停顿时长）+ 字/秒（语速）
- 训练侧用法：每条训练对注入条件标签（如 `[emotion=excited][rate=1.3][pause=0.8]`），Omni-LoRA 学"事件上下文→副语言条件→韵律"映射（CosyVoice instruct/Qwen-Audio 同构）

**管线**：`/root/autodl-tmp/crawl_zips/para_extract.py`（tmux 会话 `para`）
```
输入: data/cctv_dal_hou_16k.wav (ffmpeg 预抽 16k mono; HEVC mp4 soundfile 读不了,必须预抽)
     + datasets/pairs/cctv_dal_hou_asr.jsonl (whisper 4665 段)
输出: datasets/pairs/cctv_dal_hou_para.jsonl
     {start,end,text,emotion,rate_char_s,pause_before,f0_mean,f0_std,energy_rms}
状态: logs/para_status.json
```
**踩坑**：librosa/soundfile 不认 HEVC mp4 → ffmpeg 先抽 wav（3.26h≈376MB）

## 4. 数据产能现状（T1 目标 50-200h 的进度）

| 来源 | 体量 | 状态 |
|---|---|---|
| 锁定场中文解说（ASR+副语言） | 3.26h（4665 段全转写） | ✅ ASR 完成；para 在跑 |
| B站两队定向采集 | 每场 0.3-1.5h | 🟢 bili 爬虫在跑（8 查询循环） |
| 英文 26 场（本地归档） | ~40h | 待 OSS 中转上云（第二批） |
| YouTube 新场次 | 每场 ~40min | 本地管线（云不通） |

## 5. 运维

- tmux 会话：`asr`(完成) / `bili` / `para`；全部带 status.json 心跳
- Hermes cron `autodl-train-monitor`（30min）：抓 `logs/*_status.json` + GPU + 磁盘，不可达/完成微信推送
- 权重与数据纪律：runs/ 每日 git+OSS 双备份（AutoDL 释放即清盘）

## 变更记录

| 日期 | 版本 | 变更 |
|---|---|---|
| 2026-10-04 | v1.0 | 初版：连通性判决/爬取工作区/副语言管线/数据产能表；ASR 4665 段完工 |
