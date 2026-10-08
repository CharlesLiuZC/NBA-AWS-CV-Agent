# 发布冻结证据门

`tools/quality/release_evidence.py` 是代码质量阶段之外的独立证据门。它只回答两个问题：仓库内的合成合同 fixture 是否完整且未被篡改，以及 AWS tactical Gateway 是否有同一次真实调用的 CloudWatch 回执。它不把本地测试、CDK synth、ARN 字符串或控制台链接解释为云端运行证明。

## 命令与状态

```powershell
python -m tools.quality.release_evidence `
  --root D:\NBA-AWS\NBA-AWS-CV-Agent `
  --output artifacts/quality/release-evidence.json
```

报告顶层合同固定为：

```json
{
  "schema_version": "quality.release-evidence-report/v1",
  "status": "PASS|FAIL|NOT_RUN",
  "checks": {
    "fixture_provenance": {"status": "PASS|FAIL"},
    "aws_tactical_gateway": {"status": "PASS|FAIL|NOT_RUN"}
  },
  "errors": [],
  "limitations": []
}
```

任一 check 为 `FAIL` 时顶层为 `FAIL`；两项均为 `PASS` 时才是 `PASS`；其余为 `NOT_RUN`。CLI 对 `FAIL` 返回 1，对 `PASS` 和 `NOT_RUN` 返回 0。退出码 0 只表示证据检查器正常完成，调用方必须读取 JSON `status`，并把 `NOT_RUN` 作为冻结总门的非 PASS 状态。标准 QA 接线命令为：

```text
python -m tools.quality.release_evidence --root <root> --output <evidence-dir>/release_evidence/release_evidence.json
```

## Fixture provenance

`quality/release_evidence.json` 声明必需 fixture 的仓库相对路径、`fixture_id` 和 revision。检查器还会扫描 `tests/fixtures/quality/*.json` 的每一个文件，因此未列为必需项的损坏 fixture 也会使门失败。空目录、缺少必需路径、ID/revision 不一致、重复 ID、重复 JSON key、非标准数值或 canonical hash 不一致均为 `FAIL`。

每个 fixture 必须是 `quality.contract-fixture/v1` envelope，并固定声明：

- `classification=synthetic_contract`
- `derived_from_real_media=false`
- `gold_equivalent=false`
- `provenance.source_ref=null`
- `provenance.source_sha256=sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8"))`

所以 `fixture_provenance=PASS` 只证明合成合同 fixture 的 schema、清单和 payload 完整性。它不证明真实视频来源、人工 gold、producer 精度或被冻结的集成链；真实 gold 缺失导致的 integration skip 仍须独立阻断冻结总门。

## AWS tactical Gateway receipt

当前 manifest 的 `aws_tactical_gateway` 为 `null`。这会产生 `NOT_RUN`，且检查器不会导入 boto3、解析凭证或访问网络。下面的 receipt schema 是**待接入生产日志的合同**；当前部署代码尚未产出这类回执，本仓库也没有本轮真实 tactical Gateway 调用证据。真实调用和日志生产接线完成后，运行者才可把该字段替换为以下结构；字段中没有可接受的自报 `status`：

```json
{
  "region": "us-east-1",
  "run_id": "<run-id>",
  "revision": "<revision>",
  "gateway_arn": "<real AgentCore Gateway ARN>",
  "runtime_arn": "<real AgentCore Runtime ARN>",
  "tool_name": "get_tactical_state",
  "invocation_id": "<invocation-id>",
  "request_sha256": "<64 lowercase hex>",
  "response_sha256": "<64 lowercase hex>",
  "cloudwatch": {
    "log_group": "/aws/bedrock-agentcore/<real group>",
    "log_stream": "<real stream>",
    "event_id": "<FilterLogEvents eventId>",
    "start_time_ms": 0,
    "end_time_ms": 1,
    "event_sha256": "<canonical receipt SHA-256>"
  }
}
```

`event_sha256` 覆盖 CloudWatch `message` 中完整 JSON 对象的 canonical JSON。该对象至少必须关联以下字段：

```json
{
  "schema_version": "quality.aws-tactical-gateway-receipt/v1",
  "event_type": "agentcore_gateway_tactical_invocation",
  "service": "bedrock-agentcore",
  "outcome": "SUCCESS",
  "region": "us-east-1",
  "run_id": "<same run-id>",
  "revision": "<same revision>",
  "gateway_arn": "<same ARN>",
  "runtime_arn": "<same ARN>",
  "tool_name": "<same tactical tool>",
  "invocation_id": "<same invocation-id>",
  "request_sha256": "<same request hash>",
  "response_sha256": "<same response hash>"
}
```

正式 CLI 只会用 boto3 创建 `logs` 客户端，并把 endpoint 显式固定、复核为 `https://logs.us-east-1.amazonaws.com`，再以 `filter_log_events` 对该 log group 和时间窗做只读查询。`AWS_ENDPOINT_URL`、LocalStack 和自定义本地 endpoint 不能形成正式 PASS。缺 manifest 字段、损坏回执、hash/run/revision 不一致为 `FAIL`；缺凭证、无匹配事件或尚未运行是 `NOT_RUN`。`verify_aws_evidence(value, logs_client)` 的可注入端口只用于离线单元测试查询和相关性逻辑，CLI 不提供注入参数，离线 stub 的结果不得作为发布报告。

AWS check 的 PASS 只证明该 tactical tool invocation 与 live CloudWatch event、请求/响应 hash 和同一 `run_id/revision` 对齐。当前合同没有校验 deployed `code_sha`，不得据此声称某个本地 commit 已部署；代码版本证据仍是独立发布要求。总冻结 PASS 还必须由 QA runner 同时归约 specifications、tests、metrics、mutation、dependencies、architecture 和 browser 等代码质量门。
