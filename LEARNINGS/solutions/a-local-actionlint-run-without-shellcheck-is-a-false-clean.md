---
title: A local actionlint run without shellcheck is a false clean
type: solution
---

# A local actionlint run without shellcheck is a false clean

`actionlint` runs shellcheck on every `run:` block only when shellcheck is on
`PATH`. The `ubuntu-24.04` runner image ships shellcheck 0.9.0 and no
actionlint; a developer machine can have actionlint and no shellcheck. On
2026-11-30 (#325) actionlint passed locally on the workflow files and failed
on three of them once shellcheck was present (SC2034, an unused loop counter).

- **Recipe:** before adding an actionlint job, run it once with the image's
  shellcheck: download that shellcheck release, put it on `PATH`, and run the
  job's exact command. Decide per finding whether to fix the script or to
  exclude the rule in the job, and write the reason beside the exclusion.
- **Why it matters:** the first run of the new job would have been red on
  files nobody had touched, and the local green run gave no warning.
- **Date:** 2026-11-30 · **Ticket:** canvastekk-workflow-sdk#325
