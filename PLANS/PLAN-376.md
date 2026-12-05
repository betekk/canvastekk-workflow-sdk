# PLAN: IFC reconciliation schema

**Branch**: feat/376
**Issue**: https://github.com/betekk/canvastekk-workflow-sdk/issues/376
**Base**: dev (`a1fcf2b`)
**Epic**: betekk/canvastekk-tracker#4429

## Acceptance Criteria

- [ ] The schema holds the old-to-new GlobalId map and every decision.
- [ ] Header fixtures pass in both languages.
- [ ] Minor version bump of the SDK.
    - Not on this branch: the main session labels the PR `minor,release` and the release workflow bumps the version after merge (pipeline brief). This branch changes no package version and does not touch `CHANGELOG.md`.

## Dependency & Consumer Map

| Node (file/module) | Depends on (must precede) | Consumers (who depends on this) | Change risk |
|---|---|---|---|
| `schemas/federation/ifc.reconciliation/1.0.0.json` | Shared header definitions and the merge-plan vocabulary (#372); design §4.3, §7.1, §8.2 and §8.3 | SDK package mirrors; the consolidator's `merge_plan` policy (canvastekk-ifc-service-app#856, the writer); the check-the-consolidated-model step (canvastekk-frontend-nextjs#4522, a reader) | Medium: new file contract |
| `python/canvastekk_workflow_sdk/data/schemas/federation/ifc.reconciliation/1.0.0.json` | Canonical schema | Python wheel readers | Low: byte copy |
| `typescript/src/federation-ifc.reconciliation-1.0.0.json` | Canonical schema | Bundled TypeScript readers | Low: byte copy |
| `python/canvastekk_workflow_sdk/federation.py` | Label registration and the new reader rule | Python callers of `validate_federation_document` and `read_federation_document` | Low: additive registration; the new rule runs for the new label only |
| `typescript/src/federation.ts`, `typescript/src/index.ts` | Label registration and the new reader rule | TypeScript callers of the same functions; root exports | Low: additive registration and exports |
| `schemas/federation/vectors/header.json` and its Python packaged copy | The schema and both readers | Both header-fixture runners; wheel users reading the vectors | Low |
| `schemas/federation/vectors/canonical.json` and its Python packaged copy | The schema and the existing canonical writer | Both canonical-writer runners | Low |
| `python/tests/test_federation.py`, `typescript/tests/federation.test.ts`, `python/tests/test_parity.py` | Registration, rule and fixtures | Both CI workflows; SDK public API parity | Low |
| `typescript/scripts/pack-test.sh` | Built SDK | TypeScript CI and users installing the tarball | Low |
| `schemas/federation/README.md`, `README.md`, `python/README.md`, `typescript/README.md` | Published schema shape | Node authors and consumers | Low |

## Implementation Phases

### Phase 1: Publish the reconciliation contract and bind it in both SDKs

One atomic commit: the schema, its two packaged copies, both readers and the fixtures that pin them fail or pass together (`test_shipped_copies_are_the_canonical_files`, `test_constants_name_every_shipped_schema` and `sorted(vectors.bases) == LABELS` read all of them).

- [ ] **1.1** Define `ifc.reconciliation` 1.0.0 with the shared header.
    — **Why:** The build of the consolidated model (service-app #856) needs a published contract to write and the frontend step (#4522) one to read; without it the link from an element of the built model back to its source file has no shape.
    — **Done when:** The standalone draft-07 schema at `schemas/federation/ifc.reconciliation/1.0.0.json` embeds the 15 shared definitions unchanged, compiles in strict Ajv with no warning, accepts a document holding a kept, a dropped, a renamed and a unified copy, and refuses a missing `model_global_id` on a kept or a renamed copy, one on a dropped copy, an unknown `action` or `reason`, an unknown member and a unit without `copies`.
    — **Consumers affected:** SDK package mirrors; the consolidator's `merge_plan` policy (#856); frontend #4522.
- [ ] **1.2** Add the reconciliation rule a schema cannot state to the Python reader and register the label.
    — **Why:** A map whose key is listed twice is not a map. The schema ties `model_global_id` to `action` copy by copy but cannot compare two copies; only the reader can refuse the second copy at its path.
    — **Done when:** `canvastekk_workflow_sdk.federation` exports `IFC_RECONCILIATION_SCHEMA`, lists it in `FEDERATION_SCHEMAS` and `__all__`, `load_federation_schema` loads it, and `validate_federation_document` refuses a `model_global_id` listed twice at `units/<u>/copies/<c>/model_global_id`; the merge plan, header and unit rules are unchanged.
    — **Consumers affected:** Python callers of `validate_federation_document` and `read_federation_document`; `python/tests/test_parity.py`.
- [ ] **1.3** Mirror the rule and the registration in the TypeScript reader and export the label.
    — **Why:** Both SDKs must resolve the same published label and refuse the same files at the same paths.
    — **Done when:** `federation.ts` embeds the schema, exports `IFC_RECONCILIATION_SCHEMA` and `IFC_RECONCILIATION_SCHEMA_1_0_0`, `index.ts` re-exports both, `validateFederationDocument` refuses the repeated `model_global_id` at the Python reader's path and message, and `FEDERATION_SCHEMAS` lists the label.
    — **Consumers affected:** TypeScript callers of `validateFederationDocument` and `readFederationDocument`; `typescript/tests/federation.test.ts`.
- [ ] **1.4** Ship the byte-identical packaged copies.
    — **Why:** A wheel or tarball user must validate against the published bytes, not a transcription.
    — **Done when:** `python/canvastekk_workflow_sdk/data/schemas/federation/ifc.reconciliation/1.0.0.json` and `typescript/src/federation-ifc.reconciliation-1.0.0.json` equal the canonical file byte for byte, and the built wheel and `dist` carry them.
    — **Consumers affected:** Python and TypeScript package users.
- [ ] **1.5** Extend the shared fixtures, the tests that pin them, the parity guard and the installed-tarball smoke.
    — **Why:** The acceptance criteria are proven by fixtures both language runners judge alike, not by a schema that exists.
    — **Done when:** `vectors/header.json` holds one valid `ifc.reconciliation` base and its cases, the three existing across-unit cases that fit the reconciliation name its label, `vectors/canonical.json` holds a reconciliation vector, both runners report the same outcome and path on every run, `MIRROR_PAIRS` and `TS_ONLY` list the new names, and `pack-test.sh` validates a reconciliation and sees the reader refuse a repeated `model_global_id` from the installed tarball.
    — **Consumers affected:** Both CI workflows; SDK public API parity; tarball users.

### Phase 2: Document the reconciliation artifact

One commit, documentation only.

- [ ] **2.1** Describe the reconciliation in the federation README and list it in the three SDK READMEs.
    — **Why:** The writer (#856) needs the record layout, the presence rule of `model_global_id`, the `reissued` reason and the link-back lookup before it produces the file; the reader (#4522) needs the same to consume it.
    — **Done when:** `schemas/federation/README.md` lists the schema in its table and explains the units, the copy record, `model_global_id`, `reissued` and how to trace an element back; the root, Python and TypeScript READMEs name `ifc.reconciliation` where they list the federation schemas.
    — **Consumers affected:** Node authors; frontend and consolidator implementers.

### Phase 3: Verify

- [ ] **3.1** Verify the CI-equivalent full gate and the release routing.
    — **Why:** The SDK release must ship a contract both languages validate alike, at a minor version.
    — **Done when:** Every applicable local CI command passes in the worktree's own environments (Ruff, pytest with the CI extra on Python 3.12, `npm ci --legacy-peer-deps`, ESLint, both `tsc` runs, Vitest, the tsup build, `scripts/pack-test.sh` and the skill-mirror diff) and the Trace records the `tier=full` memo and the `minor,release` handoff.
    — **Consumers affected:** SDK package consumers and release automation.

## Technical Notes

- **What a record holds.** The reconciliation uses the merge plan's units: `file:<k>` for file k's own copies and `step:<k>/across:<i>` for file k's copies decided against file i's kept copies, no tiles. Each unit's `copies` holds one record per source copy: `global_id` (the GlobalId the copy has in its source file), `priority` and `step_id` (the copy in that file), `action` and `reason` (the decision), `model_global_id` (the GlobalId the copy has in the built model, present exactly when it is in the model) and `kept_priority` (the file of the copy it was decided against). The same member names as a merge-plan decision keep their meaning; `new_global_id` is not carried, so a plan decision copied verbatim is refused.
- **Every decision.** One record for every decision of the merge plan on a copy of the unit, in the plan's order, then one for every other rooted entity (a property set, a relationship, a type) whose GlobalId the build re-issued, with `action` `rename` and reason `reissued` (design scenario A8). A file the merge plan kept out has no record: none of its copies are in the built model.
- **Presence by action.** The schema states it: `keep` and `rename` require `model_global_id`, `drop` forbids it, `unify` leaves it free because the model holds a shared spatial element once (the copy the model holds is in it, the others are not). The forbidding form is `properties.model_global_id: {"not": {}}`: it is the only draft-07 form that names the member in the path in both validators (`not`/`required` names the copy, a `false` schema names the copy in Python and the member in Ajv).
- **The reader rule.** A `model_global_id` listed twice is refused at the second copy's path. Nothing else moves into code: the design does not ask the SDK to compare `model_global_id` with `global_id`, and a wrong `action` on a correct link misleads a display, not the link.
- **No numbers, no free-form objects.** Beyond the shared header's frame the schema has no number member, so the unit-suffix rule is met by construction; every object closes `additionalProperties`, so no free-form object can carry the writer's reserved `units` key (`docs/decisions.md`).
- **Order.** The canonical writer sorts the units and preserves the order of `copies`; the producer writes them in a stable order.
- **The release label is the version bump.** The pipeline owner applies `minor,release`; the release workflow (`reusable-release.yml`) bumps the SDK after merge.

## Dependencies

- SDK #372 merged as PR #381 (`78c6abb`) and #374 as PR #390 (`16aad49`); the header, both readers and both fixture runners are on `origin/dev` at `a1fcf2b`.
- IFC service design `docs/ifc-federation.md`, revision 17 on that repo's `origin/dev`: §4.3, §7.1, §7.4, §8.2, §8.3.

## Risks & Mitigation

| Risk | Mitigation |
|---|---|
| The two validators report a refusal at different paths | Pin every new case, including the forbidding form, in `vectors/header.json` and run it in both languages. |
| The build (#856) needs a decision this vocabulary cannot state | A minor version adds an enum value; 1.0.0 carries the design's vocabulary (§8.2 and A8). |
| A copied plan decision slips in as a record | `additionalProperties: false` on the record refuses `new_global_id`; a fixture case pins the path. |
| The file grows with renamed copies on large models | It is a file output, never an inline output; the reader streams nothing and the producer owns the order. |
| Sibling #375 (`ifc.element_index`, `ifc.clash`) edits the same registries and counts | Append-only edits here; rebase onto `origin/dev` before the PR. |

## Trace

- Step 5: `origin/dev` is `a1fcf2b`; #372 is merged and no reconciliation schema, label or vector exists. The ticket's blocker is clear. No PLAN draft, BRD/SRS draft or root `AGENTS.md` is present; read the bundled SDK assistant and `docs/decisions.md` and `docs/runbooks.md`.
- Step 5 delta: the third acceptance criterion (minor version bump) is delivered by the `minor,release` label, per the pipeline brief, not by a version edit on this branch.
