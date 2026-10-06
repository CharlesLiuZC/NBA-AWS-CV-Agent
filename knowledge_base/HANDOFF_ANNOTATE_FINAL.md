# HANDOFF — 标注战役全量交接（2026-10-05，上下文压缩前锚点）

> **压缩后第一动作**：读本文件 + `SELF_PROMPT_HOUDAL.md` + `PROGRESS.md`，然后按第六节继续派发标注。

## 一、当前主战役：framefeat + pro-annotate 双口径标注

### 1. 已完成（全部已推送 GitHub）

| 批次 | 产出 | 位置 |
|---|---|---|
| v1 Teacher（GLM API） | 97 条 teacher_events_all.jsonl（八字段） | processed/teacher_events/ |
| framefeat 波1-4（SubAgent） | ~87 份 kb.framefeat.v1（15+ 目录） | processed/frame_feats/ |
| **02/01 交锋波1（SubAgent 并发×4）** | **32 份 houdal_0201 真实比赛专业标注** | processed/frame_feats/houdal_0201/ |
| pro-annotate 冒烟（GLM API） | identify/counterfactual_pro/commentary_pro 各 2 帧 | processed/pro_annotate/houdal_0201_frames/ |
| 风格标签（内联+驱动+SubAgent） | **4,347+ 段 / 26 转写** | processed/style_tags/ |
| 纯度过滤（GLM API） | 187 篇 HOU/DAL 分类（置信 0.96） | processed/team_filter/index.jsonl |

### 2. 进行中（本轮启动）

**`pro_run.py` 全量批**：02/01 交锋帧 110-298 区段，38 采样帧 × 4 job（identify→counterfactual_pro→commentary_pro→space_gravity），后台任务 `exec_1c8188f4`，日志 `logs/pro_full2.log`。**完成后需 git add -A 提交推送**。

## 二、02/01 交锋剩余 260 帧续跑（最高优先）

**素材**：`videos/houdal_0201_frames/`（298 张 35s 间隔场景帧，帧号=秒，02/01 HOU 111-107 DAL @Toyota Center，来自 OSS `nba-frames/2026-02-01_独行侠vs火箭/annotated/`；sample/ 还有 10,420 张 1s 帧备用）。

**已完成帧**：frame_000001–001086 中 32 帧（见 processed/frame_feats/houdal_0201/）。

**续跑方法（两种均可）**：
1. **GLM API 通道**：`cd skills/pro-annotate/scripts && python pro_run.py "D:/Desktop/NBA AWS/videos/houdal_0201_frames" identify,counterfactual_pro,commentary_pro,space_gravity 38 5 22`
   - 参数：limit=每批帧数, every=采样步长, start_from=采样后列表偏移（**注意**：`imgs[::every]` 后再切片；帧110≈采样位22，帧298≈采样位59）
   - ⚠️ 已踩坑：start_from 超过采样列表长度会 0/0 空跑（无报错）——用 `ls processed/pro_annotate/houdal_0201_frames/ | wc -l` 核对产出数
