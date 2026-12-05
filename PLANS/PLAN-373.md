# PLAN: `init --only <skill>` — copy selected bundled skills

**Branch**: feat/373
**Issue**: https://github.com/betekk/canvastekk-workflow-sdk/issues/373
**Base**: dev (`cb089b4`, SDK v1.18.0)

## Acceptance Criteria
- [x] `init --only canvastekk-workflow-sdk-assistant` copies only that skill.
- [x] `init` without the option behaves as today.
- [x] An unknown skill name fails with the list of bundled skills.

## Dependency & Consumer Map
| Node (file/module) | Depends on (must precede) | Consumers (who depends on this) | Change risk |
|---|---|---|---|
| `python/canvastekk_workflow_sdk/__main__.py` — `init` dispatch, `_init_skills`, new `_only_skills` and `_bundled_skills` | none: self-contained CLI module reading the packaged `data/skills/` | `ctk` and `python -m canvastekk_workflow_sdk init` callers; `python/tests/test_cli_init.py`. `test_conformance.py` and `test_main.py` import `main` / `_probe_definition` from this module and never touch the `init` path | Low: additive keyword argument, default `None` |
| `python/tests/test_cli_init.py` | the CLI change | CI `lint-and-test` (Python 3.12 and 3.13) | Low |
| `README.md` § AI Agent Setup | the CLI change | wheel users; `python/README.md:7` links here | Low: docs only |
| `typescript/`, `installer/init.mjs` | not touched | npx installer users | None: the TypeScript CLI has no `init`; installer `add <skill>` is already per-skill |

No cross-module node: nothing outside `__main__.py` imports the `init` path.

## Implementation Phases

### Phase 1: `--only` in the Python CLI
- [x] **1.1** Parse `--only <skill>[,<skill>]` in a new `_only_skills` and pass the names to `_init_skills(..., only=...)`: list the installable bundle once in `_bundled_skills`, reject unknown names with exit 2 before any copy, and skip unselected skills in the copy loop
    — **Why:** every later step and both acceptance tests need the option to exist; the bundle list must be computed once so the unknown-name check and the copy loop cannot disagree
    — **Done when:** `init --only canvastekk-workflow-sdk-assistant` creates exactly `.agents/skills/canvastekk-workflow-sdk-assistant/SKILL.md`; `init --only no-such-skill` exits 2 with both bundled names on stderr and creates nothing; the no-option scenarios of the `init` snapshot are byte-identical to the `origin/dev` snapshot
    — **Consumers affected:** `ctk` / `python -m canvastekk_workflow_sdk init` callers (new optional flag only); `test_cli_init.py`
    — **Done:** Added `_bundled_skills` (one installable list) and `_only_skills` (flag parsing, exit 2 on a missing value); `_init_skills` takes `only=`, rejects unknown names with exit 2 before the copy loop and skips unselected skills; files: python/canvastekk_workflow_sdk/__main__.py; fixes: none
- [x] **1.2** Pin the acceptance criteria in `python/tests/test_cli_init.py`: AC1 with `--only` as a single name and as a comma list, AC3 with an unknown name alone and mixed with a known one (nothing written); AC2 stays pinned by the two existing tests in that file
    — **Why:** the three criteria are the definition of done; the mixed known-plus-unknown case is the one that would otherwise copy half the list before failing
    — **Done when:** `.venv/bin/python -m pytest tests/test_cli_init.py` passes with the two new test functions (four cases) and the two existing tests unchanged
    — **Consumers affected:** CI `lint-and-test`
    — **Done:** Two parametrized test functions (single-name / comma-list; unknown-alone / known-plus-unknown) beside the existing two, whose assertions are unchanged and still pin AC2; 6 passed in the file; files: python/tests/test_cli_init.py; fixes: review round 1 routed the two existing tests through the shared `_run_init` helper and renamed the bundled-name helper (`f814647`)
- [x] **1.3** Document the option on the CLI's own surfaces: the module docstring usage line, the `main()` docstring, and the `--help` command line and Options block
    — **Why:** `--help` is the only reference wheel users have without the README; an undocumented flag is undiscoverable
    — **Done when:** `python -m canvastekk_workflow_sdk --help` prints `init [--agents-md] [--force] [--only <skill>[,<skill>]]` and an `--only SKILL` options line; `test_help_flag` in `test_main.py` still passes
    — **Consumers affected:** CLI users reading `--help`
    — **Done:** Usage line in the module docstring and the `main()` docstring, the `--help` command line with its continuation line, and the `--only SKILL` options line; `--help` run by hand and `test_main.py` 35 passed; files: python/canvastekk_workflow_sdk/__main__.py; fixes: none
