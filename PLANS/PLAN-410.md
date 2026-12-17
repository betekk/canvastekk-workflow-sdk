# PLAN: point_cloud_check.check 2.1.0 result format accepts las, laz and copc

**Branch**: feat/410
**Issue**: https://github.com/betekk/canvastekk-workflow-sdk/issues/410
**Base**: dev

## Acceptance Criteria
- [x] `point_cloud_check.check` 2.1.0 exists in `schemas/`, the Python package data and the TypeScript embed; drift tests cover it.
- [x] 2.1.0 accepts result-layer `format` `las`, `laz` and `copc` and rejects anything else; 2.0.0 is unchanged and still rejects `laz` (Python, TypeScript, Ajv parity).
- [x] Every existing 2.0.0 example also validates against 2.1.0.
- [x] A Ruler Gap 2.1.0 example and vectors pass both stacks.
- [x] Docs updated (2.1.0 subsection, examples/vectors paragraphs, module headers).

## Post-merge actions (orchestrator, not executor)
- Cut the minor release per README "Cutting a release" (`README.md:867-893`): a release PR labelled `release` + `minor` with a conventional-commit title; merging the feat PR never releases by itself (`.github/workflows/reusable-release.yml:100-103`). Ticket AC "minor release published" is met by that release.

## Dependency & Consumer Map

| Node (file/module) | Depends on (must precede) | Consumers (who depends on this) | Change risk |
|---------------------|---------------------------|---------------------------------|-------------|
| `schemas/result-body/point_cloud_check.check/2.1.0.json` (new) | 2.0.0 schema (copied, unchanged) | Python data copy, TS embed, drift tests; downstream CPCA publisher, CFN schema copy | low (additive file) |
| `python/canvastekk_workflow_sdk/data/schemas/result-body/point_cloud_check.check/2.1.0.json` (new) | the schemas/ file | `point_cloud_check.py` loader | low |
| `python/canvastekk_workflow_sdk/point_cloud_check.py` (constants at `:33-35`, loader `:70-76`, `__all__`) | data copy | `python/tests/test_point_cloud_check.py` (exported-set assertion `:275-293`); `python/tests/test_parity.py` (mirror export guard `:74-91`, `:172-263`); CPCA `validate_result_body` | med (version list; default must stay 2.0.0) |
| `typescript/src/point-cloud-check.ts` (constants `:30-36`, embed `:118`, format `:458`, validator `:520`, `:614`) | schemas/ file | `typescript/src/index.ts:304` exports; `typescript/tests/point-cloud-check.test.ts`; `python/tests/test_parity.py` (TS-only names `:210-247`); CFN | med (version list; default must stay 2.0.0) |
| `schemas/.../examples/*` and `vectors/*` (both copies) | 2.1.0 schema | Python + TS tests | low |
| `docs/RESULT-FILE.md` §`point_cloud_check.check`, `schemas/result-body/README.md` table | schema | readers of the docs | low |

## Implementation Phases

### Phase 1: 2.1.0 schema and Python support
- [x] **1.1** Add `schemas/result-body/point_cloud_check.check/2.1.0.json` as a copy of 2.0.0 with `$id`/`title` at 2.1.0 and the result layer's `format` widened to the enum `las`, `laz`, `copc` (description: copc = LAZ 1.4 with a COPC index).
    — **Why:** released schemas are never edited in place (`schemas/result-body/README.md:26`); every later step reads this file.
    — **Done when:** the new file parses as JSON; a structural diff against 2.0.0 shows only `$id`, `title`, the result-layer `format` and its description changed; `git diff origin/dev -- schemas/result-body/point_cloud_check.check/2.0.0.json` is empty.
    — **Consumers affected:** Python data copy, TS embed (later steps).
    — **Done:** Parsed and structurally compared the two schemas; released schema diff empty; files: `schemas/result-body/point_cloud_check.check/2.1.0.json`; fixes: none.
