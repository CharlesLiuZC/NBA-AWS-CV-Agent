# conv-20261004-1614 绿色边界标注区（自研 + CVAT 双线）

> 长会话延续（多次上下文压缩），本目录于该任务节点建立。完整前史见 Handoff+对话记录.md §1-24。

## 轮次 1：自研标注器绿框（已完成，见 Handoff §24）

用户输入原文：
> 我希望的场地标注是附件图片中绿色的那个场地的标注区域，你可以先在场地上给一个类似的绿色标注区域，让队员自行进行标注

动作：fast_annotator.py R 模式 → 绿色半透明四边形（rgba(0,200,80,0.18)）+ effBoundary() 三级兜底（fix→自动→默认四边形），部署+浏览器全链路验证+测试数据清理。commit b73dc01。

## 轮次 2：CVAT 绿色四边形任务（本轮）

用户输入原文：
> CVAT才是最关键的，在CVAT的球场边界标注，参考附件图片中的绿色方形区域[Image: result-image-1.jpg]

（压缩恢复后用户补令：）
> 之前已经有这个全帧预放四边形，你去读取历史对话记录中的内容

动作摘要：
1. **读历史定位机制**：grep Handoff/conversations/tools → `cvat_s3_filter.py cmd_upload()`：court_poly polygon 标签（#00ff88 绿）+ 逐 job PUT /api/jobs/{id}/annotations 预标注——参考图即历史 S3 任务（现 task 8 骨骼S3）截图。
2. **写 tools/cvat_quad_task.py**：b1 全 7500 帧每 3 取 1 = 2500 帧；边界三级策略（健康自动边界 2229 帧直用 / 退化 3129 帧 + 缺失 2142 帧用默认四边形 [153.6,259.2]-[1766.4,972]）；segment 250 → 10 job。
3. **第一次上传失败根因**：CVAT 2.77 `_validate_data` 只接受**单个** zip——"Only one video/audio/archive/zip or many image... 5 zip(s) found"；rq job 30ms 即 failed。排查路径：data/meta 400 → 任务 size=0 → rq job HGETALL status=failed → import worker 日志 ValueError。
4. **免重传救援**：5 个 zip 已落服务器 /home/django/data/data/9/raw/（503MB）→ 容器内 python 合并成单 zip（2500 条目 502MB）→ 挪 /tmp → 删任务 9 → 容器内 python 脚本 localhost:8080 重建任务 10 + multipart 上传（10 秒完成）→ size=2500。
5. **resume 阶段全 200**：10 job（55-64）× 250 帧预放绿四边形；分配 annotator01-05 各 2 job；旧 task 2 改名 ⏸已暂停降级；新任务接管 ⭐当前唯一任务。
6. **浏览器验证**：cvlogin?u=annotator01 一键登录 → 作业列表见 55/56 → 直达 /tasks/10/jobs/55：绿色 court_poly 四边形正确渲染（analyze_image 确认：绿色半透明+四角手柄+标签色块绿）；点击选中成功；IAB 合成拖拽事件拖不动 CVAT canvas 顶点（自动化局限）——写入链路由 250 条 PUT 预标注验证，真人交互由历史同机制 task 8 佐证。
7. **教学指引 v6**：§4 整段替换为「球场边界·绿色四边形」任务教学（拖四角贴边线/特写帧不硬拖/Ctrl+S），html 同步（保留 base64 图），重部署 /annot/guide（grep=2，200）。

## 服务器数据布局（本轮摸清）

- b1 图片已从服务器清理（只存 OSS）；本地镜像 tools/fast_data/b1/img 完整（15001 帧 b1+b2）
- pose 边界块：本地+服务器 tools|/opt/nba/fast_data/b1/pose/（38 chunk，帧字段 t/boundary/boundary_src/n_raw/kept）
- b1 边界质量实测：健康 2229 / 退化（四点重合病态单应）3129 / 缺失 2142
- CVAT compose 无 share 挂载；cvat_data 卷布局 data/{tid}/raw 存客户端上传原件
- CVAT 2.77 坑：①单 zip 限制；②/api/requests 无 /retry 端点；③data/meta 返回可能是裸 list

## 交付物

- CVAT 任务 10：[⭐当前唯一任务]球场边界·绿色四边形，2500 帧，10 job 分配完毕
- tools/cvat_quad_task.py（build/resume/status 三命令，可复用于 b2）
- 教学指引 v6 上线 /annot/guide

