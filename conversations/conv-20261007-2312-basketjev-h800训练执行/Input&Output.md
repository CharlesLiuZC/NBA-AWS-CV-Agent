# conv-20261007-2312-basketjev-h800训练执行

## 会话身份
BasketJEV 训练线 Main Agent（GLM-5.3，ZCode 会话）。用户直接指令线（绕过 DISPATCH 派发，用户口令优先）。
依据：GPT 6 Astra ultra 三份文档（D:\下载\ 下）+ 用户 SSH 实例指令。

## Round 1 — 2026-10-07 23:12

### 用户输入（原文，SSH 密码脱敏不入库）
> 这是GPT 6 Astra ultra给的一个技术架构的路线，然后你先详细地读取里面的实现方式以及具体的实现内容。按照GPT提供的多Agent训练执行编排操作。以附件中的H800_完整训练方案为参考
> H800实例的SSH：ssh -p 42877 root@connect.westb.seetacloud.com
> [密码用户提供，已存本地 %TEMP%/h800pass.sh，严禁入库]
> 执行

附件四份已读全文：
1. `NBA_AWS_BasketJEV_技术路线完整建议_20261007.md`（LAYA vs JevOmni → 自研 BasketJEV/CourtJEV 共享权重 10-Agent System-1；JevOmni 只做离线 Teacher）
2. `BasketJEV_AutoDL真实训练方案_完整对话_20261007.md`（SportVU 2015-16 主训练集 / MART / Basketball-U；T0-2s→T0 因果窗口；四分类+PassTarget+Trajectory+Value 四头；50M-200M 参数；BC→CTDE，先不做 MAPPO）
3. `BasketJEV_GLM5.3_多Agent训练执行编排_20261007.md`（Main Agent + S1-S11 Subagent；Step 0-14；Gate G0-G13；十条全局规则；run provenance）
4. `BasketJEV_AutoDL_H800_训练环境与算力规范_20261007.md` + `BasketJEV_H800_完整训练实施方案_20261007.md`（Python 3.10 + PyTorch 2.5.1 + cu121 + BF16；H800 用来计算不用来等待；320GB 存储规划；1% smoke → 10% pilot → full pretrain → finetune → calibration → ablation）

### Assistant 计划与动作摘要
- 开局合规：aoci_rules 已读；建本日志；REPORT_BOARD 追加启动汇报。
- SSH：本机 id_ed25519 带 passphrase（他线所生），生成专用免密钥 ~/.ssh/id_h800_basketjev 注入实例 authorized_keys，免密打通（helper=/tmp/h800.sh）。
- H800 勘察：**H800 PCIe 80GB / driver 580.82.07 / Ubuntu 22.04.4 / 176 vCPU / 1007GB RAM / 数据盘 320GB 全空 / 无 python conda / GitHub 直连 ~1KB/s（必须 source /etc/network_turbo）/ turbo 可用**。
- 编排启动：派 S1（仓库契约盘点，Explore）、S2（SportVU/MART/Profile 数据源侦察，general-purpose）后台 Subagent；H800 后台装 Miniconda（清华镜像）。
- 代码落地策略：本地 repo 写 basketjev/ 新包（不动 world_model 现有 writer），tar→scp 部署 H800，训练产物/manifest 留 H800 + 回传关键报告。

### 关键裁定（Main Agent）
- 执行顺序按 GPT 编排 Step 0→…，但环境搭建与数据侦察并行，不串行等待。
- 第一步交付目标（今晚）：conda env + torch 验收 / SportVU 首批下载 / CanonicalTrackingDataset 管线跑通 / 1% smoke overfit 达 Gate。
- 世界坐标：进攻方向统一映射 attack→x=94ft；25Hz raw 权威保留，10Hz 训练版。
- Split：game-level 70/15/15；Gold Eval 后置人工标注（训练绝不触碰）。

## Round 2 — 2026-10-08 00:0x（用户补充指令 + v2 文档对齐）

### 用户输入（要点）
1. 学术加速订阅 URL（备用通道，用户提供，未入库）
2. **AWS S3 明早 9:00 清空，务必提前处理好数据**；AWS 密钥有一套自动获取链路
3. 附件 Clash Verge exe（本机代理存在依据）
4. "继续完成"
5. （随后）文档已更新为 v2 统一版（LAYA+JevOmni+BasketJEV 三轨），以最新为准

