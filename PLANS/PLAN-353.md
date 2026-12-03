# PLAN: PCC result 2.0.0 schema, surface bundle metadata and triangle splitting

**Branch**: feat/353
**Issue**: https://github.com/betekk/canvastekk-workflow-sdk/issues/353
**Base**: dev
**Epic**: betekk/canvastekk-tracker#4404 (T1, plan steps 1.1–1.4)

## Acceptance Criteria

- [x] Copy-drift tests pass for the Python, wheel and TS copies; `schemas/result-body/README.md` lists the schema.
- [x] The 2.0.0 example validates; a body with per-point arrays in `measurements` is rejected; an Absolute Deviation old-path body (today's `value` row with `points_checked` / `points_failed` / `pass_rate` plus `verdict`) validates.
- [x] Bundle metadata: valid/invalid fixtures pass/fail; SDK dependency list unchanged (pydantic, httpx, jsonschema).
- [x] Shared vector file: square → (A,B,C)+(A,C,D); reordered → B–D fold; concave L-shape splits; invalid inputs rejected; Python and TS outputs identical on every vector.
- [ ] Release published (wheel + TS tarball); version recorded on the epic — **held for confirmation**: the repo's release is a separate labelled release PR merged to `dev` (README "Cutting a release"); a publish is not part of the normal feature-merge flow, so this plan lands 1.1–1.3 and reports the release recipe (plan step 1.4) under NEEDS_CONFIRMATION.

## Dependency & Consumer Map

| Node (file/module) | Depends on (must precede) | Consumers (who depends on this) | Change risk |
|---------------------|---------------------------|---------------------------------|-------------|
| `schemas/surface-triangles/vectors/split.json` (+ `README.md`) | — | splitter tests in both languages, CFN preview tests (T16) | additive |
| `python/canvastekk_workflow_sdk/surface_triangles.py`, `typescript/src/surface-triangles.ts` (+ `index.ts` export) | shared vector file | CPCA Absolute Deviation surface path (T13), CFN triangle preview (T16), `point_cloud_check` validator (user-surface rows) | additive export |
| `schemas/result-body/point_cloud_check.check/2.0.0.json` (+ `examples/`, `vectors/`) | — | wheel copy, TS embed, CPCA publisher (`point-cloud-check-result` 1.2.0), CFN 2.0.0 parser, CWE `docs/result-files.md` | additive: new label folder, no released file edited |
| `python/canvastekk_workflow_sdk/point_cloud_check.py`, `typescript/src/point-cloud-check.ts` (+ `index.ts` export) | 2.0.0 schema file, splitter module | CPCA (T7/T13), CISA (T6), CFN (T5, T10) pin bumps | additive |
| `schemas/surface-bundle/1.0.0.json` (+ `examples/`, `vectors/`, `README.md`) | — | wheel copy, TS embed, CISA `ifc-assessment-surfaces` 0.3.0 (writer), CPCA shared core (reader) | additive |
| `python/canvastekk_workflow_sdk/surface_bundle.py`, `typescript/src/surface-bundle.ts` (+ `index.ts` export) | bundle schema file | CISA 4.x, CPCA 5.x | additive |
| `python/tests/test_parity.py` MIRROR_PAIRS | the three new module pairs | parity guard | additive rows |
| `README.md`, `python/README.md`, `typescript/README.md`, `docs/RESULT-FILE.md`, `schemas/result-body/README.md` | the modules above | node authors, consumers | docs only |

## Decisions (recorded for the orchestrator)

- **Splitter order**: ear clipping on the polygon's points projected along its Newell normal; tips are tried from the second point (then onward, the first point last) and the scan restarts after each clip, so a convex outline is the fan from the first point. Output triangles are index triples in polygon order, so every normal points to the polygon's positive side. Errors carry an UPPER_SNAKE `code`. A cap of 1000 vertices (`SURFACE_MAX_VERTICES`) guards the O(n²) clipping and keeps user-surface rows in the result free of per-point arrays. Predicates use exact zero tests and only `+ - * /`, comparisons and `sqrt`, in the same order in both languages.
- **`kind` on a row**: `observation` is the SDK's own non-judged reading kind (`Reading.observation`, `check_verdict.py`), so element, surface and duplicate rows use it; skipped elements use `not_evaluable` with a model-check `reason{code, message}`; the old-path row keeps `value`. Row `verdict` is optional everywhere.
- **No per-point data**: every object in the schema closes `additionalProperties`, and each row's `extra` is one of four closed shapes (deviation stats, old-path value, floor level, dropped duplicate). A per-point array has no key it can hide under, so the schema itself rejects it. Unknown `extra` keys are not allowed, scalar or not; a new stat is a minor schema version.
- **Two `check.kind` values**: `deviation-report` (no verdict required, `parameters.scan_file_ids` required and a list, `histogram_bins_mm` required, no `*_tolerance_mm` parameter name allowed) and `deviation-scalar` (the old-input path: today's 1.0.0 Absolute Deviation values `design level` / `+ above reference, - below`, `color`, `scan_identity`, `vlrs`, old summary counts incl. `floor_level_m` / `floor_level_source`; `verdict` and `overall_pass` required). The report-only rules key on `check.kind`, so the old path in the 2.0.0 shape is never mistaken for a report.
- **Histogram**: `histogram_bins_mm` is a `const` of 501 edges (0.5 mm to ±10, 1 mm to ±50, 5 mm to ±1000) → 500 regular bins `[edges[i], edges[i+1])`, plus overflow bins `500` (below −1000) and `501` (at or above +1000). Counts are sparse `[bin_index, count]` pairs, strictly rising by bin index (a validator rule, not a schema one).
- **Columns**: 2.0.0 uses the plan's `nan_meaning`; `no_data` (the 1.0.0 spelling) stays accepted so the old-path file descriptor validates. `files[]` holds exactly one `result-layer`.
- **Row rules a schema cannot state** (validator code, both languages): `element_deviation` and `duplicate_dropped` rows carry `element_id` + `element_id_type`; `surface_deviation` rows carry no element identity and record `vertices` + `triangles`, where `triangles` equals the SDK split of `vertices`; face + edge + vertex point counts add up to `points`.
- **Surface bundle**: metadata only (`schemas/surface-bundle/1.0.0.json`). Big arrays (vertices, triangle vertex indices, per-triangle `surface_index`) stay node-owned and are described by an `arrays` table (`file`, `dtype`, `shape`). Small tables (`elements`, `surfaces`, `skipped`, `duplicates_dropped`) and IFC provenance (`sha256`, `member_files`) live in the metadata. A bundle has one `source` (`ifc` | `user`).
- **Error types**: Python `ValueError` subclasses (as `ifc_consolidation` / `model_check_suggestion`); TypeScript `Error` subclasses carrying `code` / `path`. Not root-exported in Python (same as the existing loaders); exported from the TS index (same as `model-check-suggestion`).
- **Release (plan 1.4)**: not executed here; reported under NEEDS_CONFIRMATION with the release-PR recipe (expected version v1.14.0, labels `release` + `minor`).

## Implementation Phases

### Phase 1: Split into triangles (plan step 1.3)

- [x] **1.1** Add `schemas/surface-triangles/vectors/split.json` and `README.md`: square (A,B,C)+(A,C,D), reordered square (B–D fold), clockwise square, non-planar and vertical squares, concave L from a convex and from the reflex vertex, a polygon with a collinear vertex, and refusals (too few, too many, invalid, repeated, closed ring, collinear, bow-tie, touching spike).
    — **Why:** one shared file is what "Python and TS outputs identical on every vector" is measured against.
    — **Done when:** the vector file names every AC case and each case has an `expected` triangle list or an `error` code.
    — **Consumers affected:** both SDK test suites, CFN preview tests (T16).
    — **Done:** 22 shared cases (13 split, 9 refused) plus the rule table in the README; files: `schemas/surface-triangles/vectors/split.json`, `schemas/surface-triangles/README.md`; fixes: none
- [x] **1.2** Add `python/canvastekk_workflow_sdk/surface_triangles.py` (`split_into_triangles`, `SurfaceSplitError`, `SURFACE_MAX_VERTICES`, `MIN_SURFACE_VERTICES`, error codes) and `typescript/src/surface-triangles.ts` (`splitIntoTriangles`, `SurfaceSplitError`, `SURFACE_MAX_VERTICES`, `MIN_SURFACE_VERTICES`), exported from `index.ts`; embed the vectors as `SURFACE_TRIANGLE_TEST_VECTORS` (`SURFACE_TRIANGLE_SPLIT_SCHEMA` names the vector file's `schema`).
    — **Why:** the frontend preview and the backend calculation must produce the same triangles.
    — **Done when:** both runtimes reproduce every vector (triangles and error codes); mirrored unit tests cover each rejection with its message and the normal sign of every triangle; the TS embed equals the canonical vector file; the wheel copy equals the canonical file.
    — **Consumers affected:** CPCA Absolute Deviation (T13), CFN preview (T16), `point_cloud_check` validator.
    — **Done:** `split_into_triangles` / `splitIntoTriangles` with seven error codes, 1000-point cap, mirrored tests (Python 25, TypeScript 44) and the TS vector embed; files: `python/canvastekk_workflow_sdk/surface_triangles.py`, `python/tests/test_surface_triangles.py`, `python/canvastekk_workflow_sdk/data/schemas/surface-triangles/vectors/split.json`, `typescript/src/surface-triangles.ts`, `typescript/src/surface-triangles-vectors.json`, `typescript/tests/surface-triangles.test.ts`, `typescript/src/index.ts`; fixes: one vitest chain (`.toBe().toBe()`) split after a one-off strict tsc run

### Phase 2: `point_cloud_check.check` body 2.0.0 (plan step 1.1)

- [x] **2.1** Add `schemas/result-body/point_cloud_check.check/2.0.0.json` (closed objects, `if/then` on `check.kind`, histogram edges `const`, row `extra` as four closed shapes) and its wheel copy under `python/canvastekk_workflow_sdk/data/schemas/result-body/`.
    — **Why:** the PCC body is only described in CPCA markdown and FE zod; the SDK is the existing home for body schemas.
    — **Done when:** `Draft7Validator.check_schema` passes; the wheel copy is byte-identical to the canonical file; every object definition closes `additionalProperties`; Ajv in strict mode compiles it without warnings.
    — **Consumers affected:** CPCA publisher, CFN 2.0.0 parser.
    — **Done:** closed schema with `if/then` on `check.kind`, 501-edge `const`, four closed `extra` shapes, `summary` definition; Ajv strict compiles without warnings; files: `schemas/result-body/point_cloud_check.check/2.0.0.json` (+ wheel copy); fixes: `additionalItems` removed beside object-form `items` (Ajv strict); stale formatter input caught by the drift check
- [x] **2.2** Add `python/canvastekk_workflow_sdk/point_cloud_check.py`: `load_point_cloud_check_schema`, `validate_point_cloud_check_body`, `validate_point_cloud_check_summary`, `DEVIATION_HISTOGRAM_BINS_MM`, `DEVIATION_HISTOGRAM_BIN_COUNT`, overflow indices, `deviation_histogram_bin_index`, `PointCloudCheckError`; mirror them in `typescript/src/point-cloud-check.ts` (`POINT_CLOUD_CHECK_BODY_SCHEMA_2_0_0`, label/version constants) and export from `index.ts`.
    — **Why:** consumers need one validator that states the schema plus the rules a schema cannot (histogram order, triangle indices, identity per row kind).
    — **Done when:** Python and TS validators accept and refuse the same shared vectors; the edges constant equals the schema `const` in both runtimes; the dependency list in `python/pyproject.toml` is unchanged.
    — **Consumers affected:** CPCA publisher, CISA, CFN.
    — **Done:** Python module (loader, body and summary validators, edges constant, bin index) and its TypeScript mirror exported from the index; mirrored tests (Python 32, TypeScript 25); dependency list unchanged; files: `python/canvastekk_workflow_sdk/point_cloud_check.py`, `python/tests/test_point_cloud_check.py`, `typescript/src/point-cloud-check.ts`, `typescript/tests/point-cloud-check.test.ts`, `typescript/src/index.ts`; fixes: `extra` pinned by `if/then` on `check` instead of `oneOf` so both runtimes name the unexpected key; Ajv `if` errors skipped as summaries; unused test imports
- [x] **2.3** Add `examples/scan-to-ifc-2.0.0.json`, `examples/absolute-deviation-surfaces-2.0.0.json`, `examples/absolute-deviation-old-path-2.0.0.json` and `vectors/bodies.json` (patch-based accept and refuse cases: per-point arrays under several keys, scalar or empty `scan_file_ids`, missing `files`, a second file, tolerance parameter on a report, missing report fields, histogram out of range / unsorted / duplicate bin, unknown keys, row rules, old path without verdict; plus summary cases).
    — **Why:** the examples are the fixtures T5/T7/T13 import; the vectors prove both runtimes judge the same way.
    — **Done when:** every example validates under both runtimes; every refuse vector is refused by both at the named path; the per-point-array and old-path ACs are each a named vector.
    — **Consumers affected:** CPCA, CFN, CWE fixtures.
    — **Done:** three examples and 63 patch-based vectors (52 body, 11 summary), every refusal pinned to its path in both runtimes; files: `schemas/result-body/point_cloud_check.check/examples/*.json`, `schemas/result-body/point_cloud_check.check/vectors/bodies.json` (+ wheel copies); fixes: vector paths for `required` errors name the missing key
- [x] **2.4** List the schema in `schemas/result-body/README.md` and document the body, summary, histogram indexing and old-path rules in `docs/RESULT-FILE.md`.
    — **Why:** the README table is the published index of body schemas; the doc is where producers and readers look.
    — **Done when:** the README table names `point_cloud_check.check/2.0.0.json` and its copies; `docs/RESULT-FILE.md` has a `point_cloud_check.check` 2.0.0 section.
    — **Consumers affected:** CPCA, CFN, CWE docs.
    — **Done:** README table row plus copies and companions paragraph; `docs/RESULT-FILE.md` gains the 2.0.0 section (shapes, rows, histograms, summary, files, examples) and a Split into triangles section; files: `schemas/result-body/README.md`, `docs/RESULT-FILE.md`; fixes: none

### Phase 3: Surface bundle metadata 1.0.0 (plan step 1.2)

- [x] **3.1** Add `schemas/surface-bundle/1.0.0.json`, its `README.md`, wheel copy, and `examples/ifc-surfaces.json`, `examples/user-surfaces.json`, `vectors/metadata.json`.
    — **Why:** one bundle contract for user and IFC surfaces without numpy in the SDK.
    — **Done when:** the schema validates as draft-07; canonical and wheel copies match; both examples validate in both runtimes; Ajv strict compiles it without warnings.
    — **Consumers affected:** CISA 4.x (writer), CPCA 5.x (reader).
    — **Done:** closed schema (`if/then` on `source`), README, wheel copy, two examples and 48 patch-based vectors; Ajv strict compiles without warnings; files: `schemas/surface-bundle/1.0.0.json`, `schemas/surface-bundle/README.md`, `schemas/surface-bundle/examples/*.json`, `schemas/surface-bundle/vectors/metadata.json` (+ wheel copies); fixes: none
- [x] **3.2** Add `python/canvastekk_workflow_sdk/surface_bundle.py` (`load_surface_bundle_schema`, `validate_surface_bundle_metadata`, `SurfaceBundleError`) and `typescript/src/surface-bundle.ts` (`SURFACE_BUNDLE_SCHEMA_1_0_0`, `validateSurfaceBundleMetadata`, `SurfaceBundleError`), exported from `index.ts`.
    — **Why:** the cross-table rules (index tables strictly increasing, array shapes agree with the surface triangle counts, every surface names a known element, member file ids known, kept and dropped copies share a GlobalId) cannot be stated in JSON Schema.
    — **Done when:** every accept vector passes and every refuse vector fails in both runtimes at the named path; the dependency list is unchanged.
    — **Consumers affected:** CISA, CPCA.
    — **Done:** Python module and TypeScript mirror with the cross-table rules, both refusing at the same path on all 48 shared vectors; mirrored tests (Python 11, TypeScript 8); dependency list unchanged; files: `python/canvastekk_workflow_sdk/surface_bundle.py`, `python/tests/test_surface_bundle.py`, `typescript/src/surface-bundle.ts`, `typescript/tests/surface-bundle.test.ts`, `typescript/src/index.ts`; fixes: none
- [x] **3.3** Register the three module pairs in `python/tests/test_parity.py` `MIRROR_PAIRS` so a new export on one side without the other fails.
    — **Why:** the parity guard has teeth only for modules listed as mirrors.
    — **Done when:** `test_parity.py` passes with the new pairs and no unlisted names.
    — **Consumers affected:** SDK maintainers.
    — **Done:** three mirror pairs registered with commented py-only (loaders, type aliases) and ts-only (embedded constants, vector export) entries; files: `python/tests/test_parity.py`; fixes: Python error codes folded into `SURFACE_SPLIT_ERROR_CODES` so both sides expose the same names

### Phase 4: Docs sweep and exit gate

- [x] **4.1** Update `README.md` (Result Files line and a Surface geometry section), `python/README.md` and `typescript/README.md` (new sections: Point Cloud Check result body, Surface bundle, Split into triangles).
    — **Why:** SDK changes must sweep the root and language READMEs in the same change.
    — **Done when:** `grep` for each new module name finds it in the root README and its language README.
    — **Consumers affected:** node authors.
    — **Done:** root README gains the published-schema sentence and a Surface deviation section; both language READMEs gain three sections (result body, bundle, splitter) with import lines; files: `README.md`, `python/README.md`, `typescript/README.md`; fixes: none
- [x] **4.2** Run the full gate (ruff, pytest, eslint, tsc, vitest, tsup build, pack-test) on the final tree and record the memo.
    — **Why:** the ticket exit gate is `tier=full`.
    — **Done when:** every gate command exits 0 on the pushed SHA.
    — **Consumers affected:** PR review, release.
    — **Done:** full gate green on dcb813c (ruff, pytest 1655, eslint, tsc, vitest 742, tsup build, pack-test) and again on the review-fix tree cef9783 (pytest 1658); files: none (gate run); fixes: two Minor code-review findings (splitter: a huge int now raises INVALID_POINT instead of OverflowError; bin index: a non-number returns None like the TypeScript twin)

## Technical Notes

- Validators follow `ifc_consolidation.py`: schema first (first error by path), then the rules a schema cannot state. TS compiles with `new Ajv({ allErrors: true, strict: false })` after deleting `$id`, as `bundle.ts` does.
- Shared files: canonical under `schemas/`, wheel copy under `python/canvastekk_workflow_sdk/data/schemas/`, TS copy under `typescript/src/` (JSON import with `with { type: "json" }`). Every copy has a drift test in both runtimes.
- Avoid union `type` arrays in the new schemas (Ajv strict warns); use `oneOf` for nullable numbers. Keep integral numbers integral in shared files. `additionalItems` only beside array-form `items` (Ajv strict refuses it otherwise).
- Test fixture versions: the "unknown version" literal is `9.9.9`, never a roadmap version.
- New vitest files are type-checked with a one-off `tsc --noEmit --strict ...` before the gate is called green.
- Pytest runs with `PYTHONPATH=<worktree>/python`; poetry with `PYTHON_KEYRING_BACKEND=keyring.backends.null.Keyring`.
- E2E: no Playwright config in this repo and no frontend code touched → n.a.

## Risks & Mitigation

- **Ajv strict mode rejects a construct** (tuple `items`, `if/then`, `const` arrays): probed before writing the schema; all compile under `new Ajv()`.
- **Producers need a key the closed shapes do not carry**: a new key is a minor schema version (2.1.0), per the folder rule "never edit a released schema in place".
- **Float predicates differ between runtimes**: the splitter uses only `+ - * /`, comparisons and `sqrt` in the same order; shared vectors pin the outputs.
- **Release blocked on confirmation**: T5/T6/T7 pin bumps wait for the release PR; the recipe is in the final report.

## Trace

GATE ab7f2ff tier=full lint=t typecheck=t build=t unit=t e2e=n.a
LOG full gate: Phase 1 touched the package entry point `typescript/src/index.ts` (critical-area anchor)
GATE 69112f4 tier=full lint=t typecheck=t build=t unit=t e2e=n.a
LOG full gate: Phase 2 touched the package entry point `typescript/src/index.ts` (critical-area anchor)
GATE 434870d tier=full lint=t typecheck=t build=t unit=t e2e=n.a
LOG full gate: Phase 3 touched the package entry point `typescript/src/index.ts` (critical-area anchor)
GATE dcb813c tier=full lint=t typecheck=t build=t unit=t e2e=n.a
GATE cef9783 tier=full lint=t typecheck=t build=t unit=t e2e=n.a
LOG review fix: re-gated full after two Minor code-review findings (splitter huge int, bin index parity); ticket exit gate ran on dcb813c and again on cef9783
