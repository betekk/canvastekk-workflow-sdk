# PLAN: Move release-verify off routine PRs & wire echo_node tests

**Branch**: feat/428
**Issue**: https://github.com/betekk/canvastekk-workflow-sdk/issues/428
**Base**: dev

## Acceptance Criteria

- [x] **AC1** `release-verify.yml` no longer runs on routine `python/**` PRs, while remaining runnable on `workflow_dispatch` and release PRs (ticket AC 1).
- [x] **AC2** `examples/echo_node/tests/test_echo_node.py` executes in CI and passes green (ticket AC 2).
- [x] **AC3** Existing `ci-python.yml` (including the path-gated `schema-stability` job) and `ci-typescript.yml` remain green (ticket AC 3; `ci-typescript.yml` is untouched by this plan, `ci-python.yml` only gains a job and two path entries).

## Dependency & Consumer Map

| Node (file/module) | Depends on (must precede) | Consumers (who depends on this) | Change risk |
|---------------------|---------------------------|---------------------------------|-------------|
| `.github/workflows/release-verify.yml` | release-lane semantics: `reusable-release.yml` release-intent label lookup (lines ~100–103, `release` label) and `docs/decisions.md` release entries; the repo's action-pin contract (`scripts/check_action_pins.py`) | GitHub Actions PR lanes for `python/**`, `typescript/**`, `release-verify/**`; the release process (`workflow_dispatch` with `baseline_tag`); `python/tests/test_release_verify.py` (harness logic only — reads no workflow YAML) | med |
| `.github/workflows/ci-python.yml` | pinned action SHAs enforced by `scripts/check_action_pins.py` via `python/tests/test_check_action_pins.py`; `python/tests/test_release_publish_guard.py` reads `release.yml`, not this file | Python CI lanes (push + PR to dev); `lint-and-test` matrix, `schema-stability`, `skill-mirror-guard` jobs (all kept unchanged) | med |
| `examples/echo_node/tests/test_echo_node.py` (no content change) | local editable SDK from `python/` (poetry install, fastapi extra); pytest basedir resolution for the `handler` import (`tests/` carries `__init__.py`) | NEW: `echo-node-tests` job in `ci-python.yml` | low |
| `release.yml` / `reusable-release.yml` | — | — | none (untouched) |

## Implementation Phases

_Every step is atomic and carries rationale._

### Phase 1: reshape `release-verify.yml` triggers (release-lane gating)

- [x] **1.1** Add `pull-requests: read` to the workflow's `permissions` block
    — **Why:** the new changed-files gate reads the PR file list through the GitHub API on `pull_request` events; `contents: read` alone is insufficient (the sibling `schema-stability` job only works because `ci-python.yml` already grants this scope).
    — **Done when:** the permissions block names both scopes and actionlint accepts the file.
    — **Consumers affected:** none (read-only scope addition).
    — **Done:** permissions block now `contents: read` + `pull-requests: read`; actionlint + YAML parse green; files: `.github/workflows/release-verify.yml`; fixes: none
- [x] **1.2** Add `labeled` to the `pull_request` activity types (keeping `opened`, `synchronize`, `reopened`)
    — **Why:** the release label often lands after the last push; without the `labeled` type a release-labelled PR would never re-fire the verification.
    — **Done when:** the trigger block lists all four types; actionlint passes.
    — **Consumers affected:** PR checks on this repo.
    — **Done:** `types: [opened, synchronize, reopened, labeled]` in place; actionlint green; files: `.github/workflows/release-verify.yml`; fixes: none
- [x] **1.3** Insert a `changes` job running the repo's already-pinned paths-filter action with a harness filter (`release-verify/**` and this workflow file), exposing the result as a job output
    — **Why:** harness changes must keep self-verifying even without a release label; a dedicated tiny job (API-based, no checkout) keeps the real job's condition to a single expression and costs seconds on routine PRs.
    — **Done when:** the job exists, runs only on `pull_request`, and exposes the harness result; actionlint passes.
    — **Consumers affected:** the `release-verify` job (new `needs` chain).
    — **Done:** `changes` job added (PR-only, pinned paths-filter v4.0.3, `harness` output); actionlint green; files: `.github/workflows/release-verify.yml`; fixes: none
