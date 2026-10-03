# CLOUD_DEPLOY_PLAN.md — 云端标注平台部署蓝图（OSS + 腾讯云 + 域名）

> 版本：v1.0 ｜ 2026-10-03 ｜ 参考：X-AnyLabeling / X-AnyLabeling-Server 架构
> 资产：腾讯云服务器 ×1、阿里云 OSS（大容量）、域名 `buge.charlesliuzc.cloud`
> 目标：大批量标注先人工黄金案例 → AI 辅助批量生产（X-AnyLabeling 模式）

---

## 1. X-AnyLabeling 架构精读结论（源码 `tools/ext/xany`）

**AI 辅助标注的四个核心机制**（ModelManager, 1307 行，Qt 信号槽）：

| 机制 | 实现 | 我们的对位 |
|---|---|---|
| ① 配置驱动模型库 | `models.yaml` 注册全部模型（下载/加载/热切换，LRU 卸载） | prep 管线 = FTv3(pose)+court_kpt(court)+ByteTrack(track)，`fastprep_pose.py` |
| ② Prompt 式推理 | `predict_shapes(args)`：点/框/文本提示 → 模型 → shapes（SAM/GroundingDINO 范式） | **X 补人模式**=框提示→FTv3 裁剪推理（服务端，同构 X-AnyLabeling-Server） |
| ③ 预取下一帧 | `on_next_files_changed`：用户标注当前帧时后台推理下一帧 | prep 离线全量预标注（更彻底） |
| ④ 批量预测 | auto_labeling 对话框：整目录跑模型生成标签 | **黄金案例→FTv4 重训→全量重跑 prep→置信度门控复核队列**（主动学习环） |

其他要点：推理引擎可插拔（ONNXRuntime/TensorRT/OpenCVDNN）；视频内置 ByteTrack/Bot-SORT/TrackTrack/SAM2-Video；2026-10 新增 3D 点云标注（我们暂不用）；GPL-3.0（借鉴思路而非拷代码，规避传染）。

**我们独有、它没有的**：球场几何先验（逐帧单应→界内过滤）、轨迹级删除（CVAT 插值同构）、域内微调模型。

## 2. 黄金案例 → AI 批产闭环（核心工作流）

```
人工阶段（当前）: fast_annotator 审阅 → labels.json（黄金案例累积）
        ↓ 每积累 ~2000 帧
训练: labels → YOLO pose 训练集（kept 骨骼直转）→ FTv4 微调（4070 ~40min）
批产: FTv4 重跑 fastprep → 新预标注置信度分层
        ├─ 高置信(人人≥0.5, 恰10人, 边界=frame) → 自动接受（免审阅）
        └─ 低置信/异常帧 → 复核队列（标注器只展示这些）
循环: 审阅修正 → 回流训练集 → FTv5 …（DLC 主动学习环，X-AnyLabeling 批量预测同思想）
```

**遮挡/前排观众对策**（用户点名的难点，已在管线中）：
1. 前排观众=界外：逐帧 court 单应 → 脚点界内判定 + 身高门（观众 20-60px vs 球员 130-340px）；
2. 短时遮挡：ByteTrack tid 跨遮挡保持 → 轨迹级删除/保留，不逐帧处理；标注器 X 补人兜底长遮挡；
3. 镜头移动：边界逐帧算（`boundary_src=frame`），非固定模板；
4. 3D 高斯重建伏笔：逐帧单应 H=相机位姿（俯视平面），与帧序列一起正是 3DGS/重建的输入——冻结后再启动，当前只留数据（H 已随 landmarks.json 落盘）。

## 3. 云部署架构（OSS 直连模式）

```
浏览器 ──HTTPS──► Caddy(腾讯云) ──► fast_annotator(:8127, Bearer 鉴权)
   │                                    │ 控制面: manifest/pose/labels/add_pose(FTv3)
   └──302 直连──► 阿里云 OSS ──图片流量──┘
（图片带宽走 OSS，服务器只承担 JSON 与 X 补人推理）
```

### 3.1 OSS（阿里云）

```
bucket: nba-annot（私有读，签名直链；或公共读简化）
结构:  {batch}/img/*.jpg  {batch}/manifest.json  {batch}/pose/*.json
上传:  ossutil cp -r tools/fast_data/b1 oss://nba-annot/ --update
       （本机已有 ossutil 则直接用；prep 的 pose json 同步上传）
```

### 3.2 腾讯云服务器

```bash
# 1) 环境（Ubuntu 22.04 示例）
sudo apt install python3-pip caddy
pip3 install ultralytics opencv-python-headless numpy   # FTv3 推理依赖
# 2) 代码+权重
git clone <私有repo> nba && cd nba        # 或 scp fast_annotator.py + pose_finetune/best.pt
# 3) 服务（systemd）
sudo tee /etc/systemd/system/annot.service <<'EOF'
[Unit]
Description=NBA fast annotator
After=network.target
[Service]
WorkingDirectory=/opt/nba
Environment=ANNOT_AUTH_TOKEN=<随机长串>
Environment=OSS_BASE=https://<bucket>.oss-cn-<region>.aliyuncs.com
ExecStart=/usr/bin/python3 tools/fast_annotator.py
Restart=always
[Install]
WantedBy=multi-user.target
EOF
sudo systemctl enable --now annot
# 4) Caddy 反代 + 自动 HTTPS（域名 A 记录先指向服务器 IP）
#    /etc/caddy/Caddyfile:
#    buge.charlesliuzc.cloud {
#        reverse_proxy 127.0.0.1:8127
#    }
sudo systemctl reload caddy
```

访问：`https://buge.charlesliuzc.cloud/?batch=b1&token=<长串>`（fast_annotator 已云化：`ANNOT_AUTH_TOKEN` 启用 Bearer/查询参数鉴权；`OSS_BASE` 启用 /img 302 直连——本轮已实现并验证本地模式不回归）。

### 3.3 数据流与成本

| 环节 | 位置 | 说明 |
|---|---|---|
| 抽帧+prep | 本地（4070/CPU） | 重计算不上云 |
| img + pose json | OSS | b1≈1.6GB；全量≈19GB，OSS 标准存储费用可忽略 |
| labels.json | 服务器 | 标注即写服务器；定期 rsync 回本地并入训练集 |
| X 补人推理 | 服务器 CPU | 单次 ~0.5s，按需 |

### 3.4 安全红线

- 公网必须开 `ANNOT_AUTH_TOKEN`（已实现，未设则本地免鉴权）
- 比赛 repo 私有纪律同样适用于 OSS bucket（私有读+签名）
- Caddy 自动 HTTPS；勿开放 8127 原始端口

## 4. 待办

- [ ] 用户提供：OSS bucket 名/区域、服务器 IP、SSH 方式 → 我出精确命令包
- [ ] 首个黄金案例里程碑：b1 审阅 1000 帧 → FTv4 训练 → 置信度分层验证
- [ ] （冻结后）3D 伏笔：landmarks.json 的 H 序列 + 帧图 = 重建输入留档

## 5. 变更记录

| 日期 | 版本 | 变更 |
|---|---|---|
| 2026-10-03 | v1.0 | 初版：X-AnyLabeling 精读 + 黄金案例闭环 + OSS/腾讯云/Caddy 方案 |
