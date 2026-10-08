#!/usr/bin/env python3
"""Deterministic, standard-library dependency boundary checker.

The checker deliberately reasons about imports that can be resolved to a
repository source root.  Imports such as ``cv2`` or legacy imports enabled by
``sys.path`` are retained as observations, but are not guessed into another
layer.  This keeps the gate useful while the repository is being migrated to
explicit packages.

Examples::

    python tools/quality/check_dependencies.py --repo . --check
    python tools/quality/check_dependencies.py --repo . --format json
"""

from __future__ import annotations

import argparse
import ast
import fnmatch
import hashlib
import importlib.util
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Iterator, Mapping, Sequence


SCHEMA_VERSION = "quality.dependencies.v1"
DEFAULT_RULES = Path(__file__).with_name("dependency_rules.json")
_CONFIG_KEYS = {
    "$schema",
    "version",
    "source_roots",
    "ignore_globs",
    "module_aliases",
    "path_groups",
    "group_metadata",
    "rules",
    "cycle_scope",
}
_RULE_KEYS = {"allow", "forbid"}
_METADATA_KEYS = {"label", "role", "description", "public_interfaces"}
_IGNORED_PARTS = {
    ".git",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    ".venv",
    "__pycache__",
    "build",
    "config",
    "configs",
    "dist",
    "generated",
    "node_modules",
    "tests",
    "third_party",
    "vendor",
}


@dataclass(frozen=True)
class ImportObservation:
    source: str
    source_group: str
    imported: str
    line: int
    kind: str
    target_group: str | None
    target: str | None
    resolution: str

    def as_dict(self) -> dict[str, object]:
        return {
            "source": self.source,
            "source_group": self.source_group,
            "imported": self.imported,
            "line": self.line,
            "kind": self.kind,
            "target_group": self.target_group,
            "target": self.target,
            "resolution": self.resolution,
        }


@dataclass(frozen=True)
class ModuleIndex:
    """Maps importable dotted names to repository-relative Python files."""

    modules: Mapping[str, str]
    roots: frozenset[str]

    def resolve_exact(self, name: str) -> str | None:
        return self.modules.get(name)

    def resolve(self, name: str) -> str | None:
        """Resolve a module or package to the most specific known file."""
        candidate = name
        while candidate:
            path = self.modules.get(candidate)
            if path:
                return path
            candidate = candidate.rsplit(".", 1)[0] if "." in candidate else ""
        return None

    def resolve_suffix(self, name: str, source_group: str) -> str | None:
        """Resolve legacy sys.path-style imports only when they are unambiguous."""
        suffix = "." + name
        candidates = sorted(
            path
            for module, path in self.modules.items()
            if path and module.startswith(source_group + ".") and (module == name or module.endswith(suffix))
        )
        return candidates[0] if len(set(candidates)) == 1 else None


def _posix(path: str | Path) -> str:
    return str(path).replace("\\", "/")


def _relative(path: Path, repo: Path) -> str:
    return _posix(path.relative_to(repo))


def _validate_roots(data: Mapping[str, object]) -> tuple[list[str], set[str]]:
    version = data.get("version")
    roots_value = data.get("source_roots")
    if type(version) is not int or version != 1:
        raise ValueError("dependency rules require integer version=1")
    if not isinstance(roots_value, list) or not roots_value:
        raise ValueError("source_roots must be a non-empty list")
    if any(not isinstance(item, str) or not item.strip() for item in roots_value):
        raise ValueError("source_roots must contain non-empty strings")
    roots = [str(item) for item in roots_value]
    if len(roots) != len(set(roots)):
        raise ValueError("source_roots must not contain duplicates")
    invalid_roots = sorted(
        root for root in roots
        if root == "external" or root in {".", ".."} or "/" in root or "\\" in root
    )
    if invalid_roots:
        raise ValueError(f"invalid source root(s): {', '.join(invalid_roots)}")
    return roots, set(roots)


