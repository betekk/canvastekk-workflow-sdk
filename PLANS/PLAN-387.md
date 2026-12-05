# PLAN: Minimum version bump for START input changes

**Branch**: `feat/387`
**Issue**: https://github.com/betekk/canvastekk-workflow-sdk/issues/387
**Base**: `dev` (`a1fcf2b`)

## Acceptance Criteria

- [ ] Python and TypeScript agree on shared vectors for every rule, including nullable branches, `items` limits and requirement changes.
- [ ] Every non-`none` result has a reason naming the affected input.
- [ ] The TypeScript browser subpath exports the classifier and the browser VM exercises it.
- [ ] The public documentation includes the rule table.

## Dependency & Consumer Map

| Node | Depends on (must precede) | Consumers | Change risk |
|---|---|---|---|
| `python/canvastekk_workflow_sdk/workflow_inputs.py` | Existing input schema and requirement helpers | Python package root; future CWE deploy | Medium: additive SDK function, reuse requirement parsing |
| `typescript/src/workflow-inputs.ts` | Existing browser-safe input schema and requirement helpers | `typescript/src/index.ts`, tsup `./workflow-inputs` entry; future browser consumers | Medium: browser import graph must stay Node-free |
| `python/canvastekk_workflow_sdk/__init__.py`, `typescript/src/index.ts` | Classifiers | Root package importers and API parity guard | Low: additive exports |
| `python/tests/test_parity.py`, `python/tests/test_rename_map.py` | Public names | Python CI | Low: workflow-level exceptions only |
| `python/canvastekk_workflow_sdk/data/schemas/workflow-input-types/vectors/minimum-bump.json`, `typescript/src/workflow-input-minimum-bump-vectors.json` | Rule table | Python, TypeScript and browser test readers | Low: byte-mirrored fixture |
| `python/tests/test_workflow_minimum_bump.py`, `typescript/tests/workflow-minimum-bump.test.ts`, `typescript/tests/workflow-inputs-browser.test.ts`, `typescript/scripts/pack-test.sh` | Classifiers and fixtures | Python CI, TypeScript CI and installed package consumers | Low |
| `README.md`, `python/README.md`, `typescript/README.md` | Public API and rule table | Workflow authors and deploy integrators | Low |

## Implementation Phases

### Phase 1: Mirrored classifier and verification

- [ ] **1.1** Implement the START minimum bump on the existing workflow input modules and expose both public exports.
    — **Why:** Downstream deploys need a minimum version bump that detects changes breaking existing callers.
    — **Done when:** Root and subpath import checks pass and the parity and naming guards accept the new workflow-level names.
    — **Consumers affected:** SDK callers in Python and TypeScript, including the browser subpath.
- [ ] **1.2** Pin the rule table with shared vectors and exercise the real browser and installed package.
    — **Why:** A change must get the same result whether deployment is checked in the engine or a browser.
    — **Done when:** The copies compare byte-for-byte; the Python, TypeScript and browser suites compare results to the same fixture; the tarball smoke invokes the public export.
    — **Consumers affected:** SDK CI and package consumers.

### Phase 2: Public rule table and ticket exit

- [ ] **2.1** Document the call shape and the rule table in the root README and point both language READMEs at it.
    — **Why:** Deploy integrators need to know which changes require a major version and how to display the reasons.
    — **Done when:** The README shows the browser and Python imports and covers all cases in the rule table below.
    — **Consumers affected:** SDK adopters and authors preparing a deployment.

## Rule table

Use `major > minor > patch > none`. Return reasons at the winning level with a stable code, affected input name, and readable message. Sort input names in UTF-16 order for Python/TypeScript parity. Compare JSON structurally, not by text order.

| Input change | Minimum |
|---|---|
| Removed input, new required input, existing input made required | Major |
| Added optional input, removed requirement to supply an existing input | Minor |
| JSON type removed or substituted; `number` to `integer`; null removed | Major |
| Added compatible JSON type, `integer` to `number`, or null added | Minor |
| Non-null and `null` branches represented equivalently (`type` array or a simple nullable `anyOf`) | None |
| Accepted choices lost (enum/const), forbidden choices added (`not.const`/`not.enum`) | Major |
| Accepted choices gained, forbidden choices removed | Minor |
| A tighter numeric, string length, array length, object size, uniqueness, or divisibility limit | Major |
| A looser limit | Minor |
| Added validation pattern or changed opaque validation whose compatibility cannot be proved | Major; removing a pattern is minor |
| A homogeneous `items` schema changes | Same rules recursively; the reason names the parent input |
| A default or other recognized behavior annotation changes without narrowing values | Minor |
| Only title, description, examples, UI annotations or choice order changes | Patch for display annotation edits; none for equivalent set order |
| Equivalent `x-allowed` mirror edits | None; standard JSON Schema keywords determine validation |
| `anyOf`, `oneOf`, or `dependentRequired` now rejects a previously allowed input presence set | Major |
| Cross-input requirements accept additional presence sets and reject no old ones | Minor |
| Identical inputs, requirement reorderings and equivalent supported rules | None |

Unknown validation changes are conservative. This is the START contract classifier, not general Draft 7 subsumption: changes to complex combinators or opaque keywords are not assumed compatible. An absent/null START schema is empty. Only changed input-level metadata counts as a display change. The engine owns first deploy, node/edge structure and the higher of its result and this SDK result.

## Dependencies and risks

- S2 is independently based on `dev`; no import from S1. No contract-file version change: the classifier uses existing validation and requirement declarations.
- Presence comparisons use the SDK parser and minimal dependency closures. To find a new `oneOf` conflict, consider a pair of matching groups; adding inputs cannot resolve a source exclusivity conflict. This avoids enumerating every input subset.
- The `./workflow-inputs` build must remain browser-safe. Typecheck both TypeScript projects; Python has no configured static type checker. Playwright E2E does not apply.
- #386 touches shared entry points. Finish and push as requested, then apply the authoritative overlap re-check against PR #391 before creating a PR.

## Trace

- Revalidated the issue against `origin/dev` `a1fcf2b`; the workflow input requirements and both browser entry points already exist there.
