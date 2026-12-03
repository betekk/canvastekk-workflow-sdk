"""The installed survey command and the existing script report the same results."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "survey_workflow_inputs.py"


@pytest.mark.parametrize("flags", [[], ["--json"]], ids=["text", "json"])
def test_survey_command(tmp_path: Path, flags: list[str]) -> None:
    definition = tmp_path / "definition.json"
    definition.write_text(
        json.dumps({"spec": {"input_schema": {"properties": {"count": {"type": "integer"}}}}}),
        encoding="utf-8",
    )
    broken = tmp_path / "unreadable.json"
    broken.write_text("{", encoding="utf-8")

    module = subprocess.run(
        [sys.executable, "-m", "canvastekk_workflow_sdk", "survey", str(tmp_path), *flags],
        check=True,
        capture_output=True,
    )
    script = subprocess.run([sys.executable, str(SCRIPT), str(tmp_path), *flags], check=True, capture_output=True)

    assert module.stdout == script.stdout
    assert module.stderr == script.stderr == b""
    if flags:
        report = json.loads(module.stdout)
        assert (report["files"], report["inputs"], report["warnings"]) == (1, 1, 2)
        assert report["by_code"] == {"description_missing": 1, "input_type_missing": 1}
        assert report["unreadable"] == [f"{broken}: JSONDecodeError"]
    else:
        assert module.stdout.startswith(b"files: 1  inputs: 1  warnings: 2\n")
        assert b"unreadable.json: JSONDecodeError" in module.stdout
