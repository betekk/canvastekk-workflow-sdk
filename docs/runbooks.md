# Runbooks

Environment incidents and their fix, newest first (`civiltekk-memory-skill`).
A new entry goes above the previous newest; an entry a newer one replaces gets
a `Superseded-by:` line and stays.

## Release-verify harness: run it under a throwaway `HOME` with its own report dir

Created: 2026-12-19
**Symptom:** a local run of `release-verify/runner.py` either cannot download the baseline (`gh` finds no credentials under the throwaway `HOME`) or overwrites the committed snapshots in `release-verify/reports/`.
**Cause:** `gh` reads its login from `HOME`, and the runner's default `--report-dir` is the committed `release-verify/reports/` directory.
**Fix:** point `GH_CONFIG_DIR` at a scratch directory that holds the login for this run (nothing else under the real `HOME`), and pass `--report-dir <scratch>/reports`. Add `--self-check-incompatibility` to prove the gate fails on an injected drift.
**Verify:** `git status` in the worktree shows no change under `release-verify/reports/` after the run.

## Python tests: the `poetry` on PATH is invisible under a throwaway `HOME`

Created: 2026-12-19
**Symptom:** `poetry install` fails at once with `ModuleNotFoundError: No module named 'poetry'` when it runs with a throwaway `HOME` — the rule that keeps an install out of the user's scope.
**Cause:** the `poetry` on `PATH` is a shim whose package sits in the user's own site directory, which another `HOME` does not see.
**Fix:** give poetry an environment of its own for the run: `python3 -m venv <scratch>/poetry-venv`, install `poetry>=2.2` into it, and run that binary from `python/` with `POETRY_VIRTUALENVS_IN_PROJECT=true`, as the entry below describes. Do not point the subprocess at the real `HOME` to find the shim; that is the user-scope write the throwaway `HOME` exists to prevent.
**Verify:** `poetry env info --path` names `python/.venv` inside the worktree, and `git status` in the worktree stays clean.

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

## Workflow lint: a local `actionlint` run passes and the same file fails in CI
Created: 2026-11-30
**Symptom:** `actionlint` passed locally on the workflow files; the new CI job, run once with the runner image's shellcheck, failed on three files nobody had touched (SC2034), 2026-11-30 (#325).
**Cause:** `actionlint` runs shellcheck on every `run:` block only when shellcheck is on `PATH`. The `ubuntu-24.04` image ships shellcheck 0.9.0 and no `actionlint`; a developer machine can have `actionlint` and no shellcheck, so the local green gave no warning.
**Fix:** before adding or changing an `actionlint` job, run the job's exact command once with the image's shellcheck: download that shellcheck release, put it on `PATH`, and run `actionlint -shellcheck "shellcheck -e SC2034"` from the repository root. Decide per finding whether to fix the script or to exclude the rule in the job, and write the reason beside the exclusion, as `ci-workflows.yml` does for SC2034.
**Verify:** the job's first run is green on files nobody touched.

