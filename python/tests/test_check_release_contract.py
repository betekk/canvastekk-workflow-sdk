"""#380: the release-labelled publishing contract of the two release workflow files.

A pull request never runs a release, so ``scripts/check_release_contract.py``
reads the workflow text: an unlabelled merge publishes nothing, a labelled
merge publishes the exact tag and SHA under today's asset names, and the
tagger fails closed. Workflow CI runs the script on pull requests that touch
it; these tests pin what it accepts and what it refuses. The repository's own
workflows must pass, and every mutation of a copy must fail naming its point.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "check_release_contract.py"
REPO_WORKFLOWS = Path(__file__).resolve().parents[2] / ".github" / "workflows"
CALLER = "release.yml"
TAGGER = "reusable-release.yml"

PUBLISH_IF = "if: needs.release.outputs.is_release == 'true' && needs.release.outputs.new_tag != ''"
GATE_STEP = "      - name: Release compatibility gate (HTTP contract comparison, #339)"
PUSHED_SHA_GUARD = 'if [ "${GITHUB_EVENT_NAME}" = "push" ] && [ "$TAG_SHA" != "${GITHUB_SHA}" ]; then'
TARBALL_UPLOAD = 'gh release upload "${NEW_TAG}" \\\n            "canvastekk-workflow-sdk-${RELEASE_VERSION}.tgz"'

# (id, file, old, new, text the failure must contain)
MUTATIONS = [
    ("publish-gate-without-is_release", CALLER, PUBLISH_IF, "if: needs.release.outputs.new_tag != ''", "the publish gate"),
    ("publish-gate-without-new_tag", CALLER, PUBLISH_IF, "if: needs.release.outputs.is_release == 'true'", "the publish gate"),
    ("caller-uses-an-external-tagger", CALLER, "uses: ./.github/workflows/reusable-release.yml",
     "uses: betekk/betekk-gha/.github/workflows/reusable-release.yml@v1.34.0", "the only job-level uses"),
    ("caller-adds-a-release-trigger", CALLER, "on:\n  push:\n    branches: [dev]\n",
     "on:\n  push:\n    branches: [dev]\n  release:\n    types: [published]\n", "triggers must be push to dev"),
    ("caller-pushes-from-uat-too", CALLER, "    branches: [dev]", "    branches: [dev, uat]", "the push trigger must list dev only"),
    ("publish-without-needs", CALLER, "    needs: [release]\n    if: needs.release.outputs.is_release",
     "    if: needs.release.outputs.is_release", "missing needs: [release]"),
    ("publish-without-the-pushed-sha-guard", CALLER, PUSHED_SHA_GUARD, 'if [ "${GITHUB_EVENT_NAME}" = "never" ]; then',
     "missing pushed-SHA guard"),
    ("publish-without-the-head-is-tag-guard", CALLER, 'if [ "$HEAD_SHA" != "$TAG_SHA" ]; then', "if false; then",
     "missing HEAD equals tag"),
    ("uploaded-tarball-renamed", CALLER, TARBALL_UPLOAD,
     TARBALL_UPLOAD.replace(".tgz", ".tar.gz"), "the tarball upload must attach"),
    ("tarball-the-gate-verifies-renamed", CALLER,
     '--candidate-tarball "typescript/canvastekk-workflow-sdk-${RELEASE_VERSION}.tgz"', '--candidate-tarball "typescript/sdk.tgz"',
     "the compatibility gate must verify typescript/"),
    ("wheel-the-gate-verifies-renamed", CALLER,
     '--candidate-wheel "python/dist/canvastekk_workflow_sdk-${RELEASE_VERSION}-py3-none-any.whl"', '--candidate-wheel "python/dist/sdk.whl"',
     "the compatibility gate must verify python/dist/"),
    ("wheel-uploaded-without-its-sidecar", CALLER,
     'gh release upload "${NEW_TAG}" dist/*.whl dist/*.whl.sha256 --clobber', 'gh release upload "${NEW_TAG}" dist/*.whl --clobber',
     "the wheel upload must attach"),
    ("report-file-dropped-from-the-tarball-upload", CALLER,
     '"${RUNNER_TEMP}/rv-release-report/release-report.json" \\', '"${RUNNER_TEMP}/rv-release-report/release-report.txt" \\',
     "the tarball upload must attach"),
    ("npm-package-the-lane-installs-renamed", CALLER,
     'npm install "@betekk/canvastekk-workflow-sdk@${RELEASE_VERSION}"', 'npm install "@betekk/workflow-sdk@${RELEASE_VERSION}"',
     "must install @betekk/canvastekk-workflow-sdk@"),
    ("wheel-package-the-lane-installs-renamed", CALLER,
     '"canvastekk-workflow-sdk==${RELEASE_VERSION}" \\', '"canvastekk-sdk==${RELEASE_VERSION}" \\',
     "must install canvastekk-workflow-sdk=="),
    ("upload-step-before-the-gate", CALLER, GATE_STEP,
     '      - name: Early upload\n        run: gh release upload "${NEW_TAG}" x.whl\n\n' + GATE_STEP,
     "publishes before the 'Release compatibility gate' step"),
    ("wheel-attach-step-moved-above-the-gate", CALLER, GATE_STEP,
     '      - name: Checksum and attach wheel to the GitHub Release\n'
     '        run: gh release upload "${NEW_TAG}" dist/*.whl --clobber\n\n' + GATE_STEP,
     "publishes before the 'Release compatibility gate' step"),
    ("registry-publish-moved-above-the-gate", CALLER, GATE_STEP,
     "      - name: Publish early\n        run: npm publish\n\n" + GATE_STEP,
     "publishes before the 'Release compatibility gate' step"),
    ("tagger-intent-without-the-merge-sha", TAGGER,
     'pr.merged_at && pr.base.ref === "dev" && pr.merge_commit_sha === context.sha', 'pr.merged_at && pr.base.ref === "dev"',
     "missing the exact merge SHA check"),
    ("tagger-intent-fails-open", TAGGER, 'const isRelease = !lookupFailed && labels.includes("release");',
     'const isRelease = labels.includes("release");', "missing fail-closed intent"),
    ("tagger-tags-without-intent", TAGGER, "if: steps.release_intent.outputs.is_release == 'true'\n        uses: mathieudutour",
     "if: true\n        uses: mathieudutour", "gated on the release intent"),
    ("tagger-releases-from-prod", TAGGER, "release_branches: dev", "release_branches: prod", "must release from dev only"),
    ("tagger-adds-a-push-trigger", TAGGER, "on:\n  workflow_call:", "on:\n  workflow_call:\n  push:\n    branches: [dev]",
     "callable only"),
    ("tagger-output-wired-to-the-wrong-step", TAGGER,
     "is_release: ${{ steps.release_intent.outputs.is_release }}", "is_release: ${{ steps.tag_version.outputs.is_release }}",
     "must map is_release from steps.release_intent"),
    ("tagger-without-the-dev-only-guard", TAGGER, 'if (context.ref === "refs/heads/dev") {', "if (true) {",
     "missing the dev-only guard"),
]


def _check(workflows: Path) -> subprocess.CompletedProcess[str]:
    """Run the contract script against one workflows directory."""
    return subprocess.run([sys.executable, str(SCRIPT), str(workflows)], capture_output=True, text=True, check=False)


def test_the_repository_workflows_hold_the_contract() -> None:
    """The real release.yml and reusable-release.yml pass with no broken contract point."""
    result = _check(REPO_WORKFLOWS)

    assert result.returncode == 0, result.stdout + result.stderr
    assert "0 broken" in result.stdout


def test_a_missing_workflow_file_is_an_error(tmp_path: Path) -> None:
    """A directory without the tagger is an error, not a pass."""
    workflows = tmp_path / ".github" / "workflows"
    workflows.mkdir(parents=True)
    shutil.copy(REPO_WORKFLOWS / CALLER, workflows / CALLER)

    result = _check(workflows)

    assert result.returncode == 1
    assert f"{TAGGER} not found" in result.stderr


@pytest.mark.parametrize(("name", "old", "new", "expected"), [case[1:] for case in MUTATIONS], ids=[case[0] for case in MUTATIONS])
def test_a_broken_contract_point_fails_naming_it(tmp_path: Path, name: str, old: str, new: str, expected: str) -> None:
    """Each mutation of a copy of the workflows exits 1 and names the broken contract point."""
    workflows = tmp_path / ".github" / "workflows"
    shutil.copytree(REPO_WORKFLOWS, workflows)
    target = workflows / name
    text = target.read_text(encoding="utf-8")
    assert old in text, f"mutation anchor not found in {name}"
    target.write_text(text.replace(old, new, 1), encoding="utf-8")

    result = _check(workflows)

    assert result.returncode == 1, result.stdout + result.stderr
    assert expected in result.stdout, result.stdout + result.stderr
