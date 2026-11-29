---
title: A hand-typed action pin fails every run at job setup
type: anti-pattern
---

# A hand-typed action pin fails every run at job setup

In canvastekk-workflow-sdk #318 (2026-11-29) a new workflow step named
its action `actions/github-script@3a2844b7e9c2…`: a truncated ref typed by
hand, ending in a Unicode ellipsis. GitHub resolves every action a job uses
at "Set up job", before any step or `if:` runs, so every push to `dev`
failed the Release workflow for seven minutes and the failure notifier
opened #319. No release ran in that window. #322 fixed the line.

- **Rule:** never type a commit SHA. Copy the pin by code from a line that
  already works, then verify on the bytes: every `uses:` ref is exactly 40
  hex characters or a `v` tag, and the file holds no character outside the
  expected set. A diff cannot be trusted for this by eye.
- **Why the usual checks pass:** `actionlint` checks the shape of `uses:`,
  not whether the ref exists. A reusable workflow is parsed by no
  pull-request run, so a broken line reaches `dev` unseen.
- **Rule:** after merging a workflow change, read the run it triggers before
  moving on. The job's step list is where a bad pin shows.
- **Date:** 2026-11-29 · **Ticket:** canvastekk-workflow-sdk#319
