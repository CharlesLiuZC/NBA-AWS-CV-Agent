"""Local, credential-free semantic checks for synthesized CDK templates."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path


EXPECTED = ("NbawsBackend", "NbawsFrontend", "NbawsAgent")

# Must mirror nbaws.infra: deploy default is the boundary-safe static-ECR path.
IMAGE_SOURCE = os.environ.get("NBAWS_IMAGE_SOURCE", "ecr").strip().lower()


def _actions(document: object) -> set[str]:
    found: set[str] = set()
    if isinstance(document, dict):
        for key, value in document.items():
            if key == "Action":
                values = value if isinstance(value, list) else [value]
                found.update(item for item in values if isinstance(item, str))
            found.update(_actions(value))
    elif isinstance(document, list):
        for value in document:
            found.update(_actions(value))
    return found


def _load_templates(outdir: Path) -> dict[str, dict]:
    errors: list[str] = []
    templates: dict[str, dict] = {}
    for name in EXPECTED:
        path = outdir / f"{name}.template.json"
        if not path.is_file():
            errors.append(f"missing synthesized template: {path}")
            continue
        templates[name] = json.loads(path.read_text(encoding="utf-8"))

    if errors:
        raise AssertionError("\n".join(errors))
    return templates


def _validate_backend(backend: dict) -> list[str]:
    errors: list[str] = []
    task_definitions = [
        resource for resource in backend["Resources"].values()
        if resource.get("Type") == "AWS::ECS::TaskDefinition"
    ]
    if len(task_definitions) != 1:
        errors.append(f"expected one ECS task definition, found {len(task_definitions)}")
    elif str(task_definitions[0]["Properties"].get("Cpu")) != "4096":
        errors.append("render task must use Fargate Cpu=4096 (4 vCPU)")
    actions = _actions(backend)
    required = ("states:SendTaskSuccess", "states:SendTaskFailure", "ssm:GetParameter",
                "s3:GetObject", "s3:PutObject")
    errors.extend(f"backend IAM is missing {action}" for action in required if action not in actions)
    return errors


def _validate_frontend(frontend: dict) -> list[str]:
    errors: list[str] = []
    buckets = [
        resource for resource in frontend["Resources"].values()
        if resource.get("Type") == "AWS::S3::Bucket"
    ]
    if len(buckets) != 1:
        errors.append(f"expected one site bucket, found {len(buckets)}")
    else:
        methods = {
            method for rule in buckets[0]["Properties"].get("CorsConfiguration", {}).get("CorsRules", [])
            for method in rule.get("AllowedMethods", [])
        }
        if "PUT" not in methods:
            errors.append("site bucket CORS must allow browser presigned PUT")
    rules = [
        resource for resource in frontend["Resources"].values()
        if resource.get("Type") == "AWS::Events::Rule"
    ]
    if not rules or '"raw/"' not in json.dumps(rules, ensure_ascii=False):
        errors.append("frontend must route exact-bucket raw/ S3 events through EventBridge")
    return errors


def _agent_runtime_entries(agent: dict) -> tuple[str, list[dict], list[str]]:
    errors: list[str] = []
    agent_json = json.dumps(agent, ensure_ascii=False)
    if "BEDROCK_REGION" not in agent_json:
        errors.append("AgentCore runtime must receive explicit BEDROCK_REGION")
    if "placeholder-replace-me" in agent_json:
        errors.append("placeholder secret value must not be synthesized")
    runtime_entries = [
        resource for resource in agent["Resources"].values()
        if resource.get("Type") == "AWS::BedrockAgentCore::Runtime"
    ]
    if not runtime_entries:
        errors.append("AgentCore runtime resource is missing")
    return agent_json, runtime_entries, errors


def _image_source_errors(templates: dict[str, dict], agent_json: str,
                         runtime_entries: list[dict]) -> list[str]:
    errors: list[str] = []
    all_json = json.dumps(templates, ensure_ascii=False)
    build_runs = [
        (logical_id, resource)
        for template in templates.values()
        for logical_id, resource in template["Resources"].items()
        if resource.get("Type") == "Custom::EcrImageBuild"
    ]
    if IMAGE_SOURCE == "codebuild":
        if "SourceHash" not in all_json:
            errors.append("container image custom resources must include their source hash")
        if len(build_runs) != 2:
            errors.append(f"expected two explicitly enabled image builds, found {len(build_runs)}")
        if runtime_entries and not any(
            "AgentImageBuildRun" in dependency for dependency in runtime_entries[0].get("DependsOn", [])
        ):
            errors.append("AgentCore runtime must wait for the successful ARM64 image build")
        return errors
    if build_runs:
        errors.append(f"ecr image source must synthesize zero CodeBuild builds, found {len(build_runs)}")
    if "SourceHash" in all_json:
        errors.append("ecr image source must not stage container source assets")
    if "AWS::CodeBuild::Project" in all_json:
        errors.append("ecr image source must not synthesize CodeBuild projects")
    if runtime_entries and any(
        "AgentImageBuildRun" in dependency for dependency in runtime_entries[0].get("DependsOn", [])
    ):
        errors.append("ecr image source must not couple runtime to the CodeBuild trigger")
    if runtime_entries and "nbaws-commentator" not in agent_json:
        errors.append("ecr image source runtime must reference the prebuilt nbaws-commentator repository")
    return errors


def _ecr_retention_errors(templates: dict[str, dict]) -> list[str]:
    return [
        "ECR repositories must be retained on stack removal"
        for template in templates.values()
        for resource in template["Resources"].values()
        if resource.get("Type") == "AWS::ECR::Repository"
        and resource.get("DeletionPolicy") != "Retain"
    ]


def validate(outdir: Path) -> dict:
    templates = _load_templates(outdir)

    backend = templates["NbawsBackend"]
    frontend = templates["NbawsFrontend"]
    agent = templates["NbawsAgent"]
    errors = _validate_backend(backend) + _validate_frontend(frontend)
    agent_json, runtime_entries, agent_errors = _agent_runtime_entries(agent)
    errors.extend(agent_errors)
    all_templates_json = json.dumps(templates, ensure_ascii=False)
    if "AWS::IAM::OIDCProvider" in all_templates_json:
        errors.append("OIDC provider must remain outside the default application CDK app")
    errors.extend(_image_source_errors(templates, agent_json, runtime_entries))
    errors.extend(_ecr_retention_errors(templates))

    report = {
        "templates": {
            name: {
                "resource_count": len(template["Resources"]),
                "outputs": sorted(template.get("Outputs", {})),
            }
            for name, template in templates.items()
        },
        "checks": 13,
        "errors": errors,
    }
    if errors:
        raise AssertionError("\n".join(errors))
    return report


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("outdir", type=Path)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    report = validate(args.outdir)
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(
            json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
