You are an isolated mechanical review worker. Review only the bounded diff excerpts below. Do not infer runtime AWS state or files not shown. Your output is a candidate for a stronger reviewer, never final acceptance.

Return JSON only, with this exact top-level shape:
{"facts":[{"path":"repo-relative path","line":"line or range","claim":"mechanically supported claim","concern":"specific limit or mismatch, or empty string"}],"limits":["..."],"verdict":"candidate_only"}

Rules:
- At most 6 facts.
- Every fact must have path, line, claim, concern.
- Check surface propagation only: workflow tag/source, infra tag, run-scoped worker events, and server digest manifest path.
- Distinguish static wiring from runtime proof.
- Flag obvious identifier/action mismatches visible in the excerpts.
- Do not propose edits and do not claim tests or deployments.

Objective: bounded mechanical support scan of P0 commit b396fe7ce. Full semantic review belongs to another reviewer.

Excerpt A — `.github/workflows/aws-deploy.yml`:
```
5-24 workflow_dispatch adds required nbaws_image_tag and image_source choice default ecr.
31 NBAWS_IMAGE_SOURCE default changes codebuild -> ecr.
44-49 validate job overrides NBAWS_IMAGE_SOURCE=codebuild because it has no AWS credentials.
60-70 validate input against ^[A-Za-z0-9._-]+$.
89-95 deploy env maps inputs.image_source and inputs.nbaws_image_tag to NBAWS_IMAGE_SOURCE/NBAWS_IMAGE_TAG.
115-132 when image_source=ecr, aws ecr describe-images checks both nbaws-commentator and nbaws-pipeline-worker at that tag before deploy.
```

Excerpt B — `aws/cdk/nbaws/infra.py`:
```
48-66 image_tag reads NBAWS_IMAGE_TAG; missing value prints stderr warning and falls back to manual-v1; unsupported characters raise ValueError.
162-169 CodeBuild IMAGE_TAG now uses image_tag() instead of hard-coded latest.
```

Excerpt C — `aws/pipeline-worker/worker.py`:
```
31-35 RUN_ID_EXPLICIT = bool(os.environ.get("RUN_ID")); RUN_ID = env RUN_ID or JOB_ID; REVISION optional.
44-46 RUNS_ROOT defaults awsbatch/runs; LEGACY_EVENTS_KEY is bus/default/events.json.
56-105 resolve_run_events_key: explicit revision or lexicographically latest CommonPrefix; tries events.json then any JSON basename containing events; if all missing raises FileNotFoundError and says no global fallback.
119-143 if RUN_ID_EXPLICIT, resolution failure is logged and re-raised; without RUN_ID only, legacy global remains compatible.
165-179 staging events.json and manifest persist events_source.
```

Excerpt D — `aws/api-lambdas/submit.py`:
```
50-63 validates client input_hash as expected_input_sha256; removes input_hash/input_sha256 from payload; context input_sha256 is therefore not client-authoritative.
98-106 stores expected_input_sha256 separately when present.
140-146 response reports input_sha256 and expected_input_sha256 separately.
```

Excerpt E — `aws/api-lambdas/raw_event.py`:
```
23-64 _sha256_from_value accepts base64 32-byte digest or 64-char hex. _server_input_digest checks event object fields, then s3.head_object(...).ChecksumSHA256; failures return None.
74-80 payload["input_sha256"] is replaced with that server digest.
100-106 DynamoDB digest_pending is true iff input_sha256 is None.
137-143 state-machine input includes input_sha256 and digest_pending.
```

Excerpt F — `aws/cdk/nbaws/backend_stack.py`:
```
275-286 raw_upload_handler receives a policy statement actions=["s3:HeadObject"], resources=["arn:aws:s3:::*/raw/*"], intended to permit raw_event head_object.
```

Canonical boundary supplied to reviewer: static workflow/CDK/adapter wiring is not AWS runtime proof; same run_id plus resource/job ID, output SHA, and logs are required later.

