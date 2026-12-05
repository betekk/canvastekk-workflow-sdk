# PLAN: Definition-level input warnings in the SDK

**Branch**: `feat/386`
**Issue**: https://github.com/betekk/canvastekk-workflow-sdk/issues/386
**Base**: `dev` (`a1fcf2b2`, CHANGELOG 1.21.0)

## Acceptance Criteria

- [x] Python and TypeScript return byte-identical results on shared vectors covering: a clean spec, START lint, cross-input requirement warnings, each skip rule, mismatched and matching wired inputs, and missing node schemas.
- [x] The vectors include every CWE test that asserts on `definition_input_warnings`: the three `test_save_commits_and_returns_input_warnings` cases and the PCC seed of `TestCheckNodeInputs::test_start_edges_match_the_node_input_contract` (`tests/test_system_governance.py`, `tests/test_pcc_absolute_deviation_3_0_0.py`, CWE `origin/dev` `f09ad45cf`), with identical output apart from the added `start=True` warnings.
- [x] The function is exported from the TypeScript browser subpath and passes the browser `vm` test.
- [x] `wired_input_mismatch` is in the contract and the warning code list; the previous contract version stays available.
- [x] README and bundled skills document the function.

## Dependency & Consumer Map

| Node (file/module) | Depends on (must precede) | Consumers (who depends on this) | Change risk |
|---|---|---|---|
| `python/canvastekk_workflow_sdk/data/schemas/workflow-input-types/1.2.0.json` and its byte-identical copy `typescript/src/workflow-input-types.json` | The unchanged 1.1.0 tables | `load_workflow_input_types` (Python), `ContractSchema` (TypeScript), the two contract tests | medium: two tests pin the version literal |
| `python/canvastekk_workflow_sdk/workflow_inputs.py` | Contract 1.2.0 | Root package `__init__.py`; unchanged callers `workflow_node_manifest.py:587` and `_workflow_input_survey.py:84`; CWE `definition_input_warnings` (follow-up C1, other repo) | medium: new public function |
| `typescript/src/workflow-inputs.ts` | The contract copy | Root `src/index.ts`; the `./workflow-inputs` subpath build; unchanged callers `cli.ts:156` and `workflow-node-manifest-diff.ts:11`; FE seam (follow-up F1, other repo) | medium: new public function |
| `python/canvastekk_workflow_sdk/__init__.py` | The new names in `workflow_inputs.py` | Every root importer; `python/tests/test_parity.py`, `python/tests/test_rename_map.py`; CI schema-stability job | low: additive names only |
| `typescript/src/index.ts` | The new names in `workflow-inputs.ts` | Every root importer; `typescript/scripts/pack-test.sh` | low: additive names only |
| `…/workflow-input-types/vectors/1.2.0.json` and its copy `typescript/src/workflow-input-definition-vectors.json` | The two functions | `python/tests/test_workflow_inputs.py`; `typescript/tests/workflow-inputs.test.ts`, `typescript/tests/workflow-inputs-browser.test.ts` | low |
| `python/tests/test_parity.py` | The public pair | CI `ci-python.yml` | low |
| `README.md`, `python/README.md`, `typescript/README.md`, `.agents/skills/*/SKILL.md` and `python/canvastekk_workflow_sdk/data/skills/*/SKILL.md` | The public names | SDK readers, agents that load the skills, CI `skill-mirror-guard` | low |

Cross-module nodes: the two package entry points (`__init__.py`, `index.ts`) and the `./workflow-inputs` subpath consume the new names, so Step 7 runs the architecture review.

## Implementation Phases

### Phase 1: Contract 1.2.0 and the definition check in both SDKs

- [x] **1.1** Publish contract `1.2.0.json` with a `definition_input_warnings` member that names `wired_input_mismatch`, the START and END node slugs and the skipped edges; keep every 1.1.0 table unchanged; point `WORKFLOW_INPUT_TYPES_VERSION` at it in both SDKs and ship the byte-identical TypeScript copy; keep `1.0.0.json` and `1.1.0.json` in the package.
    — **Why:** The contract's own rule makes a new member a minor bump, and consumers detect support from the version; nothing in 1.1.0 may change.
    — **Done when:** `rg -n '"version": "1.2.0"' python/canvastekk_workflow_sdk/data/schemas/workflow-input-types/1.2.0.json typescript/src/workflow-input-types.json` finds both files; `cmp` reports them identical; `rg -n 'test_definition_contract_keeps_the_previous_tables' python/tests/test_workflow_inputs.py` finds the new contract test and it asserts the previous tables equal 1.1.0's.
    — **Consumers affected:** contract readers in both SDKs; the two tests that pin the version.
    — **Done:** Contract 1.2.0 published as one additive member over unchanged 1.1.0 tables, with its byte-identical TypeScript copy and 1.0.0 and 1.1.0 kept; files: data/schemas/workflow-input-types/1.2.0.json, typescript/src/workflow-input-types.json, workflow_inputs.py, python/tests/test_workflow_inputs.py, typescript/tests/workflow-inputs.test.ts; fixes: the member's message text read as an import once bundled, so it now says "the node input".