### v2 对齐裁定（Main Agent）
- v2 §111 第一优先级 = 数据+causal contract —— 本线正在执行的主线不变
- 新增 LAYA（P3/P4）/ Jev-Omni（P5）轨道与三 conda 环境隔离，在数据管线后启动，不阻塞主线
- 本线 basketjev/ 代码结构与 v2 §99 目录吻合，teachers/ 在 P3 时补
- AWS S3：本地 SSO token 均已过期，回收由既有回收线（memory 记录存活）负责；BasketJEV target-domain 数据依赖已上报主 Agent 确认

### 执行实况（H800）
- **数据源实锤（S2）**：主源 linouk23/NBA-Player-Movements 636 场（3.79GB，2015-10-27~2016-01-23）；neilmj 已被清空；sealneaward 字节同源备选。moment=6 元素 [period,unused,gclk秒,sclk秒,unused,实体]，顶层 events 嵌 moments —— 解析器已适配
- **格式适配 bug 修复链**（真实数据驱动）：7z 内部是 gameid.json 非日期名 / shot_clock=None 防护 / idxmin NaN 组 / actor_pos 索引错位 / **Pass=0 根因=球飞行期 possessor=nan 导致相邻帧转移永不出现**（改为 last_holder 状态机跨间隙转移）/ pivot_table dropna 丢列致 reshape 崩（补全 (feature×player) 列网格）/ SportVU 相邻 event moments 重叠致 t 重复（canonicalize 尾部 t 去重）/ 末帧样本边界
- **验证结果**：单场 NOP@DAL 事件 763（pass 334 / drive 388 / shoot 41，真实量级）+ decision 样本 962 + pass target 334/334 全解析 + causal check 全过
- **全量构建**：193 场成功 / 仅 4 个已知坏 7z（S2 预告 32B 坏件），split 138/24/31 train/val/test，磁盘仅用 18G/320G
- torch 2.5.1+cu121 wheel 已用 24 段并行下载（<100s 拿下 2.4GB），依赖经 tuna 安装中
- 下载进行至 214/636 场

### 工程坑记录（复用价值）
- H800 sshd 正常但本机旧 key 带 passphrase → 新建专用 key id_h800_basketjev
- **pkill/pgrep -f 自匹配陷阱**：ssh 远程命令串含目标字符串时会杀死自己的会话（三次踩中）→ 拆独立命令或用 -x
- 阿里云 pytorch 镜像单连接限速 ~107KB/s → 24 段 curl range 并行=极速
- 本地共享 anaconda 环境 pandas/numpy2.5 ABI 冲突 → 单测全部改在 H800 干净环境跑

## Round 3 — 2026-10-08 01:1x（Phase 0+Pilot 达标，过夜编排挂起）

### 执行结果
- **Phase 0 smoke overfit 达标**：GPU burn-in 90s 无 Xid → 1% overfit loss 6.49→4.90 无 NaN
  - 修复三个模型 bug：time_pool 维度错（改时间注意力池化）/ GraphAttention block mask 形状 / target_head 语义（改每-other 标量分）/ padding mask 对 float 用 ~ 恒真（NaN 根因之一）/ normalize 全局 nan_to_num
- **10% pilot 达标（G7 过门）**：19 场 43k 样本 3000 步，loss 1.54→0.34，val mask recon 0.0196，**val trajADE 3.008ft < trivial CV 3.128ft**，吞吐 3840 samp/s @ batch256
- **模型**：16.33M 参数（记录：小于规范 50M 目标，先验证架构正确性，后续可加深到 50-100M）
- **过夜编排挂起**（/root/orchestrate_full.sh）：等 636 场下载完 → build_all 补齐 → full pretrain 20000 步 @ batch512
- **v2 P3 准备**：LAYA env 安装中（复用 torch wheel）；laya_state_compiler.py 完成并真实数据冒烟通过（backcourt/21.7m/rim_facing/closing 等语义合理，template_version=bds-v1 固定）
- **runtime/batch_inference.py**：10-Agent 旋转批实现（每 slot 轮转 actor 位+各自视锥重算，单次 forward 出 10 策略）+ latency benchmark p50/p90/p99

### 数据资产（H800 /root/autodl-tmp/datasets）
- raw: 636 目标（下载进行中）；canonical + decision_v1/{decision,pretrain}/game_<gameid>.npz
- split.json: game-level 70/15/15（当前 138/24/31，随补齐增长）
- run manifest 均落 /root/autodl-tmp/runs/<run_id>/manifest.json（git_sha/config_hash/seed/env 齐全）