- [x] **1.4** Commit Phase 1 (code, tests, help text, PLAN ticks 1.1–1.3) as `feat(cli): add init --only to copy selected bundled skills`
    — **Why:** one reversible concern: the option with its tests and its own documentation
    — **Done when:** `git show --stat HEAD` lists `__main__.py`, `test_cli_init.py` and this PLAN only
    — **Consumers affected:** none
    — **Done:** Commit `feat(cli): add init --only to copy selected bundled skills` on `feat/373` with exactly those three files; files: PLANS/PLAN-373.md; fixes: none

### Phase 2: User docs
- [x] **2.1** Document `--only` in `README.md` § AI Agent Setup beside the existing `init` examples: what it copies, the comma list, exit 2 on an unknown name before anything is written, and that `--agents-md` / `--force` combine with it; commit as `docs(readme): document init --only`
    — **Why:** the README is the documented entry point for wheel users (`python/README.md:7` links here)
    — **Done when:** the Wheel users block shows an `init --only canvastekk-workflow-sdk-assistant` example that was run by hand in a scratch directory, and the sentence about unknown names matches the CLI's exit code and output
    — **Consumers affected:** wheel users reading the README
    — **Done:** README § AI Agent Setup gained two `init --only` examples (single name; comma list with `--agents-md`) and one sentence on the default, the comma list, exit 2 before any write, and the flags that combine with it; all five `init` snippets of the section run with exit 0 in a scratch directory; files: README.md; fixes: none
- [x] **2.2** Correct the bundled-skill list in the same README section: it still names `canvastekk-node-builder`, removed from the SDK in #151, so the documented names must match the list `--only` validates against; commit on its own as `docs(readme): drop the removed canvastekk-node-builder from the bundled-skill list`
    — **Why:** `--only` turns the bundled list into a CLI contract (the error prints it); a README that names a third, non-existent skill contradicts that error; separate commit so the correction can be dropped or cherry-picked on its own
    — **Done when:** `grep -n node-builder README.md` returns only the line 319 prose reference (a dangling pointer in § Deployment that names no bundled section; reported as a follow-up, not touched here), and the § AI Agent Setup table lists exactly the two directories under `python/canvastekk_workflow_sdk/data/skills/`
    — **Consumers affected:** README readers
    — **Done:** Removed `canvastekk-node-builder` from the tree, the table (now "Two bundled skills"), the "How it works" sentence and the Global setup block of README § AI Agent Setup; the table now lists the two directories under `data/skills/`; `grep -n node-builder README.md` returns line 319 only; files: README.md; fixes: none

### Phase 3: Verification and handoff
- [x] **3.1** Differential check: rerun the 13-scenario `init` snapshot on the changed tree and diff it against the `origin/dev` snapshot
    — **Why:** AC2 demands byte-for-byte sameness for the no-option path; a refactor of the copy loop can drift output or file order without any test noticing
    — **Done when:** `diff -r` of the two snapshot directories reports differences only in the `--help` text and the scenarios that pass `--only`; every no-option scenario matches in exit code, stdout, stderr and file hashes
    — **Consumers affected:** none (evidence only)
    — **Done:** Snapshot of the final tree (`59cf216`) against `origin/dev`: the 11 no-option scenarios are byte-identical across command, exit code, stdout, stderr and the file manifest (sha256 and mode); only `--help` and the two `--only` scenarios differ, as intended; files: none; fixes: none
- [x] **3.2** Run the full exit gate with the CI commands from `ci-python.yml` and `ci-typescript.yml` and record the memo under `## Trace`
    — **Why:** the final pushed SHA must carry a green `tier=full` memo
    — **Done when:** ruff, pytest, both tsc runs, eslint, vitest, tsup build and the pack smoke exit 0; `## Trace` carries the `GATE <sha> tier=full` line
    — **Consumers affected:** Step 10 PR citation
    — **Done:** Exit gate on `59cf216` green: ruff, pytest 1977 passed, `tsc --noEmit` and the tests tsconfig, eslint, vitest 1011 passed, three tsup builds, pack smoke, skill-mirror diff; memo under `## Trace`; files: PLANS/PLAN-373.md; fixes: none
- [x] **3.3** Record the TypeScript parity finding and the follow-ups under `## Decisions` for the PR body
    — **Why:** the ticket asks for parity with the TypeScript side; the finding (no `init` there, installer already per-skill) and the two out-of-scope drifts must be stated, not assumed
    — **Done when:** `## Decisions` names the TypeScript CLI, the installer `add` command and the untouched AGENTS.md template with file references
    — **Consumers affected:** PR reviewer
    — **Done:** `## Decisions` carries "No TypeScript change" (`typescript/src/cli.ts`, `installer/init.mjs`) and a follow-ups list naming the AGENTS.md template, the bundled skills, README line 319 and the installer, each with a file reference; files: PLANS/PLAN-373.md; fixes: none

