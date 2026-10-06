# lines-of-code.md — 项目代码体量盘点（2026-10-06）

> 快照 `HEAD` 当日 18:0x ｜ 口径：**git 跟踪文件**（工作树未跟踪件另列 §5）
> 方法：`git ls-files` + `wc -l`（本机**无 cloc / tokei**，已核实；因此没有"真实代码行/注释行/空行"的三分类，只有"总行"与"非空非注释行"两个口径）
> 排除：`tools/{ext,mmpose-main,cvat-develop,supervisely-master,rag-frameworks,NBA-Data*,viz_ref,aws-nba-hackathon}`、`*.venv*`、`node_modules`、`cdk.out`、`__pycache__`、`site-packages`、Qt `translations/`

## 1. 一句话答案

**自有代码约 3.4 万行**（Python 31,642 行，非空非注释 **27,457 行**，占自有代码 93.5%）；
**仓库总行数约 337.7 万行**，其中代码只占 **1.0%**——其余是语料、标注数据与第三方参考代码。
任何把 337 万行当"项目规模"的说法都是误导。

## 2. 自有代码按语言

| 语言 | 文件 | 总行 | 备注 |
|---|---|---|---|
| Python | 310 | **31,642** | 非空非注释 27,457；占自有代码 93.5% |
| Shell | 36 | 1,048 | `tools/run_batch.sh`、AutoDL 链式脚本、监控 |
| YAML / YML | 226 | 21,364（自有仅 **406**） | 其余 20,958 行是 `tools/ext/xany` 的自动标注配置 |
| HTML | 4 | 590 | 自有主体是 `aws/web/index.html` **203 行** |
| PowerShell | 1 | 75 | `aws/sync-code.ps1` |
| JavaScript | 1 | 87 | `tools/cloud/cvat_i18n_patch.js` |
| DOT / SVG | 9 / 77 | 339 / 1,747 | 本轮架构资产，非运行代码 |
| **自有合计（不含 DOT/SVG）** | — | **≈ 33,850** | — |

## 3. 自有 Python 按模块（行数 = 责任量的粗代理）

| 模块 | 文件 | 行 | 对应架构图 | 判读 |
|---|---|---|---|---|
| `tools/` | 79 | **10,831** | `module-kb-flywheel.dot` | 最大块。标注服务 + 飞轮 + CVAT 自动化 + 上云运维，**运维代码 > 算法代码** |
| `knowledge_base/` | 74 | 7,452 | 同上（KB 簇） | 抓取 + 双层 RAG 构建，全部离线 |
| `cv/` | 42 | 4,179 | `module-cv.dot` | 感知层本体：rtchain/spatial/events/identity/metrics/render |
| `agent/` | 44 | 2,597 | `module-agent-narration.dot` | 解说内核 + hero 子系统 + eval + supervisor |
| `skills/` | 20 | 2,260 | 未接入（R8） | 6 个技能包，无生产调用者 |
| `aws/` | 24 | 1,969 | `module-aws-delivery.dot` | CDK + Lambdas + worker；**前端只有 203 行** |
| `world_model/` | 13 | **1,356** | `module-world-model.dot` | 承载"唯一事实源 + 决策链"全部主张的体量 |
| `tests/` | 10 | 707 | — | 含 `test_world_model.py`、`test_fullgame_adapter.py` |
| `conversations/` `schemas/` `pack.py` | 4 | 291 | — | 工具与校验脚本 |

## 4. 非代码体量（决定"仓库有多大"的部分）

| 类别 | 行 | 占比 |
|---|---|---|
| JSON（CVAT 导出 / 标注 / manifest） | 1,497,312 | 44% |
| Markdown（其中 `knowledge_base/` 语料 **1,012,484 = 92%**；`conversations/` 42,944；`docs/` 14,389） | 1,099,792 | 33% |
| **第三方 Python（vendored，614 文件）** | **312,604** | 9.3% |
| CSV | 128,631 | 3.8% |
| TXT | 123,343 | 3.7% |
| JSONL | 117,855 | 3.5% |
| Qt `.ts` 翻译文件（**不是 TypeScript**） | 40,287 | 1.2% |
| 第三方 YAML 配置 + 其余杂项 | ≈ 23,000 | 0.7% |
| 已归类合计 | **≈ 3,376,970** | 100% |

另有 1,356 个无扩展名文件与 png/jpg/gif/webp 二进制未计入行数。

## 5. 工作树里还没进 git 的代码

| 项 | 数量 | 说明 |
|---|---|---|
| 未跟踪 `.py` | **39 个** | 含 `world_model/fullgame_adapter.py`（链A 的批量入口） |
| `_annot/` 遗留链 | 6 个 py | 整个目录 gitignore，`cv/` 的阈值同源出处在这里 |
| 权重 / 视频 / `artifacts/*` / `vectors.npy` | — | 全部 gitignore → clone 不可复现（见 `architecture-issues.md` R5） |

## 6. 三条判读

1. **这是一个"数据密集型"而非"服务密集型"工程**：代码 3.4 万行 vs 语料+数据+第三方 334 万行。评分项里的"数据运用"确实有体量支撑，但也意味着**代码质量问题的分母很小**——`world_model/` 只有 1,356 行，A3/A4/T1/T3 四条 P0 级缺陷就发生在这 1,356 行里。
2. **责任与体量不对称**：`tools/`（10,831 行，运维与飞轮）是 `world_model/`（1,356 行，全系统唯一事实源）的 **8 倍**。架构令把 WorldState 定为胜负手，投入分布却相反。
3. **裁定 A1 的缺口在行数上同样可见**：初赛主战场是页面，而自有前端只有 `aws/web/index.html` 203 行 + 一个 87 行的 JS 补丁；`04` U1 估的 8–12h 要在这上面长出 T12/V11 的五道子门，体量差是实打实的。

## 7. 复算命令

```bash
cd "D:/Desktop/NBA AWS"
V='(^|/)(ext|mmpose-main|cvat-develop|supervisely-master|rag-frameworks|NBA-Data[^/]*|viz_ref|aws-nba-hackathon|\.venv|venv_annot|node_modules|cdk\.out|__pycache__|site-packages|local-validation|translations)/'
# 自有 py 总行
git ls-files -z '*.py' | grep -zvE "$V" | xargs -0 wc -l | tail -1
# 非空非注释行
git ls-files -z '*.py' | grep -zvE "$V" | xargs -0 cat | grep -vE '^[[:space:]]*$|^[[:space:]]*#' | wc -l
# 按模块
git ls-files -z '*.py' | grep -zvE "$V" | xargs -0 wc -l \
  | awk '$2!="total"{split($2,a,"/"); L[a[1]]+=$1; C[a[1]]++} END{for(k in L) printf "%-16s %d %d\n",k,C[k],L[k]}' | sort -k3 -rn
# 某语言总量（分桶求和，避免 xargs 分批只取最后一个 total）
git ls-files -z '*.md' | xargs -0 wc -l | awk '{if($2!="total") s+=$1} END{print s}'
```

> ⚠ 方法学坑（本次真的踩到一次）：`xargs -0 wc -l | tail -1` 在文件数超过 ARG_MAX 时会被拆成多批，每批各打一个 `total`，**只取最后一批会严重低估**——`*.md` 曾被误读成 15,978 行（真实 1,099,792），vendored Python 曾被误读成 127,332 行（真实 312,604）。上面最后一条命令是修正写法，本文所有数字均以修正口径复算过。
>
> ⚠ 另：仓库在并发提交，两次测量间隔约 10 分钟，`md` 行数就从 1,099,689 漂到 1,099,792。绝对数字都是瞬时值。
