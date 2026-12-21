# PLAN: Publish the HS photo assessment.v1 output contract

**Branch**: feat/447
**Issue**: https://github.com/betekk/canvastekk-workflow-sdk/issues/447
**Base**: dev

## Acceptance Criteria

- [x] One-photo B2 and two-photo B1 outputs validate against the same published schema.
- [x] Readings support `answered`, `uncertain`, and `not_evaluated`. An answered reading carries a typed answer; otherwise the answer is null. Confidence is nullable `{value, type}`, with value in 0–1 and type `probability` or `model_score`.
- [x] Fixtures distinguish a wrong object, insufficient visual evidence, and an unavailable B1 face after a technical failure. Invalid and unsupported payloads are rejected by the respective readers.
- [x] `unit_ref` remains optional. The contract supports findings without an overall verdict, and the pilot fixtures emit no overall pass/fail.

## Dependency & Consumer Map

| Node | Depends on | Consumers | Change risk |
| --- | --- | --- | --- |
| `schemas/workflow-output/assessment/1.0.0.json` | Existing Draft 7 `WorkflowNodeManifest.output_schema` | Python resource mirror, TypeScript module, CVSA writer, CWE node/END output declarations | High: wire contract |
| `schemas/workflow-output/assessment/examples.json` | Canonical assessment schema | Python and TypeScript package fixtures, CVSA and frontend contract tests | Medium: shared baseline |
| `python/canvastekk_workflow_sdk/data/schemas/workflow-output/assessment/` | Canonical schema and examples | Python wheel, `photo_assessment.py` | Medium: installed assets |
| `python/canvastekk_workflow_sdk/photo_assessment.py` | Packaged JSON, Draft 7 validator | CVSA writer and Python consumers, `python/tests/test_photo_assessment.py` | High: producer boundary |
| `typescript/src/photo-assessment.ts` | Canonical JSON, Ajv | Dedicated browser-compatible package subpath, frontend reader, `typescript/tests/photo-assessment.test.ts` | High: consumer boundary |
| `typescript/package.json`, `typescript/tsup.photo-assessment.config.ts` | Assessment module; existing browser build convention | npm artifact, existing build consumers and package exports | High: build and export surface |
| `schemas/workflow-output/assessment/invalid.json`, `python/tests/test_photo_assessment.py`, `typescript/tests/photo-assessment.test.ts`, `typescript/tests/photo-assessment-fixture.ts`, `typescript/tests/workflow-inputs-browser.test.ts`, `typescript/tsconfig.tests.json`, `typescript/scripts/pack-test.sh` | Both SDK modules, same schema/examples | Local and CI suites, type and artifact checks | Medium: catches drift |
| `schemas/workflow-output/assessment/README.md`, `README.md`, `python/README.md`, `typescript/README.md` | Public assessment entry points | Node, workflow and frontend authors | Low: adoption |

## Implementation Phases

### Phase 1: Ship the assessment output contract

- [x] **1.1** Define the nested assessment output schema.
    — **Why:** CVSA and CWE need one embeddable node output definition.
    — **Done when:** Draft 7 validates the schema and accepts the B1 and B2 outputs; invalid status/answer combinations and confidence values fail schema validation.
    — **Consumers affected:** CVSA, CWE, both SDK readers.
    — **Done:** Draft 7 accepts B1/B2 as node outputs and embedded assessments; files: `schemas/workflow-output/assessment/1.0.0.json`; fixes: none.
- [x] **1.2** Publish canonical pilot fixtures.
    — **Why:** Producer and renderer tests need the same evidence and technical-failure cases.
    — **Done when:** Shared examples cover B2, complete B1, wrong object, insufficient evidence and technical B1 partial; the examples contain no overall verdict and demonstrate optional unit reference.
    — **Consumers affected:** CVSA and frontend tests.
    — **Done:** Five canonical examples show both photo layouts and distinct evidence and technical outcomes; files: `schemas/workflow-output/assessment/examples.json`; fixes: none.
