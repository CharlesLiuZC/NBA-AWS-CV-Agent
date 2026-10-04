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