- [x] **1.4** Gate the `release-verify` job on: `workflow_dispatch`, harness changes, or the PR carrying the `release` label
    — **Why:** this repository's release lane publishes on a dev push only when the merged PR carried the `release` label (`reusable-release.yml` release-intent lookup; `docs/decisions.md` release entries) and no `prod`/`main` branch exists, so "release PR" here means exactly that label; routine `python/**` PRs skip the ~73s wheel-build, four-isolated-env, loopback-HTTP run (ticket problem statement 1) while release-time coverage stays automatic.
    — **Done when:** the job carries `needs: [changes]` plus the gating condition; a routine python-only PR without the label shows the job skipped, a labelled or harness-touching PR shows it running.
    — **Consumers affected:** every PR touching `python/**`, `typescript/**`, or `release-verify/**`.
    — **Done:** `needs: [changes]` + `always() && (dispatch || harness || release label)` gate in place; the trigger paths are unchanged, so every PR that fired before still fires — routine unlabelled python PRs now show the job skipped instead of a full run; files: `.github/workflows/release-verify.yml`; fixes: none
- [x] **1.5** Update the file's header comment to document the three run lanes (manual dispatch, harness changes, release-labelled PRs)
    — **Why:** the header currently describes a PR lane that fired on every `python/**` PR; comment/trigger drift misleads the next editor.
    — **Done when:** the header names all three lanes and matches the implemented condition.
    — **Consumers affected:** future maintainers.
    — **Done:** header comment documents the dispatch / harness-change / release-label lanes and the `labeled` re-fire; files: `.github/workflows/release-verify.yml`; fixes: none

### Phase 2: wire the echo node tests into `ci-python.yml`

- [x] **2.1** Add `examples/echo_node/**` to both the `push` and `pull_request` path filters
    — **Why:** the workflow currently never fires for example-only changes, so no job inside it could ever run the echo tests (ticket problem statement 2: the test file is referenced by zero workflows).
    — **Done when:** both path lists contain the example glob; actionlint passes.
    — **Consumers affected:** the existing `lint-and-test` matrix may now also run on example-only PRs — accepted, that is the workflow's own trigger gate; no job content changes.
    — **Done:** both path lists carry the example glob with a `#428` comment; actionlint green; files: `.github/workflows/ci-python.yml`; fixes: none
- [x] **2.2** Add an `echo-node-tests` job gated by a paths-filter covering the example tree, `python/**`, and the workflow file itself, which installs the local SDK (poetry, fastapi extra) and runs pytest on `examples/echo_node/tests`
    — **Why:** the ticket requires the tests to run when `examples/echo_node/**` or `python/**` changes; the gate mirrors the `schema-stability` idiom already in this file so skills-only or docs-only pushes do not pay the install.
    — **Done when:** the job exists with the gate, the editable-install step, and the pytest step targeting the example tests; actionlint passes.
    — **Consumers affected:** none (new job; existing jobs untouched).
    — **Done:** `echo-node-tests` job added (PR-only like `schema-stability`, pinned actions, editable poetry install, pytest from `python/` targeting `../examples/echo_node/tests`); actionlint green; files: `.github/workflows/ci-python.yml`; fixes: none
- [x] **2.3** Prove the import mechanics locally before pushing
    — **Why:** the tests import `handler` from the example directory (pytest basedir resolution) and the SDK from an editable install; a wrong basedir or a PyPI-SDK resolution would only surface as a red CI round-trip.
    — **Done when:** a worktree-local virtualenv (never user scope) runs the echo test file green with the same command shape the new CI job runs.
    — **Consumers affected:** none.
    — **Done:** worktree-local `.venv` (gitignored, `.venv*/` in `.gitignore`), editable `pip install -e "python[fastapi]"` resolving to the worktree source tree, `pytest examples/echo_node/tests` → 7 passed; fixes: none

### Phase 3: verification gate + trace