### 下一步（按 v2 执行顺序）
1. 明晨收 full pretrain（G8 前）→ decision finetune（--init 预训练 ckpt）
2. 校准（temperature scaling on val）+ 统一评估（quick_eval：F1/Brier/ECE/target Top-k/ADE）
3. LAYA zero-shot benchmark（同 Gold val split，compiler 已就绪）
4. BasketJEV > Rule/MLP 基线对照（MLP baseline 待写）
5. runtime latency benchmark 实测

## Round 4 — 2026-10-08 01:5x（无卡模式问询 + GPU 空转纠偏 + memmap 攻坚）

### 用户输入
> H800在下载的时候，现在我使用无显卡启动？目前什么情况呢

### 裁定：不切无卡模式（三理由）
1. 过夜编排终点是 GPU 训练，切无卡必须关机→所有 nohup 进程（下载/编排）全灭，SSH 端口还有变更风险
2. 真问题是编排脚本设计失误：干等下载让 GPU 空转——已改为立即用现有 193 场开训（H800 用来计算不用来等待）
3. 省的钱（约 10 元级）远小于断链重排成本

### 攻坚记录（三次迭代后 GPU 满载）
1. 16 workers OOM 被杀：**容器 cgroup memory.max=128GB**（非宿主 1TB！）——ShardDataset 无缓存上限，16 worker 各自缓存全 shards → 修 LRU + 降 workers，仍饿（npz 压缩随机访问差，7 分钟出不了首步）
2. **memmap 方案**（mmap_convert.py + MmapDataset）：193 shards 一次性拼成 X.npy 5.08GB + R.npy 2.29GB 等，OS 页缓存跨 worker 共享 → GPU 97% / 4319 samp/s
3. mmap 版 NaN：最小复现实验定位——**MmapDataset 漏 nan_to_num，traj loss NaN×0=NaN 传染**（ShardDataset 一直有此清洗）→ 修后 loss 4.99→0.41 正常收敛
- 工程坑第四踩：kill 与 start 同一 ssh 命令串必然自匹配自杀 → 固化"kill/convert/start 三独立调用"纪律

### 当前态（01:5x）
- full pretrain 运行中（432k 样本/20k 步/batch512，预计 ~1h）+ 下载 534/636 + LAYA env 0.4.0 就绪
- 下载完成后需手动/自动：build_all 补齐 → pretrain_mm 重建 → （可选续训）→ finetune

## Round 5 — 2026-10-08 02:0x（用户令：无人值守休眠链+自动关机）

### 用户输入
> 写一个休眠期，完成训练达到标准、校准、评估，完成计算和数据汇报后，自动关机H800

### 落地（auto_night.sh，PID 25980 已启动）
A. 等 full pretrain（跑中 4000/20000 步 loss 0.34）→ **Gate A**：val trajADE < trivial CV（3.128）
B. 等下载（~600/636）→ build_all 补齐 → **split 隔离 mmap 重建**（pretrain 只用 train 场，decision 分 train/val/test 三份 mm——防 test 泄漏）
C. finetune（--init 预训练 ckpt，6000 步）→ **Gate B**：val macro-F1 > 0.28（>随机 0.25），不达标自动降 lr 重试一次
D. 校准：calibrate.py（temperature scaling on val，LBFGS，产出前后 NLL/Brier/ECE + reliability 表）
E. 评估：evaluate.py（test-only game 隔离，重算全指标不信训练日志）
F. 汇报：SUMMARY.json（全指标+gates+数据集统计）落 /root/autodl-tmp/reports/
G. sync → **/usr/bin/shutdown 自动关机**（10h 硬超时兜底：杀残留进程照样出报告关机）
- 取消方式：关机前 `pkill -f auto_night`
- 新组件：mmap_convert 加 --split-json/--subset；finetune 加 --mmap-dir；calibrate.py；evaluate.py（game_sample_indices 按 split 过滤）
- 本地 automation-0a92f077（10/8 04:00 一次性）会在关机前窗口尝试拉 SUMMARY 汇报；SSH 失败=已关机，报告在数据盘开机可取
- 预计时间线：pretrain ~02:30 完 → 全链 ~03:15-03:30 完成关机
- LAYA zero-shot 不进夜间链（v2 GPU 排程纪律：不让两训练抢卡；明晨开机后跑）

