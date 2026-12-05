# PLAN: Document that an explicit empty `applies_to` widens no limit

**Branch**: `feat/397`
**Issue**: https://github.com/betekk/canvastekk-workflow-sdk/issues/397
**Base**: `dev` (`c3a7c39`)

## Acceptance Criteria

- [x] `docs/CHECK-VERDICT.md` states the absent / empty / listed cases.
- [x] A test pins that `applies_to: []` leaves every limit's tolerance unchanged (add it if none exists).

## Dependency & Consumer Map

| Node (file/module) | Depends on (must precede) | Consumers (who depends on this) | Change risk |
|---|---|---|---|
| `python/tests/test_check_verdict.py`: extend the existing default-case test | `rules_from_inputs` and `verdict_mark_errors` in `python/canvastekk_workflow_sdk/check_verdict.py` | Python CI (`.github/workflows/ci-python.yml`) | Low: test coverage only |
| `docs/CHECK-VERDICT.md`: ownership, mark table and tolerance prose | `rules_from_inputs`, `verdict_mark_errors` and `judge`; Phase 1 pins the three cases | Check-node and definition authors, including those directed here by SDK manifest and node errors, SDK source references, `docs/RESULT-FILE.md:68`, and `schemas/result-body/README.md:6` | Low: documents behaviour that already ships |
| Release | Nothing version-bearing changes | `.github/workflows/reusable-release.yml` | None: `docs/` and `python/tests/` are in neither artifact (`python/pyproject.toml` packages only `canvastekk_workflow_sdk`; `typescript/package.json` ships `dist` only). Docs-only PR #396 carried no release label |

The guide and the tests depend on the same Python implementation. No production
caller consumes either changed file at runtime.

## Code evidence (Step 5)

`git grep -n applies_to -- python/ typescript/` finds the key only in
`python/canvastekk_workflow_sdk/check_verdict.py` and
`python/tests/test_check_verdict.py`.
TypeScript rolls up existing verdicts (`typescript/src/check-verdict.ts:73-88`)
but does not judge readings
(`typescript/src/check-verdict.ts:4-8`: "The verdict step itself (`judge`,
`CheckNodeBase`) is Python-only for now"; the `TypeScript` section of
`docs/CHECK-VERDICT.md`, `:149-153` at `c3a7c39`).
There is no TypeScript `rules_from_inputs` twin, so the two languages cannot
disagree and no TypeScript test is due.

| `applies_to` | `verdict_mark_errors` (manifest) | `rules_from_inputs` (run) |
|---|---|---|
| absent | widens every numeric `LIMIT` of the check (`check_verdict.py:339-340`) | same (`:450-457`); a `WARNING_LIMIT` is not widened |
| explicit `[]` | accepted: `all()` over an empty list holds (`:341-342`) | registers no target (`:458-459`); limits keep any separately assigned tolerance, or `0` if none (`:487`) |
| a list | each name must be a numeric `LIMIT` or `WARNING_LIMIT` of the same check (`:335-337`, `:343-347`) | exactly those limits (`:458-459`) |

Run on this worktree (`c3a7c39`) with its own `.venv`, limits `lo` (`LIMIT`
`GTE`), `hi` (`LIMIT` `LTE`), `warn` (`WARNING_LIMIT` `LTE`) and a tolerance
of 2: absent gives `lo 2, hi 2, warn 0`; `[]` gives `0, 0, 0`;
`["hi", "warn"]` gives `lo 0, hi 2, warn 2`; `verdict_mark_errors` returns
`[]` for all three. The guide's example below judges 3 mismatches FAIL with
`[]` (`limits_used` tolerance 0) and PASS when `applies_to` is absent
(tolerance 5).

## Implementation Phases

### Phase 1: Pin the behaviour beside the code

- [x] **1.1** Extend the default-case test in `python/tests/test_check_verdict.py` to pin all three `applies_to` cases.
    — **Why:** A guide statement with no test behind it can drift. The existing tests pin the absent case and one listed case only; none pins `[]`.
    — **Done when:** A parametrized test asserts the tolerances of two `LIMIT`s and a `WARNING_LIMIT` for an absent, empty, and listed `applies_to`, with `verdict_mark_errors` returning `[]` for each.
    — **Consumers affected:** Python CI. TypeScript has no judging twin, so no TypeScript test.
    — **Done:** Covered all three marks and the exact tolerances of all three limits; files: `python/tests/test_check_verdict.py`; fixes: none.

### Phase 2: State the three cases in the guide

