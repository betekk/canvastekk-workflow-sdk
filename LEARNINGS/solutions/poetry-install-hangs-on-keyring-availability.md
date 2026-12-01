---
title: Poetry install hangs indefinitely at "Checking keyring availability"
type: solution
---

# Poetry install hangs indefinitely at "Checking keyring availability"

On a host with no secret service, `poetry install` blocks at its keyring probe
and never reaches the solver. Seen 2026-12-01 (#330): a 600 s run was killed
with no output because the command was piped through `tail`, which never
flushed; `-vv` to a file showed the stall on the third line.

Solution: run every poetry command with
`PYTHON_KEYRING_BACKEND=keyring.backends.null.Keyring` (plus the usual
`env -u VIRTUAL_ENV` and `POETRY_VIRTUALENVS_IN_PROJECT=false`). The install
then finished in under two minutes and `poetry env info --path` named the
worktree's env. Log gate and install output to a file instead of a pipe so a
stall is visible where it happens (`pipe-swallows-gate-exit-code`).
