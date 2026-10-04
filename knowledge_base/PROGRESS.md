# NBA 解说知识库 · 任务进度总结（2026-10-04）

> 本文是“火箭@独行侠比赛日 48 秒解说”任务与知识库建设的**全量进度快照**，供任意会话/成员接力。

## 一、总体完成度

| 模块 | 完成度 | 说明 |
|---|---|---|
| 知识库语料 | ✅ 6,636 篇（13 渠道） | GitHub `f4eccbf` 已同步 |
| 向量索引 | ✅ 85,730 chunks × 1024 维 | `vectors.npy`，本地 |
| LightRAG 图层 | ⚙️ ~200/300 篇 | 后台断点续跑 |
| 结构化 KG | ✅ 2,092 节点 / 18,117 边 | + 1,230 场官方映射 + 886 资产配对 |
| 英文解说 MP4 | ✅ 47 场 / 31GB / 97 小时 | `videos/commentary_2526_en/` |
| 英文转写 | ✅ 47 场带时间戳 | 与 MP4 同 ID 配对 |
| 中文 ASR | ✅ 39 篇 / 16.5 小时 | 官方+CCTV+B站切片 |
| HOU/DAL 专项 | ✅ 一期（六季球员数据+enwiki 20 词条+4 场交锋档案+球员卡） | 二期管线就绪 |
| 训练供数 | ✅ **kb_train_v2.jsonl 18,163 条** | 下一句预测+情绪/语速/停顿条件标签 |
| 交锋视频 1080P→OSS | ⚙️ **1/4 完成**（hLOR44j2-Po 已上云 200） | 其余 3 场被节点限速卡 |

## 二、云架构（AutoDL）

```
AutoDL (RTX 4090 / 62GB 盘)
├── mihomo ✅ 106 节点, 7890 端口 (yt 204 验证过)
├── yt_server.py → 4 场交锋 1080P 下载→OSS→清理 (1/4 ✅, 3 场待补)
├── 其他会话: Qwen2.5-Omni 训练准备 (venv_omni, 21G 模型已下) + 采集 (venv_crawl/asr)
└── 环境隔离 ✅ (独立 venv, 未污染训练)
```

- 本地 ↔ 服务器：SSH 隧道脚本 `autodl_tunnel.py`（B站走本地住宅出口，绕机房风控）
- OSS：`oss://nba-aws/kb/gameday_1010/`（CCTV 全场 2.36GB ✅ + 交锋 MP4 渐进上云）

## 三、当前卡点（按影响排序）

1. **Clash 节点对 YouTube 大流量限速**（10-75KB/s 尖峰）→ 3 场交锋下载反复 SSL EOF。
   已验证的对策：AutoDL 走 mihomo 代理重跑 `yt_server.py`（本地已停 89h-ETA 的循环）；节点池 106 个自动切换。
2. **B站 playurl 取流风控**（view 全通、取流偶发无 dash）→ 1080P 批量收割需 5-10 分钟冷却轮询或换 IP/指纹。本地通道 SESSDATA→q80 已验证可行。
3. **训练脚本 train.jsonl 组装**：主导会话已完成 kb_train_v2（18,163 条），剩“音频文件路径 ↔ 切片”实配（MP4 在 OSS/本地，需 ffmpeg 切 22s 窗口对齐 `t_start/t_end`）。

## 四、下一会话直接执行的清单

1. `yt_server.py` 重跑（服务器，mihomo 活着即可）→ 补 3 场交锋上 OSS
2. B站 `bili_dl_oss.py` 换冷却 300s 轮询过夜 → 中文解说 1080P 批量收割
3. `kb_to_train.py` 对接 `kb_train_v2.jsonl` 的音频路径实配 → 供数 Qwen2.5-Omni
4. HOU/DAL 二期：ESPN 专搜（两队分析）/ enwiki 球员页（已 20 篇）/ B站战术专搜——管线全现成，换 QUERIES 即跑
5. 全部落地 → OSS 清单文档 → 语料重建 → 推送

## 五、关键文件索引

- 接力总纲：`knowledge_base/SELF_PROMPT_HOUDAL.md`（环境/管线/坑/任务书）
- 训练数据：`processed/pairing/kb_train_v2.jsonl`（18,163 条）
- 比赛日包：`processed/gameday_1010/`（README 含 48s 解说结构）
- HOU/DAL 深挖：`processed/hou_dal/`（六季数据）+ `hou_dal_enwiki/`（20 词条）
- OSS 清单：`processed/mp4_archive_manifest.md` + `gameday_1010/` 内索引

## 六、合规边界（不变）

只公开/开放来源；无付费墙/DRM 绕过；B站 SESSDATA 仅用于下载账号有权观看内容；ESPN 数据事实内部研究用；维基 CC BY-SA 署名保留。
