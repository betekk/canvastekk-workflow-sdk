# PLAN: Retire the per-note memory directory into rules, runbooks and decisions

**Branch**: feat/385
**Issue**: https://github.com/betekk/canvastekk-workflow-sdk/issues/385
**Base**: dev (origin/dev d2e437b; the branch started at 215a7b7 and was fast-forwarded before its first commit, see Re-validation deltas 9)
**Epic**: betekk/canvastekk-tracker#4435 (predecessor #4430; its decisions log is binding)

## Acceptance Criteria

From the ticket:

- [x] AC1 `git ls-files LEARNINGS | wc -l` is 0. Evidence on 8dbe336: `0`.
- [x] AC2 The ticket's four-pattern grep (the three write tokens it names, and `LEARNINGS/`), run as `git grep -nE '<patterns>' -- . ':!PLANS' ':!CHANGELOG.md'`, returns nothing. This PLAN refers to the three tokens by description and never spells them out, so a whole-tree count gains nothing from it. Evidence on 8dbe336: the grep exits 1 with no line; the three write tokens, over the whole tree minus `PLANS/` and `CHANGELOG.md`, also return nothing and remain only in eight pre-existing `PLANS/` files.
- [ ] AC3 Runbook and decision entries (if any) are dated, newest first; the triage counts per bucket are posted on this ticket.
  The entries are dated, newest first (17 headings with 17 `Created:` lines, 8 with 8, verified on 8dbe336). Posting the bucket counts on the ticket is the orchestrator's step, so this box stays open until then; the counts are in Technical Notes and in the report.
- [x] AC4 The repo's own CI/gates pass. Evidence on 8dbe336: the full gate in `## Trace`, every lane green, counts equal to the baseline on d2e437b.

From the task brief (this is a published SDK):

- [x] AC5 No published contract doc changes meaning or anchor: `git diff --stat origin/dev...feat/385 -- README.md docs python/README.md typescript/README.md` lists only `docs/decisions.md` and `docs/runbooks.md`. Evidence on 8dbe336: exactly those two files, 91 insertions.
- [x] AC6 The built packages are unchanged: the wheel `RECORD` built from the branch head equals the one built from `origin/dev` (115 rows, sha256 of the sorted rows `b5d9999dd86699960990236925930acf0c046387d28d591338d3fd361849e47b`), and `git diff --stat origin/dev...feat/385 -- typescript python/canvastekk_workflow_sdk` is empty. Evidence on 8dbe336: `RECORD` 115 rows, digest `b5d9999d…`, identical; sdist 114 members, concatenated content `cd2d1fd2…`, identical; zero changed files under `typescript/` or the package.
- [x] AC7 The deletion commit is a pure deletion: `git show --name-status --format= <sha>` is 133 `D` rows under `LEARNINGS/` and nothing else. Evidence: cb0d87c is `133 D` and nothing else.
- [x] AC8 No test reads a deleted path and none is added: `git diff --stat origin/dev...feat/385 -- python/tests typescript/tests` shows only the two docstring edits, and `git diff origin/dev...feat/385 -- python/tests typescript/tests | grep -cE '^\+.*(def test_|it\(|test\()'` is 0. Evidence on 8dbe336: two files, 3 insertions and 3 deletions, zero added or removed test functions.

## Re-validation deltas (ticket vs origin/dev, 2026-12-06)

