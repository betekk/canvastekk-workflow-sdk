---
title: An artefact smoke run from the source directory tests the source tree
type: anti-pattern
---

# An artefact smoke run from the source directory tests the source tree

A wheel or dist smoke check that runs with the shell inside the package
directory imports the source tree, not the artefact: for `python -` and
`python -c`, the current directory (or `''`) sits ahead of `PYTHONPATH` on
`sys.path`. In canvastekk-workflow-sdk #303 (2026-11-29), a smoke that set
`PYTHONPATH=<unzipped wheel>` from `python/` reported
`canvastekk_workflow_sdk.__file__` under the worktree, so every assertion
would have passed against the checkout and proven nothing about the wheel.

- **Rule:** run the smoke from a neutral directory (for example an empty temp
  directory) with the artefact on `PYTHONPATH`, and make the first assertion
  `Path(module.__file__).is_relative_to(<artefact dir>)`. Fail fast on it.
- **Why it matters:** a smoke that imports the wrong tree is a false green on
  the one gate whose job is to catch files missing from the artefact
  (DA-1302 class).
- **Date:** 2026-11-29 · **Ticket:** canvastekk-workflow-sdk#303 (Step 8 wheel smoke)
