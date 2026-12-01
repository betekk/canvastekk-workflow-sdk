---
title: Release notes are built from squash subjects only, so the PR body never reaches them
type: anti-pattern
---

# Release notes are built from squash subjects only, so the PR body never reaches them

`cliff.toml` renders `commit.message` (the subject line) and nothing else, and
`reusable-release.yml` publishes that file as the GitHub Release body
(`bodyFile: cliff-changelog.md`). A squash merge makes the subject the PR title
(`squash_merge_commit_title: COMMIT_OR_PR_TITLE`). So a ticket AC that asks the
release notes to "name X" can be met only through the PR title; a PR body that
names X is invisible in the notes. Seen 2026-12-01 (#330): the title grew past
the usual 72 characters to carry the consumer list.

Rule: when a release-note requirement exists, check what the notes are rendered
from before writing the PR body, and put the required words in the subject.