- [x] **2.1** Document the three `applies_to` cases and their ownership in `docs/CHECK-VERDICT.md`.
    — **Why:** The row names only the default, so an author cannot tell an explicit `[]` from a missing key, and beside a count limit the two give different verdicts.
    — **Done when:** `docs/CHECK-VERDICT.md` states absent, `[]` and a list in the `applies_to` row and in a `Tolerances` section that names who decides (the definition author), what the platform enforces, the run-time shape of each case and the millimetre-filter example; every behavioural sentence matches a row of the evidence table.
    — **Consumers affected:** Check-node authors and the SDK error messages that point to the guide. No code, schema or package.
    — **Done:** Documented all three cases and the owner split, and verified the federation example with `judge`; files: `docs/CHECK-VERDICT.md`; fixes: none.

## Technical Notes

- No test reads `docs/CHECK-VERDICT.md` (`git grep -n CHECK-VERDICT -- python/tests typescript/tests` is empty). The guide's example was checked directly with `judge`.
- An explicit `null` reads as absent in both functions (`check_verdict.py:339`, `:450`). The guide states the three cases the ticket names and does not document `null`.
- Owner principle (comment on betekk/canvastekk-tracker#4429): the definition author decides how a tolerance relates to the verdict; the platform enforces the result format at `__end__` and the verdict presentation bands. The guide explains what the SDK does with the declared `applies_to`.
- AGENTS.md R2 (`git grep -n applies_to -- README.md python/README.md typescript/README.md docs`): under `docs/` the key appears only in `docs/CHECK-VERDICT.md`.
- Release labels: none (see the Consumer Map).

## Risks & Mitigation

- The guide over-claims. Mitigation: every behavioural sentence traces to a row of the evidence table, and each case has a test.
- Host load (runbook: TypeScript tests time out above a one-minute load of 50). Mitigation: the gate script records each exit code and starts vitest only below that load.

## Trace

- Step 5: re-read #397 against `c3a7c39`. Both premises hold (`docs/CHECK-VERDICT.md:35` at `c3a7c39` names only the default; `rules_from_inputs` widens nothing for `[]`). Deltas: TypeScript has no judging twin, so "each language that implements judging" is Python only; the repo pins no doc examples, so the ticket's optional doc-pinned test does not apply; a listed `applies_to` may name a numeric `WARNING_LIMIT` while the absent default never widens one, which the text must not contradict. The ticket is not stale and was not edited.
- Skills: the loader rejected `betekk-worktree-pipeline-skill`; read its installed `SKILL.md` and phase references directly. No CodeGraph index in this worktree; verified source and consumers with `git grep` and direct reads.
- Environment: `python/.venv` built from `poetry.lock` with CI's flags (`poetry install --no-interaction -E fastapi`, Python 3.12), target verified at `<worktree>/python/.venv`; `npm ci --legacy-peer-deps` in `typescript/`. Baseline `tests/test_check_verdict.py`: 103 passed.
- Step 7 requirements detection: two criteria triggered interrogation. Source and existing tests resolve the scope: the guide must cover valid named warning limits; only Python needs the regression, and the ticket does not require a test that reads the guide. No acceptance criteria changed.
- Step 7 inline architecture review: the consumer map crosses the guide, tests and Python verdict code. The SDK links and docs referring to the guide stay valid, and `CheckNodeBase.judge_readings` passes the resolved rules to `judge` (`python/canvastekk_workflow_sdk/check_node_base.py:143-151`). The Step 5 probe confirmed the rule and verdict behaviour with the real SDK. No architecture findings or requirements gaps; added the doc links to the consumer map.
- Phase 1 light checks: scoped Ruff, both TypeScript typechecks, and 105 focused Python tests passed.
- `GATE 71671e2 tier=light lint=t typecheck=t build=- unit=t e2e=-`
- LOG Phase 2: ticket exit requires the full gate. End-to-end browser tests do not apply to the guide and Python unit test.
- TypeScript package smoke and the bundled skill mirror diff passed. All 15 recorded commands exited zero. Local runtimes: Python 3.12 and Node 24.

GATE f150df5 tier=full lint=t(py ruff+ts eslint) typecheck=t(tsc x2) build=t(tsup) unit=t(py 2685+ts 1671) e2e=n.a

- Step 9 inline review of `origin/dev...feat/397`: the Python test is collected by pytest and has no direct callers; the guide's existing links still resolve. No findings or requirements gaps, and no implementation fixes after the full gate. The final plan-only commit records the memo for the gated implementation SHA.
