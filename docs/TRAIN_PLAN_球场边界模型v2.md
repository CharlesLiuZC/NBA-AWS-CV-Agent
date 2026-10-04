# 球场边界模型 v2 · 迁移强化训练方案（SportCenter + 自标数据 → 广播域篮球）

> 目标：用公开资产（按性价比序：①SportCenter 5 万帧 ②KpSFR ③DeepSportradar）+ 我们自有标注，重训一个**语义明确、广播域可用**的球场关键点/单应模型，替换现 court_kpt.pt（其索引语义错位已由 ALS 表临时校准，根除需重训）。
> 算力：AutoDL H800（80GB 单卡即够）。产出：`court_v2.pt`（YOLO11-pose，即插即用）+ `kpsfr_basketball.pth`（可选二轨道）。
> 原则：**每阶段有独立验收线，先跑通 ①主线再上 ②③**。

---

## 0. 总体架构：三轨道与取舍

| 轨道 | 内容 | 性价比定位 | 产出 |
|---|---|---|---|
| **T1 主线** | YOLO11s-**pose** 重训（N=25 关键点、语义=官方 W48 表子集） | 兼容现有 solver（`court_model(...)` 接口零改动），最快落地 | `court_v2.pt` |
| **T2 强化** | KpSFR 架构改篮球模板（关键点=实例分割+动态滤波器，MIT 代码） | 迁移能力最强（密集对应→RANSAC 单应，天生抗遮挡/出画） | `kpsfr_basketball.pth` |
| **T3 辅助** | DeepSportradar DeepLabv3 20 条场线分割（Apache-2.0 权重） | 不重训，只推理：作场线可见性证据 → 质量门/镜头切分辅助 | 直接用其权重 |

**为什么 T1 用 25 点而不是 48 点**：官方 W48 表中只有 25 个索引有明确世界坐标；48 点里其余是语义不透明点（今日实测出界结构点）。**语义明确比点数多更重要**。25 点分布覆盖四角/禁区/三分/中线，单应求解足够（≥4 即可，25 点冗余充分）。

**可见性协议（关键）**：只有投影落在画面内（含 32px 边距）的点标为可见；出画点不监督（YOLO-pose 的 kpt visibility=0）。单应由可见点子集 + RANSAC 求出（solver 现有逻辑），**画外角天然由几何外推**——与产品语义一致。

---

## 1. 数据资产与 GT 生成

### 1.1 公开源 GT 合成（免人工标注的核心）

**SportCenter（EPFL，50,127 帧单视角篮球 + 每帧球场单应 + 模板）**
- 每帧：`px_i = H_frame @ [world_i, 1]`，对 25 个模板点逐一投影；
- 可见性：`-32 ≤ px.x ≤ W+32 且 -32 ≤ px.y ≤ H+32` → visible=1，否则 0；
- 输出 YOLO-pose 格式：一行 `cls cx cy w h kpt1_x kpt1_y kpt1_v ... kpt25_x kpt25_y kpt25_v`（框=画面内可见点集的 bbox）；
- **域差距对策（业余手机 vs 广播）**：训练侧强增强（见 §3 配置）；不可忽略但可压。

**DeepSportradar basketball-instants（728 帧 + 完整标定，Apache-2.0）**
- 用 K/T/R 把球场 3D 模板点投到像素（`cv2.projectPoints`），同样生成 25 点 GT；
- 中心相机视角与广播互补（俯视全场 vs 边线半场），恰好补"另一个视角族"。

**KpSFR/TS-WorldCup（足球）**：不混入 T1 训练（域过远）；仅 T2 用其权重/代码。

### 1.2 自有数据（持续增长的真值）

| 源 | 现状 | 用法 |
|---|---|---|
| CVAT task10 人工拖正四角 | 队员在标（今日已 5 帧） | 4 角→确定 H→投影 25 点全量 GT（**金标准**），每帧权重 1.0 |
| B0 线交点 33 簇（19 簇带 poly） | 已有 | 同上（4 角→H→25 点） |
| task2 48 点人工标注（137 帧） | 部分标注 | 只取其中与 25 点语义可对映的子集（对映表待从 CVAT 导出后核） |
| solver 伪标签（2140 帧 refine/win/b0） | 已有 | 半监督蒸馏：权重 0.3，且**人工帧入库后自动顶替**同帧伪标签 |
| b1+b2 15,001 帧未标注池 | 已有 | T2 密集对应的测试域 + 后续主动学习 |

### 1.3 金标准验证集（独立、固定、不参与训练）

