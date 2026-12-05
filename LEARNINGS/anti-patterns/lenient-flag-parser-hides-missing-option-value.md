# A Lenient Flag Parser Hides a Missing Option Value Behind the Default Behaviour

**Category**: anti-pattern · **Confidence**: High · **Scope**: project (CLI subcommands that read `sys.argv` by hand)
**Date**: 2026-12-05 · **Ticket**: betekk/canvastekk-workflow-sdk#373

`python -m canvastekk_workflow_sdk init` never validated its arguments: an
unknown flag was ignored and the command carried on. Before #373 a bare
`init --only` (value forgotten) or `init --only=x` copied every bundled skill
on the baseline tree, because nothing in `init` looked at `--only` at all.

The trap when adding a value-taking flag to such a parser: the copy loop can
be perfectly correct while a missing value still lands on the old default,
here "install everything", the exact outcome the option exists to avoid.

## Rule

- Resolve the flag's presence separately from its value. `_flag_value`
  returns `None` for "flag absent" and for "flag present without a value";
  `"--only" in args` tells the two apart (`__main__.py`, `_only_skills`).
- A flag with no usable value is a usage error (exit 2), never a silent fall
  back to the default.
- Prove the default path with a byte-level snapshot diff against the base
  tree, not only with new unit tests.

Related: `LEARNINGS/patterns/snapshot-diff-against-base-proves-default-unchanged.md`.
