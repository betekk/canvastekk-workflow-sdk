#!/usr/bin/env python3
"""Fail when the release workflows drift from the release-labelled publishing contract.

Usage: python3 scripts/check_release_contract.py [workflows-dir]

A pull request never runs a release, so the only automated evidence for the
contract below is the workflow text itself (betekk/canvastekk-workflow-sdk#380):

- ``release.yml`` triggers on pushes to ``dev`` and on dispatch only.
- The ``release`` job calls the same-repository tagger; no other job tags.
- The ``publish`` job needs ``release`` and runs only when the tagger reports a
  release and a new tag, so an unlabelled merge publishes nothing.
- ``publish`` builds from the minted tag, checks that HEAD, the tag and the
  pushed commit agree, and keeps today's asset names.
- The release compatibility gate runs before any upload or registry publish.
- ``reusable-release.yml`` is callable only, wires ``new_tag``, ``new_version``
  and ``is_release``, and derives release intent from the merged ``dev`` pull
  request at its exact merge SHA, failing closed.

Exit status is 1 when any contract point is broken or a file is missing.
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

CALLER = "release.yml"
TAGGER = "reusable-release.yml"
TAGGER_USES = f"./.github/workflows/{TAGGER}"

PUBLISH_IF = "if: needs.release.outputs.is_release == 'true' && needs.release.outputs.new_tag != ''"
TAG_STEP_IF = "if: steps.release_intent.outputs.is_release == 'true'"

WHEEL_NAME = "canvastekk_workflow_sdk-${RELEASE_VERSION}-py3-none-any.whl"
TARBALL_NAME = "canvastekk-workflow-sdk-${RELEASE_VERSION}.tgz"
REPORT_NAMES = ("release-report.md", "release-report.json")
# How consumers name the two packages (the release lane's own post-publish installs).
PACKAGE_NAMES = (
    "canvastekk-workflow-sdk==${RELEASE_VERSION}",
    "@betekk/canvastekk-workflow-sdk@${RELEASE_VERSION}",
)
PUBLISH_VERBS = ("gh release upload", "twine upload", "npm publish")
GATE_STEP = "Release compatibility gate"


@dataclass
class Report:
    """One file's contract points: how many were checked and which broke."""

    path: Path
    checked: int = 0
    problems: list[str] = field(default_factory=list)

    def expect(self, ok: bool, message: str) -> None:
        """Count one contract point and record it when broken."""
        self.checked += 1
        if not ok:
            self.problems.append(message)


def _squash(text: str) -> str:
    """Collapse whitespace and unify quotes, so layout and quoting choices do not matter."""
    return re.sub(r"\s+", " ", text.replace('"', "'"))


def _jobs_lines(lines: list[str]) -> list[tuple[int, str]]:
    """Numbered lines of the top-level ``jobs:`` mapping, comments dropped."""
    out: list[tuple[int, str]] = []
    inside = False
    for number, line in enumerate(lines, start=1):
        if re.match(r"^jobs:\s*$", line):
            inside = True
            continue
        if inside and re.match(r"^[A-Za-z]", line):  # the next top-level key ends the mapping
            break
        if inside and line.strip() and not line.lstrip().startswith("#"):
            out.append((number, line))
    return out


def _job_block(jobs: list[tuple[int, str]], job_id: str) -> list[tuple[int, str]]:
    """Lines of one job, from its key to the next job key."""
    block: list[tuple[int, str]] = []
    inside = False
    for number, line in jobs:
        if re.match(rf"^  {re.escape(job_id)}:\s*$", line):
            inside = True
            continue
        if inside and re.match(r"^  \S", line):
            break
        if inside:
            block.append((number, line))
    return block


def _continued(lines: list[tuple[int, str]], start: int) -> tuple[int, str]:
    """Join one shell command that continues with backslashes, starting at ``lines[start]``."""
    number, text = lines[start]
    index = start
    while text.rstrip().endswith("\\") and index + 1 < len(lines):
        index += 1
        text += " " + lines[index][1]
    return number, _squash(text)


