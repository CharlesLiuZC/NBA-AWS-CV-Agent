# Behaviour specification contract

The executable source format is `quality-spec/v1`. A specification may be a
JSON file or one `quality-spec` JSON fence in Markdown. Text outside the fence
is documentation and is never interpreted as a step.

Each case binds one explicit, repository-relative pytest node. Step text and
binding IDs come from the closed registry in `tools/quality/specifications.py`.
Unknown fields, contracts, bindings, altered step text, missing test files and
unbound Gherkin steps fail validation. The compiler emits ordinary `.feature`
files, validates them with `gherkin-official`, and generates pytest-bdd step
bindings under `quality/qa`.

This is a deliberately finite contract slice. It covers future isolation,
unknown preservation, claim withdrawal and pointer compare-and-swap behavior.
It does not convert arbitrary requirements prose into executable tests, and it
does not claim coverage of generated golden-run artifacts that are absent from
the checkout.

Commands:

```powershell
D:\NBA-AWS\.quality-venv\Scripts\python.exe -m tools.quality.specifications validate --root .
D:\NBA-AWS\.quality-venv\Scripts\python.exe -m tools.quality.specifications compile --root .
D:\NBA-AWS\.quality-venv\Scripts\python.exe -m tools.quality.specifications run --root .
```