- **GOLD-200**：从 task10 已人工修正帧中抽 200 帧（不足时由我按 B0 质量补标），人工四角为真值；
- 指标（每帧）：四角平均像素误差、可见模板点单应重投影误差（px）、四角出画方向正确性（布尔）。
- **验收线**：p50 ≤ 30px 且 p90 ≤ 80px（对照：现 ALS 版 court_kpt 实测约 40-120px）。

---

## 2. T1 主线实现细节（YOLO11-pose）

### 2.1 训练数据配比（课程式三阶段）

| 阶段 | 数据 | 轮数 | 目的 |
|---|---|---|---|
| A 预训练 | SportCenter 50k（合成 GT）+ DeepSportradar 728 | 3-5 epoch | 学"球场几何+视角族" |
| B 微调 | 自有金标准（task10+B0+task2）×3 过采样 + 伪标签 ×0.3 权重 + SportCenter 10% 留存防遗忘 | 15-20 epoch（早停） | 适配广播域 |
| C 持续增量 | 每日导出 task10 新增人工帧 → 追加微调 3 epoch | 长期 | 数据飞轮 |

### 2.2 关键配置（H800 单卡）

```yaml
# ultralytics YOLO11s-pose
model: yolo11s-pose.pt        # COCO-pose 预训练起步
imgsz: 1280                   # 场线细节需要；H800 显存充裕
batch: 32                     # 1280px 下 s 模型 80GB 稳
epochs: {A: 4, B: 18}
lr0: {A: 1.0e-3, B: 1.0e-4}   # cosine
mosaic: 0.8                   # pose 模式下 ultralytics 原生支持
close_mosaic: 10              # 末 10 轮关 mosaic 收敛定位
fliplr: 0.5                   # ✅ 篮球场左右对称，水平翻转合法且翻倍数据
flipud: 0.0                   # ❌ 上下翻转破坏语义
hsv_h/s/v: 0.015/0.7/0.4      # 广播调色域覆盖
degrees: 3; translate: 0.1; scale: 0.5; shear: 2
copy_paste: 0.1
erasing: 0.2                  # 模拟球员/台标遮挡
# 数据集 yaml: kpt_shape: [25, 3], flip_idx: 按球场左右对称点对显式映射（W48 表 L/R 对换）
```

**flip_idx 必须显式写**：翻转时左/右侧语义点要对换（如 (0,47)↔(50,47)），否则模型学到自相矛盾对应——这是球场关键点与人体关键点训练的最大差异。

### 2.3 数据准备脚本清单（我来写）

```
tools/court_v2/
  01_dl_sportcenter.py     # gdown 三个包 → /root/autodl-tmp/sportcenter/（学术加速）
  02_gt_sportcenter.py     # H → 25 点 GT → YOPO-pose txt（多进程，50k ≈ 10min）
  03_gt_deepsportradar.py  # K/T/R → 同格式
  04_gt_ours.py            # task10 导出(backup API)+B0+task2 → GT（含伪标签权重文件）
  05_make_splits.py        # A/B 阶段 dataset.yaml + GOLD-200 独立测试集
  06_train_A.sh / 06_train_B.sh
  07_eval_gold.py          # GOLD-200 四角误差/重投影误差 + 对比 ALS 旧模型表
  08_package.py            # court_v2.pt + 25 点 W48 表 → _annot/spatial/，solver 切换开关
```

### 2.4 与现有管线的对接

- `court_v2.pt` + 明确语义的 `W48_25` 表 → `court_quad_solver.py` 增加开关 `--model court_v2`（默认仍 court_kpt+ALS 表，A/B 跑通后切换）；
- 训练期间标注线不停：task10 人工修正照常入库（下一轮 solve 自动只更新人工帧）。

---

## 3. T2 强化轨道：KpSFR 改篮球（迁移能力上限）

- **方法**：把球场模板划分为密集网格（建议 50ft×94ft → 1ft 网格 ≈ 4,700 类 + 25 个关键点通道），模型对每个像素预测其所属模板单元（密集对应）→ RANSAC 解单应。**对遮挡/出画/局部可见天然鲁棒**（只要有任意可见片区即可恢复全局单应）——正好打我们的痛点（远端出画、球员遮挡线）。
- **改造点**（fork ericsujw/KpSFR，MIT）：
  1. 模板层：足球模板 → 篮球场 1ft 网格 + 25 点通道（模板渲染脚本一次性）；
  2. 数据层：SportCenter 合成密集 GT（H 已知 → 逐像素反投影模板 id，直接生成分割 GT）；我们的帧同法；
  3. 初始化：加载 `kpsfr.pth` 编码器权重（足球域特征仍是"场线/草地纹理"级通用低层特征，有价值）；
  4. 训练：Dice+BCE（仓库默认），imgsz 512→768，batch 16， SportCenter 3 epoch → 自有数据 10 epoch。
