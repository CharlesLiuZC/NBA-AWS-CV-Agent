# architecture-health-report.md — 架构模型时效性与可追溯性校验

> 校验时间：2026-10-05 21:04 ｜ 被校验对象：`docs/architecture/2026-10-05/`（模型快照 `HEAD 3c2c2d8d` @20:12）
> 控制证据：`HEAD 3a13bb57` @21:01（ZCode 会话在建模期间连续提交两次）
> 路由：`architecture-health`（由用户"已推送 GitHub，扫描检查 + 装 Graphviz 出 SVG"触发）

## A. 时效性：模型有 1 处结论被新提交推翻，已就地修正

| 模型原结论（§5 未入库表） | 21:01 实测 | 判定 | 处置 |
|---|---|---|---|
| `aws/` 45 py 全部未跟踪 | `aws/` 已入库 38 文件；但 `aws/agent-runtime/commentator/**` **21 个 py 仍未跟踪**（CDK 三栈/Lambdas/worker 已入库） | **部分失效** | 已改写为"agent-runtime 载荷未入库" |
| `world_model/` 5 个文件未入库 | 7 个文件全部入库 | **失效** | 已修正 |
| `CONTEXT.md` 未入库 | 已入库 | **失效** | 已修正 |
| `.github/workflows/*` 未入库 | 仍 0 跟踪（磁盘存在 `aws-ci.yml`/`aws-deploy.yml`，且 `.gitignore` 未覆盖 → 纯漏提交） | 成立 | 保留并升级为 P0 交付缺口 |
| `docs/` 6 项未入库 | **`docs/adr/`（6 条 ADR）、`docs/specs/`、`docs/champion_gap_analysis/`、`docs/WORLDSTATE_INTEGRATION_GAPS_AND_GATES.md` 全部 0 跟踪** | 成立且**扩大** | 新增为发现：本模型引用的 ADR-0002/0004/0005/0006 与缺口合同在 GitHub 上不存在 |
| 工作树 2,055 `M` / 694 `D` | 已提交；跟踪文件 19,973 → **19,534**（`tools/court_v2/datasets/` 删除已落库） | 失效 | 已修正 |

## B. 可追溯性复核：抽查的 7 个行号锚点全部仍然解析到同一事实

| sourceRef | 实测行内容 | 结论 |
|---|---|---|
| `world_model/state_builder.py:37` | `def build(run_dir: Path, t0=None, t1=None):` | ✅ 唯一 writer 锚点有效 |
| `world_model/state_builder.py:102` | `print(f"WorldState v0: {n} 帧 → {out}")` | ✅ |
| `tools/make_demo.py:104/114/122` | 分别调 `cv/scripts/run_pipeline.py` / `detect_events.py` / `cv/render/overlay.py` | ✅ 编排器 subprocess 边有效 |
| `agent/commentator/tools/similar_plays.py:18/21` | `urllib.request.Request(` / `urlopen(req, timeout=10)` | ✅ HTTP 客户端边有效 |
| `tools/fast_annotator.py:813` | `ThreadingHTTPServer(("0.0.0.0", PORT), H).serve_forever()` | ✅ :8127 stdlib（非 Flask）成立 |
| `cv/scripts/run_pipeline.py:32/40` | `def pick_default_model(...)` / `return "yolo11n-pose.pt"` | ✅ 权重回退链成立 |
| `cv/scripts/detect_events.py:39` | `DEFAULT_CALIB_MODEL = .../_annot/spatial/court_kpt.pt` | ✅ 且证实 `court_v2.pt` 仍未被 `cv/` 消费（U3 未闭合） |

**缺失 sourceRefs 的情况**：`.dot`/`.dsl` 内的边只把证据写在标签文本里（如"高：cv/rtchain/writers/jsonl_writer.py"），没有结构化 `sourceRefs` 字段。若要进 CI 溯源门，需另出一份与图同 ID 的证据 JSON（见 §F）。

## C. 渲染与语法校验（Graphviz 16.1.0，winget 安装并校验安装程序哈希）

| 文件 | `-Tcanon` | `-Tsvg` | `-Tpng` | 告警 | 最终长宽比 |
|---|---|---|---|---|---|
| `module-map.dot` | 0 | 0（59,062→重渲） | 0（6591×3366） | 无 | **2.0**（初版 7.2） |
| `data-lineage.dot` | 0 | 0（25,984） | 0（2928×2083） | 无 | 1.4 |
| `data-flywheel.dot` | 0 | 0（22,910） | 0（3043×1431） | 无 | 2.1 |
| `runtime-topology.dot` | 0 | 0（41,099） | 0（5072×1308） | 无（首轮 `unknown shape cloud` 已修） | **3.9**（初版 5.9） |

修了两处真实缺陷，不靠命令行开关掩盖：