- [x] **1.2** Implement `workflow_definition_input_warnings(spec, node_input_schemas)` in Python and `workflowDefinitionInputWarnings(spec, nodeInputSchemas)` in TypeScript: `workflow_input_warnings(input_schema, start=True)`, then one `wired_input_mismatch` per direct START-to-node edge whose declarations differ; add the code to both warning code lists; export from both root packages; register the pair in `test_parity.py`.
    — **Why:** One shared check replaces CWE's private copy so the editor, deploy and CWE cannot drift, and the SDK copy adds the cross-input warnings that CWE's save response lacks today.
    — **Done when:** `poetry run pytest tests/test_parity.py -k "workflow_inputs"` passes with `"workflow_definition_input_warnings": "workflowDefinitionInputWarnings"` in `MIRROR_PAIRS`; `python -c "import canvastekk_workflow_sdk as s; s.workflow_definition_input_warnings"` exits 0; `rg -n 'workflowDefinitionInputWarnings' typescript/src/index.ts typescript/src/workflow-inputs.ts` finds both.
    — **Consumers affected:** root-package importers; `./workflow-inputs` consumers (FE follow-up F1); CWE follow-up C1.
    — **Done:** Both SDKs lint a definition with the engine's skip rules unchanged, wired_input_mismatch is in both code lists, and the function is exported from both roots and the browser subpath; files: workflow_inputs.py, __init__.py, workflow-inputs.ts, index.ts, tests/test_parity.py, tests/test_rename_map.py; fixes: the epic #4301 guard refused the new workflow-level names until allowlisted, and two source patterns read as Node imports in the shipped script, so the endpoints and the message target are built apart.
- [x] **1.3** Add shared vectors `vectors/1.2.0.json` (TypeScript copy `workflow-input-definition-vectors.json`): CWE's four cases (its three governance cases with its asserted output, and the PCC seed it asserts is clean), a clean definition, START lint, cross-input requirement warnings, each skip rule, matching and mismatched wiring, missing node schemas and malformed specs; run every case byte-for-byte in pytest, Vitest and the browser `vm` test, and call the export from the installed tarball in `pack-test.sh`.
    — **Why:** Byte-identity across two runtimes and the browser bundle is the acceptance bar, and expectations taken from CWE's asserted output keep the vectors honest instead of mirroring whichever implementation ran first.
    — **Done when:** `rg -n 'test_definition_input_warning_vectors' python/tests/test_workflow_inputs.py`, `rg -n 'workflow input definition vectors' typescript/tests/workflow-inputs.test.ts`, `rg -n 'workflowDefinitionInputWarnings' typescript/tests/workflow-inputs-browser.test.ts typescript/scripts/pack-test.sh` all find their targets; a test asserts each required case name is present; the "every warning code is exercised" assertions pass with `wired_input_mismatch` included.
    — **Consumers affected:** CI suites; authors who rely on the documented skip rules.
    — **Done:** 29 shared vectors, the engine's four cases verbatim and every skip rule beside a twin edge that must still report, pass byte-for-byte in pytest, Vitest and the browser vm, and the pack smoke calls the export from the installed tarball; files: vectors/1.2.0.json, workflow-input-definition-vectors.json, python/tests/test_workflow_inputs.py, typescript/tests/workflow-inputs.test.ts, workflow-inputs-browser.test.ts, typescript/scripts/pack-test.sh; fixes: the END-node vector had no teeth because its input name was also a generic name.

### Phase 2: Documentation and handoff (ticket exit gate)

- [x] **2.1** Document the function, its result order and the skipped edges, and note contract 1.2.0, in the root, Python and TypeScript READMEs and in both bundled skills (both copies of each).
    — **Why:** Adopters in CWE and the editor need the call shape and the skip rules, and the CI mirror job fails when the two skill copies differ.
    — **Done when:** `rg -l 'workflow_definition_input_warnings|workflowDefinitionInputWarnings' README.md python/README.md typescript/README.md .agents/skills python/canvastekk_workflow_sdk/data/skills` lists seven files; `diff -r .agents/skills python/canvastekk_workflow_sdk/data/skills` prints nothing.
    — **Consumers affected:** SDK readers; agents that load the bundled skills.
    — **Done:** Documented the definition warning API, warning order, and skipped edges in all three READMEs and both bundled skills; `rg` found all seven files and the skill trees matched; fixes: none.

## Technical Notes

