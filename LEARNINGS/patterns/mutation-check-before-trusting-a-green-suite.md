# Mutation-check a suite that passed the first time, and prove the mutated copy is the one under test

**Category:** pattern
**Confidence:** high (one run found a dead rule, an off-by-one and four wrong expectations)
**Scope:** any new module whose tests are green before they have failed once; both language legs
**Date:** 2026-12-05 (#372)

## Trigger

A new test module passes on its first run.

## Action

Apply small mutations to a throwaway copy of the module (drop a rule, flip a comparison, change a
constant, swap a sort key) and require the suite to fail for each one. Investigate every survivor:
it is either a missing test or dead code. For pytest, mirror the package, the tests and the
fixtures into the temporary tree and run pytest from that mirror.

## Detail

A green first run proves only that nothing contradicts the tests. On #372 the check found:

- a validator rule no test could see, because the schema already enforced it (the rule was deleted);
- capture groups of a regex read one position off (every document raised);
- one equivalent mutant: UTF-16 order and code-point order are the same for the ASCII unit ids, so
  no input can tell them apart.

## Pitfall

`PYTHONPATH=<copy>` does not make pytest import the copy. With a package-style `tests/` directory,
pytest's prepend import mode puts the first directory above it without an `__init__.py` at
`sys.path[0]`, ahead of `PYTHONPATH`. The suite then tests the real worktree module and every
mutation "survives". A probe that imports the copy in a separate process passes while pytest still
runs the real one, so the probe must run in the same tree as the suite. Related:
`sdk-worktree-pytest-pythonpath-shadowing.md`, `pythonpath-tree-comparison-resolves-cwd-first.md`.

## Evidence

`python/tests/test_canonical_json.py`: 11 of 11 mutations killed (step, tie rule in both
directions, key order, ASCII escapes, units unsorted, no rounding, whole floats keeping `.0`, a
kept `-0`, `NaN` written as `null`). `python/tests/test_federation.py`: 18 of 19 killed, the
survivor equivalent. The mutation check was not run on the TypeScript twins.
