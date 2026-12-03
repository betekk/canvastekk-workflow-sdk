"""Tests for scripts/survey_workflow_inputs.py (#357): the registry backfill survey."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

PY = Path(__file__).resolve().parents[1]
SCRIPT = "scripts/survey_workflow_inputs.py"


def _run(*args: str) -> subprocess.CompletedProcess[str]:
    """Run the script with this repo's SDK first on the path, as the other script tests do."""
    existing = os.environ.get("PYTHONPATH", "")
    return subprocess.run(
        [sys.executable, SCRIPT, *args], cwd=PY, capture_output=True, text=True,
        env={**os.environ, "PYTHONPATH": f"{PY}{os.pathsep}{existing}" if existing else str(PY)},
    )


def _definition(file: Path, properties: dict, slug: str = "demo") -> Path:
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(json.dumps({"slug": slug, "spec": {"input_schema": {"type": "object", "properties": properties}}}), encoding="utf-8")
    return file


def test_counts_by_code_and_splits_user_facing(tmp_path: Path) -> None:
    _definition(tmp_path / "a.json", {
        "ratio": {"type": "number", "default": 0.5},                                   # missing type + description
        "project_id": {"type": "integer", "default": None},                            # platform-filled: description + default only
        "workflow_definition": {"type": "object", "x-engine-injected": True, "description": "Injected."},
        "point_cloud": {"type": "string", "format": "file", "description": "A node file."},
    })
    _definition(tmp_path / "nested" / "b.json", {"count": {"type": "integer", "minimum": 1, "default": 0, "description": "Count."}})
    (tmp_path / "broken.json").write_text("{not json", encoding="utf-8")
    (tmp_path / "irrelevant.json").write_text("[]", encoding="utf-8")

    result = _run(str(tmp_path), "--json")
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert (report["files"], report["inputs"], report["warnings"]) == (2, 5, 6)
    assert report["by_code"] == {"default_invalid": 1, "default_wrong_type": 1, "description_missing": 2, "input_type_missing": 2}
    assert len(report["unreadable"]) == 1
    by_input = {(item["input"], item["code"]): item for item in report["items"]}
    assert by_input[("ratio", "input_type_missing")]["user_facing"] is True
    assert by_input[("project_id", "description_missing")]["user_facing"] is False
    assert by_input[("project_id", "default_wrong_type")]["user_facing"] is False
    assert by_input[("count", "default_invalid")]["schema"] == "spec.input_schema"
    files = [item["file"] for item in report["items"]]  # files are walked in sorted order, so items are grouped
    assert files == sorted(files) and files[-1].endswith("nested/b.json") and files[0].endswith("/a.json")


def test_reads_exported_manifests_too(tmp_path: Path) -> None:
    (tmp_path / "manifest.json").write_text(json.dumps({"slug": "demo", "input_schema": {"type": "object", "properties": {"x": {"type": "number", "description": "X."}}}}), encoding="utf-8")
    report = json.loads(_run(str(tmp_path / "manifest.json"), "--json").stdout)
    assert report["warnings"] == 1 and report["items"][0]["schema"] == "input_schema"


def test_only_workflow_definition_schemas_get_start_requirement_warnings(tmp_path: Path) -> None:
    schema = {"type": "object", "properties": {}, "anyOf": [{"required": ["missing"]}]}
    (tmp_path / "definition.json").write_text(json.dumps({"spec": {"input_schema": schema}}), encoding="utf-8")
    (tmp_path / "manifest.json").write_text(json.dumps({"input_schema": schema}), encoding="utf-8")
    result = _run(str(tmp_path), "--json")
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report["files"] == 2
    assert report["by_code"] == {"requirement_unknown_input": 1}
    assert report["items"][0]["schema"] == "spec.input_schema"


def test_text_report_and_always_zero_exit(tmp_path: Path) -> None:
    _definition(tmp_path / "a.json", {"ratio": {"type": "number", "default": 0.5, "description": "Ratio."}})
    result = _run(str(tmp_path))
    assert result.returncode == 0
    assert "files: 1  inputs: 1  warnings: 1" in result.stdout
    assert "input_type_missing" in result.stdout and "(1 on user-facing inputs)" in result.stdout
