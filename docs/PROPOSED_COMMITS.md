# Git 入库提案(待用户拍板) — 2026-10-04 08:55

> 主 Agent 依纪律不擅自 commit;以下为建议的分批提交清单,批准后任一会话可代执行。

## 批次 1:Agent 体系(核心资产,优先)

- `agent/`(MAST.md/MAST-log.md/PROMPT_MAIN_V2.md/supervisor/eval results+bucket_analysis/LP提案/commentator 等)
- `skills/pre-annotate/`、`skills/bili-tactics-align/`、`skills/boundary-behavior/`、`skills/cvat-rescue/`(若未入库)
- commit msg 建议:`feat(agent): 三层指挥体系 — MAST作战手册+supervisor督导+主Agent prompt v2(文件委托设计)+eval分桶分析+LP首提案`

## 批次 2:多模态管线

- `tools/mm/`(vlm_scene_tag/mm_align/check_mm/ab_test/probe_concurrency)
- `docs/MM_ALIGNMENT_DESIGN.md`
- `cv/render/`(overlay 渲染器 v1)
- commit msg 建议:`feat(mm): 三模态对齐管线 — 4658对挂载100%/一致性三态/繁简/60fps边界skill设计`

## 批次 3:文档与规范

- `AGENTS.md`、`docs/COMPETITION_BRIEF.md`、`docs/CVAT标注教学指引.html`+shots、
  `conversations/`(各会话日志,**key 已脱敏复核后**)、`Handoff+对话记录.md`
- commit msg 建议:`docs: 模型路由规则§四·五/比赛日brief/教学手册v2/会话日志体系`

## 批次 4:标注工具栈(体量大,最后)

- `tools/fast_annotator.py`、`boundary_annotator.py`、`cvat_*.py`、`golden_*.py`、`run_batch.sh`、
  `tools/deploy/autodl/`(含 chain2_run/resume_after_restart)
- commit msg 建议:`feat(annot): 标注栈全套 — b1/b2流水线+黄金链路+CVAT桥接+AutoDL部署包`

## 红线复核(提交前必查)

- [ ] 全部密钥/cookie/token 文件不在暂存区(bili_cookie*/deploy_token/oss_env/pem)
- [ ] conversations/ 日志逐份 grep API key 模式(GLM-key-前缀8位(已脱敏) 等)——已抽查,提交前再全量 grep 一遍
- [ ] videos/、数据盘大文件不进 git(.gitignore 已覆盖,提交前 git status 复核)

## 历史遗留(另行处理)

- Handoff 历史 commit 含 OSS AccessKey、autodl_tunnel.py 曾含 root 密码(P0-6 轮换后可做 filter-repo 清史)
