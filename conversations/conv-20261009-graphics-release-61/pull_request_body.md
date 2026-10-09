当前 Agent 缺少证据绑定的原生广播图形消费者，图形演示也依赖本机素材。本次加入唯一 `native_opencv_ffmpeg` 后端、Claim/StateRef 编译门、可撤回图层、确定性渲染、异步导出与五个引用式工具，配套便携合成回归和完整技术手册。

人工校正 `LOCAL_VALIDATION` 的 13.7s/411-frame 成片、前后对照与原 QA JSON 以三个固定字节成品发布。它们是人工 offline smoothing 预演证据；自动 87-State 分支仍是 quality FAIL / withdrawal PASS / 0 layers。cloud native 包当前未打包，工具注册保持可用，调用明确 `NOT_AVAILABLE`；本 PR 不执行 AWS 部署。

验证：

- 隔离发布树 `tests + cv/tests`：590 passed、47 existing skipped、2 existing XPASS，66.87s；四项 BDD 实际执行。既有素材缺失 skips 与此前 Root 的两项 ClaimGraph xfails 分开记录。
- `tests/quality/test_product_web.py` 整文件：17 项实际 Chromium PASS；只修复证据抽屉 click 的 summary 定位，所有断言保留。
- exact staged runtime 缺 native package 的注册/调用合同与内部依赖错误不被吞掉；FFmpeg 合成媒体经唯一 builder、compiler 和 exact frame native render 确定性实际执行。
- source staging/check、credential scan、compileall、AWS unittest 17/17、Agent offline、workflow validation 均通过。Docker daemon 本地未运行，镜像构建和 CDK 等以此 PR 实际 GitHub CI 为准。
- 65 文件闭集提交，三成品哈希匹配获准原件。没有新增 skip/xfail，没有提交原 MOV、模型、商业源码、credential 或大量中间件。

完整说明：`docs/specs/2026-10-09-广播级战术可视化引擎完整技术实现.md`；复现入口：`tools/broadcast_graphics/README.md`。最新 main `dc40b9f8ea0396e7f9bce2510e2a92bbbe6aa945` 的并发 3D 方案文档已安全继承。