## Round 6 — 2026-10-08 03:0x（夜间链收官：推断已按令自动关机）

### 实况链（SSH 最后一次成功读到的状态）
- **Gate A：PASS**（pretrain val trajADE 2.7014 < trivial 3.1276，full 20k 步 loss 0.29）
- 下载 636/636 全量完成
- build：624 ok / 11 err（4 坏7z + 1 非7z + 6 因果检查严格拒绝——宁丢1%场不放水）→ 630 场 decision shards，split 417/96/111
- split 隔离 mmap 重建完成（02:38）
- **finetune 启动**（02:38，398,138 训练样本，已加载 pretrain ckpt，GPU 97%）
- 随后 SSH 断：DNS 被 Clash fake-ip 劫持（198.18.0.34，TUN 模式拦截公共 DNS 亦返回假 IP，DoH 解析真 IP=116.172.66.188）；**真 IP 直连 TCP 可达但无 banner 立即关闭 = AutoDL 关机后 NAT 端口残留假象**（memory 已知模式）；时间线（finetune~15min+校准+评估+汇总≈03:02）与关机吻合 → **推断夜间链已按用户令走完全程并自动关机**

### 待办（开机后）
1. 从数据盘取 /root/autodl-tmp/reports/SUMMARY.json（全指标+gates）
2. 确认 Gate B（finetune macro-F1）与校准/评估结果，如实汇报（若 FAIL 也在报告里）
3. LAYA zero-shot（P3）
4. basketjev/ 包 + SUMMARY commit 入库
5. 本地 04:00 automation-0a92f077 会记录"SSH 失败=已关机"

## Round 7 — 2026-10-08 03:3x（开机收官：结果汇报+LAYA对照+入库）

### 用户输入
> 我现在帮你开机，你拉取summary给我真实指标，然后跑 LAYA zero-shot 对照（P3）、把 basketjev/ 包连同结果 commit 入库。已开机，呈现所有数据给我

### 真实指标（全部 checkpoint 重算）
- **夜间链完整走完**（auto_night.log 末行 = AUTO_NIGHT_COMPLETE -> shutdown 02:51）
- Gate A PASS：pretrain val trajADE **2.7014** < trivial 3.1276
- Gate B PASS：finetune val macro-F1 0.8833
- **test（111 场未见比赛，n=107,454）：acc 92.43% / macro-F1 88.31%**（与 val 一致无过拟合）
- per-class F1：shoot .879 / pass .993 / drive .931 / hold .912
- 校准：T=1.0836，test ECE 0.09% / Brier .1075（校准前 ECE 0.63%）
- pass target：top1 .164 / top2 .281 / MRR .333（9 槽含对手槽，弱项如实记录）
- evaluate 阶段原报错（load_checkpoint 返回 int）已修复重跑

### T0 语义诚实声明（写入报告 README）
当前 T0=动作起始帧，指标语义=「起始帧动作识别」而非「提前预测」；因果纪律未破（切片≤T0/game split/校准仅val）但任务难度语义必须如实标注；v1.1 做前移消融量化真实提前量

### LAYA zero-shot（P3 完成）
- 探针验证 API（DecisionResult.values["next_action"].choice/.probabilities）
- laya env 补 pandas/pyarrow/transformers 4.57.6
- **结果：acc 24.75% / macro-F1 0.1157 ≈ 随机（零样本下限确立）**；494 samp/s
- BasketJEV 92.4% vs LAYA zero-shot 24.8%（67pp 差距=篮球专项训练价值证据，v2 §104 表首行落地）

### 入库
- commit 113b9ce72（37 文件 3618 行：basketjev 全包+reports/20261008_h800_run1 五件套+README 含 T0 声明）已 push main

## Round 8 — 2026-10-08 07:0x（Day2 七项实验收官，commit f2e395cfb 已 push）

### 用户输入
七项指令：①T0前移消融(含两张图) ②Rule/MLP基线 ③LAYA FT ④Jev-Omni ⑤ablation ⑥runtime延迟 ⑦target-domain 适配
（中途）系统盘 94% 告警 → 处置：pip/HF 缓存+ wheels 全部 mv 数据盘+软链重定向，95%→59%

