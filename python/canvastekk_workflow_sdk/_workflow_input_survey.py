"""Survey workflow inputs against the workflow input contract (#357).

Runs :func:`canvastekk_workflow_sdk.workflow_inputs.workflow_input_warnings` over every
``*.json`` file under a directory (or one file). Each file may be a workflow definition
(warnings come from ``spec.input_schema``) or an exported node manifest (``input_schema``).
The output is the backfill list for a registry: counts per warning code, the inputs to fix,
and which of them a user sees.

Usage::

    python -m canvastekk_workflow_sdk survey <directory-or-file> [--json]

A file that cannot be read is listed under ``unreadable``; it never stops the survey. The
exit code is always 0: this is a survey, not a gate. Never run it against a working tree
that has local edits you do not want to read; point it at an extracted ``git archive``.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any

from canvastekk_workflow_sdk.workflow_inputs import (
    ENGINE_INJECTED_MARK,
    PLATFORM_FILLED_INPUTS,
    workflow_input_warnings,
)


def _input_schemas(document: Any) -> dict[str, Any]:
    """Return ``{label: input_schema}`` for a definition (``spec.input_schema``) or a manifest (``input_schema``)."""
    if not isinstance(document, dict):
        return {}
    spec = document.get("spec")
    if isinstance(spec, dict) and isinstance(spec.get("input_schema"), dict):
        return {"spec.input_schema": spec["input_schema"]}
    if isinstance(document.get("input_schema"), dict):
        return {"input_schema": document["input_schema"]}
    return {}


def _user_facing(input_schema: dict[str, Any], name: str) -> bool:
    """False for platform-filled and engine-injected inputs: a user never sees them."""
    properties = input_schema.get("properties")
    if name in PLATFORM_FILLED_INPUTS:
        return False
    return not (isinstance(properties, dict) and isinstance(properties.get(name), dict) and properties[name].get(ENGINE_INJECTED_MARK))


def survey(paths: list[Path]) -> dict[str, Any]:
    """Survey ``paths`` and return counts, the items to backfill and the files that could not be read.

    Args:
        paths: Files or directories; directories are walked for ``*.json``.

    Returns:
        ``files``, ``inputs``, ``warnings`` totals, ``by_code``, ``unreadable``, and
        ``items`` (one per warning, with ``file``, ``input``, ``code``, ``message`` and
        ``user_facing``).
    """
    files: list[Path] = []
    for path in paths:
        files.extend(sorted(path.rglob("*.json")) if path.is_dir() else [path])
    by_code: Counter[str] = Counter()
    items: list[dict[str, Any]] = []
    unreadable: list[str] = []
    surveyed = inputs = 0
    for file in files:
        try:
            document = json.loads(file.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            unreadable.append(f"{file}: {type(exc).__name__}")
            continue
        schemas = _input_schemas(document)
        if not schemas:
            continue
        surveyed += 1
        for label, input_schema in schemas.items():
            properties = input_schema.get("properties")
            inputs += len(properties) if isinstance(properties, dict) else 0
            for warning in workflow_input_warnings(input_schema, start=label == "spec.input_schema"):
                by_code[warning.code] += 1
                items.append({
                    "file": str(file),
                    "schema": label,
                    "input": warning.input,
                    "code": warning.code,
                    "message": warning.message,
                    "user_facing": _user_facing(input_schema, warning.input),
                })
    return {
        "files": surveyed,
        "inputs": inputs,
        "warnings": len(items),
        "by_code": dict(sorted(by_code.items())),
        "unreadable": unreadable,
        "items": items,
    }


def _report(result: dict[str, Any], *, use_json: bool) -> None:
    if use_json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return
    print(f"files: {result['files']}  inputs: {result['inputs']}  warnings: {result['warnings']}")
    for code, count in result["by_code"].items():
        facing = sum(1 for item in result["items"] if item["code"] == code and item["user_facing"])
        print(f"  {code:<26} {count:>5}   ({facing} on user-facing inputs)")
    for unreadable in result["unreadable"]:
        print(f"  unreadable: {unreadable}")
    for item in result["items"]:
        if item["code"] != "input_type_missing":
            print(f"  - {Path(item['file']).name}: {item['message']}")


def main(argv: list[str] | None = None, *, prog: str | None = None) -> int:
    """Entry point.

    Args:
        argv: CLI arguments; defaults to ``sys.argv[1:]``.
        prog: Name to display in usage and error messages.

    Returns:
        Always 0: a survey reports, it never gates.
    """
    parser = argparse.ArgumentParser(prog=prog, description="Survey workflow inputs against the workflow input contract (#357).")
    parser.add_argument("paths", nargs="+", type=Path, help="a directory of *.json definitions or manifests, or one file")
    parser.add_argument("--json", action="store_true", help="machine-readable output including every warning")
    args = parser.parse_args(argv)
    _report(survey(args.paths), use_json=args.json)
    return 0
