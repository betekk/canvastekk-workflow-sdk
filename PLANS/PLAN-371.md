# PLAN: Node manifest `profile` field

**Branch**: feat/371
**Issue**: https://github.com/betekk/canvastekk-workflow-sdk/issues/371
**Base**: dev (`572b1ab`, SDK v1.18.0)

## Acceptance Criteria
- [x] A manifest without `profile` serializes byte-identically to today.
- [x] Each profile's must and must-not rules raise at manifest build.
- [x] Python and TypeScript SDKs both support the field.

## Dependency & Consumer Map

| Node (file/module) | Depends on (must precede) | Consumers (who depends on this) | Change risk |
|---|---|---|---|
| `python/canvastekk_workflow_sdk/workflow_node_manifest.py` — `WorkflowNodeProfile`, optional `profile` field (last field, dropped when unset), profile model validator | `check_verdict.marked_inputs`; `result_file.RESULT_FILE_OUTPUT_FIELD` (both already imported or importable without a cycle) | every Python node manifest (validator fires only when `profile` is declared — none today); `/manifest` endpoint and `export_workflow_node_manifest` (both read the model dump); `scripts/check_schema_stability.py` (one additive optional field) | medium: shared model; byte-identity is the criterion |
| `python/canvastekk_workflow_sdk/workflow_node_base.py` — `__init_subclass__`: `profile="check"` ⇒ `CheckNodeBase`; `check_node_base.check_node_conformance_errors` reports it | the manifest field | every Python node class (rule fires only on `profile="check"` — none today) | medium: runs at import of every node class |
| `python/canvastekk_workflow_sdk/workflow_node_registry.py` — `constraints["profile"]` when declared | the manifest field | `register_workflow_node`, `export_workflow_node_manifest`, CLI `probe` (`__main__._build_engine_request`); the engine's `RegisterWorkflowNodeRequest` (takes `constraints` as a free-form dict) | medium: registration wire |
| `python/canvastekk_workflow_sdk/__init__.py` — export `WorkflowNodeProfile` | the manifest module | public surface (`test_consumer_import_freeze.py`, `test_rename_map.py`); ifc-service-app#841 and #842 import from the package root | low: one additive name |
| `typescript/src/workflow-node-manifest.ts` — `WorkflowNodeProfileSchema`, optional `profile`, `validateNodeProfile` | `check-verdict.ts` `VERDICT_MARK`; `result-file.ts` `RESULT_FILE_OUTPUT_FIELD` | every TS manifest parse (rule fires only when declared); `workflow-node-app.ts` `/manifest` (spreads the parsed manifest); TS node authors | medium: shared schema |
| `typescript/src/workflow-node-registry.ts` — `constraints.profile` when declared | the TS manifest field | `registerWorkflowNode`, `exportWorkflowNodeManifest`, the TS CLI `probeManifest` | medium: registration wire |
| `typescript/src/index.ts` — export `WorkflowNodeProfileSchema` and its type | the TS manifest schema | public surface | low: two additive names |
| `python/tests/test_node_profile.py` (new); `python/tests/test_workflow_input_upgrade_safety.py` (field-set proof) | Phase 1 and Phase 2 | CI `lint-and-test` (Python 3.12 and 3.13) | low |
| `typescript/tests/workflow-node-profile.test.ts` (new) | Phase 2 | CI `typecheck-test-build` | low |
| `docs/EXTERNAL-AUTHOR-GUIDE.md`, `README.md`, `python/README.md`, `typescript/README.md` | Phases 1 and 2 | node authors | low: docs only |

Cross-module nodes: the manifest field feeds the node base class, the registry payload, two CLIs and three sibling tickets (below), so Step 7 runs the architecture review in-session.

Consumers inspected (2026-12-05, read-only):

