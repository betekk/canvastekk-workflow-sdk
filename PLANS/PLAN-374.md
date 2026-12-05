# PLAN: IFC property and geometry diff schemas

**Branch**: feat/374  
**Issue**: https://github.com/betekk/canvastekk-workflow-sdk/issues/374  
**Base**: dev (`f4610ef`)  
**Epic**: betekk/canvastekk-tracker#4429

## Acceptance Criteria

- [ ] Both schemas validate the design §5.5 facts.
- [ ] Header fixtures pass in both languages.
- [ ] Minor version bump of the SDK.

## Dependency & Consumer Map

| Node (file/module) | Depends on (must precede) | Consumers (who depends on this) | Change risk |
|---|---|---|---|
| `schemas/federation/ifc.property_diff/1.0.0.json` | Shared header definitions, design §4 and §5.5 | SDK package mirrors; property-diff, merge-plan and federation-check nodes | Medium: new file contract |
| `schemas/federation/ifc.geometry_diff/1.0.0.json` | Shared header definitions, design §4 and §5.3–5.5 | SDK package mirrors; geometry-diff, merge-plan and federation-check nodes | Medium: new file contract |
| Python `data/schemas/federation/ifc.{property_diff,geometry_diff}/1.0.0.json` | Canonical schemas | Python wheel readers | Low: byte copies |
| TypeScript `src/federation-ifc.{property_diff,geometry_diff}-1.0.0.json` | Canonical schemas | Bundled TypeScript readers | Low: byte copies |
| `python/canvastekk_workflow_sdk/federation.py`, `typescript/src/federation.ts`, `typescript/src/index.ts` | Package mirrors | SDK callers of the existing federation readers, validators and schema catalog | Low: additive registration |
| `schemas/federation/vectors/header.json` and Python packaged copy | Both schemas | Both fixture runners; wheel users reading the vectors | Low |
| `schemas/federation/vectors/canonical.json` and Python packaged copy | Both schemas and existing writer | Both canonical-writer runners | Low |
| `python/tests/test_federation.py`, `typescript/tests/federation.test.ts`, `python/tests/test_parity.py` | Registration and fixtures | Both CI workflows, SDK public API parity | Low |
| `typescript/scripts/pack-test.sh` | Built SDK | TypeScript CI and users installing the tarball | Low |
| `schemas/federation/README.md`, `README.md`, `python/README.md`, `typescript/README.md` | Published schema shape and APIs | Node authors and consumers | Low |

## Implementation Phases

### Phase 1: Publish both diff contracts in the SDK

- [ ] **1.1** Define `ifc.property_diff` 1.0.0 with the shared header.
    — **Why:** Property-diff producers and merge/check consumers need to identify both source copies and see both values for each changed property.
    — **Done when:** The standalone draft-07 schema validates within-file and across-file GlobalId groups, requiring the kept copy, compared copies and both values per named change.
    — **Consumers affected:** Property-diff, merge-plan and federation-check nodes.
- [ ] **1.2** Define `ifc.geometry_diff` 1.0.0 with the shared header.
    — **Why:** Merge and check nodes need to tell when an element moved, changed shape or stayed identical.
    — **Done when:** The standalone draft-07 schema validates tiled comparisons with all three outcomes and a required nonnegative largest difference in millimetres.
    — **Consumers affected:** Geometry-diff, merge-plan and federation-check nodes.
- [ ] **1.3** Package and register the two schemas through the existing SDK readers.
    — **Why:** Both SDKs must resolve the same published labels and schema bytes.
    — **Done when:** The packaged copies match the source bytes; the existing readers resolve both labels; both runtimes export the label constants and the TypeScript entry exports the embedded schemas.
    — **Consumers affected:** Python and TypeScript SDK users.
- [ ] **1.4** Extend the cross-language fixtures and package smoke.
    — **Why:** Both SDKs must accept the same artifacts, reject malformed facts at the same paths, and write the same canonical bytes.
    — **Done when:** Both fixture runners cover the new bases and schema failures, a canonical vector pins millimetre rounding on the geometry facts, and `MIRROR_PAIRS` and the installed-tarball smoke pass.
    — **Consumers affected:** Python and TypeScript CI and package installers.
- [ ] **1.5** Document the new hand-off contracts in the federation and SDK READMEs.
    — **Why:** Node authors need the cell layout, source references and measurement keys before they produce or consume the new files.
    — **Done when:** All four READMEs list both labels, and the federation README explains their fact layout and scopes.
    — **Consumers affected:** Node authors.
- [ ] **1.6** Verify the CI-equivalent full gate and minor release routing.
    — **Why:** The SDK release must ship interoperable contracts with a minor version increment.
    — **Done when:** All applicable local CI checks pass and the handoff records `minor,release` for the release workflow apply after merge.
    — **Consumers affected:** SDK package consumers and release automation.

## Technical Notes

- The design specifies the facts, unit scopes and source attribution but leaves their exact wire shape to this ticket. Reuse #372's `header`/`units` envelope, embedded shared definitions, source `priority` and `step_id`, and canonical writer. Pair the shared `global_id` with both source references; a repeated GlobalId within one file still has two distinct STEP ids.
- Property diffs report a property name and two JSON values; use `null` to represent a missing value. Each geometry diff has `identical`, `relocated` or `reshaped` and `largest_delta_mm`, independent of the report's verdict.
- The pipeline owner applies the `minor,release` labels. The release workflow bumps the SDK; this branch leaves the package versions and changelog to that workflow.

## Dependencies

- SDK #372 merged as PR #381 (`78c6abb`); its header, registries and both fixture runners are on `origin/dev`.
- IFC service design `docs/ifc-federation.md`, revision 17 on that repo's `origin/dev`: §4.2–4.3, §5.3–5.6, §11.2 and Appendix D.

## Risks & Mitigation

| Risk | Mitigation |
|---|---|
| A published contract cannot identify a specific duplicate copy | Carry file priority and STEP id on both sides of each comparison. |
| Geometry measurements lose the agreed write precision | Name length fields `_mm` and test canonical output in both runtimes. |
| Schema or package copies drift | Run the existing shared-header, byte parity and installed-package checks on both new labels. |

## Trace

- Step 5: `origin/dev` was `f4610ef`; #372 was already merged and neither diff schema was present. No PLAN draft, BRD/SRS draft or root `AGENTS.md` was present. Read the bundled SDK assistant and repo decisions/runbooks.
- The skill loader denied `betekk-worktree-pipeline-skill`; used its installed `SKILL.md` and phase files from disk.