- [x] **1.3** Expose the contract from the Python SDK.
    — **Why:** CVSA needs typed output and fail-closed validation using actual wheel resources.
    — **Done when:** The installed wheel loads the schema/examples and the reader rejects malformed, unsupported and inconsistent subject references.
    — **Consumers affected:** CVSA and other Python SDK callers adopting the contract.
    — **Done:** The built wheel exposes typed reads and a byte-identical schema and fixture mirror; files: `python/canvastekk_workflow_sdk/photo_assessment.py`, `python/canvastekk_workflow_sdk/data/schemas/workflow-output/assessment/`; fixes: none.
- [x] **1.4** Expose the contract from the TypeScript SDK.
    — **Why:** The frontend needs a typed reader and test fixtures through a browser-compatible entry.
    — **Done when:** The built package exposes the documented subpath, loads the examples in both module formats and rejects malformed, unsupported and inconsistent subject references.
    — **Consumers affected:** Frontend and other TypeScript SDK callers adopting the contract.
    — **Done:** The packed SDK exposes the subpath with working ESM, CommonJS, declaration and browser-bundle paths; files: `typescript/src/photo-assessment.ts`, `typescript/package.json`, `typescript/tsup.photo-assessment.config.ts`; fixes: none.
- [x] **1.5** Pin cross-language acceptance, rejection and type coverage.
    — **Why:** Consumer readers must agree on which provider outputs render.
    — **Done when:** Tests fail on untouched dev for missing contract entry points, pass after integration, and show both readers reject representative invalid versions, types, classifications and broken references; the TypeScript type fixture checks status/answer narrowing.
    — **Consumers affected:** Producer and renderer contract tests, SDK CI.
    — **Done:** Each reader passed 24 contract tests; the new tests failed on untouched dev for missing reader modules, and the compile-time reading fixture passed; files: shared invalid vectors, Python/TypeScript tests, TypeScript test config, `typescript/scripts/pack-test.sh`; fixes: put the TypeScript error directive on the failing assignment, extend browser-entry expectations, and anchor the package smoke install to its scratch project.
- [x] **1.6** Document the installed consumption paths.
    — **Why:** The teams integrating this result need to find the same versioned schema and fixtures without importing internal files.
    — **Done when:** The SDK READMEs link to the contract and its examples match verified public entry points.
    — **Consumers affected:** CVSA, CWE and frontend engineers.
    — **Done:** The SDK READMEs link to verified consumption examples; files: `README.md`, `python/README.md`, `typescript/README.md`, `schemas/workflow-output/assessment/README.md`; fixes: none.

## Technical Notes

Use `output_schema.properties.assessment` for workflows that forward the nested
object. The contract has no manifest extension and writes no result file.
The reader adds checks for unique check and subject IDs and exactly one reading
per declared subject per check, which Draft 7 cannot express with dynamic IDs.

## Dependencies

No incoming blockers. CVSA, CWE and frontend integration are outside this PR.

## Risks & Mitigation

- Packaging drift: compare the installed/schema resources with the canonical files and smoke-test wheel and npm artifacts.
- Semantic drift: run the same fixture cases through both readers and require explicit evidence or technical classification on each photo.

## Trace

LOG Full gate required for the new wire schema, cross-module consumers and package entry.
LOG Gate fixes: updated the browser build-order pin and made the npm artifact smoke test use an explicit scratch project.
GATE dbe2aca tier=full lint=t typecheck=t build=t unit=t e2e=n.a

The gate ran on the staged Git tree `dbe2aca55a646667aa133e1aafd028ac01c66b7c`.
Only this PLAN's completion evidence differs in the implementation commit.
Python: 2,802 SDK and 7 echo-node tests; TypeScript: 1,779 tests.
Built wheel resources and installed npm ESM/CommonJS, declarations and browser
bundling passed. Inline diff review found no blockers or requirements gaps.
