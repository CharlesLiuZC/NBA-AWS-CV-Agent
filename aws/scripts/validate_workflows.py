"""Static privilege-boundary checks for GitHub Actions workflows."""
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[2]
CI_PATH = ROOT / ".github" / "workflows" / "aws-ci.yml"
DEPLOY_PATH = ROOT / ".github" / "workflows" / "aws-deploy.yml"


def _load(path: Path) -> dict:
    # BaseLoader avoids YAML 1.1 treating the `on` key as boolean.
    return yaml.load(path.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)


def main() -> None:
    ci = _load(CI_PATH)
    deploy = _load(DEPLOY_PATH)
    errors: list[str] = []

    ci_text = CI_PATH.read_text(encoding="utf-8")
    deploy_text = DEPLOY_PATH.read_text(encoding="utf-8")
    if "id-token" in ci_text:
        errors.append("CI build workflow must not request an OIDC token")
    if set(deploy["on"]) != {"workflow_dispatch"}:
        errors.append("deploy workflow must be manual-only")

    validate_job = deploy["jobs"]["validate"]
    deploy_job = deploy["jobs"]["deploy"]
    if "id-token" in (validate_job.get("permissions") or {}):
        errors.append("unprivileged validation job must not request id-token")
    if (deploy_job.get("permissions") or {}).get("id-token") != "write":
        errors.append("deploy job must request id-token: write")
    if deploy_job.get("environment") != "aws-production":
        errors.append("deploy job must use the protected aws-production environment")
    if "refs/heads/main" not in deploy_job.get("if", ""):
        errors.append("deploy job must enforce the exact main ref")
    if "aws-actions/configure-aws-credentials@" not in deploy_text:
        errors.append("deploy job is missing OIDC credential configuration")
    for forbidden in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY"):
        if forbidden in ci_text or forbidden in deploy_text:
            errors.append(f"static AWS credential variable is forbidden: {forbidden}")

    if errors:
        raise AssertionError("\n".join(errors))
    print("workflow checks: manual deploy, exact main ref, protected environment, OIDC only in deploy job")


if __name__ == "__main__":
    main()