- [x] **1.2** Add the Python data copy of 2.1.0 and register it: a 2.1.0 version constant, the versions tuple listing 2.0.0 and 2.1.0, default version unchanged at 2.0.0; loader and validators accept either version; add the new public names to the module `__all__`, add the 2.1.0 version constant pair to `python/tests/test_parity.py` `MIRROR_PAIRS`, and update the module docstring header to name 2.0.0 and 2.1.0.
    — **Why:** CPCA validates published bodies through this module; producers must be able to opt into 2.1.0 without changing today's default.
    — **Done when:** `load_point_cloud_check_schema("2.1.0")` returns the 2.1.0 schema and the default call still returns 2.0.0 (checked in 1.3's tests); `test_parity.py` and the exported-set assertion pass.
    — **Consumers affected:** CPCA publisher/check nodes (opt-in only); existing Python callers unchanged.
    — **Done:** Registered the packaged schema, retained 2.0.0 as the default, and verified both exports with the parity guard; files: `python/canvastekk_workflow_sdk/{point_cloud_check.py,data/schemas/result-body/point_cloud_check.check/2.1.0.json}`, `python/tests/test_parity.py`, `typescript/src/point-cloud-check.ts`; fixes: none.
- [x] **1.3** Extend `python/tests/test_point_cloud_check.py`: 2.1.0 accepts `laz` and `copc` result layers, rejects another format; 2.0.0 still rejects `laz`; every 2.0.0 example validates under 2.1.0; the data copy equals the `schemas/` file.
    — **Why:** proves additivity and drift protection for the new version.
    — **Done when:** the new tests fail on the pre-edit tree (no 2.1.0) and pass after 1.1–1.2; full `pytest` and `ruff` green.
    — **Consumers affected:** none.
    — **Done:** Verified schema drift, format rules, legacy examples and opt-in summaries; 11 expected pre-edit test failures, then 2714 pytest passes and clean Ruff; files: `python/tests/test_point_cloud_check.py`; fixes: none.

### Phase 2: TypeScript parity
- [x] **2.1** Embed the 2.1.0 schema in `typescript/src/point-cloud-check.ts`: 2.1.0 version constant and exported body schema, versions list with both, default unchanged at 2.0.0; `validatePointCloudCheckBody` and the summary validator select the schema by version; export new names from `typescript/src/index.ts`; add the TS-only 2.1.0 body-schema constant to `python/tests/test_parity.py` `TS_ONLY` (as `POINT_CLOUD_CHECK_BODY_SCHEMA_2_0_0` is); update the file header comment to name 2.0.0 and 2.1.0.
    — **Why:** the frontend validates result files with the TS package; Python/TS parity is a release requirement.
    — **Done when:** TS validation of a `laz` result layer passes at 2.1.0 and fails at 2.0.0 (2.2's tests); `npm run typecheck` and `npm run lint` green.
    — **Consumers affected:** CFN result-file parsers (opt-in by version); existing TS callers unchanged.
    — **Done:** Exported the 2.1.0 schema and version, selected both validators by version, and verified source lint/typecheck and mirror parity; files: `typescript/src/{point-cloud-check,index}.ts`, `python/tests/test_parity.py`; fixes: none.
- [x] **2.2** Extend `typescript/tests/point-cloud-check.test.ts` with the same cases as 1.3, including a drift check that the embedded 2.1.0 equals `schemas/.../2.1.0.json`.
    — **Why:** parity proof between stacks.
    — **Done when:** the new tests fail before 2.1 and pass after; `npm test` and `npm run typecheck:tests` green.
    — **Consumers affected:** none.
    — **Done:** Verified canonical drift, strict Ajv agreement, old examples and summary selection; 10 expected pre-edit failures, then 1696 Vitest passes and both test typechecks green; files: `typescript/tests/point-cloud-check.test.ts`; fixes: unset `TMPDIR` for Vitest because two existing workflow runner tests require `/tmp`.

### Phase 3: Examples, vectors and docs
- [x] **3.1** Add a Ruler Gap 2.1.0 example body (surface reference `user-surface`, `check_id: ruler-gap`, LAZ result layer) in both example directories.
    — **Why:** the new Ruler Gap V2 node (CPCA#689) will publish this shape; an example pins it for producers and readers.
    — **Done when:** the example validates in both stacks at 2.1.0 and fails at 2.0.0 (because of `laz`).
    — **Consumers affected:** Python + TS example tests.
    — **Done:** Both stacks accept the LAZ example at 2.1.0 and reject it at `files/0/format` at 2.0.0; files: both schema folders' `examples/ruler-gap-2.1.0.json`, `python/tests/test_point_cloud_check.py`, `typescript/tests/point-cloud-check.test.ts`; fixes: none.
- [x] **3.2** Add `vectors/bodies-2.1.0.json` (both copies) carrying a `body_version: "2.1.0"` key (precedent `schemas/result-body/model_check.check/vectors/elements.json:3`), with cases based on the 2.0.0 examples and the Ruler Gap example: LAZ valid, COPC valid, an unknown format invalid; keep `vectors/bodies.json` unchanged; both test suites load every vectors file and validate at the file's `body_version` (default 2.0.0 when absent).
    — **Why:** vectors are the shared conformance cases both validators run.
    — **Done when:** both stacks run the 2.1.0 vectors green; 2.0.0 vectors unchanged in the diff.
    — **Consumers affected:** Python + TS vector tests.
    — **Done:** Both suites discover versioned vectors and agree on all outcomes; two pre-edit fixture failures per stack, then green; both released vector copies are unchanged and the built wheel contains the new files byte-for-byte; files: both schema folders' `vectors/bodies-2.1.0.json`, `python/tests/test_point_cloud_check.py`, `typescript/tests/point-cloud-check.test.ts`; fixes: none.
- [x] **3.3** Document 2.1.0: a `point_cloud_check.check` 2.1.0 subsection in `docs/RESULT-FILE.md` following the `model_check.check` 2.1.0 pattern (additive: every 2.0.0 body is valid; format enum; producers opt in via `result_schema_version`); update the examples/vectors paragraph there (`docs/RESULT-FILE.md:433-441`); add the 2.1.0 row and update the examples paragraph in `schemas/result-body/README.md` (`:44-50`).
    — **Why:** downstream repos (CPCA, CWE, CFN) read these docs to adopt the version.
    — **Done when:** both docs mention 2.1.0 and the format enum, and no paragraph still counts three examples or names only `vectors/bodies.json`.
    — **Consumers affected:** none (docs).
    — **Done:** Documented producer opt-in, the unchanged default, the new format enum and both sets of vectors; checked the links; files: `docs/RESULT-FILE.md`, `schemas/result-body/README.md`, `python/README.md`, `typescript/README.md`; fixes: none.

## Technical Notes
- Precedent for additive versions in both stacks: `model_check.check` 2.1.0–2.3.0 (`typescript/src/check-verdict.ts:24`, `:451`).
- Do not hand-edit `CHANGELOG.md`; release tooling (git-cliff) writes it from the conventional commits.
- No commitlint config in this repo; ticket refs still go only in a `Refs: #410` footer.

## Dependencies
None.

## Risks & Mitigation
- Changing the default version would silently move producers to 2.1.0 → keep the default at 2.0.0 and test it.
- Editing 2.0.0 by accident → 1.1's empty-diff check.

## Trace

SKIP-ADJUST 1.2 TS version constant added in Phase 1 to keep `test_parity.py` green; rest of TS work stays in 2.1.
LOG Gate SHAs identify staged, verified trees before each phase's PLAN update; the resulting phase commits contain the memos and the identical implementation files.
GATE c29be9c tier=light lint=t typecheck=t build=- unit=t e2e=- — Phase 1: Python Ruff and 2714 pytest tests; TypeScript lint and source typecheck.
LOG Phase 2 escalated to a full TypeScript gate because it changes the package entry point and the embedded schema.
LOG Phase 2 gate retry: use the system temporary directory for Vitest as documented in `docs/runbooks.md`; no test changes required for the retry.
GATE 35a8dd9 tier=full lint=t typecheck=t build=t unit=t e2e=n.a — Phase 2: all TypeScript gates, 1696 Vitest tests, Python Ruff and 59 affected pytest tests; SDK changes have no browser target.
LOG Phase 3 ran the full exit gate across both SDKs for the versioned examples and vectors; no browser target applies.
GATE 2b274b9 tier=full lint=t typecheck=t build=t unit=t e2e=n.a — Phase 3 exit: 2716 pytest and 1700 Vitest tests; Python Ruff, TypeScript lint, source and test typechecks, and build passed.
LOG review fixes: named LAS, LAZ and COPC in both 2.1.0 result-layer descriptions across all schema copies, and pinned the existing unknown-version summary errors in both SDKs. The focused refusal assertions passed against the existing validators; the full gate rechecked schema drift and compatibility.
GATE 84b0008 tier=full lint=t typecheck=t build=t unit=t e2e=n.a — Review fixes: 2716 pytest and 1700 Vitest tests; Python Ruff, TypeScript lint, source and test typechecks, and build passed.