1. **133 tracked files confirmed**: 132 entries plus `_index.md` (the predecessor epic's binding decision says `_index.md` is never tracked; here it is, and it goes with the directory). Subdirectories: 55 anti-patterns, 32 solutions, 24 patterns, 11 conventions, 10 decisions.
2. **Nothing to remove in `.gitignore` or `opencode.json`.** Neither holds a rule for the directory or an autoinject configuration, and no plugin directory is tracked. A user-scope plugin that injects a manifest of a project's notes is still deployed under `~/.config/opencode/plugins/` and enabled by default; it reads the directory and writes nothing, so with the directory gone it has nothing to inject here. User scope is outside this branch and is reported. The ticket's step 2 reduces there to the repoints.
3. **No tracked copy of the installed replacement skill and no tracked tool-call log** (`.opencode/laya-guard-shadow.jsonl`): the orchestrator's AC-2 exclusion is checked and not needed here. `CHANGELOG.md` has no mention.
4. **No root `AGENTS.md` and no repository-development gate.** The root `AGENTS.md` was removed on 2026-09-29 (`707e16b`, no recorded reason; its content named a skill and a `.dotnet` file that were already gone). The two skills under `.agents/skills/` are product skills for node authors, and `ci-python.yml`'s `skill-mirror-guard` holds them byte-equal to the copy the wheel ships. A promotion into either changes the published wheel, so the recurring rules land in a new root `AGENTS.md`.
5. **Six citations outside `PLANS/` and the directory itself.** Four name the artefact-origin entry: `release-verify/README.md:11`, `release-verify/nodes/python_handler.py:10`, `release-verify/nodes/ts_handler.mjs:13`, and `release-verify/runner.py:405` (an error-message string; `python/tests/test_release_verify.py` does not pin it). Two test docstrings: `python/tests/test_consumer_import_freeze.py:7-8` and `python/tests/test_parity.py:6`, which cites a slug that never had an entry file.
6. **No test reads a deleted path at runtime.** The only hits under `python/` and `typescript/` are the two docstrings.
7. **The task brief and the brief's gate.** CI commands: `ci-python.yml` (`ruff`, `pytest`, the mirror `diff -r`), `ci-typescript.yml` (`tsc`, `eslint`, `vitest`, `build`, `pack-test.sh`), `ci-workflows.yml` (`actionlint`, `scripts/check_action_pins.py`). Python 3.12 and 3.13, Node 24. This repository has `dev` only (no `uat`/`beta`/`prod`), so commits carry `Refs #385`.
8. **Nine entries did not survive a check against the current tree** although their titles read as live rules; they are dropped, not moved (Technical Notes, "Overturned on check").
9. **The base moved during planning.** `origin/dev` advanced from `215a7b7` to `d2e437b` (#393 and #394 added three federation schemas with their readers; two release records). Nothing under the directory changed (still 132 entries plus `_index.md`), nor did `.gitignore`, `opencode.json`, `.github/`, `release-verify/`, `.agents/skills/` or either dependency lock. Three surfaces of this plan did: `docs/decisions.md` gained three entries dated 2026-12-06 (7 in all), `docs/runbooks.md` gained two entries dated 2026-12-06, one of them superseding the 2026-12-05 overload entry (3 in all), and `python/tests/test_parity.py` changed below its docstring, so the line 6 citation is as described. The branch had no commit, so it was fast-forwarded (`git merge --ff-only origin/dev` with zero tracked modifications) and the base wheel was rebuilt.
10. **One pre-existing baseline failure, not caused by the directory.** On untouched `dev` (`215a7b7`, one-minute load about 80 on 24 cores) the full gate gave: Python 3.12 ruff 0, pytest green; Python 3.13 ruff 0, 2495 passed; TypeScript `tsc`, `typecheck:tests`, `eslint`, `build`, `pack-test.sh` green; vitest `1 failed | 1475 passed | 1 skipped` — `typescript/tests/output-size.test.ts`, "reports the size of a large inline string without exhausting the scanner", `Test timed out in 5000ms`. Nothing under `typescript/` differed from `dev`. It is the case `docs/runbooks.md` already records ("an overloaded host times out TypeScript tests; wait for load below 50"), first seen on `dev` by #376. It is not fixed here: the file is not touched, the timeout is not raised, and the gate compares against the baseline counts.

## Dependency & Consumer Map

| Node (file/module) | Depends on (must precede) | Consumers (who depends on this) | Change risk |
|---|---|---|---|
| `LEARNINGS/**` (133 files) | nothing imports it | `_index.md` links only within the directory; `PLANS/*.md` cite paths and slugs as history and keep their mentions | Low: delete |
| `python/tests/test_consumer_import_freeze.py:7-8` (docstring) | `docs/decisions.md` entry "The consumer-import freeze is the rename-completeness oracle" | `ci-python.yml` lint-and-test (ruff line length, pytest collection) | Low: docstring only; not in the wheel |
| `python/tests/test_parity.py:6` (docstring) | nothing: the citation is dropped because the docstring already carries the convention | same | Low: docstring only; not in the wheel |
| `release-verify/README.md:11` | `docs/decisions.md` entry "A release-verification leg proves it imported the installed artifact" | readers; `release-verify.yml` path filter | Low: one link |
| `release-verify/nodes/python_handler.py:10`, `nodes/ts_handler.mjs:13` (module docstrings) | same entry | `release-verify/runner.py` runs both as subprocesses | Low: comments |
| `release-verify/runner.py:405` (`LegError` message) | same entry | `python/tests/test_release_verify.py` (does not pin the text); the CI job summary and the release report show the message | Low: text only, no branch reads it |
| `docs/decisions.md` | the entries it receives (Phase 2) | `README.md:896` and two workflow comments already link to it; Phase 3 links four more | Low: additive |
| `docs/runbooks.md` | the entries it receives (Phase 2) | readers; the three existing entries stay above (newest) | Low: additive |
| `AGENTS.md` (new) | nothing | every agent session in this repository (OpenCode and pi load it); `ctk init --agents-md` run at the repository root would append its routing block to it (`_write_agents_md`, `__main__.py:639`) | Medium: new instruction surface; its own commit |
| `.agents/skills/**` ↔ `python/canvastekk_workflow_sdk/data/skills/**` | untouched | `skill-mirror-guard`, the wheel, `installer/init.mjs:23` | None: not edited |
| `.gitignore`, `opencode.json`, `.github/workflows/*` | untouched | CI | None: nothing to change |
| Wheel and npm tarball | `python/canvastekk_workflow_sdk/**`, `typescript/**` untouched | consumers pinning by version | None: proved by the `RECORD` comparison (AC6) |

No code edge crosses the deletion: nothing parses the directory, and the one string that names it is an error message.

## Implementation Phases

### Phase 0: Stop writes (verification only)

- [x] **0.1** Prove that nothing tracked instructs a write into the directory: the three write tokens, the `.gitignore` rules, the autoinject configuration and an installed copy of the retired skill.
    — **Why:** the epic retires writes before it retires files; a source that still writes would refill the directory.
    — **Done when:** `git grep -nE '<the three write tokens>' -- . ':!PLANS' ':!LEARNINGS'` prints nothing; `grep -n LEARNINGS .gitignore opencode.json` prints nothing; `git ls-files | grep -c '<the retired skill'"'"'s name>'` is 0.
    — **Consumers affected:** none; no commit.
    — **Done:** verified on d2e437b before any change: no write token outside `PLANS/` and the directory (grep rc 1), nothing in `.gitignore` or `opencode.json` (rc 1), no tracked copy of the retired skill, no tracked plugin or autoinject configuration; nothing to change, so no commit; files: none; fixes: none

### Phase 1: Promote the recurring rules

- [x] **1.1** Create `AGENTS.md` at the repository root with the six rules R1 to R6 (Technical Notes, "Promoted rules") and the pointer at the two memory docs.
    — **Why:** 27 entries carry the same six corrections, given between two and nine times each (R1 seven times, R3 nine). The memory skill's capture rule sends a rule with no owning gate to the repository's `AGENTS.md`; the bundled skills are excluded because they ship in the wheel.
    — **Done when:** `AGENTS.md` exists with the headings `R1` to `R6` and `## Memory`; `git grep -n 'LEARNINGS' -- AGENTS.md` prints nothing, and so does a search of the file for the ticket's three write tokens; every code identifier named in the file (function, class, test class, file, flag) resolves in the tree under that name (`git grep -w` each), because a source entry can carry a name that a later rename removed; every clause of every rule has a row in Technical Notes, "Promoted rules and their evidence"; `diff -r .agents/skills python/canvastekk_workflow_sdk/data/skills` is empty.
    — **Consumers affected:** every agent session in this repository; nothing packaged.
    — **Done:** `AGENTS.md` created at the repository root (116 lines): a Memory section pointing at the two docs and six rules, R1 to R6; no mention of the directory and no write token; every backticked token resolves in the tree or is notation (a YAML key path, a glob, a dict-key notation) or a deliberate counter-example (`node:async_hooks`), and one shorthand path was corrected to `python/canvastekk_workflow_sdk/data/templates/` before the commit; mirror `diff -r` empty; no test enumerates the repository root; files: AGENTS.md, PLANS/PLAN-385.md; fixes: none

### Phase 2: Land the survivors in the two docs

- [x] **2.1** Add ten decision entries to `docs/decisions.md` (D-A to D-K in Technical Notes, "Entries created"), each with its original `Created:` date, placed below the existing entries so dates run newest first.
    — **Why:** they are choices with a reason that still hold and are recorded nowhere else; two of them (D-A, D-B) are the target of the citations Phase 3 repoints.
    — **Done when:** `grep -c '^## ' docs/decisions.md` is 17 (7 existing plus 10); every `## ` heading is followed by a `Created: YYYY-MM-DD` line (`grep -A1 '^## ' docs/decisions.md | grep -c '^Created: '` is 17); the `Created:` dates are non-increasing from top to bottom; `git grep -n 'LEARNINGS' -- docs/decisions.md` prints nothing; every function, class, constant, file and command flag named in the ten new entries resolves in the tree under that name.
    — **Consumers affected:** readers of `docs/decisions.md`; `README.md:896` links to the file, not to an entry.
    — **Done:** ten decision entries appended below the seven existing ones (D-A to D-K, `Created:` 2026-09-25 to 2026-12-05): 17 headings and 17 `Created:` lines, dates non-increasing from top to bottom; no mention of the directory; every function, class, constant, file and flag named resolves in the tree (the tokens that do not are a FastAPI class the SDK does not use, bare module file names that exist under the package, or host paths); the seven existing entries are byte-identical, the file's prefix equals HEAD; files: docs/decisions.md, PLANS/PLAN-385.md; fixes: none
- [x] **2.2** Add five runbook entries to `docs/runbooks.md` (RB-A to RB-E), same rules for date and order; the three existing entries (two dated 2026-12-06 and the superseded 2026-12-05 one) stay above them, untouched.
    — **Why:** eleven entries describe environment incidents with a fix that a later session needs before debugging the same symptom.
    — **Done when:** `grep -c '^## ' docs/runbooks.md` is 8 (3 existing plus 5); `grep -A1 '^## ' docs/runbooks.md | grep -c '^Created: '` is 8; the first new heading sits below the `Superseded-by:` entry; dates non-increasing from the first entry to the last; no mention of the deleted directory; every function, file, flag and message named in the five new entries resolves in the tree under that name.
    — **Consumers affected:** readers of `docs/runbooks.md`.
    — **Done:** five runbook entries appended below the `Superseded-by:` entry (RB-A to RB-E, `Created:` 2026-10-12 to 2026-11-30): 8 headings and 8 `Created:` lines, dates non-increasing from the first entry to the last; no mention of the directory; every function, file, flag and message named resolves in the tree or is a host path or the git-cliff action's own `run.sh`; the three existing entries are byte-identical, the file's prefix equals HEAD; RB-C carries the first-hand poetry sentence recorded in `## Trace`; files: docs/runbooks.md, PLANS/PLAN-385.md; fixes: none

### Phase 3: Repoint the six citations

- [x] **3.1** Replace the four citations under `release-verify/` with a reference to the decision entry D-A (a relative link in `README.md`, a plain reference in the two handler docstrings and in the `runner.py` message).
    — **Why:** after Phase 4 they name a file that no longer exists; the decision entry holds the same fact and its reason.
    — **Done when:** `git grep -n 'LEARNINGS' -- release-verify` prints nothing; `python -m poetry run pytest -q tests/test_release_verify.py` is green; `python -m py_compile release-verify/runner.py release-verify/nodes/python_handler.py` exits 0 and `node --check release-verify/nodes/ts_handler.mjs` exits 0.
    — **Consumers affected:** `release-verify.yml` and the publish job show one reworded error line; `python/tests/test_release_verify.py`.
    — **Done:** the four citations now name the decision entry in `docs/decisions.md` (a relative anchor link in `README.md`, the entry's title in the two handler docstrings, the file name in the `runner.py` message); `git grep` over `release-verify/` prints nothing; `test_release_verify.py` 50 passed; `py_compile` on the two Python files, `node --check` on the handler and `ruff check` on `release-verify/` exit 0; 4 files, 6 insertions and 4 deletions, comments and one message string only; files: release-verify/README.md, release-verify/nodes/python_handler.py, release-verify/nodes/ts_handler.mjs, release-verify/runner.py, PLANS/PLAN-385.md; fixes: none
- [x] **3.2** Repoint the `test_consumer_import_freeze.py` docstring to the decision entry D-B and drop the dangling citation in `test_parity.py`.
    — **Why:** the first names an entry that Phase 4 deletes; the second names an entry that never existed, and its docstring already states the convention and the reason.
    — **Done when:** `git grep -n 'LEARNINGS' -- python typescript` prints nothing; `python -m poetry run ruff check tests/test_consumer_import_freeze.py tests/test_parity.py` and both test files are green; the wheel `RECORD` built from this commit equals the base `RECORD`.
    — **Consumers affected:** `ci-python.yml` (path filter `python/**`), `release-verify.yml` (same filter); the wheel is unchanged.
    — **Done:** the freeze suite's docstring names its decision entry in `docs/decisions.md`, and the `test_parity.py` docstring drops a citation to a slug that never had a file (its own text already states the convention and the reason); `git grep` over `python/` and `typescript/` prints nothing; `ruff check` clean and 16 passed on the two files; the wheel built from this tree carries the base `RECORD` (115 rows, `b5d9999d…`), so the package is unchanged; 2 files, 3 insertions and 3 deletions, docstrings only; files: python/tests/test_consumer_import_freeze.py, python/tests/test_parity.py, PLANS/PLAN-385.md; fixes: none

### Phase 4: Delete the directory

- [x] **4.1** `git rm -r LEARNINGS` as one commit of its own (`chore(memory): retire LEARNINGS`), then remove any untracked leftover.
    — **Why:** the procedure requires a pure deletion so the commit is auditable and revertable on its own.
    — **Done when:** `git show --name-status --format= <sha> | awk '{print $1}' | sort | uniq -c` prints one line, `133 D`, and every row starts with `LEARNINGS/`; `git ls-files LEARNINGS | wc -l` is 0; `git status --ignored -- LEARNINGS` prints nothing.
    — **Consumers affected:** `PLANS/*.md` keep their mentions as history (AC-2 excludes them).
    — **Done:** `git rm -r LEARNINGS` committed as cb0d87c: 133 `D` rows, 2,775 deletions, nothing else in the commit; `git ls-files LEARNINGS | wc -l` is 0; no untracked or ignored leftover (`git status --ignored -- LEARNINGS` clean); on that head the ticket's grep prints nothing and the three write tokens remain only in eight pre-existing `PLANS/` files; this tick rides the record commit, because the deletion commit is a pure deletion; files: `LEARNINGS/**` (133 deleted); fixes: none

### Phase 5: Gate and record

- [x] **5.1** Run the full gate on the branch head (gate contract in Technical Notes), append the `GATE` line to `## Trace`, tick this PLAN, and push.
    — **Why:** AC4 and AC6 need evidence from the final tree, and the memo must name a commit whose tree was gated.
    — **Done when:** every gate command in Technical Notes, "Gate contract", exits 0 on the head, with one recorded exception: a vitest case that times out under host load is re-run alone on the unchanged tree and passes (the runbook entry for that case); the test counts on the head equal the baseline counts on the same base, plus or minus nothing, since no test is added or removed; the wheel `RECORD` from the head equals the base `RECORD`; AC1 to AC8 each print their expected output on the head; a `GATE <sha> tier=full` line names the last content commit.
    — **Consumers affected:** the orchestrator's Step 10 reads the memo line.
    — **Done:** full gate run twice, on cb0d87c and again on 8dbe336 after the review fix, every lane green both times with the same counts (TypeScript 46 files and 1671 passed, `tsc`, `typecheck:tests`, `eslint`, `build`, `pack-test.sh`; Python 2683 passed and `ruff` clean on 3.12 and on 3.13; mirror guard, action pins, actionlint); the wheel `RECORD` and the sdist members from `git archive HEAD` equal the base; AC1, AC2 and AC4 to AC8 hold on 8dbe336, and AC3's posting clause is the orchestrator's; the memo names 8dbe336, the last content commit; files: PLANS/PLAN-385.md; fixes: none (no gate was red); one review round, four prose fixes in 8dbe336

## Technical Notes

### Triage (one pass, 132 entries, dates from `git log --diff-filter=A`)

Every entry was read in full; first match wins, in the procedure's order.

| Bucket | Entries | Where they went |
|---|---|---|
| 1 gate-cited | 2 | decision entries D-A, D-B; their six citations repointed in Phase 3 |
| 2 restates a gate, a test or a doc | 9 | dropped; the carrying surface is named below |
| 3 recurring, promoted | 27 | six rules in `AGENTS.md` (R1 7, R2 3, R3 9, R4 5, R5 1, R6 2) |
| 4 runbook | 11 | five entries in `docs/runbooks.md` (RB-A 2, RB-B 1, RB-C 3, RB-D 4, RB-E 1) |
| 5 decision | 10 | eight entries in `docs/decisions.md` (ten source entries; D-E and D-I each take a companion) |
| 6 stale or one-off | 73 | dropped; `git show <deletion>^:LEARNINGS/<path>` recovers each |

Kept entries (50). The slug is the entry's file name without `.md`.

| Created | Bucket | Entry | Destination |
|---|---|---|---|
| 2026-11-29 | 1 | `artefact-smoke-from-source-dir-tests-the-source-tree` | D-A |
| 2026-11-19 | 1 | `consumer-import-freeze-is-rename-oracle` | D-B |
| 2026-11-29 | 5 | `consumer-side-default-outlives-authority-scope` | D-C |
| 2026-12-02 | 5 | `diff-checks-input-and-output-in-opposite-directions` | D-D |
| 2026-09-25 | 5 | `heap-trim-in-finally-not-background-task` | D-E |
| 2026-09-25 | 5 | `finally-side-defensive-helper` | D-E (consequence) |
| 2026-11-28 | 5 | `version-tolerance-bounded-by-shipped-schema` | D-G |
| 2026-09-30 | 5 | `wire-parse-tolerance-loud-seam-on-legacy-removal` | D-H |
| 2026-12-05 | 5 | `jsonschema-dollar-sign-matches-trailing-newline-ajv-does-not` | D-I |
| 2026-12-03 | 5 | `ajv-strict-tuples-and-if-errors-skew-paths` | D-I (consequence) |
| 2026-09-25 | 5 | `repo-skill-mirror-drifts-from-bundled-canonical` | D-J |
| 2026-12-01 | 5 | `release-notes-come-from-squash-subject-only` | D-K |
| 2026-11-29 | 4 | `git-cliff-latest-resolves-to-previous-tag` | RB-A |
| 2026-11-29 | 4 | `regenerated-body-drops-hand-written-tail` | RB-A |
| 2026-11-30 | 4 | `a-local-actionlint-run-without-shellcheck-is-a-false-clean` | RB-B |
| 2026-10-14 | 4 | `full-pytest-needs-fastapi-extra` | RB-C |
| 2026-11-21 | 4 | `uv-run-resolves-global-pytest` | RB-C |
| 2026-12-01 | 4 | `poetry-install-hangs-on-keyring-availability` | RB-C |
| 2026-10-12 | 4 | `local-red-ci-green-means-env-drift` | RB-D |
| 2026-11-27 | 4 | `sdk-worktree-pytest-pythonpath-shadowing` | RB-D |
| 2026-12-03 | 4 | `pythonpath-tree-comparison-resolves-cwd-first` | RB-D |
| 2026-12-05 | 4 | `mutation-check-before-trusting-a-green-suite` | RB-D (pitfall) |
| 2026-11-11 | 4 | `deploy-seam-calls-need-bounded-retry` | RB-E |
| 2026-09-25 | 3 | `incomplete-deprecation-sweep-in-docs` | R1 |
| 2026-09-25 | 3 | `vocabulary-rename-overapplies-to-doc-examples` | R1 |
| 2026-10-14 | 3 | `installed-tool-env-contracts-invisible-to-invoker-greps` | R1 |
| 2026-11-19 | 3 | `string-literal-attribute-access-survives-rename-sweeps` | R1 |
| 2026-11-19 | 3 | `rename-sweep-must-exclude-dependency-trees` | R1 |
| 2026-11-20 | 3 | `ci-publish-steps-consume-deprecated-aliases` | R1 |
| 2026-11-20 | 3 | `deprecation-search-must-classify-guard-fixtures` | R1 |
| 2026-10-11 | 3 | `py-ts-sdk-changes-sweep-root-readme` | R2 |
| 2026-10-14 | 3 | `shipped-docs-must-verify-cli-surface` | R2 |
| 2026-10-07 | 3 | `tightened-gate-updates-its-equivalence-claim` | R2 |
| 2026-09-29 | 3 | `parity-port-must-widen-wire-schema` | R3 |
| 2026-10-07 | 3 | `manifest-field-three-producer-rule` | R3 |
| 2026-10-07 | 3 | `host-only-manifest-fields-payload-exclusion` | R3 |
| 2026-10-07 | 3 | `validator-loop-must-cover-new-slug-fields` | R3 |
| 2026-10-07 | 3 | `widened-wire-field-needs-producer-wiring` | R3 |
| 2026-10-11 | 3 | `additive-field-crosses-extra-forbid-rides-freeform-dict` | R3 |
| 2026-10-22 | 3 | `mirror-schema-shape-fix-input-output-sides` | R3 |
| 2026-11-03 | 3 | `sibling-module-bypasses-shared-auth-fn` | R3 |
| 2026-11-29 | 3 | `repeated-field-variant-blinds-consumer-guards` | R3 |
| 2026-09-29 | 3 | `ts-method-syntax-bivariance-additive-widening` | R4 |
| 2026-10-07 | 3 | `version-stamp-tests-import-version-constant` | R4 |
| 2026-11-29 | 3 | `next-version-literal-as-unknown-fixture` | R4 |
| 2026-12-01 | 3 | `vitest-files-outside-tsc-gate-hide-type-errors` | R4 |
| 2026-12-05 | 3 | `zod-transform-on-optional-field-makes-key-required` | R4 |
| 2026-09-29 | 3 | `tsup-dts-node-prefix-builtin-import-fails` | R5 |
| 2026-09-25 | 3 | `ci-workflow-defaults-working-directory-leaks-into-new-jobs` | R6 |
| 2026-09-28 | 3 | `pick-gate-working-directory-override` | R6 |

Bucket 2, with the surface that already carries the rule: `consumer-gate-strict-on-sdk-warnings-breaks-on-new-warnings` (`README.md:165`; the bundled patterns skill, "Check it"); `public-repo-cannot-call-private-reusable` (`docs/decisions.md`, the in-repo tagger entry); `hand-typed-action-pin-fails-every-run-at-setup` (`scripts/check_action_pins.py`, `ci-workflows.yml`); `release-bump-script-misses-new-version-leaf` (`python/tests/test_bump_versions.py`); `py-ts-feature-parity-same-change` (`README.md:12`); `cross-language-parity-guard-scoped-to-mirror-modules` (the `test_parity.py` docstring); `wired-input-comparison-and-copy` (the bundled patterns skill); `x-api-key-slot-token-semantics` (`docs/NODE-TOKEN-CONTRACT.md`); `release-intent-fails-closed-on-label-lookup` (`README.md`, "Fail-closed, always").

Overturned on check (bucket 6, although the title reads as a live rule): `stacklevel-blames-router-not-node-package` (the legacy upload warning it describes no longer exists); `dispatch-payload-environment-overrides-receiver-branch` and `dependabot-missing-secret-app-token-fallback` (the cross-repo dispatch and the pick-runner jobs were removed); `fixed-tmp-paths-on-shared-runner-pool` and `selfhosted-exit127-toolcache-triage` (GitHub-hosted runners only since #369); `poetry-2x-lock-no-update-default-changes-release-steps` (no lock step remains); `template-runtime-binary-from-transitive-dep` (the Dockerfile template was removed with its skill); `registry-convergence-owned-by-sdk-cli` and `registry-convergence-loops-one-round-per-active-version` (the module docstring and `docs/EXTERNAL-AUTHOR-GUIDE.md` carry both).

Fifteen dropped entries are pipeline process rules that belong to the skills catalog, not to this repository (PLAN ticks, gate-memo commits, rebases, staging, verdict-before-cleanup, stale summaries, review and verification techniques). They are returned as capture candidates with the report; a search of the catalog's `worktree-pipeline-skill` found the rebase, cleanup-after-verdict, "no checks reported" and triggered-run cases already stated there, and the rest not.

### Promoted rules (AGENTS.md) and their evidence

Each clause names its source entries and where the current tree shows it.

| Rule | Source entries | Evidence on origin/dev d2e437b (none of the cited files changed in the move from 215a7b7) |
|---|---|---|
| R1 removal and rename sweeps | the seven R1 entries above | `python/tests/test_bundled_skill_routing.py`; `.github/workflows/release.yml` smoke imports (canonical names since #272); `_map_legacy_vocabulary` in `workflow_node_manifest.py` is the deliberate alias machinery a quoted-string grep is allowed to hit |
| R2 docs move with behaviour | the three R2 entries | `python/tests/test_bundled_skill_routing.py`; `README.md:12`; the usage text in `__main__.py` is the dispatch surface |
| R3 manifest and wire changes have coupled sites | the nine R3 entries | `workflow_node_registry.py:364-399` (`constraints`); `export_workflow_node_manifest` re-adds `node_role`, `retry`, `node_status`, `hard_max_runtime_seconds`; `python/tests/test_registry.py:390` `TestBuildRegistryPayload`; `_reject_dot_segments` tuple with its `None` guard; `typescript/src/node-execution-request.ts:10-29` `slugField`; `_is_file_schema` serves `file_input_fields` and `file_output_fields` |
| R4 tests | the five R4 entries | `typescript/tsconfig.json:18-19` (`include: ["src"]`, `exclude` has `tests`); `tsconfig.tests.json` (three fixtures); `typescript/tests/cli.test.ts:2`, `registry.test.ts:14` import `VERSION`; `python/tests/test_check_result_reader.py:442` uses `2.99.0`, `3.0.0` |
| R5 tsup `dts` | `tsup-dts-node-prefix-builtin-import-fails` | `typescript/src/node-execution-context.ts:3` imports `async_hooks` bare; every `node:fs` import in `typescript/src` is a value import |
| R6 CI working directory | the two R6 entries | `ci-python.yml:21-23` and `ci-typescript.yml:15-17` (workflow-level default); step-level `working-directory` on the heal steps; job-level override on `schema-stability` and `skill-mirror-guard` |

### Entries created

Decisions (`docs/decisions.md`), with original dates. The file holds 7 entries before this change (three dated 2026-12-06, four dated 2026-12-05); the new ones follow them.

| Id | Created | Title |
|---|---|---|
| D-I | 2026-12-05 | A JSON Schema `pattern` is read as ECMA-262 reads it, and the sibling validators still carry the old gap |
| D-D | 2026-12-02 | Manifest inputs and outputs are diffed in opposite directions |
| D-K | 2026-12-01 | Release notes are the squash-merge subjects, so a requirement goes in the pull request title |
| D-A | 2026-11-29 | A release-verification leg proves it imported the installed artifact, not the source tree |
| D-C | 2026-11-29 | An SDK-side output limit applies only when the engine states one |
| D-G | 2026-11-28 | A result body version opens only when that exact version's schema resource ships |
| D-B | 2026-11-19 | The consumer-import freeze is the rename-completeness oracle, and a rename never edits it |
| D-H | 2026-09-30 | A parse boundary admits superseded wire shapes; the domain seam raises the domain error |
| D-E | 2026-09-25 | Post-execution heap trim runs in the endpoint's `finally`, not a BackgroundTask |
| D-J | 2026-09-25 | Repository skills mirror the bundled copy, held equal by a CI guard |

Runbooks (`docs/runbooks.md`): the file holds 3 entries before this change; the five new ones follow the `Superseded-by:` entry. RB-B (2026-11-30) local `actionlint` without shellcheck; RB-A (2026-11-29) a Release shows the previous version's notes, or a corrected body loses its hand-written note; RB-E (2026-11-11) the register step fails on one 502 after an engine deploy; RB-C (2026-10-14) Python tests in a fresh worktree; RB-D (2026-10-12) a green or red run comes from another copy of the package.

RB-C carries one sentence observed first-hand during this run (Phase 5 note in `## Trace`): poetry run with no environment it owns installs through the system interpreter. It is also returned as a capture candidate.

No entry carries a `Superseded-by:` line: none of the ten replaces an existing entry or another new one.

### Gate contract

Run in the worktree's own environments (`python/.venv` for 3.12, `.venvs/…-py3.13` for 3.13, `typescript/node_modules`), with `VIRTUAL_ENV` unset and `TMPDIR` unset:

1. Python 3.12: `python -m poetry run ruff check canvastekk_workflow_sdk/ tests/ scripts/`, then `python -m poetry run pytest -v --cov=canvastekk_workflow_sdk --cov-report=term-missing --cov-report=xml` (`ci-python.yml`).
2. Python 3.13: the same two commands (the other matrix leg).
3. TypeScript: `npx tsc --noEmit`, `npm run typecheck:tests`, `npm run lint`, `npx vitest run --coverage`, `npm run build`, `bash scripts/pack-test.sh` (`ci-typescript.yml`).
4. Repository: `diff -r .agents/skills python/canvastekk_workflow_sdk/data/skills`, `python3 scripts/check_action_pins.py`; `actionlint` only if installed locally.
5. Package identity: `poetry build` on a `git archive` extract of `origin/dev` and of the head; the wheel `RECORD` rows must be identical.
6. The AC commands AC1 to AC8.

A baseline of 1 to 4 runs on the untouched tree first, so a red under host load can be attributed; after the base moved (delta 9) the lanes whose inputs moved (Python 3.12, Python 3.13, TypeScript) ran again on `d2e437b`. A test that times out is re-run alone and both results are recorded; the head's counts are compared with the baseline's on the same base.

Known on the baseline and not this ticket's: the `output-size.test.ts` timeout under load (delta 10).

### Commit plan

Each commit carries `Refs #385`; `AGENTS.md` is its own commit so it can be reverted on its own. A step's tick rides that step's commit (commits 2 to 6), except 4.1: its tick rides commit 8, because commit 7 is a pure deletion.

1. `docs(plan): add PLAN-385.md for #385`
2. `docs(agents): add AGENTS.md with the rules promoted from the memory triage` (Phase 1)
3. `docs(decisions): add ten dated entries from the memory triage` (2.1)
4. `docs(runbooks): add five dated entries from the memory triage` (2.2)
5. `chore(release-verify): point the artifact-origin citations at docs/decisions.md` (3.1)
6. `docs(tests): point two test docstrings at docs/decisions.md` (3.2)
7. `chore(memory): retire LEARNINGS` (4.1, pure deletion)
8. `docs(plan): record the full gate for #385` (5.1)

## Risks & Mitigation

- **Dropped entries hold something still needed.** 82 entries are dropped. Mitigation: every entry was read in full and each title that read as a live rule was checked against the tree (nine overturned on check are named above); every dropped file stays in history at the deletion commit's parent.
- **A promoted rule goes further than its sources.** Mitigation: the clause-to-source-to-code table above; the code review re-checks each clause against its source entry.
- **A new root `AGENTS.md` was not asked for by the ticket.** The ticket asks for promotions and the repository has no gate to receive them; the file holds only the six rules and the memory pointer, in its own commit. `ctk init --agents-md` run at the repository root would append the CLI's routing block to it, as it would to any `AGENTS.md`.
- **The `runner.py` message changes.** One error string loses a citation; no test and no branch read the text; `test_release_verify.py` is run in 3.1.
- **CI jobs the brief cannot run locally.** `release-verify.yml` compares against the latest release in CI; locally only its unit tests run. `actionlint` runs in `ci-workflows.yml`; no workflow file changes.
- **Host load.** Load average was about 80 on 24 cores when the first baseline ran and one vitest case timed out; `docs/runbooks.md` already records the case and its handling (wait for a one-minute load below 50, re-run the unchanged command; never raise the timeout). A timeout is re-run alone and both results are recorded.
- **The base moves again before the pull request.** A branch that adds to either memory doc conflicts only at the top of that file, where both entries are kept, newest first; a change under the directory itself would need the triage redone for the new entries only (`git diff --name-status d2e437b origin/dev -- LEARNINGS`).
- **Stale branches that would re-create the directory.** Two remote branches not on `dev` by commit, `origin/docs/learnings-visibility` and `origin/feat/DA-3160`, carry only entries that already reached `dev` through other commits (`public-repo-cannot-call-private-reusable`, `fixed-tmp-paths-on-shared-runner-pool`, `pick-gate-working-directory-override`) plus an `_index.md` edit. Merging either after Phase 4 would add files under `LEARNINGS/` again. They are not touched here; the report names them for the orchestrator. No other branch off `dev` touches a file of this plan (`feat/388` has no commit).

## Trace

- 2026-12-06 Step 6: PLAN drafted on origin/dev 215a7b7. Triage: 132 entries read in full; 2 gate-cited, 9 restating a gate, 27 recurring, 11 runbook, 10 decision, 73 stale. Base wheel from `git archive origin/dev python`: 113 `RECORD` rows.
- 2026-12-06 Baseline gate on 215a7b7 (untouched tree, one-minute load about 80): Python 3.12 ruff 0 and pytest green; Python 3.13 ruff 0, 2495 passed; TypeScript `tsc`, `typecheck:tests`, `eslint`, `build`, `pack-test.sh` green; vitest `1 failed | 1475 passed | 1 skipped` (`typescript/tests/output-size.test.ts`, "reports the size of a large inline string without exhausting the scanner", timed out at 5000 ms); mirror guard, action pins and actionlint green. Pre-existing, unrelated to the directory, not fixed.
- 2026-12-06 Base moved to d2e437b before the first commit (delta 9): branch fast-forwarded with zero tracked modifications; nothing under the directory changed; base wheel rebuilt: `canvastekk_workflow_sdk-0.54.0-py3-none-any.whl`, 115 `RECORD` rows, sha256 of the sorted rows `b5d9999dd86699960990236925930acf0c046387d28d591338d3fd361849e47b`.
- 2026-12-06 Baseline gate on d2e437b (untouched tree; only the lanes whose inputs moved were re-run, one-minute load 32 falling to 10): TypeScript `tsc`, `typecheck:tests`, `eslint` green; vitest 46 files, 1671 passed, 0 failed, 0 skipped; `build`, `pack-test.sh` green. Python 3.12 ruff 0, 2683 passed, 54 warnings; Python 3.13 ruff 0, 2683 passed, 54 warnings. The case that timed out on 215a7b7 was then run alone on the unchanged tree: 15 passed in 1 s. The gate compares the head against these counts.
- 2026-12-06 Environment note, first-hand (the last sentence of runbook entry RB-C). A `poetry install` run with no environment poetry owns (`virtualenvs.create=false`, `VIRTUAL_ENV` unset) resolved to the system interpreter and installed through `/usr/bin/python3.12 -m pip` into `~/.local/lib/python3.12/dist-packages`, a directory that is not on the interpreter's `sys.path` and already held earlier runs' leftovers, and rewrote eight console scripts in `~/.local/bin` (`coverage`, `coverage3`, `coverage-3.12`, `fastapi`, `httpx`, `py.test`, `pytest`, `ruff`). Six removals of apt-installed packages were refused by PEP 668, so the system packages were not touched; `~/.local/lib/python3.12/site-packages`, the real user site, was not written; the `pytest` and `httpx` scripts resolve from it as before; `coverage` and `fastapi` were not importable by that interpreter before or after; `ruff` was not a uv tool. The prior bytes of the eight scripts cannot be recovered. Nothing under `~/.local` was changed by hand afterwards; the incident is reported to the orchestrator. From then on every install went to an environment inside the worktree (`POETRY_VIRTUALENVS_IN_PROJECT=true` for 3.12, `POETRY_VIRTUALENVS_PATH` under the worktree for 3.13), and a file-time scan confirmed zero writes outside the worktree for both.
- 2026-12-06 Phase 0.1 on d2e437b: no write token outside `PLANS/` and the directory (grep rc 1), nothing in `.gitignore` or `opencode.json` (rc 1), no tracked copy of the retired skill, no tracked plugin or autoinject configuration. Nothing to change; no commit.
- 2026-12-06 Step 7, inline. Requirements detection gate skipped: all eight ACs are commands with an expected output. Architecture review (plan atomicity and consumer traversal on the map): one Major, two Minor, one out-of-scope note, all applied or recorded. Major: the plan's control for promoted text (compare each clause with its source entry) cannot catch a name the source itself carried before a rename. The draft of R3 named `build_registry_payload`, a removed public name that `python/tests/test_rename_aliases.py:47` requires to raise `AttributeError`; the live function is `build_workflow_node_registry_payload` (`workflow_node_registry.py:299`). Applied: 1.1, 2.1 and 2.2 now require every named identifier to resolve in the tree. Minor: the commit plan now says where each tick rides (commit 7 stays a pure deletion), and AC8's "no test added" is a countable command. Out of scope, reported: a user-scope note-manifest plugin is deployed and enabled by default; it reads only (delta 2). Traversal: 23 sibling repositories, scanned at their origin head, contain no link into this repository's note directory; `python/tests/test_release_verify.py` reads only the two JSON files under `release-verify/`; nothing outside `release-verify/` parses the synthetic handlers; no test, script or workflow names the directory case-insensitively beyond the six citations.
- 2026-12-06 Step 8, Phase 1: `AGENTS.md` committed as bcf7b4d. Light gate on its tree: lint and typecheck have no target for a markdown file; unit ran the two tests that scan shipped text (`test_bundled_skill_routing.py`, `test_cli_init.py`: 10 passed); the mirror `diff -r` is empty.
GATE bcf7b4d tier=light lint=n.a typecheck=n.a build=- unit=t e2e=n.a
- 2026-12-06 Step 8, Phase 2.1: the ten decision entries committed as b500195. Light gate on its tree: a markdown-only change, so lint, typecheck and unit have no target.
GATE b500195 tier=light lint=n.a typecheck=n.a build=- unit=n.a e2e=n.a
- 2026-12-06 Step 8, Phase 2.2: the five runbook entries committed as 61d07d8. Light gate on its tree: markdown only, no target for lint, typecheck or unit.
GATE 61d07d8 tier=light lint=n.a typecheck=n.a build=- unit=n.a e2e=n.a
- 2026-12-06 Step 8, Phase 3.1: the four repoints committed as f43cb48. Light gate on its tree: `ruff check` on `release-verify/` clean, `node --check` on the handler green, `test_release_verify.py` 50 passed.
GATE f43cb48 tier=light lint=t typecheck=n.a build=- unit=t e2e=n.a
- 2026-12-06 Step 8, Phase 3.2: committed as 6f54b8c. Light gate on its tree: `ruff check` on the two test files clean, 16 passed, and the wheel built from the tree carried the base `RECORD`.
GATE 6f54b8c tier=light lint=t typecheck=n.a build=t unit=t e2e=n.a
- 2026-12-06 Step 8, Phase 4: the deletion committed as cb0d87c (133 `D` rows and nothing else). No code changed, so the light gate had no target; the ticket's grep printed nothing on that head.
GATE cb0d87c tier=light lint=n.a typecheck=n.a build=- unit=n.a e2e=n.a
- 2026-12-06 Step 9, inline code review (`code-review-inline-skill`, checklist `code-review-subagent.md`), round 1 on origin/dev...feat/385 at cb0d87c: 0 Critical, 0 Major, 4 Minor, all of one class, new prose that went further than the note it came from. R1 cited #382 where its source names #373; R3 listed a narrowed or renamed field where its sources cover a new or widened one; R4 omitted the exemption its source states for a version string injected as a constructor argument; D-A carried two rejected alternatives its source never names. All four fixed in 8dbe336. Direct-caller coverage complete: the changed runner message sits in `_boot_node` (one caller, `runner.py:511`, which does not parse it); no runtime path reads the edited docstrings (`__doc__` is never read, no doctest run); the README link's target heading exists and the anchor is its slug. Round 2 on 8dbe336: no finding remains. PLAN atomicity not checked here (Step 7).
- 2026-12-06 Ticket exit gate, full and unconditional (escalation: the last gate of the run, and fixes landed after the first green run). First run on cb0d87c: every lane green, TypeScript 46 files and 1671 passed, Python 2683 passed on 3.12 and on 3.13, mirror guard, action pins and actionlint green, counts equal to the baseline on d2e437b. Re-run after the review fix on 8dbe336 (one-minute load 42 at start): the same counts, every lane green, tree clean afterwards. The wheel `RECORD` and the sdist members from `git archive HEAD` equal the base. AC1, AC2 and AC4 to AC8 hold on 8dbe336.
GATE 8dbe336 tier=full lint=t typecheck=t build=t unit=t(py 2683+2683, ts 1671) e2e=n.a note="ticket exit gate on the review-fix commit; every lane green; counts equal the baseline on d2e437b"

