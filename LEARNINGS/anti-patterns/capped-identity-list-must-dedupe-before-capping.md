---
title: A capped identity list must dedupe before it caps
type: anti-pattern
---

# A capped identity list must dedupe before it caps

When a summary list is cut from a source that may repeat, capping first lets
repeats crowd distinct members out of the summary. In canvastekk-workflow-sdk
#303 (2026-11-29), `check_result_reader._element_ids` fed the compact
`global_ids` list (capped at 8 by `_ids`) from `elements[]`, which may legally
name one element several times. A row naming A and B four times each plus C
produced `[A, B, A, B, A, B, A, B]` with `omitted: 1`: C, the only other
element, vanished, and nothing failed.

- **Rule:** build a capped list from distinct values in first-seen order
  (`list(dict.fromkeys(...))`), then cap. Add a test whose input repeats a
  member and has more entries than the cap.
- **Why it matters:** the cap exists to bound output, and a bounded list that
  hides a distinct member misreports the data while every existing test stays
  green.
- **Date:** 2026-11-29 · **Ticket:** canvastekk-workflow-sdk#303 (code review finding)
