# court_v2 · 球场边界模型训练套件

方案全文：`docs/TRAIN_PLAN_球场边界模型v2.md`。本目录为可执行脚本。

## 文件

| 脚本 | 作用 | 需 GPU |
|---|---|---|
| `kpt_spec.py` | 27 语义点规范（NBA/FIBA 双表+flip 对+投影工具），`python kpt_spec.py` 自测 | 否 |
| `01_dl_sportcenter.py` | EPFL SportCenter 下载（discover/download/status） | 否 |
| `02_gt_sportcenter.py` | probe 格式 → H 投影合成 YOLO-pose GT + viz 抽检 | 否 |
| `03_gt_deepsportradar.py` | Kaggle basketball-instants 标定 → GT | 否 |
| `04_gt_ours.py` | task10 人工帧 + B0 簇 → 金标准 GT；solver 解 → 伪标签 | 否 |
| `05_make_splits.py` | A/B 数据集 + GOLD-200 + yaml（含 flip_idx） | 否 |
| `06_train.sh` | A 公开预训练(4ep) → B 自有微调(18ep) | **是** |
| `07_eval_gold.py` | GOLD-200 验收（新旧对比，线：p50≤30/p90≤80px） | 否(CPU 慢) |
| `08_package.py` | 权重+语义表 → `_annot/spatial/court_v2.pt` | 否 |

## AutoDL H800 执行序（Day0 无卡 → Day1 租卡）

```bash
# Day0（无卡模式）
source /etc/network_turbo
git clone <repo> && cd nba/tools/court_v2
python kpt_spec.py                        # 自测必须 OK
python 01_dl_sportcenter.py discover && python 01_dl_sportcenter.py download
python 02_gt_sportcenter.py probe         # 看格式 → 定 --calib-glob/--template
python 02_gt_sportcenter.py make-gt --template fiba --calib-glob '<probe结论>'
#   ⚠ 必看 datasets/sportcenter/viz/：点贴线=nba/fiba 模板选对；系统性偏移=换模板重跑
python 04_gt_ours.py                      # task10+B0 金标准+伪标签（需能达 CVAT）
python 05_make_splits.py                  # A/B/GOLD-200 + yaml

# Day1（租 H800）
pip install ultralytics -q
tmux new -s train
bash 06_train.sh A                        # ~3-4h（50k×4ep@1280, batch32）
bash 06_train.sh B                        # ~1-2h
python 07_eval_gold.py runs/court_v2/B/weights/best.pt
python 07_eval_gold.py --old              # 新旧对照
python 08_package.py runs/court_v2/B/weights/best.pt
# 关机前：ossutil 回传 runs/ + court_v2.pt + package_report.md
```

## 兜底与纪律

- Google Drive 慢 → 本地下载 → `ossutil cp -rf sportcenter/ oss://nba-aws/datasets/sportcenter/` → AutoDL 拉取；
- Kaggle 需 `KAGGLE_USERNAME/KAGGLE_KEY`（无则跳过 03，A 阶段仅 SportCenter）；
- 断点续跑：同命令加 `resume=True`（或改 06 的 ultralytics 参数）；
- task2 48 点对映未核 → 暂不入 GT（核表后再接 `04_gt_ours.py`）；
- 训练期间 task10 人工拖角继续 → 每日 `04→05(B)→06 B(3ep 追加)` 数据飞轮。
