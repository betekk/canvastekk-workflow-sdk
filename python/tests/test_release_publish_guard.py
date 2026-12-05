"""#380: the release lane publishes the exact commit that carried the release label.

The publish job of ``release.yml`` checks out the minted tag and, in its step
"Assert HEAD is the tagged commit", refuses a push whose tag sits on any commit
other than the pushed one. A pull request never runs a release, so these tests
run that step's real script in a scratch repository.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

RELEASE_WORKFLOW = Path(__file__).resolve().parents[2] / ".github" / "workflows" / "release.yml"
STEP_NAME = "Assert HEAD is the tagged commit"
TAG = "v9.9.9"


def _guard_step_script() -> str:
    """The ``run`` block of the publish job's guard step, as the workflow holds it."""
    lines = RELEASE_WORKFLOW.read_text(encoding="utf-8").splitlines()
    step_at = next(index for index, line in enumerate(lines) if line.lstrip().startswith(f"- name: {STEP_NAME}"))
    run_at = next(index for index in range(step_at, len(lines)) if lines[index].strip() == "run: |")
    indent = len(lines[run_at + 1]) - len(lines[run_at + 1].lstrip())
    script: list[str] = []
    for line in lines[run_at + 1 :]:
        if line.strip() and len(line) - len(line.lstrip()) < indent:
            break  # a less-indented line is the next step key: the block has ended
        script.append(line[indent:] if line.strip() else "")
    return "\n".join(script)


def _git(cwd: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(cwd), "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false", *args],
        check=True,
        capture_output=True,
        text=True,
    )
    return result.stdout.strip()


@pytest.fixture
def tagged_checkout(tmp_path: Path) -> tuple[Path, str, str]:
    """A clone checked out at the tag (on the release-labelled merge) and the SHA of a later commit."""
    origin = tmp_path / "origin"
    origin.mkdir()
    _git(origin, "init", "-q")
    _git(origin, "commit", "-q", "--allow-empty", "-m", "release-labelled merge")
    labelled = _git(origin, "rev-parse", "HEAD")
    _git(origin, "commit", "-q", "--allow-empty", "-m", "later commit")
    later = _git(origin, "rev-parse", "HEAD")
    _git(origin, "tag", TAG, labelled)
    work = tmp_path / "work"
    _git(tmp_path, "clone", "-q", str(origin), str(work))
    _git(work, "checkout", "-q", TAG)
    return work, labelled, later


def _run_guard(work: Path, event: str, pushed_sha: str) -> subprocess.CompletedProcess[str]:
    """Run the guard step the way a job does: ``bash -e`` with the job's variables."""
    env = {**os.environ, "NEW_TAG": TAG, "RELEASE_VERSION": "9.9.9", "GITHUB_EVENT_NAME": event, "GITHUB_SHA": pushed_sha}
    return subprocess.run(["bash", "-e", "-c", _guard_step_script()], cwd=work, env=env, capture_output=True, text=True, check=False)


def test_a_push_whose_tag_sits_on_the_pushed_commit_passes(tagged_checkout: tuple[Path, str, str]) -> None:
    work, labelled, _ = tagged_checkout

    result = _run_guard(work, "push", labelled)

    assert result.returncode == 0, result.stdout + result.stderr
    assert "Building v9.9.9 (bare 9.9.9)" in result.stdout


def test_a_push_whose_tag_sits_on_another_commit_fails(tagged_checkout: tuple[Path, str, str]) -> None:
    work, labelled, later = tagged_checkout

    result = _run_guard(work, "push", later)

    assert result.returncode == 1, result.stdout + result.stderr
    assert f"{TAG} points at {labelled}, not the pushed commit {later}" in result.stdout


def test_a_dispatch_rerun_from_a_later_head_still_publishes_the_tag(tagged_checkout: tuple[Path, str, str]) -> None:
    work, _, later = tagged_checkout

    result = _run_guard(work, "workflow_dispatch", later)

    assert result.returncode == 0, result.stdout + result.stderr
