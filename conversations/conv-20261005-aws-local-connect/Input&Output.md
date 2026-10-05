# AWS local connect audit — 2026-10-05

## Scope
Read-only local AWS CLI/profile metadata and STS identity verification. No credential files, secrets, tokens, environment dumps, cloud mutations, repository production edits, or deletions.

## Fresh authority read
Read AGENTS.md, CONTEXT.md, docs/adr/0001–0006, docs/specs/2026-10-05-黄金回合纵向切片.md, Handoff+对话记录.md, and aws/README.md. Document hashes and WorldState ACK will be appended after the required recheck.

## Tool actions
- Enumerated repository authority paths.
- Read authority documents without reading secret files.
- Queried command availability/version and AWS profile names/approved non-secret metadata only.
- STS will be attempted only for a clearly matching account/role profile, with output limited to account/ARN and errors reduced to code.

## Authority hashes / WorldState ACK
- AGENTS.md SHA-256: 139A823B64363748C0B4587FF84D0A9F1FD55D63DEF8C6E4647CBC6F14CBBE4F
- CONTEXT.md SHA-256: F6329BE5A6A8381306D924CD66A8438F36C6F872C15E57CAC4CCCCA15D2028DA
- Handoff+对话记录.md SHA-256: 4602FD782B1BF881E4A56A9454D5205CEC3F189A266D0E72164ECE24D4934C3D
- aws/README.md SHA-256: 0C2B78EF2F43282D7A0462F0A041AEB2415646568D20B68AFF37F5387C434B72
- docs/specs/2026-10-05-黄金回合纵向切片.md SHA-256: 9A269B9B7C00B488810142B194CD19AB070C84862961786E4DD13F9EFFFFCCFA
- docs/WORLDSTATE_INTEGRATION_GAPS_AND_GATES.md SHA-256: 3DEBE0705C791306ED956545EC1FC357ADD0D8B31D0717D4DCE26682EE486CE3

ACK: This AWS local authentication task does not claim ownership of WorldState production modules or interface changes. It records deployment prerequisites only. G5 Official remains NOT_RUN until the formal packet and typed exact join are available; service region is us-east-1 while SSO region is us-west-2. Remaining gap: CLI SSO authorization and STS identity confirmation.

## Region correction (fresh coordination)
- `aws/README.md` contains an older us-east-1 deployment instruction. Current coordinated evidence identifies the service region as ap-southeast-1 (SSO remains us-west-2); `nba-team41-task` was corrected to region ap-southeast-1. Existing `team41` was not modified. This remains a documentation/config conflict until final owner reconciliation.

## WORLDSTATE_INTEGRATION_GAPS_AND_GATES 阅读 ACK（final）

- agent / conversation：/root/integration_agents_scan — conversations/conv-20261005-aws-local-connect/Input&Output.md
- 阅读时 commit：13c57ffac82d3736d97f63d94a95352a3b1d2248
- 文档 SHA-256：6EF8A4C50F2307929EFFE2DA5F52BDAFB657D0F511847529B1D9C261C5C69AE2
- 认领模块与路径：AWS本机认证支持与 WorldState 合同读者；未认领生产 WorldState 实现
- 我将修改的接口：无
- Gate 证据：仅做合同只读校验；不新增 G0–G7 运行证据，不宣称 full-gold/runtime Gate；G5 official=NOT_RUN，core 仅可 DEGRADED
- 已确认的禁止项：不把存在当接入；unknown 不伪 false；不越过唯一 state_builder WorldState；不把 score 当 probability/xFG；不模糊强配官方事件；不删除/cleanup/unlink
- 当前 remaining gap：`nba-team41-task` 仅有 service region、不可用；`nba-team41` 才是完整 SSO profile；AWS service region=`ap-southeast-1`，SSO region=`us-west-2`；根协调者尚未确认 CLI2 device auth/STS 成功，本文合同仍不能据此宣称云 runtime 已验收
- 合同校验结论：canonical StateRef/EntityRef/ball fields/visibility/possession BoolMeasurement/join_status/PolicyResult fields are separated; observed vs inferred is separated; relative_score/calibrated_probability/xFG/official proxy are separated; G0–G7 each have positive, negative and evidence requirements. 严重内容问题：none.

## AWS CLI2 authentication handoff evidence
- Coordinator reported CLI2 `aws sso login --profile nba-team41` exit 0 after device authorization.
- Coordinator reported read-only STS success in account 405496568869 with the NBAHackathon-Team41 assumed-role identity.
- This is authentication/STS evidence only; no CDK/runtime/deploy pass is claimed.
- CLI2 path: C:\Program Files\Amazon\AWSCLIV2\aws.exe; PATH aws v1 remains distinct. `nba-team41-task` is unusable (region only); existing `team41` was not overwritten.
- Independent recheck: CLI2 `C:\Program Files\Amazon\AWSCLIV2\aws.exe sts get-caller-identity --profile nba-team41 --region ap-southeast-1 --query Account/Arn --no-cli-pager` returned exit 0, account 405496568869 and the expected AWSReservedSSO_NBAHackathon-Team41 assumed-role ARN. No debug, credentials, cache, or additional cloud calls.

## CI static support scan (AWS repo integration draft)
- Scope: read-only `.github/workflows/aws-ci.yml`, `.github/workflows/aws-deploy.yml`, `aws/sync-code.ps1`, CDK app/infra/roles/stacks, OIDC template, event payload lambdas, worker packaging. No build/test/Docker/CDK/GitHub/cloud execution.
- Confirmed isolation: CI workflow has contents:read only and no id-token; manual deploy validation job has contents:read only; deploy job alone has environment aws-production and id-token:write, with main-ref/confirmation guards.
- Findings: infra.py CustomResource starts CodeBuild on stack Create/Update by default for both Agent and Worker; no explicit image-build opt-in. Backend discards `_worker_image_build` and has no explicit task/state-machine dependency. Images use mutable `latest`. submit.py permits job_id/input_key mismatch while raw_event.py derives job_id from raw key. No `.dockerignore`; sync-code extension allowlist preserves unexpected files and does not prove secret-free content. worker.py TemporaryDirectory removes failed local artifacts. README retains us-east-1 while app/CI use ap-southeast-1. OIDC template exact default environment subject/audience is present, but main branch binding is only workflow `if` and environment protection is external; actions refs are tag-pinned, not commit-pinned. Deploy account/region are external vars without a static exact account guard. No separate AWS deployment spec exists under docs/specs (only golden-slice spec).
- Pending/unknown: remote action tag existence, GitHub environment branch rules, OIDC role/bootstrap provisioning and AWS_DEPLOY_ROLE_ARN correctness, actual ECR image presence/runtime deploy order. No static PASS claimed.