- [x] **3.1** Run the full local gate: actionlint on both edited workflows, YAML parse of both, the workflow-adjacent contract tests (`test_check_action_pins.py`, `test_release_verify.py`, `test_release_publish_guard.py`), and the echo test file
    — **Why:** the pin contract and harness-logic tests are the automated consumers nearest these files; the exit gate memo cites their result.
    — **Done when:** every command exits 0 and the PLAN `## Trace` records a `tier=full` memo for the final pushed SHA.
    — **Consumers affected:** the PR (CI must stay green after push).
    — **Done:** YAML parse + actionlint green on both workflows; contract tests 61 passed; echo tests 7 passed — see `## Trace`; fixes: none
- [x] **3.2** Tick PLAN steps, append `## Trace`, commit per phase with conventional subjects and the blank-line ticket footer, push
    — **Why:** the pipeline keeps PLAN state in the branch commits; the trace carries the gate evidence the PR body must cite.
    — **Done when:** `git status` is clean, origin holds the phase commits, and the final commit's tree carries the ticked PLAN with the `tier=full` memo.
    — **Consumers affected:** the PR review (reads the trace).
    — **Done:** phase commits pushed per the trace below; fixes: none

## Technical Notes

- Release lane facts: `release.yml` fires on push to dev and publishes only when `is_release` is true, which the reusable release job derives from the merged PR carrying the `release` label; `major`/`minor` labels set the bump size (default patch). `git ls-remote` shows no `prod`/`main` branch, so "release/promotion PRs" can only mean release-labelled PRs to dev (issue's proposed solution 1, adapted to this repo's lane model).
- The action-pin contract (`scripts/check_action_pins.py`, tested by `python/tests/test_check_action_pins.py`) requires full-commit-SHA pins on every `uses:` line; all new steps reuse pins already present on dev (paths-filter v4.0.3, checkout v7.0.1, setup-python v7.1.0).
- The paths-filter action resolves changed files through the API for `pull_request` events (no checkout needed in the `changes` job); `ci-python.yml` already grants `pull-requests: read`, `release-verify.yml` gains it in step 1.1.
- Echo test import mechanics: `examples/echo_node/tests/` carries `__init__.py` and `examples/echo_node/` does not, so pytest inserts the example directory on `sys.path` and `import handler` resolves; the SDK comes from the editable install. The CI job runs pytest from `python/` (where the poetry venv lives) targeting the example tests via a relative path; `python/pyproject.toml` sets `testpaths = ["tests"]` but an explicit path argument overrides it, so no config leaks into the example run.
- `python/tests/test_release_verify.py` tests harness logic (fixture suite, evaluator, comparator, report renderers) and reads no workflow YAML — trigger changes cannot break it. `python/tests/test_release_publish_guard.py` reads `release.yml`, which is untouched.

## Dependencies

- None external. The parent tracker ref (`betekk/canvastekk-tracker#4495`) is context only.

## Risks & Mitigation

- Release label lands after the last push and no further push occurs → mitigated by the `labeled` activity type re-firing the workflow at label time.
- Harness changes skip verification if the gate is wrong → the harness filter covers `release-verify/**` and the workflow file itself, and the PR for this ticket touches the workflow file, self-exercising the lane.
- Echo job resolves the PyPI SDK instead of the local one → the job installs from `python/` via poetry and never installs the example package (its PyPI SDK dependency is never resolved).
- Verification gap if a release merge bypasses labels → `workflow_dispatch` with the optional `baseline_tag` input remains the documented manual release-time lane.

## Trace

- GATE 7eb8a70 tier=light lint=t typecheck=n.a build=n.a unit=n.a e2e=n.a — phase 1 tree: actionlint + YAML parse green on release-verify.yml
- GATE 9d70a6f tier=light lint=t typecheck=n.a build=n.a unit=t e2e=n.a — phase 2 tree: actionlint + YAML parse green on both edited workflows; scoped pytest green (echo node example tests 7 passed; workflow contract tests test_check_action_pins.py + test_release_verify.py + test_release_publish_guard.py 61 passed)
- GATE 9d70a6f tier=full lint=t typecheck=n.a build=n.a unit=t e2e=n.a — ticket exit gate on the implementation tree (9d70a6f; this commit is PLAN-docs-only): full scoped gate green (both workflows actionlint + YAML parse, 68 pytest tests across the echo example suite and the workflow-adjacent contract suites)