## 轮次 3：历史记忆恢复 + CVAT 绿框自动识别 + 画布外角点（2026-10-04 晚）

用户输入原文：
> 首先想办法读取和恢复一下最初和所有轮次的对话记忆。目前的这个绿色矩阵，它是没有进行一个自动的识别的。而且还有一个点就是它不能允许在画布之外，因为其实那个球场真正的边界点，它可能是在画布之外的，就是需要一个角和线的计算。我记得最开始的对话里面有讲到这些，然后就是你可以通过多多几个点，增加或者删减几个点，然后来最最后计算出在画面之外球场的4个边角线的点。然后，你要先详细的读取本地的乐报的历史记录，然后尝试去用最科学的方法去找到球场的边界线，仅凭当前的单机位的有限幅度的一个画面

### 1. 历史记忆恢复（用户令第一优先）
- 审计会话曾导出全部会话转写：`conversations/conv-20261004-0415-审计/dumps/`，其中 **24 号 = 本会话被压缩掉的原始轮次（10040 行）**。
- 找回的关键记忆：①3189 行"官方做法用线不用角"（KaliCalib/SoccerNet GSR）：每条边线点 2 点，角点=相邻线交点，画面外可精确还原；②3196 行当时假设"CVAT 不接受画外坐标"故做裁剪——本轮实证**证伪**；③S3 两级单应（机位聚类池化+逐帧精化）实证 93/102；④RANSAC 松阈值退化教训；⑤B0 人工线段标定 33 簇 clicks.json（poly 本身就含画外角点如 [2379,849]）。

### 2. 病根确诊（大发现）
- **court_kpt.pt 索引语义与 basketball-court-detection-2 官方 W48 表完全错位**（"同数据集"≠"同索引序"）：画 (0,0) 标注点出现在远端等系统矛盾；fastprep 41.7% 退化四边形的真正根源；此前 S3 用 pred_court.csv 的"成功"是另一回事。
- court_kpt 的 48 点 = 球场线+界外固定结构（篮架/记录台）混合关键点（p16=(61.8,78.2) 出界但跨帧自洽<1ft）。
- **ALS 自标定**（19 帧人工 poly 初始化 → 交替最小二乘 25 轮收敛 δ=0.04ft）：得 24 索引经验世界表 `tools/pred_court/kpt_world_map.json`，相对几何可靠（残差 0.2-0.7ft），绝对标定 ~5-10ft（受人工 poly 质量限制）。
- 另修 bug：t_of 帧名切片 [1:8] 丢末位数字（时间量化 0.4s 桶，滑窗变 90 帧跨 3.6s）→ 改读 pose 块精确 t。

### 3. 求解管线（tools/court_quad_solver.py，infer/solve/upload 三相）
- 镜头切分（下采样灰度差分>25，206 段）→ 滑窗池化 ±1s（10→15px RANSAC）→ 逐帧 LSQ 精化（S3 防线全套）→ 段内借用≤5s → B0 人工簇 → default。
- 结果：win 1799 / refine 223 / b0 327 / pooled 117 / borrow 34 = 2500 帧全覆盖，无默认兜底；目验两机位"各边 10-40px 偏差、延长线正确、预标注初值可用"。
- **全场四角不裁剪外推**：近端两角出画（-223/2013）——正是用户要的画外角点。

### 4. CVAT 画外坐标实证
- API PUT (-300,-200)/(2200,1300) → 200 OK 且回读一致——**数据层接受画外坐标**（历史假设证伪）。
- UI 渲染：绿框边线延伸进灰色工作区正常显示。
- UI 拖拽：合成事件无法测试；队员实际编辑值精确落在 0.0/1920.0 → **UI 把拖拽钳制在画面边缘**。指引已改口径：画外角沿边线拖到画面边缘即可（边方向对齐=对）。

### 5. 上传与在产保护
- upload 逐帧与原预放值比对（容差 0.5px）：**替换 2495 / 保留人工 5**（job55 前 5 帧已被 annotator01 拖过——队员在干活，保护逻辑生效）。
- API 抽验 job56 frame250 与本地解逐位一致。

### 6. 交付
- task 10 预标注全面升级为"自动识别+画外四角"；指引 v6.1（画外角点说明）重部署 /annot/guide。
- 下一轮精化路径：队员拖正结果 → 反哺 ALS 表迭代（预期绝对精度 <2ft）。
