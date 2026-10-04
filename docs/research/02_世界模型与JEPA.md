# 分报告 02：世界模型与 JEPA 可行性（2026-10-04 调研 agent 原文）

## TL;DR 三问三答

| 问题 | 结论 |
|---|---|
| (a) 观众多视角视频 6 天内还原场馆 3D？ | **全量 3DGS/4D 重建不可行**（研究级难题）。可行降级路径：静态稀疏点云（VGGT/MASt3R）或单帧深度+视差伪 3D + 多角度时间同步画中画 |
| (b) "定格→预测轨迹→揭晓"怎么落地？ | **预测引擎用"2D 球检测 + 物理弹道拟合 + 蒙特卡洛采样"**（CVPRW 2025《Where Is The Ball》直接背书）；像素级世界模型（Cosmos/Sora）**无法可靠预测篮球这种快速小物体**，只能作风格化"AI 想象"点缀 |
| (c) JEPA 系是真有用还是噱头？ | **表征/检索/提前触发定格 = 真有用；用它预测轨迹像素 = 噱头**（V-JEPA 2 只输出 latent，无像素解码） |

## 一、World Labs / Marble 现状
- Marble 2025-11 结束 beta 公开发发：文本/单图/多图/短视频/360°→可走可编辑持久 3D 世界；API platform.worldlabs.ai；导出 3DGS/Mesh(glTF/USDZ)
- **关键限制：生成式，不是精确空间复制**（官方"spatial dimensions are directional"）→ 还原真实场馆在原理上不成立
- 2026-09-28 AMD 约 82 亿美元全股票收购 World Labs → API 稳定性变数
- 另开源 MIT 协议 Web 端 3DGS 渲染器（Three.js+WebGL2）

## 二、世界模型对比
| 模型 | 原理 | 开放性 | 预测篮球飞行？ |
|---|---|---|---|
| Genie 3 (DeepMind 2025-08) | 潜空间交互式世界生成 720p@24fps | 研究预览，无公开权重/API | 拿不到 |
| Marble | 生成式 3D 世界 | 有 API | 否 |
| Cosmos 3 (NVIDIA) | MoT 全模态 Generator | **开源 OpenMDW-1.1**，4B Edge 单卡 | 自述局限"object morphing, implausible dynamics"；演示域无体育 |
| Sora 2 | 像素空间视频+音频 | API 2026-09-24 已退役 | 物理一致性公认短板 |
| V-JEPA 2 (Meta 2025-06) | **潜空间**掩码特征预测 1.2B；2-AC 动作条件化 | **MIT 开源**(HF 权重) | **无像素输出，不能画轨迹** |

核心论据：**像素路线（Genie/Cosmos/Sora）能"画出"未来但画不准；latent 路线（V-JEPA 2）能"算出"误差但画不出来。**篮球=小目标+高速+亚秒精度=所有视频生成模型 worst case。

## 三、V-JEPA 2 用于决策（"JEV"即 V-JEPA 2）
- V-JEPA 2-AC：62h DROID 后训动作预测器→零样本机器人控制；真实成功率 Reach 100%/抓杯子 60%/抓盒子 20%（能力真实但粗糙）
- V-JEPA 2.1（2026-03）专补 fast motion 短板
- 体育应用：无发表先例（空白=无已验证立足点）
- **真用**：冻结编码器→高光回合 embedding→双层 RAG 相似回合检索（MIT 可商用）；动作预期(出手前0.5-1s)自动触发定格；Diving48 probe 90.2%/EK100 39.7% 证明细粒度动作表征
- **噱头**：预测轨迹像素（无解码器）；2-AC 迁移教练决策（动作空间=机器人末端位姿，需自建数据）

## 四、多视角观众视频重建
- 工具链：VGGT（CVPR25 最佳论文，免标定 1 秒级，非商用 ckpt）/MASt3R-SfM（CC BY-NC-SA，动态超纲）/nerfstudio+COLMAP（无标定异构手机视频 fragile）
- 先例：众包重建标杆=Alamo（静态建筑）；MultiEgo（2025-12，专门布设多头盔）；NHK 自由视角=~100 台专用相机；Canon 160 相机（东京巨蛋）——与"捡观众手机视频"差两个数量级
- 杀手：视角稀疏不同步（音频对齐误差>100ms 即废）/动态人群破坏静态假设/真实现场素材 10.10 前不存在
- **MVP 降级阶梯**：①全量 3DGS 放弃；②静态点云+billboard（2-3 天，采集风险高）；③**单帧伪 3D（Depth Anything V2+Ken Burns 推镜，1 天）✅**；④**多角度同步画中画（音频互相关帧级同步）✅**

## 五、篮球轨迹/命中率预测的学术靠山
- **Shah & Romijnders KDD'16 LSAS (arXiv:1608.03793)**：2万+ SportVU 三分轨迹训练 RNN 预测进/不进；关键发现"point of the shot"——**出手后 ~0.3s 结果已基本确定** → "出手瞬间定格→预测→揭晓"叙事的学术依据
- **Where Is The Ball (CVPRW'25, arXiv:2506.05763, VISTEC)**：单目视频 2D 球检测+抛物线物理反解 3D 轨迹——预测引擎现成路线
- xFG：NBA 官方=追踪数据+logistic/GBM（距离/角度/防守距离/shot clock）——不需要世界模型
- 后继：BLSTM+MDN 三分预测；CVPR'26 物理分段拟合；SynthNet 2024；斯坦福羽毛球 shuttle 3D

## 六、NBA 多机位先例
- NHK 自由视角（~100 相机体积视频含篮球）；Canon 160 相机；NBA VR 多视角；Genius Sports 增强回放
- **SportsSloMo (CVPR 2024, neu-vi, 开源)**：130K+ 剪辑 22 项目慢动作插帧——多角度慢放现成基线
- **SportMV-Bench (arXiv 2607.11844)**：首个跨异步多机位联合推理基准

## 推荐架构
```
出手帧（anticipation/球检测触发定格）
→ 2D球轨迹检测（YOLO微调+卡尔曼）→ 相机标定（已有 L2）→ 物理弹道拟合
→ 蒙特卡洛 N 条轨迹扇形 + xFG% → 揭晓真实结果
（彩蛋可选：Cosmos 3-Edge 生成 1-2s "AI 想象"并排对照，标注 AI 生成）
```
诚实边界：像素级世界模型预测篮球=做不到；预测"记录系统"永远是物理管线；世界模型三字进叙事的方式=Cosmos 想象对照+V-JEPA 表征检索。

## 信息源
worldlabs.ai ｜ hokai.io(AMD收购) ｜ github.com/facebookresearch/vjepa2 ｜ github.com/NVIDIA/Cosmos ｜ cometapi(Sora2退役) ｜ github.com/facebookresearch/vggt ｜ github.com/naver/mast3r ｜ arxiv.org/abs/1608.03793 ｜ arxiv.org/abs/2506.05763 ｜ github.com/neu-vi/SportsSloMo ｜ arxiv.org/html/2607.11844 ｜ ituaj.jp(NHK) ｜ sportsvideo.org(Canon) ｜ metricgate.com ｜ gtswarm.com