def _validate_rule(source: str, rule: object, known_targets: set[str]) -> None:
    if not isinstance(rule, dict):
        raise ValueError(f"rule for {source!r} must be an object")
    unknown_rule_keys = sorted(set(rule) - _RULE_KEYS)
    if unknown_rule_keys:
        raise ValueError(
            f"rule for {source!r} has unknown field(s): {', '.join(unknown_rule_keys)}"
        )
    for key in sorted(_RULE_KEYS):
        targets = rule.get(key)
        if not isinstance(targets, list) or any(
            not isinstance(item, str) or not item for item in targets
        ):
            raise ValueError(f"rule {source!r}.{key} must be a list of non-empty strings")
        if len(targets) != len(set(targets)):
            raise ValueError(f"rule {source!r}.{key} must not contain duplicates")
        unknown_targets = sorted(set(targets) - known_targets)
        if unknown_targets:
            raise ValueError(
                f"rule {source!r}.{key} references unknown root(s): {', '.join(unknown_targets)}"
            )
    overlap = sorted(set(rule["allow"]) & set(rule["forbid"]))
    if overlap:
        raise ValueError(
            f"rule {source!r} both allows and forbids: {', '.join(overlap)}"
        )


def _validate_rules(data: Mapping[str, object], root_set: set[str]) -> None:
    rules_value = data.get("rules")
    if not isinstance(rules_value, dict):
        raise ValueError("rules must be an object keyed by source root")
    unknown_rule_roots = sorted(set(rules_value) - root_set)
    missing_rule_roots = sorted(root_set - set(rules_value))
    if unknown_rule_roots:
        raise ValueError(f"rules contain unknown source root(s): {', '.join(unknown_rule_roots)}")
    if missing_rule_roots:
        raise ValueError(f"rules are missing source root(s): {', '.join(missing_rule_roots)}")
    for source in sorted(root_set):
        _validate_rule(source, rules_value[source], root_set | {"external"})


def _validate_ignore_globs(data: Mapping[str, object]) -> None:
    ignore_globs = data.get("ignore_globs", [])
    if not isinstance(ignore_globs, list) or any(
        not isinstance(item, str) or not item for item in ignore_globs
    ):
        raise ValueError("ignore_globs must be a list of non-empty strings")


def _validate_aliases(data: Mapping[str, object], root_set: set[str]) -> None:
    aliases = data.get("module_aliases", {})
    if not isinstance(aliases, dict) or any(
        not isinstance(alias, str) or not alias or not isinstance(target, str) or not target
        for alias, target in aliases.items()
    ):
        raise ValueError("module_aliases must map non-empty strings to non-empty strings")
    unknown_alias_roots = sorted({
        target.split(".", 1)[0]
        for target in aliases.values()
        if target.split(".", 1)[0] not in root_set
    })
    if unknown_alias_roots:
        raise ValueError(
            f"module_aliases reference unknown source root(s): {', '.join(unknown_alias_roots)}"
        )


def _validate_path_groups(data: Mapping[str, object], root_set: set[str]) -> None:
    path_groups = data.get("path_groups", [])
    if not isinstance(path_groups, list):
        raise ValueError("path_groups must be a list")
    for index, entry in enumerate(path_groups):
        if not isinstance(entry, dict):
            raise ValueError(f"path_groups[{index}] must be an object")
        unknown_entry_keys = sorted(set(entry) - {"glob", "group", "reason"})
        if unknown_entry_keys:
            raise ValueError(
                f"path_groups[{index}] has unknown field(s): {', '.join(unknown_entry_keys)}"
            )
        pattern = entry.get("glob")
        group = entry.get("group")
        reason = entry.get("reason", "")
        if not isinstance(pattern, str) or not pattern:
            raise ValueError(f"path_groups[{index}].glob must be a non-empty string")
        if not isinstance(group, str) or group not in root_set:
            raise ValueError(f"path_groups[{index}].group references an unknown source root")
        if not isinstance(reason, str):
            raise ValueError(f"path_groups[{index}].reason must be a string")