- Engine `origin/dev` `1880a89c1`: `RegisterWorkflowNodeRequest` (`fastapi_app/schemas/api/nodes.py:40`) is `extra="forbid"` and has no `profile` field; `constraints` is `dict[str, Any] | None`. `compare_node_to_manifest` (`fastapi_app/services/workflow_node_service.py:214`) reads the served `/manifest` as a plain dict and compares four fields (`name`, `version`, `input_schema`, `output_schema`); the other `/manifest` readers (`core/node_conformance.py:139`, `core/node_health.py:98`, `core/node_registry.py:1190`) are dict reads.
- No sibling repository's `origin/dev` passes `profile` to `WorkflowNodeManifest(`: ifc-service-app (40 files), workflow-nodes (50), point-cloud-app (20), audio-service-app (8), engine (4), ml-service (4), report-service-v2 (6); the two `profile` mentions under point-cloud-app nodes are an `output_profile` input and a section record key.
- frontend-nextjs and ifc-service-app `apps/node` import only the `workflow-inputs` and `surface-triangles` subpaths and the result schemas; nothing outside this repository parses a manifest with `WorkflowNodeManifestSchema`.
- Sibling ticket #372 (`feat/372`, running now) has no commits yet; this plan adds only its own names to `__init__.py` and `index.ts`.

## Implementation Phases

### Canonical step format
- [ ] **N.M** <single atomic action — verb + target + outcome>
    — **Why:** <what this unblocks / why it must precede others>
    — **Done when:** <objective, checkable completion signal>
    — **Consumers affected:** <who depends on this; none if N/A>

### Phase 1: Python manifest field, rules and registration
- [x] **1.1** Add `WorkflowNodeProfile` (a six-value `Literal`: `check`, `analysis`, `merge`, `advisory`, `transform`, `transfer`) and the optional `profile` field to `WorkflowNodeManifest`, declared after `contract` and dropped by `_drop_optional_when_none` when unset
    — **Why:** the field is what every later step validates and carries; last position keeps the key order of every existing manifest
    — **Done when:** `to_dict()` and `model_dump_json()` of a profile-less manifest carry no `profile` key in today's order (the byte comparison with `origin/dev` is step 4.1); `profile="merge"` round-trips through both; an unknown value fails construction
    — **Consumers affected:** every Python manifest (no change while unset); `check_schema_stability.py`
    — **Done:** Added `WorkflowNodeProfile` (six-value `Literal`) and `profile` as the last field, dropped by `_drop_optional_when_none`; a profile-less `to_dict()` equals the `origin/dev` bytes by a scratch run and `profile="merge"` round-trips; files: python/canvastekk_workflow_sdk/workflow_node_manifest.py; fixes: none
- [x] **1.2** Add the profile model validator, placed before `_validate_verdict_marks`, raising one `ValueError` (`Node profile '<p>' is invalid: …`) that lists every broken rule: `check` needs a non-empty `checks` map and a `result_file` output; `analysis` must not carry `x-verdict` marks or declare a `result_file` output; `merge` and `advisory` must not judge (`x-verdict` marks or a `checks` map); `advisory` needs a `result_file` output; `transform` and `transfer` add no rule
    — **Why:** acceptance criterion 2; a wrong profile must fail at node definition time, not at run time, and nothing may fire while `profile` is unset
    — **Done when:** each rule raises with its message at construction and each profile builds with a conforming manifest; a manifest without `profile` that breaks a rule (for example a `result_file` output with no profile) still builds
    — **Consumers affected:** manifests that declare a profile (none today)
    — **Done:** Added `_node_profile_problems` and the `_validate_profile` model validator (placed before `_validate_verdict_marks`), one `ValueError` naming the profile and every broken rule; files: python/canvastekk_workflow_sdk/workflow_node_manifest.py; fixes: none
- [x] **1.3** Enforce `profile="check"` ⇒ `CheckNodeBase` in `WorkflowNodeBase.__init_subclass__` (through the `_is_check_node` flag, as the marked-inputs rule does) and report it from `check_node_conformance_errors`
    — **Why:** a manifest cannot see its node class; class creation is where "marked inputs ⇒ `CheckNodeBase`" already raises, and the helper is its reporting twin
    — **Done when:** a plain `WorkflowNodeBase` subclass whose manifest has `profile="check"` raises `TypeError` at class creation; a `CheckNodeBase` subclass with it builds; the helper reports the same for a class that never went through `__init_subclass__`
    — **Consumers affected:** every Python node class (fires only on `profile="check"`)
    — **Done:** Added the `profile="check"` rule to `WorkflowNodeBase.__init_subclass__` and the same report to `check_node_conformance_errors`; files: python/canvastekk_workflow_sdk/workflow_node_base.py, python/canvastekk_workflow_sdk/check_node_base.py; fixes: none
