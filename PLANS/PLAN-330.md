# PLAN: Publish model_check.suggestion result-body schemas (0.2.0 as shipped, 0.3.0)

**Branch**: feat/330
**Issue**: https://github.com/betekk/canvastekk-workflow-sdk/issues/330
**Base**: dev (cut from `35f8fc6`)

## Acceptance Criteria

- [x] AC1 — Both schema files (`schemas/result-body/model_check.suggestion/0.2.0.json` and `0.3.0.json`), examples and drift tests exist in Python and TypeScript; `schemas/result-body/README.md` lists the label.
    — **Done:** Both schemas, two examples, Python drift tests (69) and TypeScript parity tests (27) exist; `schemas/result-body/README.md` lists both files. Proven by the Phase 2 full gate.
- [x] AC2 — Report 431's 0.2.0 suggestion files validate against 0.2.0 (one-off check; no real file is committed); a 0.3.0 example with `requirement` validates; a body with an unknown top-level key fails, in both SDKs.
    — **Done:** 15 of 15 report-431 files validate against 0.2.0 (step 1.7, no real file committed); the 0.3.0 example with `requirement` validates in both SDKs; an unknown top-level key fails under both versions in both SDKs.
- [x] AC3 — Released as an SDK minor: the PR title is a `feat` Conventional Commit with the `minor` label, and it names the consumers (frontend, ifc validator/assembler, CWE), because git-cliff builds the release notes from squash subjects alone.
    — **Done:** The PR is titled `feat(model-check): …` and carries the `minor` label at creation (Step 10a); the subject names frontend, ifc validator/assembler and CWE (step 2.4). The release PR and tag are reported after the merge, not ticked from this tree.

## Dependency & Consumer Map

