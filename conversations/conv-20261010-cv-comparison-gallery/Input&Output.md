# conv-20261010 CV算法对比图库（原图 vs 处理后）

## 轮1 用户输入（原文）

> 我们整一套项目用了大量的CV算法模型数据，但是呢，我们现在还缺少一些经过这些算法处理过后的一个对比图，就是原图跟处理过后的一个图。我希望你能够用这些算法处理之后能够提供一些这样的图，例如说CV检测球场的边界，检测球员的球衣，检测裁判以及篮筐，球的位置等，流出两张左右的这样的图就够了，就每一个模块

## 助手输出与关键动作

**目标**：为每个CV模块产出「原图 | 算法处理后」并排对比图 ×2。

### 模型资产盘点（全部本地已有权重）

| 模块 | 权重 | 类别/结构 | 实测表现 |
|---|---|---|---|
| 球场边界 | `_annot/spatial/court_v2.pt` | court, 27关键点(语义名+NBA英尺世界坐标) | t2700 检出24/27点@mean0.96 |
| 球员姿态+球衣 | `_annot/runs/pose_finetune/weights/best.pt` | player, COCO17 | t2668 检出21人 |
| 裁判识别 | `_annot/runs/pose_ftv4_cls/best_rf960.pt` | player/referee 双类+姿态 | t3336 检出8裁判 |
| 篮球检测 | `artifacts/aws_recovery_1007/awsbatch/model/ball_best.pt` | ball | t2728 conf0.81 |
| 篮筐+记分牌 | `artifacts/aws_recovery_1007/awsbatch/model/players_v25i_v1/best.pt` | 9类: Ball/Hoop/Period/Player/Ref/Shot Clock/Team Name/Team Points/Time Remaining | t2684 检出3篮筐+2球 |

### 方法

1. **模型引导选帧**（代替人眼目检）：对主视频《NBA常规赛_独行侠vs火箭中文解说全场回放_1080P.mp4》在 t600~3300 粗扫10帧 + 在 t2640-2760/t3260-3340/t1150-1250/t1750-1860 密集扫描（4-5s间隔），按各模型检出置信度选帧。
2. **渲染** `artifacts/cv_compare/render_gallery.py`：
   - 球场：27关键点→按世界坐标语义连成NBA标准线框（底线青/三分橙/禁区绿/中线蓝）+红点
   - 姿态+球衣：17关键点骨架 + 躯干HSV分队着色（HOU白→橙 / DAL深→蓝 / REF灰）
   - 裁判：rf960双类，裁判黄亮高亮+骨架、球员暗灰
   - 球球：检测框+红色圆圈十字锁定 + 4×放大镜插图（连接线）
   - v25i：9类全景彩色框
   - 统一拼版：标题栏(中文模块名+模型名) + 左「原图」右「处理后」角标 + 底部帧时间戳与检出统计，PIL微软雅黑中文
3. **QC**：`artifacts/cv_compare/qc_gallery.py` 复用 `tools/mm/ab_scene.py` 的 `call()`（glm-5.3-flash, ZHIPU_API_KEY）逐张目检 layout/same_frame/overlay_quality/text_readable/pass。

### 产出

- `artifacts/cv_compare/gallery/01_court_{2700,2668}s.jpg`
- `artifacts/cv_compare/gallery/02_pose_jersey_{2668,3312}s.jpg`
- `artifacts/cv_compare/gallery/03_referee_{3336,2680}s.jpg`
- `artifacts/cv_compare/gallery/04_ball_{2728,3300}s.jpg`
- `artifacts/cv_compare/gallery/05_hoop_scoreboard_{2684,3300}s.jpg`
- 索引 `gallery/index.json` + 说明 `gallery/README.md`

（细节待QC结果与最终收尾补充）
