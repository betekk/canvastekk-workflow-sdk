# PLAN: Lint workflows and verify action pins on pull requests

**Branch**: feat/325
**Issue**: https://github.com/betekk/canvastekk-workflow-sdk/issues/325
**Base**: dev (cut from `f8d2506`)

## Acceptance Criteria

- [x] AC1 — A pull request that changes any file under `.github/workflows/` runs the check, and its result appears on the pull request. The trigger is proven in Phase 2; the live result is proven by this PR at pipeline Step 10, where the merge is held unless the check is listed and green, and reported, not ticked here.
- [x] AC2 — The check fails when an action's reference is not a full 40-character commit SHA, and the message names the file and line.
- [x] AC3 — Tested against `reusable-release.yml` as #318 merged it (commit `42966fb`), the check fails on the truncated pin. Tested against the same file as #322 fixed it, it passes.
- [x] AC4 — The check passes on every workflow file on `dev`, including its own.
- [x] AC5 — It does not run on a pull request that changes no workflow file.

## Dependency & Consumer Map

| Node (file/module) | Depends on (must precede) | Consumers (who depends on this) | Change risk |
|---|---|---|---|
| `scripts/check_action_pins.py` (new) | nothing | `python/tests/test_check_action_pins.py`; `.github/workflows/ci-workflows.yml` | low: new file, reads only |
| `python/tests/test_check_action_pins.py` (new) | the script | Python CI (`ci-python.yml` runs pytest on this PR because `python/**` changes) | low: new file |
| `.github/workflows/ci-workflows.yml` (new) | the script; the `actions/checkout` pin already on `dev` | GitHub pull requests that change `.github/workflows/**`, including Dependabot's weekly `github-actions` updates; the merge watcher's green-only rule | medium: a broken workflow file fails at job setup, the #319 failure mode, so it is linted by the tools it runs before the PR |
| `README.md`, `python/README.md`, `typescript/README.md`, `docs/` | — | none: no document lists the repository's CI workflows (`git grep` for the workflow names and "Python CI"/"TypeScript CI" finds nothing), so no edit | n.a. |

## Implementation Phases

### Canonical step format
- [ ] **N.M** <single atomic action — verb + target + outcome>
    — **Why:** <what this unblocks / why it must precede others>
    — **Done when:** <objective, checkable completion signal>
    — **Consumers affected:** <who depends on this; none if N/A>

### Phase 1: The pin check

- [x] **1.1** Add `scripts/check_action_pins.py`: scan every `*.yml` and `*.yaml` under a workflows directory (default `.github/workflows`), find each `uses:` key wherever it sits in a line (block style and flow style alike, so no formatting can slip an action past the scan; whole-line comments are skipped), report each whose reference is not a full 40-character commit SHA as `file:line: message`, exit 1 when any is found or when the directory holds no workflow file. Local actions (`./path`) are exempt.
    — **Why:** Phase 2 calls it, and `actionlint` does not check whether a reference is a real commit (it reports nothing on a truncated or made-up pin).
    — **Done when:** run on the worktree it exits 0; run on a directory holding only the `reusable-release.yml` from commit `42966fb` it exits 1 and names line 197 (AC2); run on an empty directory it exits 1.
    — **Consumers affected:** `.github/workflows/ci-workflows.yml` (2.1); the tests (1.2).
    — **Done:** `scripts/check_action_pins.py` finds a `uses:` key anywhere in a line and prints `file:line: message` for every reference that is not a full commit SHA; exit 0 on the worktree, exit 1 naming `reusable-release.yml:197` on the `42966fb` version, exit 0 on the `f60e1b6` version, exit 1 on an empty directory; files: scripts/check_action_pins.py; fixes: none
