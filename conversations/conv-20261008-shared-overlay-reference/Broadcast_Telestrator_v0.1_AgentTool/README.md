# Broadcast Telestrator v0.1 · NBA & AWS CV Agent

**可直接运行的图像战术标注引擎（候选集成包）。** SVG/PDF 风格可编辑矢量底层 + PNG 输出。战术规划与几何实现分离，不会绕开 WorldState、ClaimGate 或修改 `published/current.json`。

## 输出预览

- `examples/illustrative_spatial.png` 空间图层
- `examples/illustrative_highlight.png` 球员光圈 + 半透明光柱
- `examples/illustrative_paths.png` 加战术连线和虚线跑位
- `examples/illustrative_explain.png` 加 Gravity **示意 proxy** 和文字解释
- `examples/illustrative_freeze_preview.mp4` 四阶段冻结预览（纯示意，非真实轨迹）

`illustrative_*` 为手绘的模拟球场与人物示例，**不代表任何真实比赛，也不代表当前 NBA 官方指标**。

## Quick start

将本包的 `tools/`、`agent/`、`examples/`、`tests/` 文件按目录结构放在仓库根目录，先不要覆盖既有文件。

```bash
pip install pillow cairosvg pytest
python examples/generate_demo.py
python -m tools.broadcast_telestrator.renderer \
  --spec examples/visual_spec.demo.json \
  --frame examples/illustrative_court.png \
  --output examples/test-render.png --phase explain
pytest -q tests/test_renderer.py
python examples/make_preview_video.py   # 需本地 ffmpeg
```

Agent tool 集成：`agent/commentator/tools/broadcast_telestrator.py`，严格只读已发布 Bundle，输出 staging。工具入口 `render_broadcast_frame(run_id,revision,source_frame_index,occurrence_id,display_claim_ids,highlight_player_ids,phase)`。

**必须手动把工具注册到 `agent/commentator/tools/__init__.py`**：`from .broadcast_telestrator import render_broadcast_frame`，然后在 `TOOLS` 列表追加 `render_broadcast_frame`；详见 `patches/agent_tools_registry.patch`。此包未合并或部署到生产仓库。

**重要：** Live AgentCore 容器可能没有本地 RunBundle，更没有图像文件，且需要渲染依赖。现有 wrapper 是同机/同挂载的可调用原型。AWS 实际部署应把编译执行放在 CPU Fargate Worker，用 S3 run/revision immutable keys 输入输出，以 Gateway/HTTP 工具方式让 AgentCore 调度。不应简单把 Pillow 和视频算子塞入聊天 Agent 容器并宣称 E2E 已完成。

## 两个不同数据合同

1. `overlay_evidence_bundle.v1`（可信生产者）：完整 state_ref + 每帧图片 + image-space anchors + ClaimGate PASS 的 allowed_visuals。
2. Agent display directive（不可信 LLM 输出）：仅 `occurrence_id`, `display_claim_ids`, `highlight_player_ids`, `phase`。不能提交几何、指标数值、事实文本。

编译器 `tools/broadcast_telestrator/compiler.py` 检查 claim 与球员作用域后生成 `broadcast_overlay.v1`（可重放 scene），Renderer 只进行 SVG/PNG 制图。

**所有检验步骤、GLM 主 Agent/Subagent 提示词、AWS 接线与 R0–R5 Gate** 参见 [接口与部署手册](docs/接口与部署手册.md)。
