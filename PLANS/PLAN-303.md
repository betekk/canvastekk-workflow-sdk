# PLAN: Add `model_check.check` body 2.3.0 with `elements[]` for multi-element findings

**Branch**: feat/303
**Issue**: https://github.com/betekk/canvastekk-workflow-sdk/issues/303
**Base**: dev

## Acceptance Criteria

- [ ] AC1 — The 2.3.0 schema, example and `elements` vectors exist under `schemas/result-body/model_check.check/` and byte-identically in the packaged mirror; `load_check_body_schema("2.3.0")` returns that schema, `CHECK_RESULT_SCHEMA_VERSION_2_3_0` and `GROUPED_CHECK_RESULT_SCHEMA_VERSIONS` name it, and the built wheel carries all three files.
- [ ] AC2 — A measurement carrying both `element_id` and `elements` is refused by the shipped schema in Python (Draft 7) and TypeScript (Ajv), and `CheckResultReader.iter_findings()` raises `INVALID_RESULT_FILE` on such a body.
- [ ] AC3 — `iter_findings()` yields a multi-element measurement with `elements` unchanged; `element(global_id)` returns that row for every member GlobalId; `failures()` lists every member GlobalId in `global_ids`.
- [ ] AC4 — A release that carries result body 2.3.0 is published for the IFC service to pin, through the repository's `release`-label trigger.
- [ ] AC5 — Every released schema file (1.0.0 through 2.2.0) is byte-unchanged; the 2.2.0 example validates unchanged under 2.3.0; TypeScript exports `MODEL_CHECK_CHECK_BODY_SCHEMA_2_3_0` deep-equal to the canonical file; every vector case passes in both SDK lanes; a grouped tag with no shipped schema still fails at open.
- [ ] AC6 — `docs/RESULT-FILE.md` documents 2.3.0, the never-both rule and the reader semantics; the 2.1.0 and 2.2.0 sections are unchanged.

## Dependency & Consumer Map

_Before writing steps, list each touched file/module and who consumes it. Use `codegraph_callers` (code) or `tofu graph` + grep (IaC)._

| Node (file/module) | Depends on (must precede) | Consumers (who depends on this) | Change risk |
|---|---|---|---|
| `schemas/result-body/model_check.check/2.3.0.json`, `examples/nested-2.3.0.json`, `vectors/elements.json` (new) | immutable 2.2.0 schema and example | canonical contract; Python and TypeScript parity tests; IFC service producer (`verdict_seam._nested_body_validator`); FE viewer #3824 | high |
| `python/canvastekk_workflow_sdk/data/schemas/result-body/model_check.check/{2.3.0.json, examples/nested-2.3.0.json, vectors/elements.json}` (new mirror) | canonical files | installed `load_check_body_schema` and `CheckResultReader`; wheel consumers (IFC service) | high |
| `python/canvastekk_workflow_sdk/check_verdict.py` | shipped 2.3.0 schema | `check_result_reader.py`; IFC service version gates importing `GROUPED_CHECK_RESULT_SCHEMA_VERSIONS` (`verdict_seam.py`, `ifc_model_check_finding_statements_http/handler.py`) | high |
| `python/canvastekk_workflow_sdk/check_result_reader.py` | 2.3.0 measurement definition | every `CheckResultReader` user (IFC service summary and statements); `__init__.py` re-exports | high |
| `typescript/src/check-verdict.ts`, `typescript/src/index.ts` | canonical 2.3.0 schema | published TypeScript validators; FE viewer #3824 contract tests | high |
| `python/tests/test_check_result_reader.py`, `python/tests/test_element_vectors.py` (new), `typescript/tests/check-verdict.test.ts` | schema, vectors and reader | regression evidence | medium |
| `docs/RESULT-FILE.md` | final schema and reader semantics | producer and consumer implementers | medium |
| `README.md`, `python/README.md`, `typescript/README.md` | — | none for this surface: `grep` finds no mention of the changed symbols, so no edit | n.a. |

## Implementation Phases

_Every step MUST be atomic and carry rationale. Reject any step missing a "Why"._

### Canonical step format
- [ ] **N.M** <single atomic action — verb + target + outcome>
    — **Why:** <what this unblocks / why it must precede others>
    — **Done when:** <objective, checkable completion signal>
    — **Consumers affected:** <who depends on this; none if N/A>

### Phase 1: Publish the 2.3.0 contract, example and vectors

- [ ] **1.1** Add canonical and packaged `2.3.0.json` as an additive copy of 2.2.0: the measurement gains an optional `elements[]` (`minItems` 2; each entry `element_id`, `element_id_type` `ifc_guid`, optional `element_id_source_file` and `role`, `additionalProperties: false`) and `not: {required: [element_id, elements]}`; leave every released schema file byte-unchanged.
    — **Why:** producers and readers need one immutable, versioned contract before any 2.3.0 result is emitted.
    — **Done when:** Draft 7 accepts the unchanged 2.2.0 example and refuses a both-identities row, a single-entry list and an unknown entry member; `git diff --stat origin/dev -- schemas/result-body/model_check.check/{1.0.0,2.0.0,2.1.0,2.2.0}.json` is empty; the packaged copy is byte-identical (`cmp`).
    — **Consumers affected:** Python and TypeScript validators, IFC service producer, FE viewer.