def _triggers(lines: list[str]) -> list[str]:
    """Keys of the top-level ``on:`` mapping, with the keys of its ``push`` entry after a dot."""
    keys: list[str] = []
    section = ""
    for line in lines:
        if re.match(r"^on:\s*$", line):
            section = "on"
            continue
        if section and re.match(r"^[A-Za-z]", line):
            break
        if not section or not line.strip() or line.lstrip().startswith("#"):
            continue
        key = re.match(r"^  ([A-Za-z_]+):", line)
        if key:
            keys.append(key.group(1))
            section = "push" if key.group(1) == "push" else "on"
            continue
        sub = re.match(r"^    ([A-Za-z_]+):", line)
        if section == "push" and sub:
            keys.append(f"push.{sub.group(1)}")
    return keys


def check_caller(text: str, report: Report) -> None:
    """Contract points of the caller workflow."""
    lines = text.splitlines()
    jobs = _jobs_lines(lines)
    report.expect(
        _triggers(lines) == ["push", "push.branches", "workflow_dispatch"],
        f"triggers must be push to dev and workflow_dispatch only, found {_triggers(lines)}",
    )
    report.expect("push: branches: [dev]" in _squash(text), "the push trigger must list dev only")

    uses = [(number, line) for number, line in jobs if re.match(r"^    uses:", line)]
    report.expect(
        len(uses) == 1 and uses[0][1].split("uses:", 1)[1].strip() == TAGGER_USES,
        f"the only job-level uses must be {TAGGER_USES}, found {[line.strip() for _, line in uses]}",
    )
    report.expect("github-tag-action" not in text, "the caller must not tag; the tagger does")

    release = _job_block(jobs, "release")
    report.expect(bool(release), "release job not found")
    publish = _job_block(jobs, "publish")
    if not publish:
        report.expect(False, "publish job not found")
        return
    body = _squash(" ".join(line for _, line in publish))

    for label, fragment in (
        ("needs: [release]", "needs: [release]"),
        ("the publish gate", PUBLISH_IF),
        ("NEW_TAG from new_tag", "NEW_TAG: ${{ needs.release.outputs.new_tag }}"),
        ("RELEASE_VERSION from new_version", "RELEASE_VERSION: ${{ needs.release.outputs.new_version }}"),
        ("checkout of the minted tag", "ref: ${{ needs.release.outputs.new_tag }}"),
        ("HEAD SHA", 'HEAD_SHA="$(git rev-parse HEAD)"'),
        ("tag SHA", 'TAG_SHA="$(git rev-parse "${NEW_TAG}^{commit}")"'),
        ("HEAD equals tag", '"$HEAD_SHA" != "$TAG_SHA"'),
        ("pushed-SHA guard", '"${GITHUB_EVENT_NAME}" = "push"'),
        ("tag equals pushed commit", '"$TAG_SHA" != "${GITHUB_SHA}"'),
    ):
        report.expect(_squash(fragment) in body, f"publish job: missing {label} ({fragment})")

    # Asset and package names are consumer-facing: consumers pin release asset URLs and
    # registry coordinates, so each name is pinned where it is produced or uploaded.
    uploads = [_continued(publish, index) for index, (_, line) in enumerate(publish) if "gh release upload" in line]
    report.expect(
        any("dist/*.whl dist/*.whl.sha256" in command for _, command in uploads),
        "publish job: the wheel upload must attach dist/*.whl and dist/*.whl.sha256",
    )
    report.expect(
        any(all(name in command for name in (TARBALL_NAME, *REPORT_NAMES)) for _, command in uploads),
        f"publish job: the tarball upload must attach {TARBALL_NAME} and both report files",
    )
    report.expect(
        _squash(f'--candidate-wheel "python/dist/{WHEEL_NAME}"') in body,
        f"publish job: the compatibility gate must verify python/dist/{WHEEL_NAME}",
    )
    report.expect(
        _squash(f'--candidate-tarball "typescript/{TARBALL_NAME}"') in body,
        f"publish job: the compatibility gate must verify typescript/{TARBALL_NAME}",
    )
    pip_installs = [_continued(publish, index) for index, (_, line) in enumerate(publish) if 'bin/pip" install' in line]
    npm_installs = [_continued(publish, index) for index, (_, line) in enumerate(publish) if "npm install " in line]
    report.expect(
        any(PACKAGE_NAMES[0] in command for _, command in pip_installs),
        f"publish job: the post-publish check must install {PACKAGE_NAMES[0]}",
    )
    report.expect(
        any(PACKAGE_NAMES[1] in command for _, command in npm_installs),
        f"publish job: the post-publish check must install {PACKAGE_NAMES[1]}",
    )

    step_lines = [(number, line) for number, line in publish if re.match(r"^\s+- (name|uses):", line)]
    gate_at = [number for number, line in step_lines if GATE_STEP in line]
    report.expect(len(gate_at) == 1, f"publish job: expected one '{GATE_STEP}' step, found {len(gate_at)}")
    if len(gate_at) == 1:
        early = [
            f"{number}: {line.strip()}"
            for number, line in publish
            if number < gate_at[0] and any(verb in line for verb in PUBLISH_VERBS)
        ]
        report.expect(not early, f"publish job: publishes before the '{GATE_STEP}' step: {early}")


