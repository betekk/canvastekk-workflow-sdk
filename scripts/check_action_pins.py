#!/usr/bin/env python3
"""Fail when a workflow uses an action that is not pinned to a commit.

Usage: python3 scripts/check_action_pins.py [workflows-dir]

Every ``uses:`` in the workflow files (default ``.github/workflows``) must
name a full 40-character commit SHA. A tag or a shortened SHA can be moved or
mistyped, and GitHub resolves a job's actions before any step runs, so one
bad reference fails the whole job (#318, #319). Local actions (``./path``)
are versioned with the repository and are exempt.

Exit status is 1 when any reference is unpinned or no workflow file is found.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

# A `uses:` key wherever it sits in a line: YAML flow style (`- {uses: x@v1}`)
# puts other keys on the same line, so a line-anchored pattern would miss it.
USES = re.compile(r"\buses:\s*([^},\s]+)")
COMMIT_SHA = re.compile(r"[0-9a-f]{40}")


def workflow_files(workflows: Path) -> list[Path]:
    """Return the workflow files under a directory, in a stable order."""
    return sorted(path for pattern in ("*.yml", "*.yaml") for path in workflows.glob(pattern))


def unpinned_uses(path: Path) -> list[str]:
    """Return a ``line: message`` entry for every action in a file that is not pinned."""
    findings = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if line.lstrip().startswith("#"):
            continue
        for match in USES.finditer(line):
            uses = match.group(1).strip("'\"")
            name, _, reference = uses.partition("@")
            if not uses.startswith(".") and not COMMIT_SHA.fullmatch(reference):
                findings.append(f"{number}: {name} must be pinned to a full 40-character commit SHA, found {uses}")
    return findings


def main(argv: list[str] | None = None) -> int:
    """Check every workflow file, print each unpinned action, and return the exit status."""
    parser = argparse.ArgumentParser(description="Fail when a workflow uses an action not pinned to a commit SHA.")
    parser.add_argument("workflows", nargs="?", type=Path, default=Path(".github/workflows"))
    args = parser.parse_args(argv)
    files = workflow_files(args.workflows)
    if not files:
        print(f"error: no workflow files found under {args.workflows}", file=sys.stderr)
        return 1
    unpinned = [(path, finding) for path in files for finding in unpinned_uses(path)]
    for path, finding in unpinned:
        print(f"{path}:{finding}")
    if unpinned:
        return 1
    print(f"{len(files)} workflow file(s): every action is pinned to a full commit SHA")
    return 0


if __name__ == "__main__":
    sys.exit(main())