## Release: a GitHub Release shows the previous version's notes, or a corrected body loses its hand-written note
Created: 2026-11-29
**Symptom:** every Release page from v1.6.0 to v1.9.0 was titled with the version before it. Correcting those pages on 2026-11-29 (#309), by pasting a regenerated section over each body, deleted the hand-written notes on v1.0.0 and v1.7.0 for 10 to 20 minutes; a comparison by eye had passed both.
**Cause:** `reusable-release.yml` checks out before it pushes the new tag, and the tag is pushed through the API, so the workspace never sees it and `git-cliff --latest` resolves to the previous release. Generated text and hand-written text share one body, so overwriting the whole body removes the tail.
**Fix:** the changelog step names the range and the tag (`<previous_tag>..HEAD --tag "<new_tag>" --strip header`). To correct a page, rebuild the body as the new generated block followed by the old tail that sits after the `<!-- generated by git-cliff -->` footer, and stop before editing if a tail is found. Save every old body before the first edit.
**Verify:** count `^## \[` headings in the output: `--tag T` alone prints the whole changelog when the tag is absent, and `--tag T --unreleased` prints an empty section when it is present (measured with git-cliff 2.14.2 on the real release commit). Diff each old body line by line against what replaced it; "new body equals generated" proves the edit applied, not that nothing was lost. Before a changelog change ships, replay the release commit with the action's own `run.sh` and the pinned binary, in a clone whose newest tag is the previous release.

## Deploy: the register step fails on one 502 minutes after an engine deploy
Created: 2026-11-11
**Symptom:** whole deploys failed on a single `POST` to the registry, four times between 2026-11-03 and 2026-11-07, and the same deploy passed when it was retried.
**Cause:** the engine-before-nodes ordering guarantees restart windows, so a deploy-gated call made in the minutes after an engine deploy walks into intermittent 502s. A single-shot call turns a covered operation into a failed deploy.
**Fix:** the retry lives in the shared CLI, not in per-repository deploy scripts: `ctk register` makes up to four attempts with 2, 4 and 8 second backoffs on HTTP 5xx and transport errors, fails on 4xx at the first attempt, prints each attempt to stderr, and maps the final failure into the existing exit codes (#242). A wrapper in each repository re-imports the fault into every new one. Before copying the shape to another call, verify that the operation is idempotent; the registry is an upsert by slug.
**Verify:** a run that meets a 502 logs `register: attempt 1/4 failed (HTTP 502); retrying in 2s` and ends with exit 0.

## Python tests: collection errors, a hung install or a foreign interpreter in a fresh worktree
Created: 2026-10-14
**Symptom:** in a fresh environment `pytest` collects import errors (`No module named 'fastapi'`); `poetry install` blocks for minutes at "Checking keyring availability" (2026-12-01, #330: a 600 s run was killed with no output); `uv run pytest` imports fastapi in one command and fails to collect it in the next (#281).
**Cause:** since SDK 0.43 the base install ships without fastapi and the full suite needs it. On a host with no secret service, poetry's keyring probe blocks. `uv run` picks a `pytest` that is not in the project environment, a user-global install bound to another interpreter, when the project environment has none.
**Fix:** install as CI does, into an environment inside the worktree: `cd python && poetry install --no-interaction -E fastapi`, then `poetry run pytest`. Give poetry an environment it owns (`POETRY_VIRTUALENVS_IN_PROJECT=true` puts it at `python/.venv`) and leave `VIRTUAL_ENV` unset only then. Set `PYTHON_KEYRING_BACKEND=keyring.backends.null.Keyring` on a host without a secret service, and log install output to a file rather than a pipe, so a stall is visible where it happens. With uv, pin the interpreter (`.venv/bin/python -m pytest`) and install the dev tools into the environment before believing a collection error is a code error.
**Verify:** `poetry env info --path` names a path inside the worktree, and `poetry run python -c "import fastapi"` succeeds. Poetry run with no environment it owns (`virtualenvs.create=false`, `VIRTUAL_ENV` unset) installs through the system interpreter into that interpreter's user directory, which on Ubuntu is `~/.local/lib/python3.12/dist-packages`, not on `sys.path`, and rewrites the console scripts in `~/.local/bin`; such a run is not a test environment (seen 2026-12-06, #385).

## Tests: a green or a red run comes from another copy of the package than the tree under test
Created: 2026-10-12
**Symptom:** the suite is red locally and green in CI on the same commit; a test that shells out to a script fails with `ImportError` on a branch that touched no code (#296); a base-versus-PR comparison reports "identical" after running the PR tree twice (#357); every mutation in a pytest mirror "survives" (#372).
**Cause:** Python puts the current directory (or `''`, or for pytest the first directory above a package-style `tests/`) ahead of `PYTHONPATH` on `sys.path`, and a subprocess imports whichever copy of the package its environment has installed. A local environment behind the lock, an older installed copy, or a run started inside the checkout each resolve to a tree other than the one being tested.
**Fix:** before recording "pre-existing failures", diff the environment's installed pins against the lock (`python -c "import canvastekk_workflow_sdk as s; print(s.__version__)"`); a local-red, CI-green split is environment drift until proven otherwise, and the fix is `poetry install` in the worktree's own environment, never syncing a shared one mid-flight. Run the suite in the project's environment; where a subprocess must import the worktree sources, `PYTHONPATH=<worktree>/python python -m pytest`. Compare two trees with `python -P` and `PYTHONPATH=<tree>/python`, from a neutral directory, and prove which tree resolved with a marker that only one tree has, or `Path(module.__file__).is_relative_to(<tree>)`. For a mutation check, mirror package, tests and fixtures into the temporary tree and run pytest from that mirror.
**Verify:** the resolved `__file__` is under the tree under test, in the same process as the suite; a probe in a separate process can pass while pytest still runs the real module.