### 重大数据 bug 双修（本轮核心发现）
1. **pass 样本 actor/target 同人**：旧 build 用 T0 帧 possessor 当 actor，而 pass 事件记录在接球帧 → 主口径 pass 样本 actor=接球人 target=接球人（slot0 噪声标签）。新 build 用事件 actor（传球员），主口径重建重训（v3）
2. **target_slot off-by-one**：slots.index()∈1..9 被直接当 0..8 的 logits 索引 → shift FT CUDA assert + 主 run target 指标错位（16.4% 假低）

### 最终数字（v3 干净口径）
- 主：**test acc 93.2% / macroF1 89.1% / 校准 ECE 0.14%**（111 场）
- T0 前移：-0.3s 88.6%/.784；-0.5s 83.6%/.718；起始帧模型零样本迁移即崩至 40%（证实信号依赖）→ **真实预测能力成立**
- ablation：no-graph -35.7pp >> no-vis -7.0pp > no-pretrain -1.1pp
- 基线：Rule 35.1/.166；MLP 89.7/.808（归一化修复后）；LAYA zero-shot 24.8/.116
- runtime：**p50 7.85ms / p99 9.99ms / 10-Agent 单 forward / 0.25GB**（<50ms 达标 6 倍余量）
- target：起始帧 1.0（识别语义，球已飞向接球人）；-0.5s 92.4% —— 高于文献，**待 50 例人工抽检**后方可当预测指标引用

### 未完成（诚实）
- ③ LAYA FT：上游 finetune 的 choice 内部 schema 两次拒绝（最后 invalid_target 62k 全拒）；62k 导出数据+benchmark 通道就绪，下一步按 train.py 源码对齐 schema（<1h）
- ④ Jev-Omni：HF 大文件通道受限（turbo 单流 ~60KB/s，直连被路由封），72GB 权重不可当日；管线/脚本就绪，续传中
- 两图：basketjev/reports/20261008_h800_run1/figures/{t0_shift_curves,ablation_summary}.png

## Round 9 — 2026-10-08 08:0x（v3 架构评估+V3-B 采纳执行，用户令自动关机）

### 用户输入
> 自行评估v3架构是否具有合理性，自行判断是否采纳，倘若采纳则按照GPT6 Astra的规划跑训练，跑完训练、验收、汇报之后，记得及时关机H800。系统盘只有30GB，注意系统盘容量，尝试找到解决方式

### v3 评估裁定（Main Agent，基于一手实验证据）
- **采纳 V3-B**：ablation 证明 no-graph -35.7pp（关系=最核心通道）而 v2 边特征仅 7 维基础几何；CourtRelationEdge 13 维篮球语义特征（径向闭合/切向/朝向差/防守-篮筐对齐/闭合时间/进攻深度差/关系持续性等）全部可从现有 X 张量可微派生 → 无需重建数据、当日可公平对照
- V3-C（RelateAnything）不进本轮：独立环境（py3.12+torch2.13）+AGPL+视频对齐管线 → PENDING
- V3-D（Hyperedge）自动降级 disabled：无 screen 标签（GPT 规划预设路径）
- 验收门 G11：V3-B vs v2（93.2/0.891 同 split 同预算同 seed），B>A 才采纳
- 实现：relations/court_geometry.py（纯张量 90 对计算无 Python 循环）+ GraphAttentionLayer 全矩阵 court bias（enable_court_edges 惰性构建）+ finetune --court-edges（pretrain ckpt strict=False 热启动，court 层新随机初始化——诚实记录）
- 系统盘纪律：零新 env；产物全数据盘；链头 disk gate（实测 sys 13G/data 154G 通过）
- v3b_chain.sh 全链：smoke→FT 6k→校准→eval→verdict→latency→**自动 shutdown**

### Round 9 尾声（08:3x）
- V3-B 链按令走完自动关机（TCP 无响应确认）；验收数字（V3B_VERDICT.txt/eval_v3b.json）在数据盘待开机取回
- commit dc51bea29（V3-B 实现+链脚本）已 push；本地日志/汇报板上浮完毕
- 待用户开机后：拉取 verdict → 若 ADOPT_V3B 则更新主模型口径与 README；否则保留 v2 并归档 V3-B 为负结果（G11 规则，工程服从实验）

## Round 10 — 2026-10-08 09:1x（抽检台交付 + 三卡点分析）

### 用户输入
> 思考目前的进度如何？传球目标高值待 50 例人工抽检排除特征泄漏，这个具体的流程交给我，但是你要现在本地搭建交给我排查的可视化UI。详细分析 LAYA FT schema / Jev-Omni 权重 / V3-C,D 挂起 这几个问题的卡点