1. `shape=cloud` 在 Graphviz 16 不存在 → 3 个外部 API 节点被静默降级成 box，已改 `shape=component` 并重渲至 0 告警。
2. **版式违反 contract**：`module-map` 与 `runtime-topology` 初版渲染成长宽 7.2 / 5.9 的横条，在 Canvas 里会超出可视区。已在 `.dot` 源内写入 `newrank=true` + 放大 `ranksep/nodesep`（不是临时 `-G` 参数），降到 2.0 / 3.9，并逐图目视确认簇框、中文、虚线告警样式都正确。
   - 一次 PNG 覆写报 `Permission denied`（文件被预览句柄占用），改渲染到临时名再 `mv -f` 成功——非布局问题，已复核最终文件时间戳。
- 中文与字体：SVG 内 `font-family="Microsoft YaHei"` 命中 46–123 处/文件；`module-map.png`、`runtime-topology.png` 已目视确认中文正常成字。
- 已知观感限制：`module-map` 是**全景图**（约 30 节点 + 8 簇），必然有跨簇长边；要讲某一段请用 `data-lineage` / `data-flywheel` / `runtime-topology` 三张聚焦图，别放大全景图当主视觉。

## D. 复核后仍然成立的核心结论（重新取证，非沿用）

1. **WorldState 仍是"存在"而非"接入"**：全仓库 `grep -rln worldstate --include=*.py` 排除 `world_model/` 自身后，唯一命中仍是 `tests/test_world_model.py`。渲染与解说链仍走 `tracks.jsonl`/`events.json`。
2. **双层 RAG 仍未接进解说**：`KB_API_URL/search` 在服务端方向无任何实现（`knowledge_base/scripts` 里的 `fetch_*_search` 是**出向**抓取，不是提供 `/search`）。
3. **反事实：引擎 0，数据已在攒**。`counterfactual/` 与 `agents/player/` 目录仍不存在；但 `skills/pro-annotate/scripts/pro_common.py:63` 的教师标注 schema 已含 `"alternatives":[{"option":…,"probability":0.5}]` 与 `"counterfactual":"一句"` 字段。
   → 模型原表述"零实现"精确化为：**计算引擎零实现，标注契约已预留字段**。这是本轮回唯一一处表述升级。
4. `cv/metrics/official_adapter.py` 仍只被自身测试引用。

## E. 本轮无法核验的项（不得当作已确认）

| 项 | 原因 | 影响 |
|---|---|---|
| GitHub **服务端**是否真的收到 `3a13bb57` | `git fetch` 与 `git ls-remote` 均报 `schannel: failed to receive handshake, SSL/TLS connection failed`；只有本地 remote-tracking ref 显示与 HEAD 同点 | "已推送"这一条**只有间接证据**（本地 ref 前进），需换网络或 `git push --dry-run` 复确认 |
| `.structurizr.dsl` 语义正确性 | 本机无 Structurizr CLI/Java 校验器；只做了引号/括号平衡（OK） | DSL 若要在 Structurizr Playground 打开，可能仍需微调；DOT 侧不受影响 |
| AWS 栈真实部署状态（U5） | 无云端证据，region 口径仍自相矛盾（`ap-southeast-1` vs `us-east-2`） | 维持"目标态"标注 |
| U1/U2/U6 | 未在本轮取证 | 保持待办 |

## F. 信任级别判定与复跑

**可现在信任**：4 张 DOT 视图及其 SVG/PNG（语法经 `-Tcanon` 验证、渲染 exit 0、中文目视确认）；§B 的 7 个行号锚点；§D 四条结论（本轮重新取证）。
**需更新后才可信任**：`system-model.evidence.md` §5 与 `system-model.summary.md` §5 的"未入库"清单——已按 21:01 状态改写，后续每次推送都要重跑 §A 的比对。
**需要更多证据**：GitHub 服务端状态（网络受阻）、DSL 可解析性、AWS 部署事实。

复跑命令（可直接进 CI 或每班次跑一次）：

```bash
DOT="/c/Program Files/Graphviz/bin/dot.exe"
cd "docs/architecture/2026-10-05"
for f in module-map data-lineage data-flywheel runtime-topology; do
  "$DOT" -Tcanon "$f.dot" >/dev/null || echo "PARSE FAIL $f"
  "$DOT" -Tsvg "$f.dot" -o "$f.svg" && "$DOT" -Tpng -Gdpi=110 "$f.dot" -o "$f.png"
done
cd "D:/Desktop/NBA AWS"
git ls-files world_model aws .github docs/adr | wc -l     # 入库覆盖漂移
grep -rln worldstate --include=*.py . | grep -v world_model # WorldState 接入度（期望仍只有 tests/）
```

建议的常驻门（尚未落地，需你点头再建）：把上面三条包成 `scripts/arch_freshness.sh`，并在模型目录加一份 `nodes.json`（图元素 ID → sourceRefs），使"缺证据"从人工发现变成确定性失败。
