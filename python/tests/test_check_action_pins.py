"""#325: every action a workflow uses must be pinned to a full commit SHA.

A truncated pin reached ``dev`` in #318 and failed every Release run at job
setup. The pull-request check runs ``scripts/check_action_pins.py``; these
tests pin what it accepts and what it refuses.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "check_action_pins.py"

# The actions/checkout pin that every CI workflow on dev already uses.
CHECKOUT = "actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1"
# Line 197 of reusable-release.yml: as #318 merged it, and as #322 fixed it.
TRUNCATED = "uses: actions/github-script@3a2844b7e9c2… # v9.0.0"
FIXED = "uses: actions/github-script@3a2844b7e9c422d3c10d287c895573f7108da1b3 # v9.0.0"
HEADER = "jobs:\n  build:\n    steps:\n"


def _check(tmp_path: Path, *steps: str) -> subprocess.CompletedProcess[str]:
    """Run the script on one workflow whose steps are the given lines."""
    workflows = tmp_path / ".github" / "workflows"
    workflows.mkdir(parents=True)
    body = "".join(f"      {step}\n" if step.startswith("#") else f"      - {step}\n" for step in steps)
    (workflows / "ci.yml").write_text(HEADER + body, encoding="utf-8")
    return subprocess.run([sys.executable, str(SCRIPT), str(workflows)], capture_output=True, text=True)


def test_full_sha_local_action_and_comment_pass(tmp_path: Path) -> None:
    """A full commit SHA, a local action and a whole-line comment are accepted."""
    result = _check(tmp_path, f"uses: {CHECKOUT}", "uses: ./.github/actions/build", "# uses: actions/checkout@v7")

    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.parametrize("uses", ["actions/checkout@v7", "actions/checkout@3d3c42e5aac5", "docker://alpine:3.20"])
def test_unpinned_reference_fails_naming_file_and_line(tmp_path: Path, uses: str) -> None:
    """A tag, a shortened SHA or an image tag fails, and the message names the file and line."""
    result = _check(tmp_path, f"uses: {uses}")

    assert result.returncode == 1
    assert "ci.yml:4: " in result.stdout
    assert uses in result.stdout


@pytest.mark.parametrize(("line", "expected"), [(TRUNCATED, 1), (FIXED, 0)], ids=["truncated", "fixed"])
def test_the_line_318_merged_and_the_line_322_fixed(tmp_path: Path, line: str, expected: int) -> None:
    """The pin that broke every Release run is refused; the corrected pin passes."""
    result = _check(tmp_path, line)

    assert result.returncode == expected, result.stdout + result.stderr
    assert ("github-script" in result.stdout) == (expected == 1)


def test_flow_style_step_is_scanned(tmp_path: Path) -> None:
    """A step in flow style is checked too: a full SHA passes and a tag fails."""
    result = _check(tmp_path, f"{{uses: {CHECKOUT}, with: {{fetch-depth: 0}}}}", "{uses: actions/setup-node@v4}")

    assert result.returncode == 1
    assert "ci.yml:4:" not in result.stdout
    assert "ci.yml:5: actions/setup-node" in result.stdout


def test_no_workflow_files_fails(tmp_path: Path) -> None:
    """A directory with no workflow file is an error, not a pass."""
    workflows = tmp_path / ".github" / "workflows"
    workflows.mkdir(parents=True)

    result = subprocess.run([sys.executable, str(SCRIPT), str(workflows)], capture_output=True, text=True)

    assert result.returncode == 1
    assert "no workflow files" in result.stderr