- [x] **1.4** Carry a declared profile in the registration payload as `constraints["profile"]` (a caller-supplied key wins) and export `WorkflowNodeProfile` from the package root
    — **Why:** the engine's request model is `extra="forbid"` without `profile` and this SDK releases before the engine changes; `constraints` is the free-form dict the `contract` field already rides (#110), so no registration can fail with 422 before engine#1850 lands
    — **Done when:** payload tests show `profile` inside `constraints` only when declared and never at the top level; the CLI probe of a profile node passes with the whitelist untouched
    — **Consumers affected:** `register_workflow_node`, `export_workflow_node_manifest`, the CLI probe; engine registration (stores `constraints` as is)
    — **Done:** A declared profile rides `constraints["profile"]` (caller key wins) and `WorkflowNodeProfile` is exported from the package root; files: python/canvastekk_workflow_sdk/workflow_node_registry.py, python/canvastekk_workflow_sdk/__init__.py; fixes: none
- [x] **1.5** Pin criteria 1 to 3 on the Python side in `python/tests/test_node_profile.py` and widen the #357 field-set proof (`test_workflow_input_upgrade_safety.py`) by exactly `profile`
    — **Why:** the three criteria are the definition of done; the field-set test is a #357 proof that must name the one field this ticket adds
    — **Done when:** the new file passes (criterion 1: `to_dict`, `model_dump`, `model_dump_json`, the payload and the served `/manifest` carry no `profile`; criterion 2: every rule and the class rule; criterion 3: the vocabulary and a declared profile on the wire) and the full Python suite passes
    — **Consumers affected:** CI `lint-and-test`
    — **Done:** Added python/tests/test_node_profile.py (20 cases: criterion 1 as contract points, criterion 2 as every rule plus the class rule, criterion 3 on every wire) and widened the #357 field-set proof by `profile`; files: python/tests/test_node_profile.py, python/tests/test_workflow_input_upgrade_safety.py; fixes: test bugs only (a marked plain node tripped the #283 rule, `$` anchor after pydantic's suffix, class-scope `manifest = manifest`)
- [x] **1.6** Commit Phase 1 (code, tests, PLAN ticks 1.1 to 1.5) as `feat(manifest): optional node profile with must and must-not rules`
    — **Why:** one reversible concern: the Python side of the field
    — **Done when:** `git show --stat HEAD` lists the five Python source files, the two test files and this PLAN only
    — **Consumers affected:** none
    — **Done:** Commit `23cea32` on `feat/371` with the five Python source files, the two test files and this PLAN; files: PLANS/PLAN-371.md; fixes: none

### Phase 2: TypeScript mirror
- [x] **2.1** Add `WorkflowNodeProfileSchema` and the optional `profile` field to the TypeScript manifest schema (`nullish`, normalised to `undefined`, so an unset profile leaves no key) with `validateNodeProfile` in the schema transform, the same rules and messages as Python; carry `constraints.profile` in `buildWorkflowNodeRegistryPayload`; export the schema and its type from `index.ts`
    — **Why:** criterion 3; the two SDKs are one contract in two languages, and an unset profile must leave every serialization of a parsed manifest byte-identical
    — **Done when:** `tsc --noEmit` and `tsc -p tsconfig.tests.json` pass; a profile-less manifest parses without a `profile` key; each rule fails `safeParse` with the Python message
    — **Consumers affected:** every TS manifest parse (no change while unset); TS node authors; the TS CLI probe
    — **Done:** Added `WorkflowNodeProfileSchema`, the `nullish` `profile` field normalised to `undefined`, `validateNodeProfile` in the schema transform, `constraints.profile` in `buildWorkflowNodeRegistryPayload`, and the schema and type in `index.ts`; files: typescript/src/workflow-node-manifest.ts, typescript/src/workflow-node-registry.ts, typescript/src/index.ts; fixes: none
