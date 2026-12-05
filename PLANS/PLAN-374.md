# PLAN: IFC property and geometry diff schemas

**Branch**: feat/374
**Issue**: https://github.com/betekk/canvastekk-workflow-sdk/issues/374
**Base**: dev (`f4610ef`)
**Epic**: betekk/canvastekk-tracker#4429

## Acceptance Criteria

- [x] Both schemas validate the design §5.5 facts.
- [x] Header fixtures pass in both languages.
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

- [x] **1.1** Define `ifc.property_diff` 1.0.0 with the shared header.
    — **Why:** Property-diff producers and merge/check consumers need to identify both source copies and see both values for each changed property.
    — **Done when:** The standalone draft-07 schema validates within-file and across-file GlobalId groups, requiring the kept copy, compared copies and both values per named change.
    — **Consumers affected:** Property-diff, merge-plan and federation-check nodes.
    — **Done:** Draft-07 and strict Ajv checks passed for the standalone schema and shared definitions; both fixture runners validate source references and both property values; files: `schemas/federation/ifc.property_diff/1.0.0.json`; fixes: require scalar or list property values to avoid the canonical `units` collision.
- [x] **1.2** Define `ifc.geometry_diff` 1.0.0 with the shared header.
    — **Why:** Merge and check nodes need to tell when an element moved, changed shape or stayed identical.
    — **Done when:** The standalone draft-07 schema validates tiled comparisons with all three outcomes and a required nonnegative largest difference in millimetres.
    — **Consumers affected:** Geometry-diff, merge-plan and federation-check nodes.
    — **Done:** Both validators accept tiled within/across comparisons for all three classifications and refuse invalid classifications or missing/negative differences; files: `schemas/federation/ifc.geometry_diff/1.0.0.json`; fixes: none.
- [x] **1.3** Package and register the two schemas through the existing SDK readers.
    — **Why:** Both SDKs must resolve the same published labels and schema bytes.
    — **Done when:** The packaged copies match the source bytes; the existing readers resolve both labels; both runtimes export the label constants and the TypeScript entry exports the embedded schemas.
    — **Consumers affected:** Python and TypeScript SDK users.
    — **Done:** Both readers load the labels by version and read back the canonical files; built wheel and TypeScript schema mirrors match byte for byte; files: both schema mirrors, `python/canvastekk_workflow_sdk/federation.py`, `typescript/src/federation.ts`, `typescript/src/index.ts`; fixes: none.
- [x] **1.4** Extend the cross-language fixtures and package smoke.
    — **Why:** Both SDKs must accept the same artifacts, reject malformed facts at the same paths, and write the same canonical bytes.
    — **Done when:** Both fixture runners cover the new bases and schema failures, a canonical vector pins millimetre rounding on the geometry facts, and `MIRROR_PAIRS` and the installed-tarball smoke pass.
    — **Consumers affected:** Python and TypeScript CI and package installers.
    — **Done:** Both suites passed 253 shared header/fact cases, the canonical `largest_delta_mm` vector, export parity and installed tarball validation; files: canonical and packaged `header.json` and `canonical.json` vectors, `python/tests/test_federation.py`, `python/tests/test_parity.py`, `typescript/tests/federation.test.ts`, `typescript/scripts/pack-test.sh`; fixes: added the opaque property object refusal vector.
- [x] **1.5** Document the new hand-off contracts in the federation and SDK READMEs.
    — **Why:** Node authors need the fact layout, source references and measurement keys before they produce or consume the new files.
    — **Done when:** All four READMEs list both labels, and the federation README explains their fact layout and scopes.
    — **Consumers affected:** Node authors.
    — **Done:** All four READMEs list both labels; the federation README documents scopes, source references, property values and geometry classifications; files: `README.md`, `python/README.md`, `typescript/README.md`, `schemas/federation/README.md`; fixes: none.