## Decisions

- **Exit code 2 for a bad `--only` value** (unknown name, missing value, empty list). `init` treats it as a usage error like the other subcommands: `verify --protocol` rejects a value outside its set with exit 2 and a one-line list (the `--protocol` branch of `main()`); `register` and `diff` usage errors exit 2 as well.
- **Fail before any write.** Names are checked against the bundle before the copy loop, so `--only known,unknown` creates nothing. A partial copy followed by a failure would leave the project half-scaffolded.
- **Name handling.** Comma-separated; surrounding whitespace stripped; blanks and duplicates dropped; order-insensitive because output order stays bundle-sorted. Matching is exact after stripping.
- **`--agents-md` and `--force` are unchanged and combine with `--only`.** The AGENTS.md template (`data/templates/AGENTS.md`) is written byte-for-byte as today; it is not filtered by `--only`, because AC2 covers the `--agents-md` path too.
- **Unknown flags stay ignored by `init`.** Today `init --no-such-flag` exits 0 and copies everything; that is left alone (AC2), even though it means a typo in `--only` used to fail silently. The new flag is documented on `--help`.
- **No TypeScript change.** `typescript/src/cli.ts` dispatches `register` and `probe` only: the package has no `init`. The repo-root npx installer (`installer/init.mjs`) is the equivalent and is already per-skill: `add <skill>` copies one skill and an unknown name exits 1 with `skill not found: <name>` and `available: <list>` (`installer/init.mjs:204-207`). Comma lists for `add` are not added: `name` is a single directory argument that the version router also uses for stamping (`installer/init.mjs:191`).
- **No CHANGELOG edit and no version bump.** `CHANGELOG.md` is generated by git-cliff in the release workflow (`cliff.toml`, `release.yml`); versions are stamped at release, never committed in feature PRs.
- **Tests: one function per acceptance criterion**, beside the existing `init` tests. AC1 is parametrized over the single-name and comma-list forms, AC3 over an unknown name alone and mixed with a known one. AC2 is pinned by the two existing tests plus the Step 3.1 snapshot diff.
- **Follow-ups, out of scope here** (each changes shipped content or another command, so each needs its own ticket):
  - The bundled skills still name `canvastekk-node-builder`, removed in #151. `data/skills/canvastekk-workflow-sdk-assistant/SKILL.md` lines 17, 22, 86 and 174 route node creation to it; `data/skills/canvastekk-node-patterns/SKILL.md` lines 29 and 31 call it a companion (same lines in the `.agents/skills` mirror). An `--only canvastekk-workflow-sdk-assistant` install therefore ships an assistant that points at a skill that is not installed.
  - `python/canvastekk_workflow_sdk/data/templates/AGENTS.md:9` routes "Create a workflow node" to `canvastekk-workflow-sdk-assistant → canvastekk-node-builder`. Editing it changes what `--agents-md` writes, which AC2 keeps byte-for-byte here.
  - `README.md:319` (§ Deployment) points to "the node-builder skill's *Engine Registration* section"; no bundled skill has that section.
  - The npx installer's `add <skill>` takes one name per run; a comma list would change how the version router treats `name` (`installer/init.mjs:191`).

## Technical Notes

- `_bundled_skills(skills_src)` returns `(name, skill_dir)` pairs in the existing `sorted(skills_src.iterdir())` order with the existing predicates (directory, has `SKILL.md`, plain name). `_init_skills` iterates it and keeps its loop body (resolve guard, skip-unless-force, `copy2`, created/skipped bookkeeping) unchanged, so the no-option output order is the same.
- The `init` dispatch in `main()` stays inline (it is three lines today); only `only = _only_skills(args)` is added. `_only_skills` uses the existing `_flag_value` helper, so `--only a,b` and `--only=a,b` both work.
- `_init_skills` gains one keyword-only argument with default `None`; `None` means "copy all", which is the only behaviour that existed before.
- Help text alignment: the command line moves to its own line with the description on a continuation line, the layout `register` already uses; the Options column is 15 characters wide, so `--only SKILL` takes two spaces.