- [x] **2.2** Pin criteria 1 to 3 in `typescript/tests/workflow-node-profile.test.ts` and add the vocabulary parity pin (the TypeScript enum read from source equals the Python `Literal`) to `python/tests/test_node_profile.py`
    — **Why:** the criteria need the same proof on the TypeScript side, and one pin keeps the two vocabularies from drifting
    — **Done when:** vitest passes the new file (criterion 1: parsed manifest, payload and served `/manifest` carry no `profile`; criterion 2: every rule; criterion 3: a declared profile round-trips, is served and rides `constraints`) and the Python parity test passes
    — **Consumers affected:** CI `typecheck-test-build`, `lint-and-test`
    — **Done:** Added typescript/tests/workflow-node-profile.test.ts (19 cases: criteria 1 to 3, including `null` as unset) and the vocabulary parity pin in python/tests/test_node_profile.py; files: typescript/tests/workflow-node-profile.test.ts, python/tests/test_node_profile.py; fixes: none
- [x] **2.3** Commit Phase 2 (code, tests, PLAN ticks) as `feat(manifest): TypeScript node profile field, rules and registration`
    — **Why:** one reversible concern: the TypeScript side of the field
    — **Done when:** `git show --stat HEAD` lists the four TypeScript files, the Python test file and this PLAN only
    — **Consumers affected:** none
    — **Done:** Commit on `feat/371` with the four TypeScript files, the Python test file and this PLAN; files: PLANS/PLAN-371.md; fixes: none

