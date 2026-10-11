# 实例归属判定

## 1. 工作线归属

**主线：basketjev 线**(球员轨迹运动预测预训练+微调)
**次线：omni 解说线**(v9 LoRA 微调)

其余线(CV、knowledge_base、aws、telestrator/agent)在本实例**无任何证据**(无 YOLO/.pt 检测权重、无 RAG/向量库、无 CDK、无渲染/人格相关文件)。

判定理由：basketjev 相关资产在目录、conda 环境、脚本、数据、checkpoint 数量上占绝对多数;omni 线以 `v9/` + `omni_lora_v9*` 独立存在，且是最近仍在更新的目录之一，故列为次要承载。

## 2. 关键证据

**basketjev 主线：**
- `/root/basketjev_repo`、`/root/autodl-tmp/basketjev/`(24G)
- 基座权重:`basketjev/models/jevomni/model.safetensors`(23G)→ 对应 JevOmni
- `setup_jevomni.sh`、`setup_laya.sh`、`laya-requirements.lock.txt`、`laya-basketball-v1-clean/` → laya 工作线
- `download_sportvu.sh`、`par_dl.sh` → SportVU 数据下载
- 40+ 个 run:`runs/basketjev-pretrain-*`(6个)、`runs/basketjev-finetune-*`(约30+个)
- conda 环境:`basketjev`、`jevomni`、`laya`
- 编排脚本:`orchestrate_full.sh`、`day2_chain.sh/day2b.sh/day2c.sh/day3.sh/day5.sh`、`auto_night.sh`、`fix_evals.sh`、`diag_actor.py`(actor 诊断)、`schema_val*.py`
- 大量打包:`basketjev_code.tgz`、`bj_all/bj_full/bj_qf/bj_v3b/bj_w0/bj_tests/bj_pl/bj_rt.tgz`

**omni 次线：**
- `/root/autodl-tmp/v9/Qwen2.5-Omni-7B/`(5 个分片)→ v9 中文扩量基座
- `runs/omni_lora_v9/`(20 个 ckpt + final)、`runs/omni_lora_v9b/`(20 个 ckpt)→ LoRA 微调产物

## 3. 关键资产清单

**模型权重**
| 资产 | 位置 | 大小 |
|---|---|---|
| JevOmni 基座 | `basketjev/models/jevomni/model.safetensors` | 23G |
| Qwen2.5-Omni-7B(5分片) | `v9/Qwen2.5-Omni-7B/` | ~21G |
| laya 模型 ×2 | `laya-basketball-v1-clean/model.safetensors` + `checkpoint_latest/` | 各804M |
| basketjev finetune ckpt ×30 | `runs/basketjev-finetune-*/checkpoints/last.pt` | 各187–188M |
| basketjev pretrain ckpt ×6 | `runs/basketjev-pretrain-*/checkpoints/last.pt` | 大小未列出 |
| omni LoRA adapter ×42 | `runs/omni_lora_v9{,b}/ckpt-*/` + `v9/final` | 大小未列出 |
| mlp_baseline.pt | `/root/autodl-tmp/` | 1.8M |
| 隔离区不完整 Qwen 副本 | `v9/.quarantine/Qwen2.5-Omni-7B/` | 4.7G + 246M |

**数据集**
- `autodl-tmp/datasets/` 177G(结合 `download_sportvu.sh` 判断为 SportVU 系)
- `laya-basketball-v1-clean/` 1.6G;`ab/` 2.3G;`hf/` 缓存 808M

**conda 环境**:`basketjev`、`jevomni`、`laya`

**重要脚本**：根目录约 20 个 shell 编排脚本(`auto_night.sh`/`day2~day5.sh`/`orchestrate_full.sh`/`setup_*.sh`/`download_sportvu.sh`/`mig1.sh`/`mig2.sh`)+ 诊断/校验脚本(`diag_actor.py`/`schema_val*.py`)

## 4. 异常与值得注意的点

1. **磁盘水位**:`/dev/md0` 已用 **95%**(9.9T/11T,仅剩 604G)。虽为平台公共盘，仍需关注写入空间。
2. **GPU 状态不可见**:`nvidia-smi` Permission denied,仅能从 PCI 地址确认 8 卡；实际占用无法核实。
3. **当前无训练在跑**:PROCS 仅平台服务(jupyter/tensorboard/proxy),screen/tmux 均无会话；load 8.4 应为宿主机共享负载。
4. **密集微调 runs**:`basketjev-finetune` 从 10-08 02:38 至 10-09 05:32 约 **30 个 run、间隔 13–15 分钟**，形似循环扫描/夜间批跑(配合 `auto_night.sh`/`night2/`);其中 `065720` 与 `065741` 相隔 21 秒，疑似重复补跑。
5. **明确的迁移痕迹**:`mig1.sh`/`mig2.sh`、`mig4090/`(4G)、空目录 `mig_incoming/`;tmp 下 `basketjev_repo` 为空而 root 下存在同名目录 → 仓库迁移未完成或已迁走;`bj_*.tgz` 系列为逐模块代码/结果打包，属搬运中间产物。
6. **损坏/隔离权重**:`v9/.quarantine/Qwen2.5-Omni-7B/` 中 `model-00004` 仅 246M(完整应为 4.7G),系下载中断后被隔离，正式目录已有重下副本；另有 `.quarantine_caches/`。
7. **空占位目录**:`checkpoints/`、`envs/`、`wheels/`、`mig_incoming/` 均为空。
8. **环境小问题**：裸 shell 下 `python: command not found`(依赖 conda activate);tmp 中存有 torch 2.5.1 whl(745M)可清理。
9. **时间线**：全部活动集中在 Oct 7 23:05 ~ Oct 9 15:54(黑客松冲刺约 2 天)，最新为 `reports/`(10-09 15:54)与 `v9/`(13:12);run 时间戳年份为 **2026**,系统日期疑似配置异常。
10. 最后的 `runs_7m/`(11 子目录，106M)+ `night2/` 为最新一批小规模实验，产物尚未纳入主线 runs 命名，建议确认是否需归档。