# PLAN: IFC reconciliation schema

**Branch**: feat/376
**Issue**: https://github.com/betekk/canvastekk-workflow-sdk/issues/376
**Base**: dev (`a1fcf2b`)
**Epic**: betekk/canvastekk-tracker#4429

## Acceptance Criteria

- [x] The schema holds the old-to-new GlobalId map and every decision.
- [x] Header fixtures pass in both languages.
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

- [x] **1.1** Define `ifc.reconciliation` 1.0.0 with the shared header.
    — **Why:** The build of the consolidated model (service-app #856) needs a published contract to write and the frontend step (#4522) one to read; without it the link from an element of the built model back to its source file has no shape.
    — **Done when:** The standalone draft-07 schema at `schemas/federation/ifc.reconciliation/1.0.0.json` embeds the 15 shared definitions unchanged, compiles in strict Ajv with no warning, accepts a document holding a kept, a dropped, a renamed and a unified copy, and refuses a missing `model_global_id` on a kept or a renamed copy, one on a dropped copy, an unknown `action` or `reason`, an unknown member and a unit without `copies`.
    — **Consumers affected:** SDK package mirrors; the consolidator's `merge_plan` policy (#856); frontend #4522.
    — **Done:** The standalone schema embeds the 15 shared definitions unchanged (the block is text-identical to `ifc.property_diff`'s and equal to the header's), passes `Draft7Validator.check_schema` and compiles in strict Ajv with no warning; accepts a document holding a kept, a dropped, a renamed and a unified copy and refuses each listed case at the member named; files: `schemas/federation/ifc.reconciliation/1.0.0.json`; fixes: none.
- [x] **1.2** Ship the byte-identical packaged copies.
    — **Why:** A wheel or tarball user must validate against the published bytes, not a transcription, and each reader loads its own package's copy.
    — **Done when:** `python/canvastekk_workflow_sdk/data/schemas/federation/ifc.reconciliation/1.0.0.json` and `typescript/src/federation-ifc.reconciliation-1.0.0.json` equal the canonical file byte for byte, and the built wheel and `dist` carry them.
    — **Consumers affected:** Python and TypeScript package users; both readers (steps 1.3 and 1.4).
    — **Done:** Both packaged copies equal the canonical file byte for byte (`cmp`); the built wheel lists the schema and both updated vectors byte-identical, and `dist/index.js` and `dist/index.cjs` bundle it; files: `python/canvastekk_workflow_sdk/data/schemas/federation/ifc.reconciliation/1.0.0.json`, `typescript/src/federation-ifc.reconciliation-1.0.0.json`; fixes: none.
- [x] **1.3** Add the reconciliation rule a schema cannot state to the Python reader and register the label.
    — **Why:** A map whose key is listed twice is not a map. The schema ties `model_global_id` to `action` copy by copy but cannot compare two copies; only the reader can refuse the second copy at its path.
    — **Done when:** `canvastekk_workflow_sdk.federation` exports `IFC_RECONCILIATION_SCHEMA`, lists it in `FEDERATION_SCHEMAS` and `__all__`, `load_federation_schema` loads it, and `validate_federation_document` refuses a `model_global_id` listed twice at `units/<u>/copies/<c>/model_global_id`; the merge plan, header and unit rules are unchanged.
    — **Consumers affected:** Python callers of `validate_federation_document` and `read_federation_document`; `python/tests/test_parity.py`.
    — **Done:** `IFC_RECONCILIATION_SCHEMA` is exported and registered, `load_federation_schema` loads the packaged file, and the reader refuses a repeated `model_global_id` at the second copy's path with the message the TypeScript reader gives; Ruff is clean; files: `python/canvastekk_workflow_sdk/federation.py`; fixes: none.
- [x] **1.4** Mirror the rule and the registration in the TypeScript reader and export the label.
    — **Why:** Both SDKs must resolve the same published label and refuse the same files at the same paths.
    — **Done when:** `federation.ts` embeds the schema, exports `IFC_RECONCILIATION_SCHEMA` and `IFC_RECONCILIATION_SCHEMA_1_0_0`, `index.ts` re-exports both, `validateFederationDocument` refuses the repeated `model_global_id` at the Python reader's path and message, and `FEDERATION_SCHEMAS` lists the label.
    — **Consumers affected:** TypeScript callers of `validateFederationDocument` and `readFederationDocument`; `typescript/tests/federation.test.ts`.
    — **Done:** `federation.ts` embeds and exports the schema and both constants, `index.ts` re-exports them, and the reader refuses the repeated `model_global_id` at the Python path and message; both `tsc` runs pass; files: `typescript/src/federation.ts`, `typescript/src/index.ts`; fixes: none.
- [x] **1.5** Extend the shared fixtures, the tests that pin them, the parity guard and the installed-tarball smoke.
    — **Why:** The acceptance criteria are proven by fixtures both language runners judge alike, not by a schema that exists.
    — **Done when:** `vectors/header.json` holds one valid `ifc.reconciliation` base and its cases, the three existing across-unit cases that fit the reconciliation name its label, `vectors/canonical.json` holds a reconciliation vector, both runners report the same outcome and path on every run, `MIRROR_PAIRS` and `TS_ONLY` list the new names, and `pack-test.sh` validates a reconciliation and sees the reader refuse a repeated `model_global_id` from the installed tarball.
    — **Consumers affected:** Both CI workflows; SDK public API parity; tarball users.
    — **Done:** 86 cases make 309 runs, judged alike by both runners (407 Python and 404 TypeScript tests over the federation, parity and canonical suites): 13 reconciliation cases, 2 existing across-unit cases name the label, the 8th canonical vector is a valid reconciliation, `MIRROR_PAIRS` and `TS_ONLY` list the new names, and `pack-test.sh` sees the installed tarball refuse a repeated `model_global_id`; files: `schemas/federation/vectors/header.json`, `schemas/federation/vectors/canonical.json` and both packaged copies, `python/tests/test_federation.py`, `python/tests/test_parity.py`, `typescript/tests/federation.test.ts`, `typescript/scripts/pack-test.sh`; fixes: `tile_suffix_on_an_across_unit` asserts that a tile is accepted, which the reconciliation refuses, so the label left that case and `reconciliation_unit_with_a_tile_suffix` was added.

### Phase 2: Document the reconciliation artifact

One commit, documentation only.

- [x] **2.1** Describe the reconciliation in the federation README and list it in the three SDK READMEs.
    — **Why:** The writer (#856) needs the record layout, the presence rule of `model_global_id`, the `reissued` reason and the link-back lookup before it produces the file; the reader (#4522) needs the same to consume it.
    — **Done when:** `schemas/federation/README.md` lists the schema in its table and explains the units, the copy record, `model_global_id`, `reissued` and how to trace an element back; the root, Python and TypeScript READMEs name `ifc.reconciliation` where they list the federation schemas.
    — **Consumers affected:** Node authors; frontend and consolidator implementers.
    — **Done:** `schemas/federation/README.md` lists the schema and explains the units, the copy record, `model_global_id` by action, the reader rule, `reissued` and the link-back lookup; the root, Python and TypeScript READMEs name `ifc.reconciliation`; files: `README.md`, `python/README.md`, `typescript/README.md`, `schemas/federation/README.md`; fixes: none.

### Phase 3: Verify

- [x] **3.1** Verify the CI-equivalent full gate and the release routing.
    — **Why:** The SDK release must ship a contract both languages validate alike, at a minor version.
    — **Done when:** Every applicable local CI command passes in the worktree's own environments (Ruff, pytest with the CI extra on Python 3.12, `npm ci --legacy-peer-deps`, ESLint, both `tsc` runs, Vitest, the tsup build, `scripts/pack-test.sh` and the skill-mirror diff) and the Trace records the `tier=full` memo and the `minor,release` handoff.
    — **Consumers affected:** SDK package consumers and release automation.
    — **Done:** Every applicable local CI command passed on the rebased tree `f5d5bfb` (memo below); browser E2E does not apply (no frontend code) and the manifest-stability filter names files this branch does not touch; the `minor,release` label is the main session's to apply, so no version or changelog changed here; files: `PLANS/PLAN-376.md`; fixes: none.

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
- Step 7 requirements detection: skip interrogation. The three criteria are verifiable against design §8.2 and A8 (which decisions), the two shared fixture runners (both languages) and the explicit release-label instruction; no vague quantifier, no conflicting pair.
- Step 7 architecture review (in session, `reviewer-baseline-skill` then `architecture-review-skill`, both loaded by the skill loader): selected because the Consumer Map crosses `schemas/`, both package trees, the tests and the CI smoke script.
- Step 7 blast radius: every existing consumer of the changed symbols was inspected. In this repo the callers are `python/tests/test_federation.py`, `python/tests/test_parity.py`, `typescript/tests/federation.test.ts`, `typescript/src/index.ts` and `typescript/scripts/pack-test.sh`. In canvastekk-ifc-service-app `origin/dev` the readers are called by label at `apps/python/libs/ifc_federation/handoff.py:43` and `header.py:55`; nothing there reads `FEDERATION_SCHEMAS`, so an added label and a rule that runs for that label only change no existing caller. The engine and frontend checkouts hold no caller. The two future consumers (#856, #4522) are open issues: their needs come from design §7.1 and §8.3, not from code, and are recorded as unproven.
- Step 7 review finding applied (Major, plan ordering): the Python reader step first listed before the packaged copy it loads. Steps reordered to schema, packaged copies, Python reader, TypeScript reader, fixtures.
- Step 7 review note (Minor, no action here): adding a federation schema edits about a dozen files, two of them hard-coded run counts (`python/tests/test_federation.py`, `typescript/tests/federation.test.ts`). It is the convention #372 and #374 set and this plan follows it exactly; the count is what makes a lost fixture case fail.
- Step 7 requirements gap, proceeded on a documented default: "every decision" could mean the merge plan's decisions only, or also GlobalIds the build itself re-issues (shared property-set and relationship GlobalIds, design A8). Default taken: the record vocabulary holds both (the plan's four actions and eight reasons, plus reason `reissued`); a producer that re-issues nothing writes no `reissued` record, so the reading that omits them still validates. Relayed to the main session in the Return block.
- Step 7 design checks: the schema has no free-form object and no number beyond the shared header's frame, so the reserved `units` decision (`docs/decisions.md`) and the unit-suffix rule hold by construction; `kept_priority` and `reissued` each name the future need that justifies them (#856 and #4522, design A8).
- LOG full gate (Phase 1): anchor — the schema file under `schemas/federation/` and its packaged copies (a critical-area anchor), and Consumer Map nodes with cross-module consumers.
- Step 8: inline execution of `PLANS/PLAN-376.md`. `ruff format --check` is not a CI gate here (CI runs `ruff check` only) and 53 files on `origin/dev` fail it under the locked Ruff 0.17.2, so nothing is reformatted; the added code is format-stable.
- LOG fix-on-fail (Phase 1 gate, attempt 1): the first full gate on `1c3deaa` was red on one axis, Vitest `tests/output-size.test.ts:89` (`Test timed out in 5000ms`; 1446 of 1447 passed); every other axis was green. It is the host, not the tree, as `docs/runbooks.md` records for that same test: load average 75 to 101 on 24 cores, no diff under that test's paths, and the test passes alone in 570 ms. Nothing was changed; the unchanged gate was re-run and passed.
- GATE 1c3deaa tier=full lint=t(py ruff+ts eslint) typecheck=t(tsc x2) build=t(tsup) unit=t(py 2430+ts 1447) e2e=n.a
- Step 8 (Phase 2): documentation only; the exit gate below runs full on the same tree, so no light memo is recorded for it.

- Step 9: `code-review-inline-skill` reviewed `origin/dev...feat/376` (19 files; PLAN atomicity is not checked there, Step 7 covered it). Direct callers of every changed symbol were inspected: in this repo `python/tests/test_federation.py`, `python/tests/test_parity.py`, `typescript/tests/federation.test.ts`, `typescript/src/index.ts` and `typescript/scripts/pack-test.sh`; in canvastekk-ifc-service-app `apps/python/libs/ifc_federation/handoff.py` and `header.py`, which pass a label through. No Critical or Major finding and no requirements gap. Three Minor findings, fixed by judgment: 686bb9f (the `reissued` reason read as if the merge plan decided it, and an annotation next to the forbidding form was redundant) and f5d5bfb (an unread member on the TypeScript reader type; a Python test named for what it checks). The re-review found nothing further.
- LOG rebase: `origin/dev` moved to `215a7b7` (#386 and #387 merged). `feat/376` rebased with no conflict, and the full gate was re-run on the rebased tree before the `--force-with-lease` push. Commits above this line keep their names from before the rebase; they are now 3d95ebc → 24e90e0, 7550715 → c34c331, 1c3deaa → b39e15f, 27ee476 → 75347d0, 36139d2 → 686bb9f and f370420 → f5d5bfb.
- LOG Python 3.13 (the CI matrix's second interpreter), on the pre-rebase tree `f370420`: in the worktree's own in-project environment Ruff was clean and 2,430 pytest tests passed, and the environment was restored to 3.12. Not repeated after the rebase: the rebased tree's Python lane ran on 3.12 (below) and the pull request's CI runs 3.13 on it.
- LOG exit gate, Vitest axis (on `f5d5bfb`): the full run was green on every other axis and 1,541 of 1,542 Vitest tests passed; `tests/output-size.test.ts:89` timed out (`Test timed out in 5000ms`), the host-overload incident `docs/runbooks.md` records. One-minute load average 59 to 63 on 24 cores with CPU pressure near 50%, no diff under that test's paths, and the test passes alone on the same tree (15 of 15). One more run of the unchanged command under the same load timed out the same way, and so did a run with `--no-file-parallelism` added; nothing in the tree was changed and the test's timeout was not raised.
- LOG exit gate, Vitest axis, re-run: after a 20-second wait for the one-minute load to fall below 50, the unchanged `npx vitest run --coverage` passed on the unchanged tree: 46 files, 1,542 tests. Every axis of the memo below is green on `f5d5bfb`; the nine non-Vitest axes come from the full run, Vitest from this re-run.
- LOG correction to the Phase 2 note above: the exit gate did not run on the Phase 2 tree. The review fixes landed first (686bb9f, f5d5bfb), then the rebase, and the exit gate ran on `f5d5bfb`.
- GATE f5d5bfb tier=full lint=t(py ruff+ts eslint) typecheck=t(tsc x2) build=t(tsup) unit=t(py 2558+ts 1542) e2e=n.a
