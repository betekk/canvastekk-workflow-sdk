---
title: An empty release-intent PR starts no checks, and a negated watch resets its exit code
type: anti-pattern
---

# An empty release-intent PR starts no checks, and a negated watch resets its exit code

A release-intent PR is one empty commit on `dev` with the `release` and
`minor` labels (the #302 pattern). It changes no files, so the path-filtered
`pull_request` workflows create no check runs and `gh pr checks --watch`
prints "no checks reported". On 2026-11-29 (#307) the pipeline watcher waited
five minutes for checks, then took the failure branch of
`if ! gh pr checks --watch; then rc=$?`. After `!`, `$?` is always 0, so the
timeout test never fired, and a second slip (an already-extracted array fed
back through `jq`) left an empty red count. The run ended
"not-red-unclassified" and did not merge. That was the safe outcome, but the
release stalled until someone read the log.

- **Rule:** a PR whose tree is byte-identical to a CI-green merge has nothing
  left for CI to prove. Prove the identity (`git diff --quiet <green sha>
  <head>`), then merge and say so. Treat "no checks reported" as that case,
  never as an unknown verdict.
- **Rule:** in watchers, capture status without negation, as
  `pipe-swallows-gate-exit-code` already advises: `cmd; rc=$?; if [ $rc -ne
  0 ]`. `if ! cmd; then rc=$?` silently reports success.
- **Date:** 2026-11-29 · **Ticket:** canvastekk-workflow-sdk#307
