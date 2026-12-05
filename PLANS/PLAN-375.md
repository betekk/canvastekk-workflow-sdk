# PLAN: IFC element index and clash schemas

**Branch**: feat/375
**Issue**: https://github.com/betekk/canvastekk-workflow-sdk/issues/375
**Base**: dev (`4193f9d`)
**Epic**: betekk/canvastekk-tracker#4429

## Acceptance Criteria

- [x] Both schemas validate the design §5.5 and §5.8 facts.
- [x] Header fixtures pass in both languages.
- [ ] Minor version bump of the SDK.
    - The pipeline owner applies `minor,release` to the PR for the post-merge bump. No package version or changelog edit on this branch.

## Dependency & Consumer Map

| Node (file/module) | Depends on (must precede) | Consumers (who depends on this) | Change risk |
|---|---|---|---|
| `schemas/federation/ifc.element_index/1.0.0.json` | Shared header; design §4.2, §5.5, §5.7, §5.8 | Package mirrors; element index producer and geometry-reading nodes (first integration: service-app #854) | Medium: new hand-off contract |
| `schemas/federation/ifc.clash/1.0.0.json` | Shared header; design §4.2, §4.3, §5.7, §5.8 | Package mirrors; clash producer and federation check reader (service-app #854) | Medium: both sides must be attributable to an uploaded file |
| Packaged schema files under `python/canvastekk_workflow_sdk/data/schemas/federation/` and `typescript/src/` | Canonical schemas | Python wheel and TypeScript builds | Low: byte copies |
| `federation.py`, `federation.ts`, TypeScript `index.ts` | Packaged schemas | SDK schema loaders, validators and readers; service-app federation analysis and hand-off helpers | Low: new labels; existing labels keep their rules |
| `schemas/federation/vectors/`, Python vector copies, both federation test suites and `test_parity.py` | Schemas, writer and registrations | Both CI fixture runners; SDK public API and mirror guards | Low: fixture and parity extensions |
| `typescript/scripts/pack-test.sh` | Built SDK and its root exports | CI and users installing the tarball | Low: installed-package smoke coverage |
| `schemas/federation/README.md` and the SDK READMEs | Published contracts | Node authors, especially service-app #854 | Low: contract reference |

## Implementation Phases

### Phase 1: Publish the two IFC facts contracts

The contract, copies, registrations and shared tests land together so the shipped-label and schema-copy guards pass at the commit boundary.

- [x] **1.1** Define the two standalone 1.0.0 schemas with the unchanged shared definitions.
    — **Why:** The index can spare other nodes re-extracting element facts; the clash check needs measurements and both source elements to report a useful finding.
    — **Done when:** Draft-07 validators accept a file unit with the inventory, element records, trades and exclusions, and tiled within/across units with hard clash facts; malformed geometry, attribution, clash types and scopes are refused.
    — **Consumers affected:** Both package mirrors; IFC service-app #854.
    — **Done:** Both draft-07 schemas embed the shared definitions unchanged and pass strict Ajv compilation, Python schema checks and the shared positive and negative cases; files: `schemas/federation/ifc.element_index/1.0.0.json`, `schemas/federation/ifc.clash/1.0.0.json`; fixes: keep missing-mesh `geometry: null` valid when applying the open-volume rule.
- [x] **1.2** Mirror the canonical schemas into both SDKs.
    — **Why:** Installed readers validate against the same bytes as the published schemas.
    — **Done when:** Both copies of each schema pass the existing byte-parity guard and are accessible from the installed packages.
    — **Consumers affected:** Python wheel and TypeScript package users.
    — **Done:** Both packaged copies of both schemas pass byte parity; both validate through the built wheel and installed npm tarball; files: `python/canvastekk_workflow_sdk/data/schemas/federation/ifc.{clash,element_index}/1.0.0.json`, `typescript/src/federation-ifc.{clash,element_index}-1.0.0.json`; fixes: mirrored the missing-mesh correction.
- [x] **1.3** Register both labels and export the schema constants in the existing SDK surfaces.
    — **Why:** Producers and readers use the published labels through the same entry points as the earlier IFC facts files.
    — **Done when:** Both loaders and document validators resolve 1.0.0 for the two labels; the Python public module exports and TypeScript root exports pass parity checks.
    — **Consumers affected:** Both SDKs' federation readers and service-app federation helpers.
    — **Done:** Both registries resolve the new labels and both validators reject source priorities inconsistent with the tile. The root TypeScript and public Python module exports pass parity; files: `python/canvastekk_workflow_sdk/federation.py`, `typescript/src/federation.ts`, `typescript/src/index.ts`; fixes: none.
- [x] **1.4** Extend shared header and canonical vectors, parity checks and installed-package smoke.
    — **Why:** Producers and consumers need the same verdicts, refusal paths and canonical bytes in both runtimes.
    — **Done when:** Both fixture runners cover the two valid labels, rejection paths and canonical rounding; `MIRROR_PAIRS`, `scripts/pack-test.sh` and the full gate pass.
    — **Consumers affected:** Both CI suites and SDK package users.
    — **Done:** 122 shared header cases produce 424 runs in each language. The canonical writers match the new expected bytes. The tarball smoke and `MIRROR_PAIRS` pass; files: `schemas/federation/vectors/{header,canonical}.json` and their packaged copies, `python/tests/test_{federation,parity}.py`, `typescript/tests/federation.test.ts`, `typescript/scripts/pack-test.sh`; fixes: none.

### Phase 2: Document and verify the hand-off

- [x] **2.1** Document the two artifacts beside the other federation contracts and list them in the SDK READMEs.
    — **Why:** Service-app authors need to know which facts go into each unit, which measurements are rounded and how to resolve the two source references.
    — **Done when:** The federation reference explains the unit shapes, units of measure, geometry availability, source attribution and hard-only clash vocabulary; the SDK READMEs list both artifacts.
    — **Consumers affected:** Node authors and service-app #854.
    — **Done:** The federation reference describes both contracts, including source attribution, geometry availability and units. All three SDK READMEs list the labels; files: `schemas/federation/README.md`, `README.md`, `python/README.md`, `typescript/README.md`; fixes: none.
- [x] **2.2** Verify the ticket exit gate and record the minor release handoff.
    — **Why:** Both consumers need releasable packages whose tests agree on the contracts.
    — **Done when:** The CI-equivalent Python and TypeScript commands pass in the worktree, including packaging and the skill mirror diff; the Trace records the full gate and `minor,release` handoff.
    — **Consumers affected:** SDK package users and release automation.
    — **Done:** The locked Python 3.12 environment and Node 24 passed all applicable CI commands, including packaging and the skill-mirror diff. The pipeline owner applies `minor,release` for the SDK version bump after merge; files: `PLANS/PLAN-375.md`; fixes: none.

## Technical Notes

- The index uses `file:<i>` units with the complete GlobalId inventory and a separate list of physical-element facts. A missing mesh and an open mesh are distinct. The index carries exclusion relationships and trade decisions; it does not impose a closed list of custom trade names.
- The clash uses tiled `within` and `across` units. Each pair includes both original GlobalIds, STEP ids and source priorities (indexes into `header.files`). Version 1 accepts `hard` with `protrusion`, `pierce`, or `contained`; `trade_scope` belongs to the producer's filters. The native triangle tree and provisional 16 m tile side from #853 are computation choices, not schema constraints.
- Names ending in `_m`, `_mm` and `_m3` use the existing canonical rounding. Direction vectors and matrices are unitless. Closed object shapes keep the canonical writer's reserved `units` key out of body members.

## Dependencies

- SDK #372 (PR #381) and #374 (PR #390) provide the shared header and the integration pattern. SDK #376 is already present on the base.
- Service-app `origin/dev`: design `docs/ifc-federation.md` §4.2–4.3, §5.5, §5.7–5.8 and the #853 entry in `docs/decisions.md`.

## Risks & Mitigation

| Risk | Mitigation |
|---|---|
| A check points to the wrong upload | Require a source priority on both element references and exercise within/across attribution in shared vectors. |
| Canonical writing silently rounds unitless axes or accepts a field it cannot write | Keep unit suffixes only on dimensional quantities, use closed objects, and pin the writer output in both languages. |
| Validators disagree on an error path or package copy drifts | Run both fixture suites and the existing byte-parity and installed-package checks. |

## Trace

- Step 5: `origin/dev` at `4193f9d` already includes #372, #374 and #376. Neither requested schema is registered or shipped. No matching draft or SDK root `AGENTS.md` was present; consulted the bundled SDK assistant and the repository decision and runbook entries. The ticket's third criterion is delivered by the post-merge minor release, per the brief.
- Step 7 requirements detection: no interrogation. The three criteria are independently verifiable against the design facts, the two fixture suites and the post-merge release instruction.
- Step 7 architecture review: the map crosses the canonical and packaged schemas, readers and CI. Inspected the registration consumers (both SDKs' exports, federation/parity tests and pack smoke) and service-app `analysis.py`, `handoff.py` and `header.py` on `origin/dev`; the service passes labels to the SDK and supports writing individual units, so existing labels need no new checks.
- Step 7 finding applied: a pair with two syntactically valid priorities can still point a finding at the wrong upload. Both SDK readers will compare the pair's priorities to the already-validated unit id and report the offending element path. Shared vectors will pin the rule.
- Step 7 design dependency: #854's exact output parity with and without the index is unproven until the producer exists. The file schema carries the documented element records; the producer owns use of rounded metadata, mesh access and exact computation. A contained clash can carry null penetration where the containment stage found no surface crossing.
- LOG full gate (Phase 1): schema files and cross-module package consumers require the full tier.
- LOG focused check fix: the index's open-volume `else` branch required an object even for `geometry: null`. Inherit the parent object-or-null type so the `properties` check applies only to objects. Both focused fixture suites pass after the correction.
- Step 8: executed `PLANS/PLAN-375.md` in `plan-execution-skill --inline` mode. The loader denied `betekk-worktree-pipeline-skill`; read and applied its installed `SKILL.md` and phase references from disk.
- Step 8 package proof: imported both schemas from the built wheel and validated both canonical artifacts. Mapped the across-clash element references through `header.files`; the resulting `model_check.check` 2.3.0 measurement validated with source file IDs 4101 and 4102.
- GATE bc9b907 tier=full lint=t(py ruff+ts eslint) typecheck=t(tsc x2) build=t(tsup) unit=t(py 2683+ts 1671) e2e=n.a
- LOG full gate (Phase 2): ticket exit gate. Browser E2E does not apply; the manifest stability job's file filter does not match the federation artifacts.
- GATE e09ddce tier=full lint=t(py ruff+ts eslint) typecheck=t(tsc x2) build=t(tsup) unit=t(py 2683+ts 1671) e2e=n.a
- Step 9: reviewed `origin/dev...feat/375` inline across 22 files. Inspected both runtime readers, exports and test callers, and the service-app label-driven consumers. No Critical or Major findings or requirements gaps. One Minor finding fixed: pass the pack smoke's checkout fixture path as a Node argument so a quote in the checkout path cannot change the JavaScript. PLAN atomicity was checked in Step 7.
- Step 9 re-review: shell syntax passed, and Node loaded both fixtures through the smoke test argument from a path containing an apostrophe. No remaining findings.
- LOG Python 3.13: the second CI interpreter passed Ruff and all 2,683 tests with the locked FastAPI extra. Restored the worktree environment to Python 3.12 before the full re-gate. The review fix changed only the TypeScript pack smoke and this PLAN.
- LOG full gate (Step 9): rerun the exit gate after the pack smoke review fix.
- GATE 258f861 tier=full lint=t(py ruff+ts eslint) typecheck=t(tsc x2) build=t(tsup) unit=t(py 2683+ts 1671) e2e=n.a