- [ ] **1.2** Add canonical and packaged `examples/nested-2.3.0.json`: every 2.2.0 member plus a single-element row (`element_id` + `element_id_type`) and two multi-element rows (a pair with roles and source files; a run with only the required entry members).
    — **Why:** a complete valid example pins the intended additive shape and gives every consumer one fixture.
    — **Done when:** both copies are byte-identical and validate under Draft 7 and Ajv.
    — **Consumers affected:** SDK tests, IFC service and FE fixture authors.
- [ ] **1.3** Publish `vectors/elements.json` (named accept and refuse cases, each one measurement) canonically and in the packaged mirror, and run every case through the shipped and packaged 2.3.0 schema in `python/tests/test_element_vectors.py`.
    — **Why:** both SDK validators and downstream producers must agree on every accept and refuse case; the fixture is the shared proof.
    — **Done when:** packaged vectors equal the canonical bytes; each case validates exactly as its `valid` flag says; the list names the never-both, `minItems`, missing-type, unknown-member, non-GUID, bad-file-id and over-long-role refusals and the repeated-element acceptance.
    — **Consumers affected:** SDK Python tests; IFC service and FE tests that reuse the vectors.
- [ ] **1.4** Export `CHECK_RESULT_SCHEMA_VERSION_2_3_0` and `MODEL_CHECK_CHECK_BODY_SCHEMA_2_3_0` from `typescript/src/check-verdict.ts` and `index.ts`, and add parity, rejection and vector tests beside the 2.2.0 tests.
    — **Why:** publishing only the Python mirror would leave the TypeScript contract at 2.2.0 and split the SDK's cross-language guarantee.
    — **Done when:** Ajv deep-equals the canonical 2.3.0 file, accepts the 2.2.0 and 2.3.0 examples, refuses a both-identities row, matches every vector's `valid` flag, and both symbols are reachable from the package root.
    — **Consumers affected:** published TypeScript SDK consumers and FE contract tests.

### Phase 2: Loader entry, reader attribution and documentation

- [ ] **2.1** Add `CHECK_RESULT_SCHEMA_VERSION_2_3_0`, append it to `GROUPED_CHECK_RESULT_SCHEMA_VERSIONS`, and list the 2.2.0 and 2.3.0 constants in `__all__`.
    — **Why:** the IFC service gates `result_body_version` on that tuple, so without the entry no producer can select 2.3.0; the loader then finds the shipped file by version.
    — **Done when:** `load_check_body_schema("2.3.0")["$id"]` ends in `:2.3.0`; `"2.3.0" in GROUPED_CHECK_RESULT_SCHEMA_VERSIONS`; `open_check_result` opens a 2.3.0 file; a grouped tag with no shipped schema still raises `UNSUPPORTED_RESULT_SCHEMA_VERSION`.
    — **Consumers affected:** IFC service version gates, every `CheckResultReader` user.
- [ ] **2.2** Resolve element identity through one `_element_ids(row)` helper in `check_result_reader.py`: `element()` matches a row when the GlobalId is its `element_id` or any `elements[]` member, and the compact `global_ids` lists every member; `file_id` stays `None` for a multi-element row.
    — **Why:** shipping the schema alone would hide a pair finding from `element()` for both of its elements and show `global_ids: []` for it, which reads as "no element".
    — **Done when:** `element()` returns the pair row for each member GlobalId; the `failures()` item lists both ids (capped at 8 with `omitted`); `file_id` is `None`; a both-identities body raises `INVALID_RESULT_FILE` matching `malformed measurement`; malformed `elements` is never stripped; existing 0.x, 1.x and 2.x reader tests pass unchanged.
    — **Consumers affected:** every `CheckResultReader` user; IFC service summary and statements.
- [ ] **2.3** Re-point the unshipped-version refusal fixture in `python/tests/test_check_result_reader.py` from `2.3.0` to a far-future grouped tag, and add `2.3.0` to the nested-findings and compact-query version lists.
    — **Why:** `2.3.0` was the "grouped but unshipped" counterexample; shipping it would turn that refusal test into a false verdict.
    — **Done when:** the refusal test passes for the new fixture with `UNSUPPORTED_RESULT_SCHEMA_VERSION`, and 2.3.0 runs through both existing parametrized reader tests.
    — **Consumers affected:** SDK Python test suite.