def check_tagger(text: str, report: Report) -> None:
    """Contract points of the same-repository tagger."""
    lines = text.splitlines()
    flat = _squash(text)

    report.expect(
        _triggers(lines) == ["workflow_call"],
        f"the tagger must be callable only (workflow_call), found {_triggers(lines)}",
    )

    for output, step in (("new_tag", "tag_version"), ("new_version", "tag_version"), ("is_release", "release_intent")):
        report.expect(
            f"{output}: description:" in flat and f"value: ${{{{ jobs.release.outputs.{output} }}}}" in flat,
            f"workflow output {output} must map to jobs.release.outputs.{output}",
        )
        report.expect(
            f"{output}: ${{{{ steps.{step}.outputs.{output} }}}}" in flat,
            f"the release job must map {output} from steps.{step}.outputs.{output}",
        )

    for label, fragment in (
        ("the PR lookup", "github.rest.repos.listPullRequestsAssociatedWithCommit("),
        ("the dev-only guard", 'context.ref === "refs/heads/dev"'),
        ("the PR base check", 'pr.base.ref === "dev"'),
        ("the exact merge SHA check", "pr.merge_commit_sha === context.sha"),
        ("the release label read", 'labels.includes("release")'),
        ("fail-closed intent", 'isRelease = !lookupFailed && labels.includes("release")'),
    ):
        report.expect(_squash(fragment) in flat, f"release intent: missing {label} ({fragment})")

    intent_at = text.find(TAG_STEP_IF)
    tag_action_at = text.find("uses: mathieudutour/github-tag-action@")
    report.expect(
        0 <= intent_at < tag_action_at,
        "the tag step must be gated on the release intent and come after it",
    )
    report.expect("release_branches: dev" in text, "the tag step must release from dev only")


def main(argv: list[str] | None = None) -> int:
    """Check both release workflow files, print every broken contract point, and return the exit status."""
    parser = argparse.ArgumentParser(
        description="Fail when the release workflows drift from the release-labelled publishing contract."
    )
    parser.add_argument("workflows", nargs="?", type=Path, default=Path(".github/workflows"))
    args = parser.parse_args(argv)
    reports: list[Report] = []
    for name, check in ((CALLER, check_caller), (TAGGER, check_tagger)):
        path = args.workflows / name
        if not path.is_file():
            print(f"error: {path} not found", file=sys.stderr)
            return 1
        report = Report(path)
        check(path.read_text(encoding="utf-8"), report)
        reports.append(report)
    broken = 0
    for report in reports:
        for problem in report.problems:
            print(f"{report.path}: {problem}")
        broken += len(report.problems)
    if broken:
        print(f"{sum(r.checked for r in reports)} contract points checked, {broken} broken")
        return 1
    print(f"{CALLER} and {TAGGER}: {sum(r.checked for r in reports)} contract points checked, 0 broken")
    return 0


if __name__ == "__main__":
    sys.exit(main())