- [x] **1.6** Verify the CI-equivalent full gate and minor release routing.
    — **Why:** The SDK release must ship interoperable contracts with a minor version increment.
    — **Done when:** All applicable local CI checks pass and the handoff records `minor,release` for the release workflow to apply after merge.
    — **Consumers affected:** SDK package consumers and release automation.
    — **Done:** All applicable local CI commands passed; the merged-PR label lookup and tagger in `.github/workflows/reusable-release.yml` use `minor,release`; the pipeline owner applies those labels and the actual version bump remains pending merge; files: `PLANS/PLAN-374.md`; fixes: none.

## Technical Notes

- The design specifies the facts, unit scopes and source attribution but leaves their exact wire shape to this ticket. Reuse #372's `header`/`units` envelope, embedded shared definitions, source `priority` and `step_id`, and canonical writer. Pair the shared `global_id` with both source references; a repeated GlobalId within one file still has two distinct STEP ids.
- Property diffs report a property name and two values (scalars or lists); use qualified names for members of structured properties and `null` for a missing value. Each geometry diff has `identical`, `relocated` or `reshaped` and `largest_delta_mm`, independent of the report's verdict.
- Property uses `within` and `across` units; geometry uses the tiled form of each. Shared header vectors run on every schema; unit mutations that depend on tiling get schema-specific cases so both the scope rule and the shared cross-field rule stay covered. Producers supply deterministic group, copy and property order because the canonical writer sorts only the `units` array.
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
- Step 7 requirements detection: skip interrogation. The three criteria are verifiable against design §5.5, the shared fixture runners and the explicit release-label instruction; architecture review selected.
- Step 7 architecture review: read `architecture-review-skill/SKILL.md` from disk after the loader denied it. Traversed both reader/validator paths, TypeScript root exports and tarball smoke, Python package-data include and parity test, and both fixture consumers. The change adds leaf schemas and registration without a new reader, writer or runtime dependency. The future IFC producers and consumers are specified in the service design; no implementation compatibility claim is made about them.
- Step 7 review finding applied: the existing generic tile mutations assume untiled bases or accept arbitrary tiles (`schemas/federation/vectors/header.json`). Pin the two new scope rules with targeted vectors and keep shared header cases across all bases. No unresolved requirements gaps.
- Step 8: inline execution of `PLANS/PLAN-374.md`. The standalone schema files, packaged SDK entry point and cross-module consumers trigger the full gate.
- Round-trip check: an opaque property object with a `units` array validated but the canonical writer refused it. The schema now requires scalars or lists and uses qualified names for structured properties. Both header runners cover the refusal; the writer's shared rules are unchanged.
- Package and cross-runtime checks: the built Python wheel contains both canonical schema files and both updated vectors byte for byte. The Python and built TypeScript writers agree on both new base documents (`sha256: c8dc9fd991c3d7275ed5899077fc5e9ab5b967d7dcd12a18dff8881201e05fd8`); built ES modules and CommonJS both validate the output.
- CI-equivalent gate: Poetry install with `-E fastapi` and the verified worktree `.venv` on Python 3.12 and 3.13, Ruff, 2,367 pytest tests per interpreter with coverage; `npm ci --legacy-peer-deps` on Node 24, ESLint, both `tsc` runs, tsup build, 1,382 Vitest tests with coverage, installed-tarball smoke and skill mirror diff. Browser E2E and the manifest-stability workflow filter do not apply to this SDK artifact change.
- GATE 275cca5 tier=full lint=t(py ruff+ts eslint) typecheck=t(tsc x2) build=t(tsup) unit=t(py 2367+ts 1382) e2e=n.a
- Step 9: `code-review-inline-skill` reviewed `origin/dev...feat/374` (22 files). Inspected both schemas, canonical round trips, cloned definitions/copies, registration in both validators, Python public API parity, TypeScript public exports and installed tarball. All direct callers in this repo were checked; no Critical or Major findings, no requirements gaps and no review fixes. The final commit only records this evidence.