def _validate_metadata(data: Mapping[str, object], root_set: set[str]) -> None:
    metadata = data.get("group_metadata", {})
    if not isinstance(metadata, dict):
        raise ValueError("group_metadata must be an object keyed by source root")
    unknown_metadata_roots = sorted(set(metadata) - root_set)
    if unknown_metadata_roots:
        raise ValueError(
            f"group_metadata contains unknown source root(s): {', '.join(unknown_metadata_roots)}"
        )
    for group, value in sorted(metadata.items()):
        if not isinstance(value, dict):
            raise ValueError(f"group_metadata[{group!r}] must be an object")
        unknown_metadata_keys = sorted(set(value) - _METADATA_KEYS)
        if unknown_metadata_keys:
            raise ValueError(
                f"group_metadata[{group!r}] has unknown field(s): {', '.join(unknown_metadata_keys)}"
            )
        for key in ("label", "role", "description"):
            if key in value and not isinstance(value[key], str):
                raise ValueError(f"group_metadata[{group!r}].{key} must be a string")
        interfaces = value.get("public_interfaces", [])
        if not isinstance(interfaces, list) or any(
            not isinstance(item, str) or not item for item in interfaces
        ):
            raise ValueError(
                f"group_metadata[{group!r}].public_interfaces must be a list of non-empty strings"
            )


def load_rules(path: Path = DEFAULT_RULES) -> dict[str, object]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("dependency rules must be a JSON object")
    unknown_keys = sorted(set(data) - _CONFIG_KEYS)
    if unknown_keys:
        raise ValueError(f"unknown dependency-rule field(s): {', '.join(unknown_keys)}")
    _, root_set = _validate_roots(data)
    _validate_rules(data, root_set)
    _validate_ignore_globs(data)
    _validate_aliases(data, root_set)
    _validate_path_groups(data, root_set)
    _validate_metadata(data, root_set)
    if data.get("cycle_scope") != "source_roots":
        raise ValueError("cycle_scope must be 'source_roots'; module-level cycles are not evaluated")
    return data