- [ ] **2.4** Append a 2.3.0 section to `docs/RESULT-FILE.md` (the `elements[]` keys, the never-both rule, the reader semantics, the vectors link) and move the "currently 2.0.0 through 2.2.0" sentence to 2.3.0; leave the 2.1.0 and 2.2.0 sections unchanged.
    — **Why:** producers and renderers need the contract and the compact-read semantics in the SDK's canonical documentation.
    — **Done when:** a diff shows only the new section and the one version sentence; the section links the schema, example and vectors.
    — **Consumers affected:** SDK users, IFC service and FE implementers.
- [ ] **2.5** Run the full SDK gate on the final tree (Python Ruff, compile smoke, full pytest, wheel build and installed-wheel smoke; TypeScript ESLint, both typechecks, full Vitest, tsup build and dist smoke), tick the satisfied ACs and record the final-SHA full-gate memo.
    — **Why:** this is a public schema plus a cross-module reader change, so the ticket exit gate is full.
    — **Done when:** every gate is green, the built wheel exposes the 2.3.0 schema, example and vectors through `load_check_body_schema` and package resources, the `feat` commit subjects and the PR release-note sentence name result body 2.3.0, no AC remains unchecked, and `GATE <short-sha> tier=full` names the pushed tree.
    — **Consumers affected:** all SDK release consumers.

## Technical Notes

- Draft source: betekk/canvastekk-ifc-service-app `docs/element-attribution-decisions.md` (decision (b), checks 03, 07, 09, 10 and 11 pair rows, 12, 13 multi-id refusals, 22).
- **Gate Q1 — entry `element_id` shape.** Plan uses the IFC GUID pattern `^[0-3][0-9A-Za-z_$]{21}$` (same as the measurement-level `element_id`), not the draft's `minLength: 1`. Reason: `element_id_type` is the const `ifc_guid`, and the seam's `_verified` already drops non-GUID ids. Recommended answer: GUID pattern.
- **Gate Q2 — entry `element_id_source_file` shape.** Plan mirrors the measurement-level `oneOf [{integer, minimum 1}, {string, minLength 1}]`, not the draft's integer-only. Reason: one concept, one type inside one schema; the IFC service emits integers, a subset. Recommended answer: mirror the measurement-level shape.
- **Gate Q3 — release trigger for AC4.** Two repository patterns exist: #299 (2.2.0) carried `release` + `minor` on the feature PR and published on merge; #301 was followed by the separate no-file release PR #302 (`chore(release): v1.8.0`). Recommended answer: `release` + `minor` on this PR, provided `dev` still equals the v1.8.0 release commit at Step 10a.
- No `uniqueItems` on `elements`: a zone sequence may legitimately revisit an element, so duplicates are the producer's call (pinned by a vector).
- `role` stays the draft's `{type: string, maxLength: 64}`.
- Reader semantics: `_element_ids(row)` is the single place a grouped row's identity is resolved. The compact `file_id` is `None` for a multi-element row because the schema forbids a top-level `element_id_source_file` without `element_id`; per-entry files ride the lossless `elements[]`. Upgrade path: return the shared file when a compact consumer needs it.
- Malformed `elements` is never stripped (unlike optional `report_visual_refs` / `spatial_context`): element identity is required evidence and is never guessed.
- The SDK writer is unchanged: `Reading` and `to_body()` still emit the 1.0.0 shape; the IFC service seam lifts evidence into 2.x rows. IFC service follow-ups (out of scope, listed in the PR): add `elements` to the `_nested_body` lift list, widen the `version == "2.2.0"` attachments to 2.2.0-or-later, add `verified_elements=[...]`.
- No TypeScript runtime vectors module: the TypeScript lane reads the canonical vectors file. Add an export when a consumer asks for one.
- Version tolerance stays bounded by shipped schema resources (decision of #297): a syntactically grouped tag without a schema file fails at open.
- Release notes come from the squash-merged `feat` commit. The PR body must carry a release-note sentence naming `model_check.check` result body **2.3.0**; never hand-edit `CHANGELOG.md`.

## Dependencies

None in the run. The IFC service producer ticket and FE viewer #3824 are blocked by this merge and release.

## Risks & Mitigation

- **Risk:** a both-identities or malformed `elements` body is read as valid. **Mitigation:** the schema `not` clause, the shared vectors, and reader refusal tests in both lanes.
- **Risk:** jsonschema and Ajv disagree on `not`, `dependencies` or `const`. **Mitigation:** the same vectors file runs through both validators.
- **Risk:** 2.2.0 and earlier bodies break. **Mitigation:** released schema files byte-unchanged (diff check in 1.1), the 2.2.0 example validates under 2.3.0, and the existing parametrized reader tests gain 2.3.0.
- **Risk:** the IFC service selects 2.3.0 before its seam writes `elements` or attaches drawings. **Mitigation:** 2.3.0 is opt-in through `result_body_version`; the PR body lists the seam follow-ups.
- **Risk:** a release publishes unintended content. **Mitigation:** the `release` label is applied only on explicit confirmation (Gate Q3) and `dev` is re-checked against the v1.8.0 release commit at Step 10a.

## Trace