2. **SubAgent 通道（用户指定优先）**：按 `ANNOTATION_AGENT_TEMPLATE.md` 模板并发派发，每 Agent 8 帧（帧号连续步长 35），prompt 中【目录路径】= `D:\Desktop\NBA AWS\videos\houdal_0201_frames\`，帧清单按 frame_001121/001156/...（步长 35）填写

**号码表（本场实况纠错版）**：HOU #7杜兰特 #28申京 #12亚当斯 #10史密斯 #1阿门 #17伊森 #30卡佩拉 #5范弗里特（红/白客队）；DAL #32弗拉格 #11欧文 #2莱夫利 #21加福德 #25华盛顿 **#13马绍尔(实穿13,号码表3有误)** #7鲍威尔 #0克里斯蒂（蓝/深主队，Toyota Center）。

## 三、六槽位 kb.pro.v1（用户最新指令的落地形态）

**六个 skill job**（`skills/pro-annotate/scripts/pro_run.py`，JOBS 字典）：identify（记分牌+球员识别+数据卡）/ space_field（空间=无球无人地+高斯影响源+动量丢失身后）/ gaze_biomech（朝向/注视/注意力锥±35-60-90/负荷）/ win_context（**确定性计算**：剩余回合=秒/14.6，clutch=末5分钟分差≤5）/ counterfactual_pro（**冠军核心**：hidden_contributor+归因链+Top-4替代概率）/ commentary_pro（§25 冠军叙事模板）。

**冒烟质量实证**：反事实链"伊森中路填充引力→防守人二选一→卡佩拉被放空→阿门吊传终结"（processed/pro_annotate/houdal_0201_frames/frame_003151__counterfactual_pro.json）。

## 四、风格标注（并行线）

- 脚本：`scripts/annot_inline.py <bvid>`（ZCode 内联，JSONL 容错+断点），后台驱动 `annotate_driver.py`（正序）
- 已完成 26 个转写（4,347+ 段），**正序驱动与倒序派发按文件首字母相向错开**
- SubAgent 派发模板：`ls processed/yt_commentary/*.md` 对比 `style_tags/`，未标的逐个 `python scripts/annot_inline.py <bvid>`

## 五、全部坑位（本对话真踩过，勿重踩）

1. pip --target 会拖 CPU torch；pypi 直连卡死→清华镜像
2. GLM 长生成必须 stream；Anthropic 端点取 content[] text 块；429 退避 20-95s
3. **GLM 输出常为逐行 JSONL 非数组**——解析需容错（annot_inline 已修）
4. ESPN 文章页 202 反爬（curl_cffi impersonate）；B站 playurl 风控最严（view 全通也可能取流失败）——冷却 300s/换指纹/多轮收敛
5. B站指纹：`GET api.bilibili.com/x/frontend/finger/spi` 领 buvid3/4；finger/spi 连发限流
6. "火箭"关键词误召回（发射游戏/模型火箭/FPS）——**帧判定 material_type 是最后防线**，EXCLUDE_LIST.json 已列 5 个
7. save_md 重名 __2 副本——重跑批处理先清目录
8. heredoc f-string 撞花括号→独立脚本 SFTP；pkill -f 自杀
9. pro_run start_from 参数是采样后列表偏移，超界=0/0 空跑（无报错，需核对产出数）
10. SSH banner 限流（服务器高载）→180s 重试循环；mihomo 僵尸实例占端口
11. 严禁硬编码密钥（本战役修过一次）；凭据在 .env/oss_env.local/bili_cookie.txt/autodl_pw.txt（全 gitignored）

## 六、续跑指令（逐条执行）

1. 等 `pro_full2` 完成通知 → `git add -A knowledge_base/ && commit && push`
2. **并发派发 SubAgent 标注剩余 260 帧**（模板见上，每 Agent 8 帧×4-6 并发，持续派发不允许暂停）
3. 风格标注剩余 ~39-16=23 个转写（正序+倒序两路继续）
4. 全部落地 → `build_corpus.py`（注意：framefeat JSON 摄取补丁上次转义写坏已回滚，重写时用独立转换脚本）→ 推送
5. 48s 解说脚本生成（素材全齐：交锋档案/球员卡/风格谱系/规则/历史/266帧标注完成后）

## 七、知识库资产总账

语料 6,837+ 篇 / 向量 85,730 / KG 2,092 节点 / MP4 归档 47 场 31GB / 中文 ASR 39 篇 16.5h / style_tags 4,347+ 段 / Teacher 97 条 / framefeat 176+ 份（本轮持续+）/ kb_train_v2 18,163 条 / HOU-DAL 六季数据+enwiki 20 词条+4 场交锋档案。GitHub `13c57ffa` 之后持续推送中。


## ✅ Q4 决胜段 pro-annotate 阻断已解除（2026-10-06 更新，替代 10-05 误诊记录）

**真根因（10-05 记录的"格式变化"系误诊）**：glm-5.3-flash 的 **thinking 吃满 max_tokens 预算**——精确复现 `stop_reason=max_tokens, output_tokens=2600, content=[thinking(空)]`，text 根本没机会生成。长 system/深度任务（counterfactual_pro）触发大量 thinking；简单 prompt thinking 短所以显得"正常"。
**最终修复（三层，全部落地）**：
1. `glm_client.chat()`：空 text + stop_reason=max_tokens → 自动倍增预算重试（2600→5200→10400，上限 16000），所有调用方受益
2. `glm_client.extract_json()`：新增 `find_json_objects()` 括号配平扫描（容忍噪声/JSONL/截断碎片），取键最多对象
3. `pro_run.py`：EXPECTED 槽位校验（顶层缺期望键拒绝入库）+ FAIL 时 `.raw.txt` 留痕 + 链式 job 无 identify 前置自动 skip
**验证**：故障帧 frame_003221 端到端通过（两次升档后产出完整 counterfactual_pro+gravity_chain，隐藏贡献链质量在线）；补跑批次 0 FAIL，生产环境 4+ 次自动升档全部成功。
**审计**：`audit_pro_annotate.py` 全目录 130 产物 0 坏碎片；10-05 遗留坏产物 frame_000001__counterfactual_pro.json 已移入 `_quarantine/`。

## 当前 pro_annotate 完成率（2026-10-06 补跑完成 ✅ 全绿）

| Job | 完成 | 样本 |
|---|---|---|
| identify | 37 | 已识别帧全集 |
| win_impact | 37 | 100% |
| counterfactual_pro | 37 | 100% |
| commentary_pro | 40 | 37+3 冒烟扩展帧 |
| space_gravity | 37 | 100% |
| gaze_biomech | 58 | 37+21 旧进程扩展帧 |

终审计（audit_pro_annotate.py）：246 产物 0 坏碎片；7 份 .raw.txt 为故障模式诊断留痕（thinking 吞预算/散文输出两类）。
**扩样本方向**：pro 六 job 已在 37 帧样本上齐套；扩到更多帧只需重跑同一命令（已存在文件自动跳过），每帧六 job ≈ 8-12 分钟（含 thinking 升档）。

**注意**：frame_feats（framefeat.v1 口径）对同一批帧有 122+ 份已完成标注（不含 pro 槽位），pro 槽位是增量增强。
