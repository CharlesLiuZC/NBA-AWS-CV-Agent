# nba-frames annotated/ schema 摸底（2026-10-06）
- 格式: LabelMe v4.1.0; shapes[]=label("球员N"/"头")+quadrilateral 四点(像素坐标)
- 现状: 仅 frame_000001.json 1 个 JSON(球员1-3四边形+头点) + 298 张 jpg(疑为并行会话比分标注可视化输出, 待证)
- 对架构的价值: 球员定位人工金标种子(V3 检测组件评测/检测器微调种子); **非** T1 九时点小金标本体
- T1 差距: 九时点 gold 需 B 线在冻结 episode 上人工标注(标注平台 CVAT), 本样本可作标注模板示范
- 样本: frame_000001.json (本目录)
