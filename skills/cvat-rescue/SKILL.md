---
name: cvat-rescue
description: CVAT 骨骼/球场48点标注的 GLM 二次辅助识别——扫描 CV 检测器低置信/漏检帧(pose chunks + pred_court.csv)，交给 GLM-5.3 系(画面标注 A/B 胜者为默认)做关键点二次识别(球场 48 点/边界多边形/COCO17 骨骼/高速移动球员邻帧先验)，渲染人工复核图并导出 CVAT 预标注；最后一道关永远是人工审核。当需要补齐骨骼标注漏检、球场关键点低置信点、或给 CVAT/快速标注器生成预标注时使用。
---

# CVAT 标注二次辅助识别(cvat-rescue)

## 定位

CV 检测器(FTv4-pose / court_kpt.pt)在碎镜、遮挡、高速移动球员上漏检或低置信——本 skill 把这些帧捞出来交给 GLM 视觉模型做**二次辅助识别**，渲染成复核图推给**人工终审**，再导出 CVAT 预标注。质量优先级：人审 > GLM 预标注 > 检测器原始输出。

## 流程(四步，声明先于执行)

```
rescue_scan.py ──► candidates.jsonl ──► vlm_rescue.py ──► rescue.jsonl ──► overlay_review.py ──► review/*.jpg + review_index.md
                                                        │                                        │
                                                        └──► export_cvat.py ──► cvat_export/*.xml + queue_entries.json ──► 人工在 CVAT/快速标注器终审
```

## 用法(本地，anaconda python；key 一律读 `ZHIPU_API_KEY` 环境变量，严禁硬编码)

```bash
cd /d/Desktop/NBA\ AWS
# 0) shell 未继承 key 时用 PowerShell 从用户级注入(不回显明文):
#    powershell -NoProfile -Command '$env:ZHIPU_API_KEY=[Environment]::GetEnvironmentVariable("ZHIPU_API_KEY","User"); & "D:/anaconda3/python.exe" <脚本> ...'

# 1) 扫描低置信/漏检(两个源:pose chunks + pred_court.csv)
D:/anaconda3/python.exe skills/cvat-rescue/scripts/rescue_scan.py --out cvat_rescue/candidates.jsonl

# 2) GLM 二次识别(默认 glm-5.3-flash;若画面标注 A/B 结论为 glm-5.3 更优则 --model glm-5.3)
D:/anaconda3/python.exe skills/cvat-rescue/scripts/vlm_rescue.py --cands cvat_rescue/candidates.jsonl --model glm-5.3-flash --limit 20

# 3) 渲染人工复核图(球场边界/48点/骨骼/置信配色/点号)
D:/anaconda3/python.exe skills/cvat-rescue/scripts/overlay_review.py --rescue cvat_rescue/rescue.jsonl

# 4) 导出 CVAT 预标注 + 标注平台队列条目
D:/anaconda3/python.exe skills/cvat-rescue/scripts/export_cvat.py --rescue cvat_rescue/rescue.jsonl
```

## 执行模式 A/B（2026-10-04 用户裁定:ZCode 内优先 Subagent）

| 模式 | 适用 | 说明 |
|---|---|---|
| **B: ZCode Subagent（优先）** | ZCode 会话内推进时 | 派 general-purpose 子代理用 Read 读帧图,按 vlm_rescue.py 的 SYSTEM/任务段原文作工作单,直接产出同 schema JSON(走会话模型,**不占 GLM API 配额**,可多代理并行);结果写入 rescue_zcode.jsonl,走同一 overlay_review/export_cvat 管线 |
| A: API 直连(vlm_rescue.py) | 无人值守长链(AutoDL tmux) | 默认 glm-5.3-flash;三档 thinking 变体+429 退避;**API 配额被其它链占满时复杂图任务会超时/空文本**(2026-10-04 实测:与 fix-asr 7 路叠加时两帧全败,同帧 Subagent 全成) |

冒烟实证(2026-10-04,3 轮视觉交叉复核):court 帧 14/15 点(8准5偏1错——p37 弧顶错位 260-300px 须重标、边界下沿过深)、skeleton 帧 9 人(与 YOLO 先验坐标级对齐+补全腿脚+BLUR 标记;存在 P1 队名错/P4P6P8 误检/漏 1 裁判)。**预标注底稿定位成立,人工终审不可省**——这正是 review_index.md 留人工结论列的原因。

## 质量纪律

1. **null 铁律**：模型 prompt 强制"看不准就 null，严禁编造坐标"——每点必须带 conf 与证据短语；复核图上 conf<0.3 画红点，人工重点看。
2. **高速移动球员**：检测先验(邻帧/本帧 kpts)注入 prompt；模型须标 `motion_blur` 与 `motion_hint`；复核图黄色框提示。
3. **人工终审**：`review_index.md` 留"人工结论/备注"空列，审完才允许 export 产物入 CVAT；GLM 坐标是**预标注不是真值**。
4. **坐标约定**：模型输出 0-1000 归一化坐标(抗分辨率差异)，脚本负责换算像素；球场 48 点只要求标 15 个已定语义点(见 court48.py)，其余语义未定点交给人工在 CVAT 里点。
5. **CVAT label 对齐**：court 任务子标签=p0..p47(`court-kpt48-137frames` 已存在)；person 骨骼导出前核对目标任务的 skeleton 子标签名(export_cvat.py 顶部配置区)，不匹配先改配置再导。

## 数据源与对接

- pose chunks: `tools/fast_data/b1/pose/chunk_*.json`(帧→kept[] 人员 17 kpts+scores)
- court 预测: `tools/pred_court/pred_court.csv`(137 帧 × 48 点 conf)
- 复核图可 OSS 化后并入 fast_annotator ⚡队列(golden_queue.py 的 queue.json 同风格条目在 queue_entries.json)
- 模型路由/并发(429 退避)/端点铁律见 AGENTS.md §四·五