### 交付（commit 949012c1e）
- tools/target_audit/：单文件审阅 UI（球场俯视+2s轨迹+T0速度箭头+球轨迹+真实绿圈/预测橙圈+9槽分数条+四档裁定+导出）+ 操作手册（判定逻辑优先级表+结论规则）+ 6例demo数据；basketjev/eval/export_audit_samples.py（H800 开机跑一次出真实50例分层抽样包）
- 三卡点分析全文入回复（LAYA=target_from_gold 与 criteria key/value 布局不匹配、Jev-Omni=hf_transfer 不读 http_proxy+直连被墙→**HF_ENDPOINT=hf-mirror.com 首选解**、V3-C=环境互斥+AGPL+视频对齐+300帧金标、V3-D=screen 标签零来源）

## Round 11 — 2026-10-08 10:5x（无卡模式收线：审计包交付+LAYA schema 修复+多轮 UI 攻坚）

### 实况
- 无卡模式 cgroup 实测 **2GB**：V3-B 的 calibrate（val 91k CPU）通过（temperature 已产出）；test 全量 evaluate 两轮 OOM(Killed RC=137) → 留有卡分钟级
- V3-B 训练本身昨夜已完成（val quick_eval acc .9299/F1 .8893）；test 全量数字待有卡
- **审计包交付**：流式导出器（npz 分片+model_from_ckpt）→ test 25 例（pool 320 全对，100% 一致无错例）→ 本地 UI 渲染修复三轮（render 被正则误删重建/NaN→null/null 容错）→ 浏览器实测 25 例完整渲染
- 先验发现：抽样前 3 例 gold 接球人 ball_dist_t0=1.05/1.06/1.36ft——**球在 T0 已到接球人手上**，起始帧识别语义主导的假设大概率成立；预测力结论要靠 shift 版数据抽检
- LAYA schema 修复验证：1248/1248 零拒绝（gold={qid:{probabilities:...}}）；FT 待有卡
- Jev-Omni hf-mirror：60KB/s→460KB/s（8x），72GB 仍需 ~43h，继续挂
- 用户 demo 6 例裁定读回成功（导出链路验证）

### Round 12 深挖：audit_001 三层对质（用户红圈裁定触发）
- 页面球贴slot9现象 → 逐帧距离序列 → npz槽序对质 → canonical possession链 → 最终实锤：
  **事件✓标签✓特征✓，根因=SportVU上游ID交换毛刺**（actor 1626156 窗口1秒瞬移30ft，球贴真实出球人）
- 毛刺面初查：持球矛盾帧21.2%（含设计容忍灰区）；audit_001 为硬毛刺实证
- 导出器补溯源字段；新12例包已刷新页面
- 关键启示：模型 pass F1 99.98% 不受此类毛刺影响的原因=has_ball/ball_rel 真值通道冗余（模型看几何不看actor槽序）——但也意味着 actor 语义通道在特征里被模型忽略

### Round 13 — 抽检终局（用户裁定闭环）
- 用户终版裁定：012/015/017 毛刺 + 018 三人场 + 其余无问题
- 核验：015=轨迹断续（帧跳仅2.1ft干净但~100缺失帧，机扫盲区）；018=T0全场掉线（数据层10人在场但T0帧多null，UI只画3人）+58.7ft ID毛刺+球30ft瞬移
- 终报入库 basketjev/reports/20261008_h800_run1/TARGET_AUDIT_REPORT.md：干净12例100% inferable/0泄漏→指标可信（识别语义）；毛刺面46%全景

### Round 14 — go on：幽灵槽根因修复+过滤器上线+无卡重建（commit 6b0344b8c）
- 过滤器全灭谜团三层深挖终破：**slots 候选含全部 roster（板凳全 NaN 列）+ NaN 距离排序不稳定 → 半数窗口槽是幽灵槽**（mask=1 但 0/21 有效）；顺带解释审计包 present 槽缺帧现象
- 修复：T0 在场者才可入选槽；三重过滤器（瞬移>15ft/有效帧<80%/T0<8人）上线
- 验证：三场 kept 744/561/664（过滤率 25-42% 与抽检毛刺率吻合）、**validFrac=1.00**
- 无卡重建：4 workers OOM（2GB cgroup）→ 单进程重挂（~40 分钟）
- Jev-Omni 下载疑似停滞在 1.1G（待查）
- push 连续 SSL 失败（本机网络），3 个 commit 积压待推
