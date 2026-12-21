# PLAN: Make assessment.v1 the canonical nested wire envelope

**Branch**: feat/450
**Issue**: https://github.com/betekk/canvastekk-workflow-sdk/issues/450
**Base**: dev

## Acceptance Criteria

- [x] The exported writer schema, canonical B1/B2 fixtures and docs use a literal `assessment.v1` envelope. Bad or unknown versions are rejected.
- [x] Python and TypeScript validate the same nested contract, with existing subject-link and reading rules intact. Previously published `assessment.schema_version` payloads remain readable for compatibility. Mixed envelopes are rejected.
- [ ] Verify the new envelope in the built wheel and npm tarball and publish a corrected SDK release before CVSA or CFN pins the package for the pilot.
    — Artifact verification passed; publication remains open for the release owner.

## Dependency & Consumer Map

| Node | Depends on | Consumers | Change risk |
| --- | --- | --- | --- |
| `schemas/workflow-output/assessment/{1.0.0,examples}.json` and `python/canvastekk_workflow_sdk/data/schemas/workflow-output/assessment/` | Existing Draft 7 output schema and fixture content | CVSA writers, CWE `__end__`, both SDK modules and wheel/npm packs | High: writer shape |
| `python/canvastekk_workflow_sdk/photo_assessment.py`, `typescript/src/photo-assessment.ts` | Canonical schema and fixtures | Published v1.30 reader and fixture callers, frontend reader, CVSA producers | High: compatibility |
| `schemas/workflow-output/assessment/invalid.json`, `python/tests/test_photo_assessment.py`, `typescript/tests/photo-assessment.test.ts`, `typescript/tests/photo-assessment-fixture.ts` | Canonical and compatibility APIs | SDK CI and integration callers | Medium: validation parity |
| `typescript/scripts/pack-test.sh` | New and retained API exports | npm ESM/CommonJS consumers and SDK CI | Medium: installed artifact |
| `schemas/workflow-output/assessment/README.md`, root and SDK READMEs | Public writer and reader API names | Node, seeder and frontend engineers | Low: adoption |

## Implementation Phases

### Phase 1: Correct the writer and preserve existing readers

- [x] **1.1** Nest the writer contract and canonical fixtures under the literal version key.
    — **Why:** Pilot writers and workflow seeds need to agree on one output path.
    — **Done when:** Draft 7 accepts nested B1/B2, denies discriminator/unknown/mixed writer shapes, and the previous findings body matches after removing the old discriminator.
    — **Consumers affected:** CVSA, CWE, wheel and npm packs.
    — **Done:** Both Draft 7 validators rejected the nested samples on dev and accepted them in the corrected schema; structural comparison proved the findings schema and all five fixture bodies unchanged; files: canonical and wheel schema/example assets; fixes: none.
- [x] **1.2** Normalize both input forms at the Python reader boundary.
    — **Why:** Previously published payloads and existing Python return types must stay usable.
    — **Done when:** The Python canonical reader and fixture loader return the nested form, v1.30 reader and fixture functions retain their old types and results, and both forms use the same shape and subject checks.
    — **Consumers affected:** CVSA and Python SDK callers.
    — **Done:** Both reader forms validate through one boundary; exact prior fixtures still read and round-trip with the old API; files: `python/canvastekk_workflow_sdk/photo_assessment.py`; fixes: none.
- [x] **1.3** Normalize both input forms at the TypeScript reader boundary.
    — **Why:** The frontend needs one canonical read model during rollout without disrupting current TypeScript callers.
    — **Done when:** The TypeScript canonical reader and fixture loader return the nested form, v1.30 reader and fixture functions retain their old types and results, and both forms use the same shape and subject checks.
    — **Consumers affected:** CFN and TypeScript SDK callers.
    — **Done:** Both readers support canonical and legacy inputs; the consumer fixture pins the old and new types; files: `typescript/src/photo-assessment.ts`; fixes: none.
- [x] **1.4** Verify boundary and shipped artifact behavior.
    — **Why:** Acceptance must hold across both implementations and packages.
    — **Done when:** Shared cases exercise both wire forms, malformed versions, mixed envelopes and reading rules; regression probes fail on dev and pass after the fix; wheel and npm smoke tests use the new and retained APIs.
    — **Consumers affected:** CI, package publishers, and pilot integrators.
    — **Done:** 45 assessment tests passed per language, and the built wheel and installed npm ESM/CJS outputs verified the envelope APIs and backward reads; files: shared invalid vectors, Python/TypeScript assessment tests and type fixture, `typescript/scripts/pack-test.sh`; fixes: none.
- [x] **1.5** Document the canonical writer and compatible consumers.
    — **Why:** Pilot teams need to adopt the corrected release without application-local reshaping.
    — **Done when:** Published SDK docs name and demonstrate the nested writer and read APIs, identify the compatibility APIs, and state the release dependency.
    — **Consumers affected:** CVSA, CWE and CFN engineers.
    — **Done:** Documented the literal path, canonical fixture loaders, retained APIs, and publication dependency; files: root, Python, TypeScript and assessment READMEs; fixes: none.

## Technical Notes

Use a single findings schema and fixture set. Keep the existing v1.30
writer helpers and schema artifact unchanged. Add explicit envelope writer,
reader and fixture APIs; derive the v1.30 compatibility examples from
the canonical assets. Readers accept both.

## Dependencies

The parent owns CI, merge and a separate SDK release after this PR. Use
`Part of #450` in the implementation PR and leave publication and closure
pending until both artifacts are attached to the corrected release.

## Risks & Mitigation

Normalize only the recognized legacy discriminator before validating the
canonical envelope. Keep unknown fields visible to the strict schema so
mixed inputs cannot become valid when adapted.

## Trace

LOG Full gate required for the wire schema and both public package APIs.
GATE ffc0452 tier=full lint=t typecheck=t build=t unit=t e2e=n.a

The gate ran on staged tree `ffc04523b2c06eadeaa1d6305356030b384a7068`.
Only this PLAN's completion evidence differs. Python: 2,823 SDK and
7 echo-node tests. TypeScript: 1,800 tests. The built wheel and installed
npm tarball smoke tests passed. Inline review found no blockers or requirements gaps.
Publication is outside this implementation PR and remains an open acceptance item.

### Review fix

- [x] **1.6** Preserve the v1.30 writer API and add a separate envelope writer accessor.
    — **Why:** Existing manifests can upgrade SDK versions without changing their output contract.
    — **Done when:** Both old writer helpers match the v1.30 package contract; the new accessors derive a strict nested schema from the same findings rules and are verified in the wheel and npm tarball.
    — **Consumers affected:** Existing SDK writers, CVSA, CWE and CFN.
    — **Done:** Restored both schema files byte-for-byte from the v1.30.0 tag. The built wheel and TypeScript distribution return the released schema and matching legacy fixtures, and both produce the same strict nested schema through the new accessor. The npm tarball verifies both accessors in ESM and CommonJS.

LOG Review fix re-ran the full gate for both public writer APIs. Inline review found no blockers.
GATE a792607 tier=full lint=t typecheck=t build=t unit=t e2e=n.a

The review-fix gate ran on staged tree `a792607b7de0c5b85ca6e11d4da3b74f859e3c35`.
Only this PLAN's completion evidence differs. Python: 2,824 SDK and
7 echo-node tests. TypeScript: 1,801 tests. Wheel, npm and v1.30 compatibility
checks passed. The additive release recommendation is `minor`.
