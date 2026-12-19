# PLAN: point_cloud_check.check 3.0.0 — a minimal result structure with no statistics

**Branch**: feat/419
**Issue**: https://github.com/betekk/canvastekk-workflow-sdk/issues/419
**Base**: dev (`0066768`, the tree v1.26.0 was cut from)

## Ticket re-validation against origin/dev (2026-12-19)

The ticket was read with `gh issue view -R betekk/canvastekk-workflow-sdk 419`
and checked against `origin/dev` at `0066768`.

| Ticket statement | Evidence on origin/dev | Verdict |
|---|---|---|
| 2.0.0 and 2.1.0 require a statistics block on every element and surface | `schemas/result-body/point_cloud_check.check/2.0.0.json:295` (`deviation_extra` requires `points, mean_mm, std_mm, rms_mm, p50_mm, p95_abs_mm, max_abs_mm, histogram`) and `:258` (`surface_stats` requires `surface_index, area_m2, points, mean_mm, p95_abs_mm, histogram`). `diff 2.0.0.json 2.1.0.json` shows three hunks (`$id`, `title` and the description together; the `files` description; the `format` enum). Both carry the block. | Holds |
| Every object is closed, so a check cannot add a key | Every `type: object` that has `properties` outside `if`/`then` carries `additionalProperties: false`; `python/tests/test_point_cloud_check.py:139-142` pins it | Holds |
| The file-level summary carries statistics | `2.0.0.json:641-687`: `p95_abs_deviation_mm`, `max_abs_deviation_mm`, `max_deviation_mm`, `pass_rate`, `points_*`, `coverage_share` and the element and surface counts | Holds; the keys are optional there, not required |
| p95 is computed wrongly (point-cloud-app#699) | betekk/canvastekk-point-cloud-app#699 is open: "Remove PCC result statistics and the broken p95 helper" | Holds; the calculation is not re-derived here and is out of scope |
| v1.26.0 is taken, so the release is v1.27.0 | `e66f6f2 chore(release): v1.26.0 (#418)`; GitHub Release v1.26.0 was published 2026-12-18T21:17Z and is `Latest` | Holds; the next minor is v1.27.0 |
| Parent epic tracker#4415 | betekk/canvastekk-tracker#4415 "LAZ result layers for PCC checks" is open | Holds |

The ticket holds as corrected. It leaves seven points open; each takes the
default below. Every one is inside the ticket's latitude and is reversible
before the release (none changes a released file).

### Defaults taken

1. **`check.scalar_field`, `check.unit` and `summary.scalar_field` are bounded
   strings, not the 2.x constants.** 2.x fixes both `scalar_field`s to
   `deviation_mm` and `check.unit` to `mm` (`2.0.0.json:111-112`, `:648`). The
   ticket lists all three as required core
   and does not say whether the constant stays. A structure "for any
   point-cloud check" cannot fix the value, and the frontend already reads
   `check.scalar_field` as the name of the layer's column
   (canvastekk-frontend-nextjs `src/lib/actions-v2/reports/point-cloud-check-result.ts:60`,
   `src/domains/point-cloud-checker/components/__tests__/TekkPccScanToIfcViewer.test.tsx:96`).
   Default: `minLength 1`, `maxLength 64` for the field name and `maxLength 16`
   for the unit, the bound the 2.x row `unit` already has (`2.0.0.json:442`).
   Today's checks still write `deviation_mm` and `mm`. Flip cost: three
   `const` lines in each of the three copies.
2. **A row that could not be measured still carries `points` and
   `max_abs_mm`.** The owner's required core puts both on every `measurements[]`
   row. The keys are always present; `max_abs_mm` keeps its 2.x type (a number
   of at least 0, or `null`; `2.0.0.json:338-343`) and `points` is `0`.
3. **`actual` equals `max_abs_mm` is a validator rule.** Draft-07 cannot
   compare two instance values, and neither `jsonschema` nor Ajv is configured
   with `$data` here, so the rule is stated in the schema description and
   enforced after the schema pass, refused at `measurements/<i>/actual`. The
   2.x validators already carry cross-field rules
   (`python/canvastekk_workflow_sdk/point_cloud_check.py:153-158`,
   `typescript/src/point-cloud-check.ts:658-669`), which is the condition the
   owner set for adding one.
4. **`files` keeps exactly one `result-layer` entry.** The ticket changes the
   required keys, not the count, and keeps `role` a defined field, so its enum
   and the `minItems`/`maxItems` 1 pair stay as in 2.x (`2.0.0.json:21-27`).
5. **`check.kind` becomes optional and keeps its enum.** No other 2.x
   conditional rule is carried into 3.0.0: no report-takes-no-tolerance rule and
   no row rule on `element_id` or `extra`. The 3.0.0 validator is the schema
   plus the one `actual` rule.
6. **A defined optional field keeps its type.** Row fields `actual`, `unit`,
   `verdict`, `reason`, `element_name`, the three `element_id*` keys,
   `area_m2`, `surface_index`; file fields `file_id`, `las_version`,
   `point_format`, `point_count`, `columns`, `vlrs`; `parameters` is an open
   object whose 2.x keys keep their types. `extra`, `scan_identity` and
   `histogram_bins_mm` are not defined: they ride as extra keys, unchecked.
7. **No statistics-only vector exists for 3.0.0.** The ticket's criterion
   "removed from the 3.0.0 vectors, not ported" is read as: the new vectors
   carry no case whose only subject is a statistics field, and the 2.x vector
   files stay untouched.

## Acceptance Criteria

- [x] `point_cloud_check.check` 3.0.0 exists in `schemas/`, the Python package data and the TypeScript embed, byte-identical or deep-equal to the canonical file; drift tests cover it.
- [x] The required core is exactly: top level `check`, `files`; `check` `id`, `label`, `short_label`, `scalar_field`, `unit`; `files[]` `role`, `check_id`, `file_name`, `format` (`las | laz | copc`); `measurements[]` `check`, `subject_id`, `kind`, `points`, `max_abs_mm`; summary `check_id`, `label`, `short_label`, `scalar_field`.
- [x] Extra keys are allowed at every level; a field the schema defines keeps its type and enum when present.
- [x] No statistic is defined anywhere: no mean, std, rms, p50, p95 or histogram, and no file-level max, max_abs, p95, `points_*`, pass rate, coverage or count.
- [x] `actual` equals `max_abs_mm` when present, refused at `measurements/<i>/actual` otherwise.
- [x] A body with only the required core validates; a body with extra keys validates; a body without `files`, a measurement without `points` or `max_abs_mm`, and a `format` outside the enum fail, at the same path in Python and TypeScript.
- [x] Examples ship for Absolute Deviation on surfaces, Scan-to-IFC and Ruler Gap, with shared accept and refuse vectors both stacks run.
- [x] 2.0.0 and 2.1.0 files are byte-identical to `origin/dev`, and their tests are unchanged apart from the version-list assertions that must name the new version (two rewritten lines) and additions.
- [x] The validators' default version stays 2.0.0 (the 2.1.0 precedent).
- [x] Docs name 3.0.0: `docs/RESULT-FILE.md`, `schemas/result-body/README.md`, both package READMEs and the root README.
- [x] The full exit gate is green on the final tree (lint, typecheck, both full suites, build, pack smoke).

## Post-merge actions (orchestrator, not executor)

- The version bump is not part of the feature PR. Version files are never
  committed for a release (`README.md:854`); a release is cut by merging a
  release PR that carries one empty `chore(release): v1.27.0` commit and the
  labels `release` and `minor` (`README.md:856-875`,
  `.github/workflows/reusable-release.yml:100-103`). The bump size is the
  PR's semver label, not the commit type (`docs/decisions.md:81`).
- Release notes are the squash-merge subjects (`docs/decisions.md:77-81`), so
  the feature PR title is the line readers of v1.27.0 get. Suggested:
  `feat(point-cloud-check): add result body 3.0.0, a minimal structure with no statistics`.
  Labels: `minor` only (adding a schema version is additive to the package).
- Consumer follow-ups are separate tickets in their own repositories: CPCA
  adds 3.0.0 to `RESULT_SCHEMA_VERSIONS` and moves its publishers; CFN copies
  the 3.0.0 schema and extends its reader.

## Dependency & Consumer Map

Paths are relative to the repository root unless a repository is named.

| Node (file/module) | Depends on (must precede) | Consumers (who reads it) | Change risk |
|---|---|---|---|
| `schemas/result-body/point_cloud_check.check/3.0.0.json` (new) | the 2.1.0 vocabulary for field names and types | the Python data copy, the TypeScript embed, the drift tests; the CFN schema copy (`src/lib/actions-v2/reports/point-cloud-check-<version>.schema.json`, added by a CFN ticket, not here) | low: an additive file nothing reads until a producer opts in |
| `python/canvastekk_workflow_sdk/data/schemas/result-body/point_cloud_check.check/3.0.0.json` (new) | the `schemas/` file | the loader `load_point_cloud_check_schema` (`point_cloud_check.py:70-85`) and `test_published_copy_matches_the_wheel_copy` | low |
| `python/canvastekk_workflow_sdk/point_cloud_check.py` (constants `:32-36`, body validator `:137-158`, `__all__` `:236-253`) | the data copy | CPCA publisher: `apps/python/core/assessment/v2/check_nodes.py:54` and `:416-428` (`RESULT_SCHEMA_VERSIONS` is `1.0.0` and `2.0.0`; it routes a 2.0.0 body to this validator), `apps/python/core/assessment/surface_measure/result.py:514` (default version), the two surface-deviation node handlers (input enum and `_BODY_VERSION` pinned to 2.0.0); CWE `tests/test_result_file_check.py:154` (pins its fixtures at `"2.0.0"`); `python/tests/test_point_cloud_check.py`, `python/tests/test_parity.py:74-90`, `:188-189` | medium: the version tuple grows; the default must stay 2.0.0 |
| `typescript/src/point-cloud-check.ts` (constants `:27-42`, schema map `:541-544`, body validator `:655-670`) | the canonical file | `typescript/src/index.ts:294-306`; CFN (`src/lib/actions-v2/reports/point-cloud-check-result-v2.ts`, its own zod reader plus the copied schema JSON; SDK tarball pinned at v1.25.0); `typescript/tests/point-cloud-check.test.ts`; `python/tests/test_parity.py:228-230` | medium: same as Python |
| `schemas/.../examples/*-3.0.0.json` and `vectors/bodies-3.0.0.json` (both copies) | the 3.0.0 schema | the Python and TypeScript vector tests, which glob the vectors folder | low |
| `docs/RESULT-FILE.md:325-463`, `schemas/result-body/README.md:16-27` and `:44-54`, `python/README.md:619-632`, `typescript/README.md:500-513`, `README.md:773-775` | the schema | CPCA, CWE and CFN authors who adopt the version | low |
| Released `2.0.0.json`, `2.1.0.json`, `vectors/bodies.json`, `vectors/bodies-2.1.0.json` and the 2.x examples (both copies) | nothing | every stored 2.x result; CPCA's validators; CWE's fixture test; CFN's 2.x readers | must not change: proven byte-identical in Phase 3 |

Who reads these schemas today, and what this change does to each:

- **CWE** imports `validate_point_cloud_check_body` in one test only
  (`canvastekk-workflow-engine`, `tests/test_result_file_check.py:15-16`,
  `:154`), always with `"2.0.0"`. The engine runtime never validates a body
  (`schemas/result-body/README.md:5-6`). Unchanged.
- **CPCA publisher** accepts `1.0.0` and `2.0.0` only
  (`canvastekk-point-cloud-app`, `apps/python/core/assessment/v2/check_nodes.py:54`)
  and pins the SDK wheel at v1.17.0 (`apps/python/pyproject.toml:38`), which
  has no 3.0.0. A 3.0.0 body raises `Unsupported ... body version '3.0.0'`
  there until CPCA bumps to v1.27.0 and lists 3.0.0. Unchanged by this PR.
- **CFN** reads 2.0.0 and 2.1.0 bodies with its own zod reader and its copied
  schema files (`point-cloud-check-2.0.0.schema.json`,
  `point-cloud-check-2.1.0.schema.json`), on SDK tarball v1.25.0. It gains a
  3.0.0 reader in its own ticket.

## Implementation Phases

### Phase 1: Contract, validators and conformance tests (tests first)

- [x] **1.1** Write the 3.0.0 conformance tests before any 3.0.0 schema exists: extend `python/tests/test_point_cloud_check.py` and `typescript/tests/point-cloud-check.test.ts` with the cases the owner named (a core-only body validates; extra keys validate; missing `files`, a measurement without `points` or `max_abs_mm`, and `format: "ply"` fail at a named path), the `actual` rule, the open-objects and no-statistics walk of the schema, the examples, the not-additive-with-2.x check, the summary core, and the three version-list assertions that must name 3.0.0.
    — **Why:** the owner requires the new tests to fail before the schema exists, so a green run later proves the schema and validators rather than the tests.
    — **Done when:** on a tree with the new tests and no 3.0.0 schema or validator, every new 3.0.0 case fails in both stacks and every 2.x case still passes; the commands and counts are recorded in `## Trace`.
    — **Consumers affected:** none (tests only).
    — **Done:** Extended both test files before any schema existed: RED gave 19 failed and 59 passed in Python and 20 failed and 39 passed in Vitest, and GREEN on the same three files byte for byte gave 78 passed and 59 passed; files: `python/tests/test_point_cloud_check.py`, `typescript/tests/point-cloud-check.test.ts`; fixes: the not-additive assertion names either missing row key, because the two stacks pick a different first problem when two required keys are missing on one object (a pre-existing difference, recorded in Trace).
- [x] **1.2** Add the three 3.0.0 examples to both example folders: `scan-to-ifc-3.0.0.json`, `absolute-deviation-surfaces-3.0.0.json`, `ruler-gap-3.0.0.json` (the last is the required core plus `file_id`).
    — **Why:** the acceptance criteria name these three checks, and the shared vectors start from them.
    — **Done when:** each example validates at 3.0.0 in both stacks and is byte-identical in the two folders.
    — **Consumers affected:** Python and TypeScript example tests.
    — **Done:** Wrote the three examples once per folder in the compact style of the 2.1.0 example and proved each pair byte-identical with `cmp`; all three pass the canonical 3.0.0 schema in strict Ajv; files: `schemas/result-body/point_cloud_check.check/examples/{scan-to-ifc,absolute-deviation-surfaces,ruler-gap}-3.0.0.json` and their `python/.../data/schemas` copies; fixes: none.
- [x] **1.3** Add `vectors/bodies-3.0.0.json` to both vector folders: `body_version: "3.0.0"`, accept cases (the three examples, COPC, core only before the layer is stored, core only without `measurements`, no optional keys, extra keys at every level, a row without `actual`, `actual` equal to `max_abs_mm`, verdict with `overall_pass`) and refuse cases (missing `files`, a row without `points`, a row without `max_abs_mm`, `format` outside the enum, `actual` differing from `max_abs_mm`, `points` not a count, a negative `max_abs_mm`, `check` without `unit`, a second file, an unknown `role`, an unknown verdict, an unknown row `kind` and row `check`, a scalar `scan_file_ids`, a column without `source`), plus summary cases. No case has a statistics field as its only subject.
    — **Why:** the vectors are the one set of accept and refuse cases both validators run, so they are the parity proof.
    — **Done when:** both stacks run the file green and agree on every path; the file lists no statistics-only case.
    — **Consumers affected:** Python and TypeScript vector tests.
    — **Done:** Added the vectors once per folder, byte-identical: 26 body cases and 8 summary cases, none with a statistics field as its subject; both stacks run the file green and agree on every path; files: `schemas/result-body/point_cloud_check.check/vectors/bodies-3.0.0.json` and its `python/.../data/schemas` copy; fixes: none.
- [x] **1.4** Add `schemas/result-body/point_cloud_check.check/3.0.0.json` and its byte-identical copy under `python/canvastekk_workflow_sdk/data/schemas/result-body/point_cloud_check.check/`, written in the 2.x file style: required exactly the owner's core, every object open, the optional fields of Defaults 5 and 6 typed, no statistics key defined, `actual`'s rule stated in the descriptions of the row and of `actual`.
    — **Why:** released schemas are never edited in place (`docs/RESULT-FILE.md:548-549`), so a different shape is a new major file.
    — **Done when:** the file parses, passes `Draft7Validator.check_schema` and Ajv's strict `validateSchema`, a walk finds no `additionalProperties: false` and no statistics key under any `properties`, and `cmp` reports the two copies identical.
    — **Consumers affected:** Python data copy, TypeScript embed.
    — **Done:** Wrote the schema in the 2.x file style: 10 object schemas, each explicitly open, and no `if`, `then`, `allOf` or `dependencies`; it parses, passes `Draft7Validator.check_schema` and Ajv's strict `validateSchema`, and `cmp` reports the wheel copy identical; files: `schemas/result-body/point_cloud_check.check/3.0.0.json` and its `python/.../data/schemas` copy; fixes: none.
- [x] **1.5** Register 3.0.0 in `python/canvastekk_workflow_sdk/point_cloud_check.py`: `POINT_CLOUD_CHECK_SCHEMA_VERSION_3_0_0`, the versions tuple listing 2.0.0, 2.1.0 and 3.0.0, `__all__`, the module docstring; the default `POINT_CLOUD_CHECK_SCHEMA_VERSION` stays 2.0.0. `validate_point_cloud_check_body` runs the schema, then for 3.0.0 the one `actual` rule and nothing else; the 2.x rules run only for 2.x.
    — **Why:** CPCA validates published bodies through this module; a producer opts in per call and today's callers must see no change.
    — **Done when:** `load_point_cloud_check_schema("3.0.0")` returns the new file, the default call still returns 2.0.0, a 3.0.0 body with a differing `actual` is refused at `measurements/0/actual`, and every 2.x test passes unchanged.
    — **Consumers affected:** CPCA publisher and CWE's fixture test (opt-in only; both call with an explicit 2.x version).
    — **Done:** Registered the version and kept the default at 2.0.0; after the schema pass 3.0.0 runs the one `actual` rule and the 2.x rules run only for 2.x; Ruff clean and the point-cloud and parity tests pass (61); files: `python/canvastekk_workflow_sdk/point_cloud_check.py`, `python/tests/test_parity.py`, `python/tests/test_point_cloud_check.py` (its two version-list assertions); fixes: none.
- [x] **1.6** Embed 3.0.0 in `typescript/src/point-cloud-check.ts` as its own `bodySchema3_0_0` (not a spread of the 2.0.0 object, whose closed objects and conditional rules would leak in), export `POINT_CLOUD_CHECK_SCHEMA_VERSION_3_0_0` and `POINT_CLOUD_CHECK_BODY_SCHEMA_3_0_0`, list the version, keep the default at 2.0.0, add the `actual` rule for 3.0.0, export the two names from `typescript/src/index.ts`, and list the pair and the TS-only constant in `python/tests/test_parity.py`.
    — **Why:** the frontend validates result files with the TypeScript package; parity between the stacks is a release requirement.
    — **Done when:** the embedded schema deep-equals the canonical file and compiles in strict Ajv, both validators agree with Python on every vector, and `test_parity.py` is green.
    — **Consumers affected:** CFN result-file readers (opt-in by version); existing TypeScript callers unchanged.
    — **Done:** Embedded 3.0.0 as its own object, generated from the canonical file and deep-equal to it; exported both names from the package root and listed the pair and the TS-only constant in the parity guard; source typecheck, lint, the 39 existing point-cloud tests and the R4 per-file check pass; files: `typescript/src/point-cloud-check.ts`, `typescript/src/index.ts`, `python/tests/test_parity.py`, `typescript/tests/point-cloud-check.test.ts` (its version-list assertion); fixes: none.

### Phase 2: Documentation

- [x] **2.1** Document 3.0.0 where 2.1.0 is documented: a "Body 3.0.0" section in `docs/RESULT-FILE.md` (what is required, what is open, what is not defined, the `actual` rule, that it is not additive with 2.x, how a producer opts in) and an updated examples-and-vectors paragraph; the table row and the examples paragraph in `schemas/result-body/README.md`; the Point Cloud Checker sections of `python/README.md` and `typescript/README.md`; the root `README.md` result-body table row and the sentence that says every result body holds rows on fixed histogram bins.
    — **Why:** downstream repositories read these pages to adopt a version (`AGENTS.md` R2: docs move with behaviour).
    — **Done when:** `git grep -n "3\.0\.0" -- README.md python/README.md typescript/README.md docs/RESULT-FILE.md schemas/result-body/README.md` hits each file, no page still says the SDK publishes only 2.0.0 and 2.1.0, and every link resolves.
    — **Consumers affected:** none (docs).
    — **Done:** Documented 3.0.0 at every site 2.1.0 is documented: a Body 3.0.0 section (the required core, open objects, typed defined fields, no statistic, the `actual` rule, what is kept and what is dropped, how to opt in), the examples-and-vectors list, a Versioning bullet, the schemas README row and paragraph, both package READMEs with an opt-in snippet, and the root README row and sentence; the five files name 3.0.0, no page still lists only 2.0.0 and 2.1.0, and every touched link and anchor resolves; files: `docs/RESULT-FILE.md`, `schemas/result-body/README.md`, `python/README.md`, `typescript/README.md`, `README.md`; fixes: none.

### Phase 3: Exit gate

- [x] **3.1** Run the full exit gate on the final tree for both languages, the commands CI runs: Python `ruff check canvastekk_workflow_sdk/ tests/ scripts/` and the whole pytest suite; TypeScript `npx tsc --noEmit`, `npm run lint`, `npx vitest run`, `npm run build` and `bash scripts/pack-test.sh`; the strict per-file typecheck `AGENTS.md` R4 requires for an edited `tests/*.test.ts`; the skill-mirror guard `diff -r .agents/skills python/canvastekk_workflow_sdk/data/skills`.
    — **Why:** a schema version ships in the wheel and the npm tarball; the packaging check proves the new files reach both.
    — **Done when:** every command exits 0 and the memo line is appended to `## Trace`.
    — **Consumers affected:** none.
    — **Done:** Ran every CI command for both languages on the final tree, in CI order, plus the R4 per-file check, the skill-mirror guard and two packaging checks: Python 2,737 passed and the wheel carries the 13 files byte-identical; TypeScript 1,720 passed and 1 skipped as in CI, with the build and the pack smoke green; files: none (verification only); fixes: none.
- [x] **3.2** Prove the released files are untouched: `git diff --stat origin/dev -- '*2.0.0*' '*2.1.0*' '*bodies.json' '*bodies-2.1.0.json'` prints nothing, and `git diff origin/dev -- python/tests/test_point_cloud_check.py typescript/tests/point-cloud-check.test.ts` shows only additions plus the version-list assertions.
    — **Why:** stored 2.x results must stay valid, and the ticket's criterion says their tests stay unchanged.
    — **Done when:** the first command's output is empty and the second shows no deleted or rewritten 2.x assertion.
    — **Consumers affected:** none.
    — **Done:** The first command prints nothing and `git diff --quiet` exits 0; all 23 tracked paths the four patterns match have the same blob at `origin/dev` and `HEAD`, and no branch commit touches them. The second command showed five rewritten pre-existing lines, three of them inventory lines rather than version-list assertions, so those three were restored and the 3.0.0 inventory moved into two new tests; the two test files now differ from `origin/dev` by the two version-list assertions and 406 added lines; files: `python/tests/test_point_cloud_check.py`, `typescript/tests/point-cloud-check.test.ts`; fixes: restored the 2.x published-copy `required` line and the 2.x vectors-inventory test to their `origin/dev` text.

## Technical Notes

- Layout follows the 2.1.0 change (#411, `0593ed3`): the root `schemas/` file and the wheel copy are kept identical; the TypeScript embed is pinned to the canonical file by a deep-equal test; examples and vectors exist once per folder; the vectors file carries `body_version` and both test suites glob the folder.
- The 3.0.0 validator adds no error class and changes no message: it raises `PointCloudCheckError` with `path`, as 2.x does.
- `typescript/tsconfig.json` excludes `tests/`, and `tsconfig.tests.json` does not name `point-cloud-check.test.ts`, so no gate typechecks it; run the R4 command by hand after editing it.
- No commitlint config exists in this repository (no `.commitlintrc*`, no `commitlint` block in `package.json`); commit subjects still follow Conventional Commits with a 72-character subject and the footer `Refs: #419`.
- Do not hand-edit `CHANGELOG.md`; git-cliff writes it at release.
- CI path filters: `ci-python.yml` runs when `python/**` changes, `ci-typescript.yml` when `typescript/**` changes. Both run for this change. A root `schemas/`-only follow-up would run neither.

## Risks & Mitigation

- Moving the default to 3.0.0 would silently change what CPCA and CWE validate → the default stays 2.0.0 and an assertion pins it.
- Editing a released 2.x file by accident → Phase 3.2's empty diff.
- The two stacks refusing at different paths (for example a `oneOf` nullable number) → every 3.0.0 refusal is a shared vector that asserts the path in both.
- A per-point array hidden under an extra key: 2.x refused it by closing objects; 3.0.0 cannot. The descriptions and the docs keep "never per-point data" as a convention and say it is no longer enforced.
- A reader treating an extra statistics key as checked because it validated → the docs say an undefined key is accepted and not checked.

## Trace

LOG RED 1.1, tests authored before any 3.0.0 schema or validator existed: `python -m pytest tests/test_point_cloud_check.py tests/test_parity.py` gave 19 failed and 59 passed; `npx vitest run tests/point-cloud-check.test.ts` gave 20 failed and 39 passed. Every failure is a 3.0.0 case refused as `Unsupported point_cloud_check.check body version '3.0.0'`, the missing `3.0.0.json`, or one of the version-list assertions that must name the new version. Every 2.x behavioural test passed in both stacks.
LOG Commit order: after the RED run the new tests and vectors were parked outside the tree and return in the test commit, so every commit's own tree is green and nothing red is pushed.
LOG Light gate on the validator commit's tree: Python `ruff check canvastekk_workflow_sdk/ tests/ scripts/` clean and the point-cloud and parity files at 61 passed; TypeScript `npx tsc --noEmit`, `npm run lint`, `tests/point-cloud-check.test.ts` at 39 passed and the R4 strict per-file check at 0 diagnostics. A Node check against the transpiled module showed the embed deep-equal to `schemas/.../3.0.0.json`, versions `2.0.0, 2.1.0, 3.0.0`, default `2.0.0`, and a differing `actual` refused at `measurements/0/actual`.
LOG GREEN 1.1: with the schema and validators in place, the same three files as the RED run (sha256 `4f711fb9…`, `0ddfbf00…`, `a06c6627…`) give 78 passed in Python (`tests/test_point_cloud_check.py`, `tests/test_parity.py`) and 59 passed in Vitest.
LOG Fix-on-fail 1 of 3 on 1.1: the first GREEN run had one Python failure, the not-additive assertion. The cause is pre-existing and outside this change: when two required keys are missing on one object, `jsonschema` reports one `required` error and the Python validator names the first missing key in schema order (`points`), while Ajv with `allErrors` reports one error per missing key and the TypeScript sort names the alphabetically first path (`max_abs_mm`). Both refuse the body. No shared vector can meet it (each case changes one thing; all 26 body paths and 8 summary outcomes agreed), so the assertion now names the pair. No validator changed.
LOG First full run, on `fb47c37` at host load 14 to 23: every CI command green, with two lines to account for. `poetry build` exited 1 there because my gate script had run it as `poetry run poetry build`; run directly it builds the wheel. Vitest reported 1,720 passed and no skip, because the baseline's build had left `dist/` in place and `tests/workflow-inputs-browser.test.ts:305` skips itself without those files; rerun without `dist/`, as in CI, it gave 1,719 passed and 1 skipped.
LOG Step 3.2 then restored three inventory lines that were not version-list assertions, so the gate was run again on the final tree.
LOG The host's one-minute load reached 84 on 24 cores before the second run, from other sessions. Per `docs/runbooks.md` the gate waited for it to fall below 50 (460 s) and ran at 26 to 47; no timeout was raised and no test was rerun.
LOG `ruff format --check` is not a gate in this repository (`docs/runbooks.md`). On the three changed Python files it names only the lines it already names on `origin/dev`: the lines it would rewrite are identical before and after this change (19 in `point_cloud_check.py`, 17 in `test_point_cloud_check.py`, 0 in `test_parity.py`), so the change adds no format hunk.

Python: Ruff, Poetry build (the wheel carries all 13 `point_cloud_check.check` files byte-identical to `schemas/`), full pytest with coverage (2,737 passed). TypeScript: ESLint, source and fixture typechecks, the strict per-file point-cloud test typecheck, full Vitest with coverage in CI's order, before the build (1,720 passed, 1 skipped as in CI), package build and isolated install smoke; `dist` carries the 3.0.0 embed and its declaration. The skill-mirror guard passes. No standalone Python type checker, commitlint or e2e is configured.

GATE 63709da tier=full lint=t typecheck=t build=t unit=t e2e=n.a

The memo commit adds only this verification record to the tested tree.
