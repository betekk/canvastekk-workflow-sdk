"""Tests pinning the `sdk init` scaffold destination.

The scaffold target is an API contract: DA-2982 moved it from
`.opencode/skills/` (OpenCode-only) to `.agents/skills/` (the Agent Skills
standard location discovered by OpenCode v2 AND pi). These tests fail if the
destination regresses.

Uses subprocess.run per the test_main.py convention: never import
canvastekk_workflow_sdk at module scope.
"""

import os
import subprocess
import sys
from pathlib import Path

import pytest

PYTHON_BIN = Path(sys.executable)
REPO_PYTHON_DIR = Path(__file__).resolve().parents[1]
BUNDLED_SKILLS_DIR = REPO_PYTHON_DIR / "canvastekk_workflow_sdk" / "data" / "skills"


def _cli_env() -> dict[str, str]:
    """Env that forces the CLI subprocess to import THIS repo's SDK code."""
    env = dict(os.environ)
    existing = env.get("PYTHONPATH", "")
    repo_dir = str(REPO_PYTHON_DIR)
    env["PYTHONPATH"] = f"{repo_dir}{os.pathsep}{existing}" if existing else repo_dir
    return env


def test_init_scaffolds_skills_into_agents_skills(tmp_path):
    """`init` scaffolds both bundled skills into .agents/skills/<id>/SKILL.md."""
    result = subprocess.run(
        [PYTHON_BIN, "-m", "canvastekk_workflow_sdk", "init"],
        cwd=tmp_path,
        env=_cli_env(),
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    for skill_id in (
        "canvastekk-workflow-sdk-assistant",
        "canvastekk-node-patterns",
    ):
        scaffolded = tmp_path / ".agents" / "skills" / skill_id / "SKILL.md"
        assert scaffolded.is_file(), f"missing scaffold: {scaffolded}"


def test_init_does_not_create_legacy_opencode_skills(tmp_path):
    """The legacy .opencode/skills destination must not be recreated."""
    result = subprocess.run(
        [PYTHON_BIN, "-m", "canvastekk_workflow_sdk", "init"],
        cwd=tmp_path,
        env=_cli_env(),
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    assert not (tmp_path / ".opencode" / "skills").exists(), "init recreated the legacy .opencode/skills destination"


def _bundled_skills() -> list[str]:
    """Skill names the CLI sees: every directory of the repo's packaged `data/skills`."""
    return sorted(p.name for p in BUNDLED_SKILLS_DIR.iterdir() if (p / "SKILL.md").is_file())


def _run_init(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    """Run `init` with *args* in *cwd*, importing THIS repo's SDK code."""
    return subprocess.run(
        [PYTHON_BIN, "-m", "canvastekk_workflow_sdk", "init", *args],
        cwd=cwd,
        env=_cli_env(),
        capture_output=True,
        text=True,
        timeout=60,
    )


def _installed_skills(cwd: Path) -> list[str]:
    """Names under *cwd*/.agents/skills; empty when nothing was scaffolded."""
    skills_dir = cwd / ".agents" / "skills"
    return sorted(p.name for p in skills_dir.iterdir()) if skills_dir.is_dir() else []


@pytest.mark.parametrize(
    "only_value",
    ["canvastekk-workflow-sdk-assistant", "canvastekk-workflow-sdk-assistant,canvastekk-node-patterns"],
    ids=["single-name", "comma-list"],
)
def test_init_only_copies_just_the_named_skills(tmp_path, only_value):
    """`init --only canvastekk-workflow-sdk-assistant` copies that skill and nothing else (#373)."""
    requested = only_value.split(",")
    result = _run_init(tmp_path, "--only", only_value)
    assert result.returncode == 0, result.stderr
    assert _installed_skills(tmp_path) == sorted(requested)
    for skill_id in requested:
        installed = tmp_path / ".agents" / "skills" / skill_id / "SKILL.md"
        assert installed.read_bytes() == (BUNDLED_SKILLS_DIR / skill_id / "SKILL.md").read_bytes()


@pytest.mark.parametrize(
    "only_value",
    ["no-such-skill", "canvastekk-workflow-sdk-assistant,no-such-skill"],
    ids=["unknown-alone", "known-plus-unknown"],
)
def test_init_only_unknown_skill_fails_with_the_bundled_list(tmp_path, only_value):
    """An unknown `--only` name fails naming it, lists the bundled skills and writes nothing (#373)."""
    result = _run_init(tmp_path, "--only", only_value)
    # Exit code and message first: an unrelated crash (traceback, exit 1) must not pass the
    # "nothing written" assertion vacuously.
    assert result.returncode == 2, result.stderr
    assert "'no-such-skill'" in result.stderr
    assert f"Bundled skills: {', '.join(_bundled_skills())}" in result.stderr
    assert not (tmp_path / ".agents").exists(), "init wrote files before rejecting an unknown skill"