| Node (file/module) | Depends on (must precede) | Consumers (who depends on this) | Change risk |
|---|---|---|---|
| `schemas/result-body/model_check.suggestion/0.2.0.json`, `0.3.0.json` (new) | nothing | `examples/` (1.2), the README (1.3), the wheel copy (1.4), the TypeScript embed (2.1), both test files | low: new files, nothing on `dev` reads them yet |
| `schemas/result-body/model_check.suggestion/examples/*.json` (new) | the two schemas | both test files | low: new files |
| `schemas/result-body/README.md` (edit) | the two schemas | readers of the schema folder | low: docs |
| `python/canvastekk_workflow_sdk/data/schemas/result-body/model_check.suggestion/**` (new) | the canonical folder | the wheel (`pyproject.toml` already includes `data/**/*`); `model_check_suggestion.py` | low: data copy; step 1.7 lists the built wheel |
| `python/canvastekk_workflow_sdk/model_check_suggestion.py` (new) | the wheel copy | `python/tests/test_model_check_suggestion.py`; later readers (CWE end-of-run check, the generic validate node betekk/canvastekk-tracker#4262) | low: new module, not re-exported from `__init__.py` (mirrors `ifc_consolidation`), so the schema-stability CI job stays off |
| `python/tests/test_model_check_suggestion.py` (new) | the module, the canonical folder | Python CI (`ci-python.yml` runs pytest because `python/**` changes) | low: new file |
| `typescript/src/model-check-suggestion.ts` (new) | the canonical folder | `typescript/src/index.ts` (2.2), `typescript/tests/model-check-suggestion.test.ts`, the npm package | low: new module |
| `typescript/src/index.ts` (edit: one export block) | `model-check-suggestion.ts` | npm consumers; existing root exports untouched | low: additive |
| `typescript/tests/model-check-suggestion.test.ts` (new) | the module, the canonical folder | TypeScript CI | low: new file |

## Implementation Phases

### Canonical step format
- [ ] **N.M** <single atomic action — verb + target + outcome>
    — **Why:** <what this unblocks / why it must precede others>
    — **Done when:** <objective, checkable completion signal>
    — **Consumers affected:** <who depends on this; none if N/A>

### Phase 1: Canonical schemas, examples, README and the Python side

- [x] **1.1** Add `schemas/result-body/model_check.suggestion/0.2.0.json` and `0.3.0.json` (draft-07, `$id` `urn:canvastekk:result-body:model_check.suggestion:<version>`). 0.2.0 is today's body as the validator writes it: `source{project_id>=1, report_id>=1, check_workflow_run_id 1..128, check_workflow_definition_id 1..256}`, `workflow_definition_version` 1..64, `ai{provider 1..64, prompt_overridden boolean}`, `checks[]` minItems 1 of `{check 1..128, suggestions[1..6]{text 1..400, implication 1..400}}`; every object `additionalProperties: false`. 0.3.0 is 0.2.0 plus optional `checks[].requirement` (string 1..128) and a `check` description stating the rule: a `body.checks[].check` key with verdict FAIL in the advised run (contract text, since JSON Schema cannot cross-check files).
    — **Why:** everything else copies, embeds or tests these two files; the bounds come from the validator, the writer and so the binding source.
    — **Done when:** both files parse, `Draft7Validator.check_schema` passes on each, and the only structural differences are the `requirement` property and the two descriptions (AC1).
    — **Consumers affected:** 1.2–1.6, 2.1–2.3.
    — **Done:** `schemas/result-body/model_check.suggestion/0.2.0.json` and `0.3.0.json` written; `Draft7Validator.check_schema` passes on both; a structural diff shows exactly five differences (`$id`, `title`, `description`, the `check` description, `+requirement`); every object with `properties` closes `additionalProperties`; files: schemas/result-body/model_check.suggestion/0.2.0.json, 0.3.0.json; fixes: none
- [x] **1.2** Add `schemas/result-body/model_check.suggestion/examples/two-failed-checks-0.2.0.json` (bare body, two groups whose `check` values are legacy requirement ids, as shipped) and `examples/with-requirement-0.3.0.json` (bare body; `check` is a `body.checks[].check` key, `requirement` the legacy id). Synthetic ids and prose only.
    — **Why:** the tests need a known-good body per version and the ticket asks for an examples folder; the real dev files carry ids and stay out of the repo.
    — **Done when:** the 0.2.0 example validates against 0.2.0 and 0.3.0; the 0.3.0 example validates against 0.3.0 and fails against 0.2.0 (`requirement` unknown); no id from the scratch folder appears in the repo (AC2).
    — **Consumers affected:** 1.6, 2.3.
    — **Done:** `examples/two-failed-checks-0.2.0.json` (two groups, legacy ids as `check`) and `examples/with-requirement-0.3.0.json` (one group with `requirement`, one without) written; the 0.2.0 example validates under 0.2.0 and 0.3.0, the 0.3.0 example validates under 0.3.0 and is refused by 0.2.0 at `checks/0` for `requirement`; 45 real UUIDs, 15 definition ids, 17 check keys and 58 prose strings from the scratch folder, none in the five new files; files: schemas/result-body/model_check.suggestion/examples/*.json; fixes: none
- [x] **1.3** Add two rows for the label to `schemas/result-body/README.md` and update the Copies paragraph.
    — **Why:** the ticket's "the README lists the label".
    — **Done when:** the table names `model_check.suggestion/0.2.0.json` and `model_check.suggestion/0.3.0.json`, and the Copies paragraph names `typescript/src/model-check-suggestion.ts` and `canvastekk_workflow_sdk.model_check_suggestion` (AC1).
    — **Consumers affected:** readers; nothing at build time.
    — **Done:** Two rows for the label added to the table and the Copies paragraph now names `typescript/src/model-check-suggestion.ts` and `canvastekk_workflow_sdk.model_check_suggestion`, plus a short paragraph on 0.2.0 versus 0.3.0; files: schemas/result-body/README.md; fixes: none
- [x] **1.4** Copy the two schemas and two examples byte for byte into `python/canvastekk_workflow_sdk/data/schemas/result-body/model_check.suggestion/` with `cp`, never retyped.
    — **Why:** the wheel ships from this folder and the drift test compares it with the canonical folder.
    — **Done when:** `diff -r` of the two folders prints nothing (AC1).
    — **Consumers affected:** the wheel; 1.5, 1.6.
    — **Done:** Two schemas and two examples copied with `cp`; `diff -r` of the two folders prints nothing; files: python/canvastekk_workflow_sdk/data/schemas/result-body/model_check.suggestion/**; fixes: none
- [x] **1.5** Add `python/canvastekk_workflow_sdk/model_check_suggestion.py` mirroring `ifc_consolidation.py`: `MODEL_CHECK_SUGGESTION_SCHEMA`, `MODEL_CHECK_SUGGESTION_SCHEMA_VERSION_0_2_0`, `MODEL_CHECK_SUGGESTION_SCHEMA_VERSION_0_3_0`, `MODEL_CHECK_SUGGESTION_SCHEMA_VERSIONS`, `ModelCheckSuggestionError`, `load_model_check_suggestion_schema(version="0.3.0")` (cached, unknown version raises, never substitutes) and `validate_model_check_suggestion_body(body, version="0.3.0")` (first error, path-qualified). Not re-exported from `__init__.py`.
    — **Why:** readers need a loader that returns the shipped copy by version.
    — **Done when:** the loader returns the packaged schema for both versions, raises `ModelCheckSuggestionError` on `9.9.9`, and the validator names the path of a first error (AC2).
    — **Consumers affected:** 1.6; later CWE and the generic validate node.
    — **Done:** `model_check_suggestion.py` mirrors `ifc_consolidation.py`: constants, `ModelCheckSuggestionError`, a cached loader that raises on `9.9.9`, and a validator that names the first error's path; not re-exported from `__init__.py`; files: python/canvastekk_workflow_sdk/model_check_suggestion.py; fixes: none
- [x] **1.6** Add `python/tests/test_model_check_suggestion.py`: canonical equals packaged for both versions and `check_schema` passes; every object with `properties` closes `additionalProperties`; every JSON under the canonical folder equals its wheel copy; unknown version refused; examples valid as in 1.2; an unknown top-level key refused by both versions; bounds refused (empty `checks`, 7 suggestions, a 401-char `text`, an empty `implication`, a 129-char `check`, `project_id` 0, a missing `source` key, a non-boolean `prompt_overridden`); `requirement` optional in 0.3.0.
    — **Why:** the drift test is the ticket's deliverable and the bounds lock the validator's limits.
    — **Done when:** `poetry run pytest tests/test_model_check_suggestion.py` passes and `poetry run ruff check` on the two new files is clean (AC1, AC2).
    — **Consumers affected:** Python CI.
    — **Done:** 69 tests in `python/tests/test_model_check_suggestion.py`: canonical equals packaged for both versions, closed objects, every canonical JSON equals its wheel copy, examples, unknown top-level key under both versions, 23 bound refusals under both versions, fields at their limit accepted, `requirement` optional and bounded, a key no run held still validates under 0.3.0; all passing, ruff clean; files: python/tests/test_model_check_suggestion.py; fixes: the first-error test guessed jsonschema's wording (`too short`; it says `should be non-empty`), and the bounds table validated the 0.2.0 example with the default 0.3.0 validator, where `requirement` is a known key; the table now pins the version and runs under both, with `clause_ref` as the key unknown in both
- [x] **1.7** Validate every real 0.2.0 suggestion file of dev report 431 against the shipped 0.2.0 schema with the new validator, then build the wheel and list its contents.
    — **Why:** AC2 names those files, and the LEARNINGS rule says to verify a wheel by unzipping it, never by reading `pyproject.toml`.
    — **Done when:** 15 of 15 bodies validate, 0 fail, the count is recorded in Trace; the built wheel lists the two schemas and two examples under `canvastekk_workflow_sdk/data/schemas/result-body/model_check.suggestion/`; nothing from the scratch folder is staged (AC2).
    — **Consumers affected:** none (evidence only).
    — **Done:** All 15 suggestion files in the scratch folder (header 0.2.0) validate against the shipped 0.2.0 schema, 0 fail, and 15 of 15 against 0.3.0; the built wheel `canvastekk_workflow_sdk-0.54.0-py3-none-any.whl` lists both schemas and both examples under `data/schemas/result-body/model_check.suggestion/`, each byte-identical to the canonical file, and packages `model_check_suggestion.py`; `git status` shows no scratch or `dist/` path; files: none (logs in the session's scratch directory); fixes: none

### Phase 2: TypeScript embed, root export and parity tests (ticket exit gate)

- [x] **2.1** Add `typescript/src/model-check-suggestion.ts`: `MODEL_CHECK_SUGGESTION_SCHEMA`, `MODEL_CHECK_SUGGESTION_SCHEMA_VERSION_0_2_0`, `MODEL_CHECK_SUGGESTION_SCHEMA_VERSION_0_3_0`, `MODEL_CHECK_SUGGESTION_BODY_SCHEMA_0_2_0`, `MODEL_CHECK_SUGGESTION_BODY_SCHEMA_0_3_0` as readonly constants that equal the canonical JSON.
    — **Why:** the npm package embeds schemas as code (the `check-verdict.ts` pattern) and a test pins the embed to the canonical file.
    — **Done when:** the parity test in 2.3 passes against both canonical files (AC1).
    — **Consumers affected:** 2.2, 2.3.
    — **Done:** `typescript/src/model-check-suggestion.ts` holds the label, both version constants and both schemas as readonly constants built from shared `source`, `ai` and `suggestion` sub-schemas, 0.3.0 spread from 0.2.0 with only the `group` replaced; the parity test equals both canonical files; files: typescript/src/model-check-suggestion.ts; fixes: none
- [x] **2.2** Export the five names from `typescript/src/index.ts`.
    — **Why:** the `model_check.check` schemas are reachable from the package root; this mirrors them.
    — **Done when:** `npm run typecheck` passes and the root-export test in 2.3 passes (AC1).
    — **Consumers affected:** npm consumers; additive only.
    — **Done:** One export block added to `typescript/src/index.ts` beside the `check-verdict` exports; `npm run typecheck` exit 0 and the root-export test passes; files: typescript/src/index.ts; fixes: none
- [x] **2.3** Add `typescript/tests/model-check-suggestion.test.ts`: the embed equals the canonical file for both versions; the names are exported from the root; Ajv accepts the 0.2.0 example under both versions and the 0.3.0 example under 0.3.0 only; an unknown top-level key fails under both; `requirement` is optional in 0.3.0; bounds refused (7 suggestions, a 401-char `text`, empty `checks`).
    — **Why:** the ticket's TypeScript drift test; both SDKs must agree on every vector.
    — **Done when:** `npx vitest run tests/model-check-suggestion.test.ts` passes and `npm run lint` is clean on the two new files (AC1, AC2).
    — **Consumers affected:** TypeScript CI.
    — **Done:** 27 tests in `typescript/tests/model-check-suggestion.test.ts`: embed equals canonical for both versions, well-formed draft-07 with distinct ids, root exports, the additive structure of 0.3.0, examples under both versions, `requirement` refused by 0.2.0 at `/checks/0` and optional in 0.3.0, unknown top-level key under both, 16 refusals under both, fields at their limit accepted; `npx vitest run` 27 passed, `npm run lint` exit 0, and a one-off strict `tsc --noEmit` on the test file exit 0 (no CI gate typechecks test files); files: typescript/tests/model-check-suggestion.test.ts; fixes: the first run had 21 lint errors (19 explicit `any`, 2 unused imports; the repo's recommended config forbids both), replaced by a `Body` interface and typed views; the strict check then found `delete` on a required key and a field missing from the `source` type, both fixed
- [x] **2.4** Fix the PR shape for the minor release: a `feat(model-check)` subject that names frontend, ifc validator/assembler and CWE, the `minor` label, and `Part of betekk/canvastekk-workflow-sdk#330` as the ticket reference (no close keyword on a promotion-lane PR).
    — **Why:** AC3 can only be met through the squash subject: git-cliff renders `commit.message` alone and the Release body is that file, so the PR title is the one place the consumers can reach the notes.
    — **Done when:** the `minor` label exists in the repo, the title starts with `feat(`, its length and text are recorded in Trace, and a dry render of `cliff.toml`'s body over the candidate subject shows the consumers; the PR itself is created at pipeline Step 10a and the release PR is reported after the merge (AC3).
    — **Consumers affected:** the release notes; the merge watcher.
    — **Done:** The `minor` label exists (alongside `patch`, `major`, `release`); the title `feat(model-check): publish model_check.suggestion 0.2.0/0.3.0 schemas for frontend, ifc validator/assembler, CWE` parses as `feat` with scope `model-check`, 112 characters, past the usual 72 because the subject is the only path to the release notes; rendered through `cliff.toml`'s body template it reads `- **model-check**: Publish model_check.suggestion 0.2.0/0.3.0 schemas for frontend, ifc validator/assembler, CWE`; the PR is created at Step 10a with `Part of betekk/canvastekk-workflow-sdk#330`; files: none (the PR); fixes: none

## Technical Notes

- **Binding source.** The ifc validator (`apps/python/ifc_model_check_ai_suggestion_validate_http/handler.py`, `origin/dev` `acc16c93`) is the writer, so its bounds win: `MAX_SUGGESTIONS_PER_CHECK = 6`, `MAX_FIELD_CHARS = 400`, `check` at most 128 characters, ids at most 128 and 256, the version at most 64. The frontend Zod reader (`src/lib/actions-v2/model-checker-v2/suggestion-result.ts`, `1088f12fc`) is deliberately loose (50 suggestions, 2000 characters, `.loose()`) and the assembler's `SavedAdvice` (`libs/model_check_report/summary.py`) ignores `ai`; neither writes, so neither widens the schema. The check workflow engine's definition profile (`fastapi_app/registry/definition-profiles/model_check.suggestion.json`, read through the GitHub API) allows the label as a run's result file; the published description names only these four, each checked this session.
- **What `check` means.** All 19 groups in report 431's fifteen files carry a legacy requirement id (each is a key of the advised run's `body.extra.requirements`); only 5 are also a `body.checks[].check` key with verdict FAIL. 0.3.0 states the rule as description text; JSON Schema cannot read the advised file, and the test proves a wrong key still validates.
- **`ai.provider`** is a bounded string, not `const "cls"`: the validator keeps the value in one module constant, and a reader-side contract that pins a data value would refuse a future provider under an unchanged shape. Every shipped file carries `cls`; the description says so.
- **Loader default** is `0.3.0`: every 0.2.0 body is a 0.3.0 body (additive), so the default never rejects a shipped file, while a 0.2.0 default would refuse `requirement`.
- **No root re-export in Python**, mirroring `ifc_consolidation`: `canvastekk_workflow_sdk/__init__.py` is on the schema-stability CI filter, and leaving it untouched keeps that job off.
- **Examples are bare bodies**, like `model_check.check/examples/nested-*.json`, not whole result files.
- **Real files are never committed.** Step 1.7 reads the scratch folder under `/tmp`; the count goes in Trace and the PR body.
- **Release notes** are rendered by git-cliff from squash subjects alone (`cliff.toml` body uses `commit.message`; `reusable-release.yml` publishes that file as the Release body), so the PR title names the consumers and runs past the usual 72-character subject; the PR body cannot reach the notes.
- **Lessons applied.** Gates run bare or with the exit code captured (`pipe-swallows-gate-exit-code`); the memo cites a real ancestor and is never amended (`gate-memo-sha-amend-orphan`); the wheel is verified by listing its zip (`release-bump-script-misses-new-version-leaf`).

## Risks & Mitigation

| Risk | Mitigation |
|---|---|
| The TypeScript embed drifts from the canonical JSON | Parity test with `toEqual` on both versions, as `check-verdict.test.ts` does |
| A reader takes 0.3.0's `check` rule as enforced | The description says the schema cannot check it; a test shows a wrong key still validates |
| A new provider value fails validation | `provider` is a bounded string, not a constant |
| New JSON files miss the wheel | `pyproject.toml` already includes `data/**/*`; step 1.7 lists the built wheel |
| A long squash subject breaks a release step | Nothing in `reusable-release.yml` or `cliff.toml` reads subject length; the bump script validates the tag only |

## Trace

LOG Step 4 CodeGraph: skipped, the `codegraph` CLI is absent though the checkout has `.codegraph`.
LOG Step 4 board Start: not done, the gh token lacks `read:project`/`project` scopes (GitHub has no status field; the transition is the board's).
LOG Step 4 poetry install hung 600 s at "Checking keyring availability" (no secret service on this host; the pipe through `tail` hid it); rerun with `PYTHON_KEYRING_BACKEND=keyring.backends.null.Keyring` and `-E fastapi` as CI does, exit 0; `poetry env info --path` names `canvastekk-workflow-sdk-_oBkFR1q-py3.12`, created for the worktree (the main checkout has no env).
LOG Step 7 requirements detection gate: skip. Three ACs each carry a predicate an implementation can pass or fail, no vague quantifier, no conflicting pair, one reviewer selected.
LOG Step 7 architecture review (inline; skill read from disk after the loader refused it): every Consumer Map node inspected. No file on `dev` names `model_check.suggestion` under `python/` or `typescript/`; the whole-tree scans `test_rename_map.py:148,166` (stem and export names containing `definition`) and `test_scope_rename_parity.py:25` (`scope = "global"` literals) cannot match the planned names; no test snapshots the root export surface; tsup's `src/index.ts` entry bundles the new module; `pack-test.sh` checks two unrelated exports. Atomicity: 11 steps, 0 malformed, ordering matches the map. F1 Minor: the TypeScript side stays a hand-maintained mirror with a parity test although `resolveJsonModule` is on; a JSON import would be a cross-cutting refactor of the existing embeds, out of scope. F2 Minor: a shape change touches three copies, the standing cost of every published schema. F3 Minor applied: the schema description names only consumers checked this session (validator, frontend parser, assembler, engine profile via the API); the ticket's "version on spec.result_file" is not restated. Requirements Gaps, each resolved on a documented default because this run cannot ask: loader default version (0.3.0, additive); `ai.provider` bound (string 1..64, not a constant); consumers reach the release notes only through the squash subject (step 2.4). UI/UX review not selected: no frontend signal.
LOG Phase 1 full-gate escalation: the phase adds result-body schema files and wheel data (critical-area anchor: schema), and `python/**` changes run Python CI.
LOG Phase 1 pre-gate test fixes (2 of 3 used): two tests in the new file were wrong on their first run, the schema was right; see 1.6. `ruff format` applied to the two new files only (the repo enforces `ruff check`; 84 of 114 existing files are format-clean).
GATE 87732a4 tier=full lint=t typecheck=t build=t unit=t e2e=n.a
LOG Phase 2 full-gate escalation: this is the ticket exit gate, and the phase edits the package root export (entry point).
LOG Phase 2 gate fix 1/3 (lint step): 21 eslint errors in the new test file on its first run, 19 explicit `any` and 2 unused imports; the schema constants were right. Rewritten with a `Body` interface, typed views and both version constants used. No rule disabled.
GATE f9d495a tier=full lint=t typecheck=t build=t unit=t e2e=n.a
LOG Phase 2 exit gate also ran CI's pack smoke (`bash scripts/pack-test.sh`, exit 0); e2e n.a: no Playwright, no frontend code.
LOG Inline code review (code-review-subagent checklist): 15 files in origin/dev...feat/330. Direct-caller coverage complete: `model_check_suggestion.py` is imported only by its test; `model-check-suggestion.ts` only by `src/index.ts` and its test; the five root-export names appear once each in `index.ts`. 0 Critical, 0 Major, 4 Minor, none actioned because each is the house pattern the ticket asks to mirror: the loader and validator shape is the third near-copy (`ifc_consolidation.py`, `check_verdict.load_check_body_schema`); `_canonical`, `_packaged` and `_walk` duplicate per-file test helpers; a caller that omits `version` validates a 0.2.0 file under 0.3.0 and so accepts `requirement` (a documented default, the caller should pass the header version); the label constant is named for parity with Python rather than after `CHECK_RESULT_SCHEMA`. Verified beyond the tests: both TypeScript embeds stringify to the canonical files with identical key order. PLAN atomicity not checked here (Step 7 owns it). Requirements Gaps: none new.
LOG LEARNINGS captured (4): poetry hangs at the keyring probe without a secret service (solution); release notes come from squash subjects only (anti-pattern); vitest files sit outside every tsc gate (anti-pattern); a version-sensitive vector passes on a wider default (anti-pattern). `_index.md` left alone, as the #323 commit did.