- **产出用法**：与 T1 双模型投票——T1 出 25 点，T2 出密集单应；两者单应差 >阈值帧 → 低置信队列（人工优先标）。**这就是"迁移能力更强"的落点：不是替换 T1，而是互检**。

## 4. T3 辅助：DeepSportradar 线分割（零训练成本）

- 直接下载其 DeepLabv3 权重推理（Apache-2.0）：20 条场线分割掩码；
- 用途：①solver 质量门（T1 预测点位是否落在 T3 线掩码 ±5px 内，不符 → 降权）；②镜头切分辅助（线掩码突变=切镜）；③GOLD-200 自动预筛（线掩码清晰的帧才值得人工精标）。

---

## 5. AutoDL H800 执行手册

```
机型: H800 80G 单卡（无卡模式开不了 H800 的训练，直接租卡）
镜像: PyTorch 2.x + CUDA 12.x（AutoDL 市场"PyTorch 2.1 + CUDA 12.1"）
盘: 数据盘 ≥ 100G（SportCenter ~25G + 解压翻倍 + 权重缓存）

# Day 0（无卡模式即可）——数据就位
git clone 本仓库到 /root/autodl-tmp/nba
bash tools/court_v2/01_dl_sportcenter.sh   # 学术加速 + gdown；失败 fallback:
#   本地下载 → OSS 中转（oss://nba-aws/datasets/sportcenter/）→ AutoDL ossutil 拉
python tools/court_v2/02_gt_sportcenter.py # 无卡模式可跑（纯 CPU 投影）

# Day 1（租 H800）——T1 两阶段
tmux new -s trainA && bash tools/court_v2/06_train_A.sh   # ~3-4h（50k×4epoch@1280）
tmux new -s trainB && bash tools/court_v2/06_train_B.sh   # ~1-2h
python tools/court_v2/07_eval_gold.py                      # GOLD-200 验收
# 预算参考: H800 ~8折后约 ¥9-11/时（AutoDL 按量），Day1 全程 ≤6h ≈ ¥60

# Day 2（可选）——T2 KpSFR 改造训练 ~6-8h；T3 权重下载推理集成

纪律（AutoDL 五雷）：tmux 内跑、脚本幂等断点续跑（ultralytics resume=True）、
关机前回传 {weights,court_v2.pt,eval报告} 三件到 OSS
```

**时间与预算**：T1 全链路（数据+训练+验收）1.5 天、≤¥100；T2 再加 1 天、≤¥150；对标 10.10 截止完全来得及（且 T1 完成即有即插即用收益）。

---

## 6. 风险与对策

| 风险 | 概率 | 对策 |
|---|---|---|
| SportCenter 下载慢（Google Drive） | 高 | OSS 中转预案（本地→OSS→AutoDL，ossutil 双端已有配置） |
| 域差距大导致 B 阶段才收敛 | 中 | A 阶段加强增强；B 阶段金标准过采样 ×3；验收只看 GOLD-200（广播域） |
| 25 点在部分机位全不可见（特写） | 低 | visibility 全 0 的帧直接丢弃（无监督信号） |
| flip 映射写错 → 精度天花板 | 中 | 02/04 脚本内置单测：翻转一帧 GT 后关键点语义表必须互换来校验 |
| KpSFR 改造量超预期 | 中 | T2 可降级为"仅用其编码器初始化 U-Net 线分割"（退化为 T3+） |

## 7. 验收与切换

1. `07_eval_gold.py` 输出对比表（旧 ALS 版 vs court_v2）：GOLD-200 四角误差 p50/p90 + 重投影 px；
2. 达标（p50≤30px）→ solver 切 `--model court_v2`，重跑 b1 solve + task10 预放更新（保留人工帧）；
3. 不达标 → 输出 per-frame 误差榜，Top 差帧进 CVAT 人工队列（主动学习闭环），追加 3 epoch 再验。

---

## 附：与既有结论的衔接
- 病根（court_kpt 索引语义错位）→ 本方案以"重训语义明确 25 点"根除；
- ALS 经验表（kpt_world_map.json）→ 保留为旧模型的运行时兼容层 + 新模型语义表的交叉校验源；
- 线交点法/B0 簇 → 持续供金标准 GT；队员在 task10 的每一次拖角都在喂这个飞轮。
```
