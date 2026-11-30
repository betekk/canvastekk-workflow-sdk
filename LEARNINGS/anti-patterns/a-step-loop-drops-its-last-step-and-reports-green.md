---
title: A step loop drops its last step and reports green
type: anti-pattern
---

# A step loop drops its last step and reports green

On 2026-11-30 (#325) a rehearsal ran a workflow job's steps one by one from a
list file written with `"\n".join(names)`. Bash `while read` returns false on
a final line that has no newline, so the loop body never ran for the last
step. Two of three steps printed `exit=0` and the output looked complete.

- **Rule:** a loop that drives steps from a list must prove it ran all of
  them: compare a count of executed steps with the list's length, or read
  with `while read -r name || [ -n "$name" ]`. Before calling a rehearsal
  green, read its output for the number of results you expect.
- **Why it matters:** the dropped step was the pin check, the reason the job
  exists. A rehearsal that skips a step is a false clean, the same family as
  a gate piped through `tail`.
- **Date:** 2026-11-30 · **Ticket:** canvastekk-workflow-sdk#325
