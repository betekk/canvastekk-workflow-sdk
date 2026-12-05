# Snapshot-Diff the CLI Against a Base Extract to Prove "Default Behaviour Unchanged"

**Category**: patterns · **Confidence**: High · **Scope**: project (any CLI change whose criterion is "behaves as today")
**Date**: 2026-12-05 · **Ticket**: betekk/canvastekk-workflow-sdk#373

A criterion such as "init without the option behaves as today" cannot be
proven by unit tests written after the change: they only show that the new
tree passes today's assertions. For #373 the evidence was a byte-level
snapshot of the command run against two trees.

## Procedure

1. Base tree without a second worktree or branch:
   `git archive origin/dev python/canvastekk_workflow_sdk | tar -x -C <tmp>`.
2. One script runs the command over a scenario list (bare, each existing
   flag, existing files skipped and overwritten, rerun, unknown flag), each in
   a fresh directory, with `PYTHONPATH` pointing at either tree. Per scenario
   it records the command, exit code, stdout, stderr and a manifest of every
   created file (sha256 and mode).
3. Run it on the untouched tree first and `diff -r` against the archive
   extract; the two must be identical, so a later "no difference" is known to
   mean something.
4. After the change, `diff -r` must show differences only in the scenarios
   the change is meant to alter (#373: `--help` and the two `--only` cases;
   11 no-option scenarios identical across 5 artefacts each).

Related: `LEARNINGS/anti-patterns/lenient-flag-parser-hides-missing-option-value.md`.