- [x] **1.2** Add `python/tests/test_check_action_pins.py` covering: full-SHA pins and local actions pass; a tag, a shortened SHA and a `docker://` reference each fail with the file and line named; a flow-style step with a full SHA passes and one with a tag fails; the line #318 merged fails and the line #322 fixed passes (both copied from git by code); an empty directory fails.
    — **Why:** locks the rule the ticket requires, and Python CI runs this file on the PR.
    — **Done when:** `poetry run pytest tests/test_check_action_pins.py` passes and `poetry run ruff check tests/test_check_action_pins.py` is clean (AC2, AC3).
    — **Consumers affected:** Python CI.
    — **Done:** 8 cases in `python/tests/test_check_action_pins.py` (accept, three refusals naming file and line, flow style, the #318 and #322 lines, empty directory), all passing, ruff clean; files: python/tests/test_check_action_pins.py; fixes: the helper wrote the comment case as a list item (`- # uses:`), which is not a whole-line comment, so the script scanned it; comment lines are now written as given

### Phase 2: The pull-request check, verified the way the runner runs it

- [x] **2.1** Add `.github/workflows/ci-workflows.yml` ("Workflow CI"): `pull_request` to `dev` with `paths: ['.github/workflows/**']` and no other trigger; `permissions: contents: read`; one job on `ubuntu-24.04` with `timeout-minutes: 5` that checks out, installs actionlint 1.7.12 from its release tarball after checking the tarball's sha256 against a value written in the workflow, runs `actionlint -shellcheck "shellcheck -e SC2034"`, then runs the pin script.
    — **Why:** this is the ticket's deliverable; each choice is reasoned in Technical Notes.
    — **Done when:** a YAML read-back of the file shows `on` has exactly the key `pull_request` with `branches: [dev]` and `paths: ['.github/workflows/**']` (AC5); its only `uses:` reference is byte-identical to the `actions/checkout` line in `ci-python.yml`; the sha256 in the file equals the linux_amd64 line of the release's `actionlint_1.7.12_checksums.txt`; no line was typed by hand (AC1, AC5).
    — **Consumers affected:** pull requests that change workflows; Dependabot `github-actions` PRs; the merge watcher.
    — **Done:** `.github/workflows/ci-workflows.yml` ("Workflow CI") runs only on pull requests to `dev` that change `.github/workflows/**`, on `ubuntu-24.04` with `contents: read`; its three steps install actionlint 1.7.12 after a sha256 check, run `actionlint` with shellcheck (SC2034 excluded) and run the pin script. The checkout reference is byte-identical to the sibling CI workflows', the tarball hash equals the release's checksum line, and the file was generated with those two values copied by code; files: .github/workflows/ci-workflows.yml; fixes: none
- [x] **2.2** Run the job's three steps in order on a clean copy of the branch, using the hosted image's tool versions (actionlint 1.7.12 from the verified tarball, shellcheck 0.9.0, `python3`), without piping either tool's output, and record the exit codes: both tools pass on all five workflow files (AC4); then run the pin script on the `reusable-release.yml` from commit `42966fb` and on the file as #322 fixed it (AC3).
    — **Why:** the PR is the first place GitHub runs this file, and the #319 failure showed that a clean local parse is not enough; this is the closest rehearsal of the runner.
    — **Done when:** actionlint exits 0 and the pin script exits 0 on the five files; the pin script exits 1 naming line 197 on the #318 version and 0 on the #322 version; the outputs are kept for the PR body (AC1, AC3, AC4).
    — **Consumers affected:** none.
    — **Done:** on a clean export of tree `a0b9508` under `bash -e` with actionlint 1.7.12, shellcheck 0.9.0 and Python 3.12: install exit 0, lint exit 0 ("Found 0 errors in 5 files"), pins exit 0 (5 files). Control with the `42966fb` version of `reusable-release.yml`: lint exit 0, pins exit 1 naming line 197; the `f60e1b6` version exits 0. files: none (logs in the session's scratch directory); fixes: the rehearsal loop dropped its last step, because its step-list file had no trailing newline, so the pin step was run on its own before the gate was called green

## Technical Notes

- **Runner.** `ubuntu-24.04` directly, as the publish job in `release.yml` does. The job takes seconds and needs only `curl`, `tar` and `python3`, all on that image. The `pick-runner` probe and the "Heal runner workspace" step exist for long jobs on the self-hosted pool and add nothing here.
- **actionlint is not on the runner image** (checked against the image's software list); shellcheck 0.9.0 and Python 3.12 are. actionlint is downloaded from its GitHub release and checked against a sha256 written in the workflow, the same guarantee as pinning an action to a commit. An upgrade changes the version and the hash together; the hash comes from the release's `actionlint_<version>_checksums.txt`.
- **SC2034.** With shellcheck present, plain `actionlint` fails on `dev`: three runner-probe scripts loop over an unused counter (`for attempt in 1 2 3`). The ticket scopes out changes to the Release workflow, so the check excludes that one rule. Renaming the loop variable in the three files would remove the exclusion; offered as a follow-up, not done here.
- **Checkout depth.** The default shallow checkout is enough: both tools read the working tree only.
- **Output.** The pin script prints `file:line: message` and no workflow commands; inline PR annotations are not added.
- **Fail closed.** A missing release, a changed tarball or a wrong path fails the check loudly. A workflows directory with no workflow file is an error, not a pass. The scan reads a `uses:` key wherever it sits in a line, because a line-anchored pattern misses YAML flow style (`- {uses: x@v1}`) and lets an unpinned action through.
- **shellcheck is an implicit dependency.** actionlint runs shellcheck only when it is on `PATH`; if the image ever drops it, shell linting stops without a signal. The image ships 0.9.0 today, so nothing asserts it.
- **Lessons applied.** `$RUNNER_TEMP`, never a fixed `/tmp` path (`fixed-tmp-paths-on-shared-runner-pool`); the action pin and the tarball hash are copied by code (`hand-typed-action-pin-fails-every-run-at-setup`); neither tool's output is piped through a filter (`pipe-swallows-gate-exit-code`). The hosted runner also sidesteps the self-hosted pool's known failure modes (`selfhosted-exit127-toolcache-triage`).
- **Tests cannot read old commits.** CI checks out one commit, so the tests carry the #318 and #322 lines as literals copied from git by code; the run against the real commits is step 2.2 and its evidence goes in the PR body.

## Risks & Mitigation

| Risk | Mitigation |
|---|---|
| A mistake in the new workflow fails every run at job setup (#319) | The file is linted by the tools it runs, with shellcheck 0.9.0, before the PR; its action pin is copied by code from `ci-python.yml` and compared on the bytes; the PR itself runs the check. |
| The check goes red on files nobody touched, blocking workflow PRs | Verified green on the four files on `dev` before the PR (2.2). |
| Excluding SC2034 hides a future unused variable | The rule is a low-value one and the exclusion is named in the workflow comment; removing it is a three-line rename. |
| The actionlint download fails in a run | The check fails and says why; it never passes silently. |

## Trace

LOG Step 7 requirements detection gate: skip. Five ACs each carry a predicate an implementation can pass or fail, no vague quantifier, no conflicting pair, one reviewer selected.
LOG Step 7 architecture review (inline; skill read from disk with the user's authorization after the loader refused it): every Consumer Map row inspected. Python CI collects the test file (`pyproject.toml` testpaths), Dependabot's weekly `github-actions` update will trigger the check, nothing outside the workflows names a workflow file, the planned names are free on `dev`. F1 Major: a line-anchored scan misses YAML flow style, so steps 1.1 and 1.2 were amended before implementation. F2 Minor: the ticket's Scope now names the script and its tests. F3 Minor: shellcheck's presence on the image is implicit; noted, nothing added. UI/UX review not selected: no frontend signal.
LOG Phase 1 gate fix 1/3: one test failed on its first run. The test helper wrote the whole-line-comment case as a list item (`- # uses:`), which the script scans by its stated rule. The helper was fixed to write comment lines as given; the script was not changed.
GATE 0120fc2 tier=light lint=t typecheck=n.a build=- unit=t e2e=n.a
LOG Phase 2 full-gate escalation: the phase adds a CI workflow file (critical-area anchor) and is the ticket exit gate.
LOG Phase 2 rehearsal: the loop that ran the job's steps read their names from a file with no trailing newline and silently dropped the last step. The pin step was run on its own; no gate was called green before all three steps had an exit code.
GATE 5a687f2 tier=full lint=t typecheck=t build=t unit=t e2e=n.a
LOG Inline code review (code-review-subagent checklist): 4 files in origin/dev...feat/325. Direct-caller coverage complete: the workflow step and the test file call the script and rely on its exit status, stdout and stderr; `workflow_files` and `unpinned_uses` have `main` as their only caller; no caller exists on dev. 0 Critical, 0 Major, 3 Minor notes, none actioned: the scan is line-based (an explicit-key `? uses` form would not be seen), the job has no push-to-dev run (ticket scope), composite actions are not scanned (none exist). PLAN atomicity not checked here; the architecture review at Step 7 owns it. No review fix, so the code tree is the gated 5a687f2.
LOG LEARNINGS captured (2): a step loop drops its last step and reports green (anti-pattern); a local actionlint run without shellcheck is a false clean (solution).
