# Runbooks

Environment incidents and their fix, newest first (`civiltekk-memory-skill`).
A new entry goes above the previous newest; an entry a newer one replaces gets
a `Superseded-by:` line and stays.

## Local gate: `ruff format --check` is not a gate in this repository
Created: 2026-12-06
**Symptom:** `ruff format --check` fails on files the change never touched.
**Cause:** CI runs `ruff check` only (`.github/workflows/ci-python.yml:71`); 53 files on `dev` do not pass the format check under the locked Ruff 0.17.2.
**Fix:** gate with the CI commands (`ruff check canvastekk_workflow_sdk/ tests/ scripts/`); format only the files you change.
**Verify:** the local gate's lint line matches CI's.

## Local gate: an overloaded host times out TypeScript tests; wait for load below 50
Created: 2026-12-06
**Symptom:** the same vitest case (`typescript/tests/output-size.test.ts:89`) times out repeatedly at a one-minute load of 59 to 63 on 24 cores, also with `--no-file-parallelism`.
**Cause:** host oversubscription; running test files one at a time does not help.
**Fix:** confirm the box, not the tree (no diff under that package; the test passes alone), then wait until the one-minute load is below 50 (poll `/proc/loadavg` every 20 s, bounded) and re-run the unchanged command on the unchanged tree. Never raise the timeout. Run with `TMPDIR` unset (`typescript/tests/workflow-runner.test.ts:181,202`).
**Verify:** the unchanged command is green on the same commit (#376).

## Local gate: a lone TypeScript test times out while the host is overloaded
Created: 2026-12-05
Superseded-by: [Local gate: an overloaded host times out TypeScript tests; wait for load below 50](#local-gate-an-overloaded-host-times-out-typescript-tests-wait-for-load-below-50)
**Symptom:** one vitest case fails on the default 5 s timeout (seen: `typescript/tests/output-size.test.ts:89`) during a full local gate, with nothing under `typescript/` changed.
**Cause:** host load far above the core count (load average 66 to 75 on 24 cores while several full suites ran at once); the same test takes 464 ms alone on the same tree.
**Fix:** confirm it is the box, not the tree: no diff under that package, and the test passes alone. Then re-run the unchanged command; never raise the timeout in an unrelated test. Run the gate with `TMPDIR` unset: `typescript/tests/workflow-runner.test.ts:181,202` assert the `/tmp/wf-runner-` prefix and fail with a custom `TMPDIR`.
**Verify:** the unchanged command is green on the re-run (#382, Phase 1 gate attempts 1 and 2).