## Risks & Mitigation
- **Default path drifts during the refactor** → Step 3.1 byte-level snapshot diff against `origin/dev` over 13 scenarios (bare, `--agents-md`, `--force`, existing files skipped and overwritten, foreign / marked AGENTS.md, rerun, unknown flag).
- **A missing `--only` value silently installs everything** (today's behaviour for `init --only`) → explicit usage error, exit 2, covered by the Step 3.1 snapshot.
- **README correction in 2.2 reads as scope creep** → own commit and own PLAN step with the reason; the PR body names it.
- **Wheel-installed (zipped) package** → the bundle is still read through `importlib.resources.as_file`, unchanged; only iteration moved into a helper.

## Trace

- Revalidated against `origin/dev` `cb089b4`. Deltas from the ticket text, none affecting the criteria: `canvastekk-node-patterns/SKILL.md` is 1100 lines (ticket: 972); the copy loop is `__main__.py:519-578` and the dispatch `:789-793` (ticket: ~511 and ~767).
- The wheel bundles two skills (`data/skills/canvastekk-node-patterns`, `data/skills/canvastekk-workflow-sdk-assistant`). `README.md` § AI Agent Setup still lists three and `data/templates/AGENTS.md` still routes to `canvastekk-node-builder` (removed in #151). The README is corrected in 2.2; the template is left as is (it is `--agents-md` output) and reported as a follow-up.
- Baseline on the untouched tree: 13-scenario `init` snapshot taken from the worktree and from a `git archive origin/dev` extract; the two are identical. Today `init` ignores unknown flags, so `init --only` and `init --only=x` copy every skill.
- Step 7 requirements gate (zero-reviewer rule, new work): interrogation route. This spawned session has no question channel, so the run proceeds on the Decisions above. Questions with recommended answers, for the orchestrator to override: (1) AC3 "fails" means which exit code and stream? Recommended 2 on stderr, before any write, as `verify --protocol` does. (2) Does AC1's list accept surrounding whitespace and depend on order? Recommended: strip, order-insensitive. (3) Does AC2 "as today" include `--agents-md` output and `init` ignoring unknown flags? Recommended: yes, both byte-identical. (4) Should `--only` filter the AGENTS.md template? Recommended: no, that is `--agents-md` output and AC2 keeps its bytes.
- Step 7 reviewer triage: no cross-module node and no frontend signal, so zero reviewers; the Step 9 code review is the backstop.
- LOG Phase 1 gate escalated to full: `__main__.py` is the `python -m` and `ctk` entry point (critical-area anchor).
- Snapshot after step 1.1, against `origin/dev`: differences only in `--help` and the two scenarios that pass `--only` (`init --only` is now a usage error instead of copying everything; `init --only=x` copies only `x`). Scenarios s01 to s11 (bare, `--agents-md`, `--force`, existing files skipped and overwritten, foreign and marked AGENTS.md, rerun, unknown flag) match in exit code, stdout, stderr and file hashes.
- `GATE b917993 tier=full lint=t(py ruff+ts eslint) typecheck=t(tsc x2) build=t(tsup) unit=t(py 1977+ts 1011) e2e=n.a` (Phase 1; the memo rides the next PLAN-touching commit so it cites a real commit).
- Phase 2 docs check: each `python -m canvastekk_workflow_sdk init …` snippet of README § AI Agent Setup was run exactly as written in a scratch directory; all exit 0 and create the files the section describes.
- `GATE b546461 tier=light lint=n.a typecheck=n.a build=- unit=n.a e2e=n.a` (step 2.1, docs only).
- LOG Full gate: ticket exit gate, runs full unconditionally.
- `GATE 59cf216 tier=full lint=t(py ruff+ts eslint) typecheck=t(tsc x2) build=t(tsup) unit=t(py 1977+ts 1011) e2e=n.a` (ticket exit gate; step 2.2 changed README prose only, so the same tree covers its docs gate).
- Step 9 inline review, round 1, over `origin/dev...feat/373` (4 files): no Critical or Major. Direct-caller coverage complete: `_init_skills` is called only by `main()`, `_bundled_skills` only by `_init_skills`, `_only_skills` only by `main()`; the tests that import `main` exercise the `verify`, `validate`, `probe` and `register` branches, none the `init` branch. Two Minor findings fixed by judgment in `f814647`: the new `_run_init` helper had left two verbatim copies of the same subprocess call in the pre-existing tests, and the test helper `_bundled_skills` shared its name with a different function in the module under test. The pre-existing tests' assertions are unchanged.
- LOG Full gate re-run after the review fix (Phase 9 re-gate rule).
- `GATE f814647 tier=full lint=t(py ruff+ts eslint) typecheck=t(tsc x2) build=t(tsup) unit=t(py 1977+ts 1011) e2e=n.a` (re-gate after review round 1).
- Step 9 review, round 2, on the fixed tree: no finding of Major or higher remains. The module under test did not change in the fix. PLAN atomicity is not checked by the code review. LEARNINGS from the learning gate: two new entries and one existing entry extended with evidence, landed in the trailing `chore(learnings)` commit together with these PLAN lines.