- The function is `workflow_input_warnings(input_schema, start=True)` followed by one `wired_input_mismatch` per edge, in `edges` order. A wired warning carries the START input name in `input` and the message `Start input '<from_output>' differs from '<to_node>.<to_input>' in <differing keys>.`, exactly as CWE writes it.
- `node_input_schemas` maps each spec node id to `{ slug, input_schema }` from the node manifest. Extra manifest keys are ignored. An id that is absent or maps to `None`/`null`, a node whose `input_schema` or its `properties` is missing, and a name that is not declared on either side all skip that edge; the START warnings are still returned.
- Skipped edges, unchanged from CWE (`workflow_definition_service.py:319-327` at `f09ad45cf`): the edge's source slug is not `__start__`; the target slug is `__end__`; `from_output` is `output` or `default`; `to_input` is `input` or `default`; `from_output` starts with `literal:`; either side contains a dot; `edge_type` is `failure`.
- One deliberate difference from CWE: an edge that is not an object, or whose `from_node`, `to_node`, `from_output` and `to_input` are not all strings, is skipped. CWE reaches this code only after `validate_spec_integrity`; an SDK linter must not raise on what a caller hands it. A spec that is not an object returns no warnings.
- The `cwe_pcc_absolute_deviation_seed_is_clean` vector copies the `pcc-absolute-deviation-v1` seed spec and the check node's input schema verbatim from CWE (`fastapi_app/registry/workflow-definitions/`, `tests/pcc_node_manifests.py` at `f09ad45cf`). Only `start-1` and `ff-1` are in its node map, so it also shows that edges into unmapped nodes are skipped.
- `wired_input_mismatch` is appended last in both warning code lists: it is a definition-level code, never emitted by `workflow_input_warnings`, so `WorkflowNodeManifest.input_warnings`, the `validate`/`probe` reports and the survey CLI are unchanged.
- The new contract member documents the rule; the three skip constants stay in code on both sides, as `_VERDICT_LIMIT_ROLES` does, and are pinned by the shared vectors.
- Steps 1.2 and 1.3 share one commit: both suites assert that the vectors exercise every warning code, so a commit that adds the code without its vector would be red.
- Typecheck means the two TypeScript typechecks (`tsc --noEmit`, `tsc --noEmit -p tsconfig.tests.json`); the repository configures no Python type checker. E2E is not applicable: no Playwright configuration and no frontend code.

## Dependencies

- SDK only. CWE adoption (C1), the FE seam (F1) and the release (S3, #388) are separate tickets.
- Not blocked. Works from `dev` as it stands.

## Risks & Mitigation

- **CWE and the SDK disagree after C1 replaces CWE's copy.** Mitigation: the four CWE vectors carry CWE's asserted output (both CWE call sites that assert on the function), and C1 keeps CWE's tests as its own guard.
- **A skip rule is copied wrongly.** Mitigation: one vector per rule, each with a twin edge that must still report, so a rule that skips too much or too little fails.
- **The contract bump breaks a consumer pinned to 1.1.0.** Mitigation: 1.1.0 and 1.0.0 stay in the package; the new member is additive and the TypeScript `ContractSchema` ignores unknown members.

## Trace

- Revalidated against `dev` `a1fcf2b2`. Baseline on the untouched tree: Ruff clean, 2367 pytest passed, `tsc` (both configs), ESLint, Vitest, build and pack smoke all green.
- Requirements detection gate: skip. Five ACs with pass/fail predicates, no conflicts, one reviewer selected. The optional classifier timed out; the call rests on reading.
- Plan review (architecture, inline): no Critical or Major finding. One Minor applied: the vector set for AC2 was narrowed to one of CWE's two asserting call sites; the PCC seed case is added. Capture candidates: 0.
- LOG: Full gate for Phase 1: the schema contract data and both package entry points changed.
- LOG: Fix 1 of 3, on the first full gate: 2 failed in `tests/test_rename_map.py`. The epic #4301 law keeps "definition" out of node-level public names; the three new names are workflow-level and joined the guard's allowlists. Amended into the feature commit, which is green on its own.
- LOG: Step 1.1 is commit `3aeb9f6`; steps 1.2 and 1.3 share `a84c450`. Both are pushed together after this gate.
- LOG: A mutation check over the seven skip rules found one vector without teeth (see 1.3). All seven are caught now, five of them by a test in the suite.
- LOG: Vitest timed out once in the pre-existing 16 MB `output-size` test (a module this branch does not touch) while it ran beside the Python suite on a host at load about 70. The CI command run on its own passed 1417 of 1417 on the same tree. The two halves run one after the other from here.
- LOG: Schema stability, as CI runs it: base `origin/dev` against this branch gives no schema changes and byte-identical dumps.
- `GATE a84c450 tier=full lint=t typecheck=t build=t unit=t e2e=n.a`
- LOG: Full ticket exit gate includes the Phase 2 docs (`65bdde5`) and the Step 9 fixes (`317631a`). Inline review verified package exports, existing input warning consumers and test callers. It corrected the contract's example message and TypeScript compatibility with registry entries typed as interfaces. Re-review: no remaining Critical or Major findings, no requirements gaps, capture candidates: 0.
- LOG: Ruff `All checks passed!`; ESLint and both `tsc --noEmit` checks exited 0; Poetry built the sdist and wheel; tsup built JavaScript and declarations; pytest `2439 passed, 54 warnings`; Vitest `1418 passed (1418)` in 45 files; installed tarball `./workflow-inputs subpath import OK (browser build, no node: imports)`. E2E does not apply.
- `GATE 317631a tier=full lint=t typecheck=t build=t unit=t e2e=n.a`