### Phase 3: Docs
- [x] **3.1** Document the field: a "Node profile" section in `docs/EXTERNAL-AUTHOR-GUIDE.md` (the six profiles with must and must-not, what raises at manifest build and what the node repository proves), one row each in the manifest field tables of `python/README.md` and `typescript/README.md`, a pointer beside "SDK Provenance & Docs Fields" in the root `README.md`, and a row in `docs/GLOSSARY.md` that keeps the node profile apart from the engine's definition profile
    — **Why:** node authors adopting a profile (ifc-service-app#841, #842) need the vocabulary and the rules where the other manifest fields are documented
    — **Done when:** every name and snippet in the new text exists in both SDKs (the snippet runs); the grep over the five files finds each entry
    — **Consumers affected:** node authors
    — **Done:** Added the "Node profile" section to docs/EXTERNAL-AUTHOR-GUIDE.md (vocabulary table, a runnable snippet, the rules, the registration wire), a vocabulary row to docs/GLOSSARY.md, a field-table row each to python/README.md and typescript/README.md, and a "Node Profile" pointer to README.md; the guide snippet ran (`execute` returned `HELLO`) and the grep finds the five files; files: docs/EXTERNAL-AUTHOR-GUIDE.md, docs/GLOSSARY.md, README.md, python/README.md, typescript/README.md; fixes: none
- [x] **3.2** Commit Phase 3 as `docs(manifest): document the node profile field`
    — **Why:** docs ride their own commit so they can be dropped or cherry-picked alone
    — **Done when:** `git show --stat HEAD` lists the five documentation files and this PLAN only
    — **Consumers affected:** none
    — **Done:** Commit on `feat/371` with the five documentation files and this PLAN; files: PLANS/PLAN-371.md; fixes: none

### Phase 4: Verification and handoff
- [x] **4.1** Snapshot-diff a profile-less corpus (the two manifests of the Python test plus every manifest literal under `examples/` and `release-verify/`) through the `origin/dev` package and the branch: `to_dict`, `model_dump_json`, the registration payload and the served `/manifest`
    — **Why:** criterion 1 says "today"; a test written after the change only shows the new tree passing, so the bytes must come from both trees
    — **Done when:** the two snapshot directories are identical (`diff -r` empty) after the same run on the untouched tree proved the harness (an empty diff against itself)
    — **Consumers affected:** none
    — **Done:** Python: 17 manifests x 8 forms plus 4 handler-served manifests plus the model JSON schema = 140 files per run (`/tmp/opencode/371/snap/py_snapshot.py`, run with `python -P` and `PYTHONPATH` on the `origin/dev` extract, on a second copy of that extract, and on the branch); harness self-check identical; base and branch differ in one file only, `model_json_schema.json`, which gains the `profile` property. TypeScript: 16 manifests x 5 forms = 80 files per run (`ts_snapshot.mjs` against the `tsup` build of the `origin/dev` extract, of its second copy, and of the branch); harness self-check identical; base and branch identical. Forms: `to_dict`, `model_dump_json`, registry payload, export, OpenAPI, CLI validate and probe reports, served `/manifest` (Python: both SDKs; TypeScript: parsed manifest, payload, export, probe, served `/manifest`); files: none (scratch scripts under /tmp/opencode/371/snap, outputs under /tmp/opencode/371); fixes: two script bugs (a test module import the base SDK cannot resolve; a manifest with marks attached to a plain node class)
- [x] **4.2** Run the manifest schema stability check the way `ci-python.yml` does (dump `origin/dev` and the branch, then diff)
    — **Why:** the PR triggers the `schema-stability` job because `workflow_node_manifest.py` changes; the result decides the `major` label question before the PR exists
    — **Done when:** the diff reports one `ADDITIVE` change (`optional field 'profile' added` on `WorkflowNodeManifest`) and no `BREAKING` change
    — **Consumers affected:** the PR's `schema-stability` job
    — **Done:** `schema-base.json` dumped through the `origin/dev` extract and `schema-pr.json` through the branch with the unchanged `scripts/check_schema_stability.py`; the diff reports `ADDITIVE WorkflowNodeManifest: optional field 'profile' added` and no breaking change, so the PR needs no `major` label; files: none (scratch outputs under /tmp/opencode/371); fixes: none
- [x] **4.3** Run the ticket exit gate with the CI commands and record the memo under `## Trace`; the Phase 4 ticks and the memo ride the next PLAN-touching commit (Step 9), never an amend
    — **Why:** the exit gate is full and unconditional; a memo cannot cite the commit that carries it
    — **Done when:** ruff, pytest, both tsc runs, eslint, vitest, the tsup build, `scripts/pack-test.sh` and the skill-mirror `diff -r` exit 0; `## Trace` carries the `GATE <short-sha> tier=full` line
    — **Consumers affected:** the PR's gate citation
    — **Done:** Exit gate on the tree of `a5b8481` with the CI commands: py ruff 0, pytest 1998 passed; ts `tsc --noEmit` 0, `tsc -p tsconfig.tests.json` 0, eslint 0, vitest 1029 passed and 1 skipped of 1030 (CI order: vitest before the build), `npm run build` 0, `scripts/pack-test.sh` 0, skill-mirror `diff -r` identical; e2e not applicable (no frontend code); the memo is the last Trace line; files: PLANS/PLAN-371.md; fixes: none

## Technical Notes
- Rules a manifest cannot see are not validated here and are not claimed: running alone from user-level inputs, self-describing outputs with a declared SDK schema, the frame substep, outputting a model or a merge plan with provenance, converting one format, moving data (design §10.1). The node repository proves them (ifc-service-app#842, isolation harness and conformance fixtures).
- "Judge" means the SDK verdict step: `x-verdict` marks and a `checks` map. That is what `merge` and `advisory` refuse.
- The `CheckNodeBase` rule is Python-only: TypeScript has no `CheckNodeBase` (`check-verdict.ts` header). TypeScript enforces the manifest-level rules of `check`.
- Registration wire: a declared profile rides `constraints.profile`, as `contract` rides `constraints.contract`. `workflow-engine#1850` reads it there and owns any promotion to a top-level request field. The served `/manifest` and the model dumps carry `profile` top level when declared.
- TypeScript unset shape: `profile` is `nullish` and normalised to `undefined`, not `nullable().default(null)` like `checks`. With no key at all, `JSON.stringify(parsed)`, `{ ...parsed }` and the served manifest stay byte-identical without a null-drop list; `null` parses as unset, like Python's `None`.
- Error text is identical in both SDKs: `Node profile '<profile>' is invalid: <rule>; <rule>`.
- No version bump and no `CHANGELOG.md` edit: git-cliff writes the changelog and the release stamps the version.
- The manifest diff needs no change: a new top-level key is a non-breaking `metadata 'profile' changed`, which still requires a version bump because the data changed.

## Dependencies
- Design: `docs/ifc-federation.md` §10.1 on ifc-service-app `origin/dev` (landed with ifc-service-app#840, PR #857).
- Consumers, in order: `workflow-engine#1850` (stores the profile; reads `constraints.profile`), ifc-service-app#841 (`CoordinationCheckNode`), ifc-service-app#842 (test switch by profile). Each bumps its SDK pin after the release.
- Sibling ticket #372 runs in `worktrees/372` at the same time; this plan touches only its own names in the shared export lists.

## Risks & Mitigation
- **A profile-less manifest changes bytes** → the field is last and dropped when unset (the `checks` mechanism); criterion 1 is proven against `origin/dev` bytes in both SDKs and by the 4.1 snapshot diff.
- **A rule is too strict and fails a valid node** → each rule maps to one row of design §10.1; nothing fires while `profile` is unset and no sibling declares one; every profile has a passing case.
- **Registration rejects the profile** → it rides `constraints`, which the engine accepts today; the CLI whitelist is untouched, so the probe stays a true mirror of the engine.
- **A node declares `check` without `CheckNodeBase`** → refused at class creation with the fix in the message, before the node can be served or registered.
- **Export-list conflict with #372** → one name added next to the manifest names in each list.
- **A consumer gate strict on SDK warnings turns red** → this change adds no CLI warning (`_validate_definition` and `probeManifest` are untouched).

## Trace

- Step 5 (re-validation, 2026-12-05): the ticket is unchanged against `origin/dev` `572b1ab`; four deltas recorded on the issue — `CheckNodeBase` is enforced at node class creation, behaviour rules stay with the node repository, the profile crosses to the engine inside `constraints`, and one #357 field-set proof is widened.
- Step 7 (plan review, inline): requirements detection gate skipped — three acceptance criteria, each with a verifiable predicate, no conflict, and a reviewer selected. Architecture review selected (cross-module nodes) and skipped with this note: `architecture-review-skill` is not loadable in this session (skill loader: permission denied); the consumer evidence under the map is implementation diligence, not that review, and Step 9's code review backstops. UI/UX review not selected (no frontend signal). Requirements Gaps: none (no reviewer ran).
- Blast radius (`blast-radius-skill` ladder, before implementation): the one safety fact — a manifest without `profile` takes today's paths — rests on four gates: the serializer drops the unset key (`workflow_node_manifest.py`, `_drop_optional_when_none`), every model rule returns early when `profile is None`, the class rule fires only on `profile == "check"`, and the payload adds nothing unless declared. Ladder step 2 at planning (lines pointed at); step 4 is the 4.1 run. Engine `origin/dev` reads four `constraints` keys and never checks the key set; `workflow_node_service.py:47` keeps `constraints` in the immutability diff, so adopting a profile on a registered node needs a version bump.
- Phase 1 tests assert contract points (no `profile` key, key order, rule messages), not snapshots of generated output (`testing-inline-skill`); the byte comparison against `origin/dev` is step 4.1.
- LOG full gate, Phase 1: the manifest field is a Consumer Map node with cross-module consumers (node base class, registry payload, CLI probe, three sibling tickets).
- NOTE, Phase 2: step 1.6's Done-when undercounted the two test files; corrected here and in its Done line.
- `GATE 23cea32 tier=full lint=t(py ruff+ts eslint) typecheck=t(tsc x2) build=t(tsup) unit=t(py 1997+ts 1011) e2e=n.a` (Phase 1; the memo rides the next PLAN-touching commit so it cites a real commit).
- LOG full gate, Phase 2: the TypeScript manifest schema is a Consumer Map node with cross-module consumers (`workflow-node-app.ts` `/manifest`, the registry payload, the CLI probe).
- Phase 2 gate, TypeScript tree with a built `dist/`: vitest 1030 passed (1030) — the browser-entry test that CI skips on a fresh checkout (`workflow-inputs-browser.test.ts:265`, `skipIf` without `dist`) ran and passed.
- `GATE f0b9dc0 tier=full lint=t(py ruff+ts eslint) typecheck=t(tsc x2) build=t(tsup) unit=t(py 1998+ts 1030) e2e=n.a` (Phase 2; rides this commit so it cites a real one).
- `GATE a5b8481 tier=light lint=t typecheck=t build=- unit=n.a e2e=n.a` (Phase 3, documentation only; ruff, both tsc runs and eslint on an unchanged source tree).
- LOG full gate, Phase 4: the ticket exit gate runs full unconditionally; its anchors are the manifest model and schema (Consumer Map nodes with cross-module consumers).
- Acceptance criteria: (1) proven by the 4.1 snapshot diff in both SDKs and pinned by `test_manifest_without_profile_serializes_as_before` and the TypeScript `AC1` test; (2) by the ten rule cases per SDK and the class rule in Python (`test_check_profile_requires_check_node_base`), with the rules a manifest cannot see left to the node repository (issue comment, Step 5); (3) by `test_a_declared_profile_is_supported_on_every_wire`, `test_the_typescript_vocabulary_is_the_same` and the TypeScript `AC3` test.
- Pre-existing, not changed here: the TypeScript CLI's `ENGINE_REQUEST_ALLOWED` (`typescript/src/cli.ts:43`) lacks `checks`, so the TS probe reports a declared `checks` map as outside the engine whitelist while the Python CLI accepts it; identical in the `origin/dev` and branch snapshot outputs (`00-test-full.probe.json`).
- `GATE a5b8481 tier=full lint=t(py ruff+ts eslint) typecheck=t(tsc x2) build=t(tsup) unit=t(py 1998+ts 1030) e2e=n.a` (ticket exit gate; rides the next PLAN-touching commit so it cites a real commit).
- Code review (Step 9, inline, checklist `code-review-subagent.md`), round 1 over `origin/dev...feat/371` at `a5b8481`: 0 Critical, 1 Major, 3 Minor. Major, fixed: `profile` was a required key in the inferred TypeScript `WorkflowNodeManifest` type (`nullish().transform()` without a trailing `.optional()`), so a typed manifest literal without it would fail `tsc` in every consumer repo after the SDK bump; vitest does not type-check and `src/` builds no full literal, so only a one-off `tsc` on a scratch literal showed it. Fix: trailing `.optional()`, same runtime output, pinned by `typescript/tests/workflow-node-profile-fixture.ts` under `tsconfig.tests.json`. Minor, fixed: the `it.each` generic placement (two TS2558, outside every tsc gate), `!= null` in the TypeScript payload builder for an unparsed `profile: null`, and the Python criterion-1 test's exact key list for the full manifest. Direct-caller coverage complete by grep (no `.codegraph/`): Python `build_workflow_node_registry_payload` (`register_workflow_node`, `export_workflow_node_manifest`, `__main__._build_engine_request`), `WorkflowNodeManifest.to_dict` (the `/manifest` route), `WorkflowNodeManifest(**raw)` (`__main__._manifest_from_source`), `__init_subclass__` (every node class), `check_node_conformance_errors` (package export); TypeScript `WorkflowNodeManifestSchema.parse`/`safeParse` (`workflow-node-base`, `workflow-node-registry`, `cli`), `buildWorkflowNodeRegistryPayload` (`registerWorkflowNode`, `exportWorkflowNodeManifest`, `cli.buildEngineRequest`), the `{ ...def }` spread in `workflow-node-app`. Not changed, reported to the main session: the TS2610 accessor-override pattern every test file shares, the TypeScript CLI whitelist without `checks`, and a CI that does not run `typecheck:tests`. PLAN atomicity not checked here. Requirements Gaps: none.
- `GATE 39292ca tier=full lint=t(py ruff+ts eslint) typecheck=t(tsc x2) build=t(tsup) unit=t(py 1998+ts 1030) e2e=n.a` (re-gate after review round 1; rides this commit so it cites a real one).
- TypeScript snapshot re-run on the fixed tree `39292ca`: base and branch identical, 80 files. The Python SDK is unchanged since `a5b8481`, so the 140-file comparison stands.
- Code review round 2 (the fix diff only): 0 Critical, 0 Major, 0 Minor.
- LEARNINGS: 1 new (`anti-patterns/zod-transform-on-optional-field-makes-key-required.md`) and 3 re-confirmed with evidence (`anti-patterns/vitest-files-outside-tsc-gate-hide-type-errors.md`, `solutions/additive-field-crosses-extra-forbid-rides-freeform-dict.md`, `patterns/snapshot-diff-against-base-proves-default-unchanged.md`).