def rules_digest(path: Path) -> str:
    """Return a stable digest of the exact UTF-8 rules bytes."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _is_ignored(rel: str, patterns: Sequence[str]) -> bool:
    rel = _posix(rel).lstrip("./")
    parts = rel.split("/")
    if any(part in _IGNORED_PARTS for part in parts):
        return True
    # ``fnmatch`` treats ``*`` as crossing '/' on Windows.  Matching both the
    # full path and suffixes makes the config portable without a glob package.
    candidates = (rel, f"/{rel}")
    for pattern in patterns:
        pattern = _posix(pattern)
        if any(fnmatch.fnmatchcase(candidate, pattern) for candidate in candidates):
            return True
        trimmed = pattern.removeprefix("**/")
        if trimmed and fnmatch.fnmatchcase(rel, trimmed):
            return True
    return False


def iter_source_files(repo: Path, rules: Mapping[str, object]) -> tuple[list[Path], int]:
    roots = [str(item) for item in rules.get("source_roots", [])]
    patterns = [str(item) for item in rules.get("ignore_globs", [])]
    files: list[Path] = []
    ignored = 0
    for root_name in sorted(set(roots)):
        root = repo / root_name
        if not root.is_dir():
            continue
        for path in sorted(root.rglob("*.py"), key=lambda item: _relative(item, repo)):
            rel = _relative(path, repo)
            if _is_ignored(rel, patterns):
                ignored += 1
                continue
            if path.is_file():
                files.append(path)
    return files, ignored


def _module_name(path: Path, repo: Path) -> str:
    rel = path.relative_to(repo)
    parts = list(rel.parts)
    parts[-1] = Path(parts[-1]).stem
    if parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


def build_module_index(files: Iterable[Path], repo: Path, roots: Iterable[str]) -> ModuleIndex:
    mapping: dict[str, str] = {}
    root_set = frozenset(str(item) for item in roots)
    # A file wins over an inferred namespace package.  Sorting means duplicate
    # candidates are resolved identically on every platform.
    for path in sorted(files, key=lambda item: _relative(item, repo)):
        module = _module_name(path, repo)
        if module:
            mapping.setdefault(module, _relative(path, repo))
        parts = module.split(".") if module else []
        for end in range(1, len(parts)):
            package = ".".join(parts[:end])
            mapping.setdefault(package, "")
    # Package __init__.py files are already mapped to a real path.  For
    # namespace packages, choose the first deterministic child as a useful
    # source link when a package itself is imported.
    for package, value in list(mapping.items()):
        if value:
            continue
        children = sorted(
            path for module, path in mapping.items()
            if module.startswith(package + ".") and path
        )
        if children:
            mapping[package] = children[0]
    return ModuleIndex(mapping, root_set)


def _source_group(rel: str, roots: frozenset[str]) -> str | None:
    first = _posix(rel).split("/", 1)[0]
    return first if first in roots else None


def _configured_group(rel: str, roots: frozenset[str], rules: Mapping[str, object]) -> str | None:
    rel = _posix(rel)
    overrides = rules.get("path_groups", [])
    if isinstance(overrides, list):
        for entry in overrides:
            if not isinstance(entry, Mapping):
                continue
            pattern = entry.get("glob")
            group = entry.get("group")
            if isinstance(pattern, str) and isinstance(group, str) and fnmatch.fnmatchcase(rel, pattern):
                if group not in roots:
                    raise ValueError(f"path group {group!r} is not a configured source root")
                return group
    return _source_group(rel, roots)


def _relative_import(module: str | None, level: int, current_module: str, is_package: bool) -> str:
    package = current_module.split(".")
    if package and not is_package:
        package = package[:-1]
    # level=1 means the current package; level=2 means its parent.
    keep = max(0, len(package) - level + 1)
    base = package[:keep]
    suffix = module.split(".") if module else []
    return ".".join(base + suffix)


def _alias_target(name: str, aliases: Mapping[str, object]) -> tuple[str, str] | None:
    first, *rest = name.split(".")
    target = aliases.get(first)
    if not isinstance(target, str):
        return None
    translated = ".".join([target, *rest])
    return target.split(".", 1)[0], translated


def _resolve_import(
    imported: str,
    source_group: str,
    index: ModuleIndex,
    aliases: Mapping[str, object],
    current_module: str,
    is_package: bool,
) -> tuple[str | None, str | None, str]:
    if not imported:
        return None, None, "unresolved"
    first = imported.split(".", 1)[0]
    if first in index.roots:
        target = index.resolve_exact(imported)
        return first, target, "internal" if target else "missing-internal"
    aliased = _alias_target(imported, aliases)
    if aliased:
        group, translated = aliased
        target = index.resolve_exact(translated)
        return group, target, "internal-alias" if target else "missing-internal"

    package_parts = current_module.split(".")
    if not is_package:
        package_parts = package_parts[:-1]
    package_candidate = ".".join([*package_parts, imported]) if package_parts else imported
    target = index.resolve_exact(package_candidate)
    if target:
        return _source_group(target, index.roots), target, "internal-sibling"
    root_candidate = f"{source_group}.{imported}"
    target = index.resolve_exact(root_candidate)
    if target:
        return source_group, target, "internal-root"
    target = index.resolve_suffix(imported, source_group)
    if target:
        return source_group, target, "internal-legacy"

    if first in getattr(sys, "stdlib_module_names", frozenset()) or first in sys.builtin_module_names:
        return "external", None, "stdlib"
    try:
        installed = importlib.util.find_spec(first) is not None
    except (ImportError, ModuleNotFoundError, ValueError, AttributeError):
        installed = False
    return "external", None, "installed" if installed else "not-installed"


def _iter_imports(path: Path, repo: Path, source_group: str, index: ModuleIndex) -> Iterator[ImportObservation]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    current_module = _module_name(path, repo)
    is_package = path.name == "__init__.py"
    aliases: Mapping[str, object] = index_aliases(index)
    rel = _relative(path, repo)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for item in node.names:
                group, target, resolution = _resolve_import(
                    item.name, source_group, index, aliases, current_module, is_package
                )
                yield ImportObservation(rel, source_group, item.name, node.lineno, "import", group, target, resolution)
        elif isinstance(node, ast.ImportFrom):
            imported = _relative_import(node.module, node.level, current_module, is_package) if node.level else (node.module or "")
            # ``from package import child`` may refer to a child module.  Keep
            # the package edge as the primary observation and add a child edge
            # only when it resolves to a repository file.
            group, target, resolution = _resolve_import(
                imported, source_group, index, aliases, current_module, is_package
            )
            yield ImportObservation(rel, source_group, imported or ".", node.lineno, "from", group, target, resolution)
            for item in node.names:
                if item.name == "*":
                    continue
                child = ".".join(part for part in (imported, item.name) if part and part != ".")
                child_group, child_target, child_resolution = _resolve_import(
                    child, source_group, index, aliases, current_module, is_package
                )
                if child_target and child_target != target:
                    yield ImportObservation(
                        rel, source_group, child, node.lineno, "from-child",
                        child_group, child_target, child_resolution,
                    )


def index_aliases(index: ModuleIndex) -> Mapping[str, object]:
    # The index stores aliases separately in ``_ALIASES`` only when created by
    # ``scan``.  This small hook keeps the public dataclass immutable while
    # allowing the parser to be used by the viewer.
    return getattr(index, "aliases", {})


def _with_aliases(index: ModuleIndex, aliases: Mapping[str, object]) -> ModuleIndex:
    # Dataclasses with frozen fields are still safe to extend for this local
    # runtime object; use object.__setattr__ instead of changing the serialized
    # contract.
    object.__setattr__(index, "aliases", dict(aliases))
    return index


def _rule_for(rules: Mapping[str, object], group: str) -> Mapping[str, object]:
    all_rules = rules.get("rules", {})
    value = all_rules.get(group, {}) if isinstance(all_rules, Mapping) else {}
    return value if isinstance(value, Mapping) else {}


def _matches_group(value: object, group: str) -> bool:
    if not isinstance(value, list):
        return False
    return group in {str(item) for item in value}


def _source_root_cycles(observations: Sequence[ImportObservation], roots: frozenset[str]) -> list[list[str]]:
    """Return cycles in the source-root graph, not file or Python-module cycles."""
    graph: dict[str, set[str]] = {}
    for item in observations:
        if item.target_group in roots and item.target_group != item.source_group:
            graph.setdefault(item.source_group, set()).add(item.target_group)
            graph.setdefault(item.target_group, set())
    # Tarjan SCC, with sorted traversal for deterministic output.
    index = 0
    stack: list[str] = []
    on_stack: set[str] = set()
    indices: dict[str, int] = {}
    low: dict[str, int] = {}
    result: list[list[str]] = []

    def visit(node: str) -> None:
        nonlocal index
        indices[node] = index
        low[node] = index
        index += 1
        stack.append(node)
        on_stack.add(node)
        for child in sorted(graph.get(node, ())):
            if child not in indices:
                visit(child)
                low[node] = min(low[node], low[child])
            elif child in on_stack:
                low[node] = min(low[node], indices[child])
        if low[node] == indices[node]:
            component: list[str] = []
            while True:
                child = stack.pop()
                on_stack.remove(child)
                component.append(child)
                if child == node:
                    break
            if len(component) > 1:
                result.append(sorted(component))

    for node in sorted(graph):
        if node not in indices:
            visit(node)
    return sorted(result)


def _parse_error(path: Path, repo: Path, exc: Exception) -> dict[str, str]:
    if isinstance(exc, SyntaxError):
        location = f"line {exc.lineno or 0}, column {exc.offset or 0}"
        error = f"SyntaxError: {exc.msg} ({location})"
    elif isinstance(exc, UnicodeDecodeError):
        error = f"UnicodeDecodeError: {exc.reason} (byte {exc.start})"
    else:
        error = f"{type(exc).__name__}: {exc}"
    return {"file": _relative(path, repo), "error": error}


def _collect_observations(
    repo: Path,
    rules: Mapping[str, object],
    roots: frozenset[str],
    files: Sequence[Path],
    index: ModuleIndex,
) -> tuple[list[ImportObservation], list[dict[str, str]]]:
    observations: list[ImportObservation] = []
    parse_errors: list[dict[str, str]] = []
    for path in files:
        group = _configured_group(_relative(path, repo), roots, rules)
        if not group:
            continue
        try:
            observations.extend(_iter_imports(path, repo, group, index))
        except Exception as exc:  # defensive: an unreadable source must fail the gate
            parse_errors.append(_parse_error(path, repo, exc))
    observations.sort(key=lambda item: (item.source, item.line, item.imported, item.kind, item.target or ""))
    return observations, parse_errors


def _evaluate_observations(
    observations: Sequence[ImportObservation], rules: Mapping[str, object],
) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    violations: list[dict[str, object]] = []
    unresolved: list[dict[str, object]] = []
    for item in observations:
        if item.resolution in {"not-installed", "missing-internal", "unresolved"}:
            unresolved.append(item.as_dict())
        rule = _rule_for(rules, item.source_group)
        forbidden = rule.get("forbid", [])
        allowed = rule.get("allow", [])
        reason: str | None = None
        if _matches_group(forbidden, item.target_group):
            reason = "forbidden dependency"
        elif isinstance(allowed, list) and item.target_group not in {str(v) for v in allowed}:
            reason = "dependency is outside the source allow-list"
        if reason:
            entry = item.as_dict()
            entry["reason"] = reason
            violations.append(entry)
    violations.sort(key=lambda item: (str(item["source"]), int(item["line"]), str(item["imported"]), str(item["reason"])))
    unresolved.sort(key=lambda item: (str(item["source"]), int(item["line"]), str(item["imported"]), str(item["kind"])))
    return violations, unresolved


def _group_files(
    repo: Path, rules: Mapping[str, object], roots: frozenset[str], files: Sequence[Path],
) -> dict[str, list[str]]:
    grouped: dict[str, list[str]] = {root: [] for root in roots}
    for path in files:
        rel = _relative(path, repo)
        group = _configured_group(rel, roots, rules)
        if group:
            grouped[group].append(rel)
    return grouped


def _dependency_evidence(
    observations: Sequence[ImportObservation], roots: frozenset[str],
) -> tuple[
    dict[tuple[str, str], set[tuple[str, int, str, str]]],
    dict[tuple[str, str], set[tuple[str, int]]],
]:
    dependency_evidence: dict[tuple[str, str], set[tuple[str, int, str, str]]] = {}
    external_evidence: dict[tuple[str, str], set[tuple[str, int]]] = {}
    for item in observations:
        if item.target_group in roots and item.target_group != item.source_group:
            key = (item.source_group, str(item.target_group))
            dependency_evidence.setdefault(key, set()).add(
                (item.source, item.line, item.imported, item.target or "")
            )
        elif item.target_group == "external":
            top_level = item.imported.split(".", 1)[0]
            external_evidence.setdefault((top_level, item.resolution), set()).add((item.source, item.line))
    return dependency_evidence, external_evidence


def _dependency_records(
    evidence_by_edge: Mapping[tuple[str, str], set[tuple[str, int, str, str]]],
) -> list[dict[str, object]]:
    return [
        {
            "source_group": source,
            "target_group": target,
            "count": len(evidence),
            "evidence": [
                {"source": file, "line": line, "imported": imported, "target": target_file or None}
                for file, line, imported, target_file in sorted(evidence)
            ],
        }
        for (source, target), evidence in sorted(evidence_by_edge.items())
    ]


def _external_records(
    evidence_by_import: Mapping[tuple[str, str], set[tuple[str, int]]],
) -> list[dict[str, object]]:
    return [
        {
            "name": name,
            "resolution": resolution,
            "references": [
                {"source": source, "line": line} for source, line in sorted(references)
            ],
        }
        for (name, resolution), references in sorted(evidence_by_import.items())
    ]


def scan(repo: Path, rules_path: Path = DEFAULT_RULES) -> dict[str, object]:
    repo = repo.resolve()
    rules = load_rules(rules_path)
    roots = frozenset(str(item) for item in rules.get("source_roots", []))
    files, ignored_count = iter_source_files(repo, rules)
    index = _with_aliases(build_module_index(files, repo, roots), rules.get("module_aliases", {}))
    observations, parse_errors = _collect_observations(repo, rules, roots, files, index)
    violations, unresolved = _evaluate_observations(observations, rules)
    source_root_cycles = _source_root_cycles(observations, roots)
    group_files = _group_files(repo, rules, roots, files)
    dependency_evidence, external_evidence = _dependency_evidence(observations, roots)
    dependencies = _dependency_records(dependency_evidence)
    external_dependencies = _external_records(external_evidence)
    result: dict[str, object] = {
        "schema_version": SCHEMA_VERSION,
        "repo": _posix(repo),
        "rules": _posix(rules_path.resolve()),
        "rules_sha256": rules_digest(rules_path),
        "source_roots": sorted(roots),
        "files_scanned": len(files),
        "files_ignored": ignored_count,
        "imports_scanned": len(observations),
        "groups": [
            {"name": name, "files": sorted(group_files[name])}
            for name in sorted(group_files)
        ],
        "dependencies": dependencies,
        "external_dependencies": external_dependencies,
        "unresolved_imports": unresolved,
        "violations": violations,
        "cycle_scope": "source_roots",
        "source_root_cycles": source_root_cycles,
        "parse_errors": sorted(parse_errors, key=lambda item: item["file"]),
        "status": "PASS" if not violations and not source_root_cycles and not parse_errors else "FAIL",
    }
    return result


def _json_dump(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _text_report(result: Mapping[str, object]) -> str:
    lines = [
        f"dependency-check: {result.get('status')}",
        f"files={result.get('files_scanned')} ignored={result.get('files_ignored')} imports={result.get('imports_scanned')}",
        f"violations={len(result.get('violations', []))} source_root_cycles={len(result.get('source_root_cycles', []))} parse_errors={len(result.get('parse_errors', []))}",
    ]
    for item in result.get("violations", []):
        lines.append(
            f"VIOLATION {item['source']}:{item['line']} {item['source_group']} -> {item['target_group']} ({item['imported']}): {item['reason']}"
        )
    for cycle in result.get("source_root_cycles", []):
        lines.append(f"SOURCE_ROOT_CYCLE {' -> '.join(str(item) for item in cycle)}")
    for item in result.get("parse_errors", []):
        lines.append(f"PARSE_ERROR {item['file']}: {item['error']}")
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    parser.add_argument("--rules", type=Path, default=DEFAULT_RULES)
    parser.add_argument("--format", choices=("text", "json"), default="text")
    parser.add_argument("--output", type=Path, help="write the report to a file as well as stdout")
    parser.add_argument("--check", action="store_true", help="return non-zero when a gate fails")
    args = parser.parse_args(argv)
    result = scan(args.repo, args.rules)
    rendered = _json_dump(result) if args.format == "json" else _text_report(result)
    print(rendered)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(_json_dump(result) + "\n", encoding="utf-8")
    if args.check and result["status"] != "PASS":
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
