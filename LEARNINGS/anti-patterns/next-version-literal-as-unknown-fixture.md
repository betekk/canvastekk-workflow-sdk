---
title: A next-version literal used as the "unknown version" fixture flips meaning when it ships
type: anti-pattern
---

# A next-version literal used as the "unknown version" fixture flips meaning when it ships

A refusal test for "syntactically valid but unshipped" is often pinned to the
next version literal. In canvastekk-workflow-sdk #297 the unshipped-version
counterexample became `"2.3.0"`
(`python/tests/test_check_result_reader.py:402` at dev@20db307). Ticket #303
then shipped 2.3.0, which turns that test into a refusal of a real version.

- **Rule:** when shipping version N, grep the tests for the literal `N` and
  re-point every unknown/unshipped/not-yet fixture to a literal no roadmap
  will reach (for example a high minor). Treat such hits as fixtures to
  re-point, never as occurrences to replace mechanically.
- **Why it matters:** a blanket `s`/`replace` over the version string either
  deletes the refusal coverage or leaves a test that fails for the wrong
  reason.
- **Date:** 2026-11-29 · **Ticket:** canvastekk-workflow-sdk#303 (architecture review)
