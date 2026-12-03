# PLAN: Cross-input requirement rules in the input contract

**Branch**: `feat/366`
**Issue**: https://github.com/betekk/canvastekk-workflow-sdk/issues/366
**Base**: `dev` (`d981206`, SDK v1.17.0)

## Acceptance Criteria

- [x] Both SDKs lint and evaluate START `anyOf`, `oneOf` and `dependentRequired` against shared vectors.
- [x] The browser subpath reports rule groups, titles, missing inputs and exclusive-rule conflicts in the browser `vm` test.
- [x] Existing definitions without rules and node manifest validation keep their behavior. No semantic annotations.
- [ ] Record the minor release on the issue after the feature PR merges.

## Dependency & Consumer Map

| Module | Depends on | Consumers | Change risk |
|---|---|---|---|
| Packaged `workflow-input-types/1.1.0.json` and TS mirror | 1.0.0 tables | Both SDKs | Versioned additive contract |
| `workflow_inputs` / `workflow-inputs` | Shared tables; START schema and values | Lint, survey, setup UIs | Incorrect presence or one-of handling |
| Shared vectors, browser test, SDK docs | Contract API | Python/TS and browser consumers | Bundle or parity regression |

## Implementation Phases

### Phase 1: Version and evaluation

- [x] **1.1** Publish a versioned 1.1.0 contract and mirror it in TypeScript.
    — **Why:** Consumers can detect support for cross-input rules.
    — **Done when:** The current contract is byte-identical in both SDKs and 1.0.0 remains intact.
    — **Consumers affected:** SDK contract readers.
- [x] **1.2** Implement shared-semantics START rule lint, reader and validator in both SDKs.
    — **Why:** Authors and UIs can rely on one interpretation of each rule.
    — **Done when:** The same rule representation drives warnings and value evaluation without changing per-property validation.
    — **Consumers affected:** Definition lint, survey and browser consumers.

### Phase 2: Verification and handoff

- [x] **2.1** Verify rule lint and evaluation with shared vectors and the real browser bundle.
    — **Why:** Python, TypeScript and browser consumers must agree.
    — **Done when:** Both suites cover all rules and invalid definitions, including overlapping alternatives and dependency closure.
    — **Consumers affected:** SDK maintainers and UI consumers.
- [x] **2.2** Document the API and run the full SDK gate.
    — **Why:** SDK users can adopt the feature without guessing at fill semantics.
    — **Done when:** Usage is documented and lint, typecheck, builds, unit suites and the package smoke test pass.
    — **Consumers affected:** Workflow authors and release maintainers.

## Decisions

- Bump `workflow-input-types` to 1.1.0: the contract's own versioning rule calls for a minor bump for additive members. Keep 1.0.0 available. SDK package versions are stamped in the later release PR.
- Interpret rules against the provided value set: missing and null (or JS `undefined`) are empty; `false`, `0`, empty strings and empty lists count as filled. Defaults are not applied by the reader. Existing property/schema validators still check value types and bounds.
- START lint is explicit at the existing warning seam, so general node schemas can continue using JSON Schema independently. The SDK's local workflow runner uses a different `config_schema` model; the new validator consumes the START `input_schema` directly.
- For presence satisfiability, close the mandatory inputs and selected alternatives over dependency edges. An exact-one conflict established in that closure cannot be fixed by adding more inputs. Check root `required` when the property cannot be null and recognize direct schemas that cannot accept any non-null value. The lint is not a general JSON Schema solver.

## Trace

- Branch created from freshly fetched `origin/dev`; the main checkout is untouched.
- Inline plan/code review checked the root-schema scope, existing manifest/CLI callers, the survey's explicit START mode, unchanged #357 vectors and the browser import graph.
- Exhaustive comparison matched the lint against all possible filled-input sets for 2,000 generated cases.
- The GitHub CLI credential cannot read Projects, so the Project board status was left unchanged.
- LOG: Full gate required for shared schema, public package exports and the ticket exit.
- `GATE 1c85dfc tier=full lint=t typecheck=t build=t unit=t e2e=n.a`
- The feature PR carries the full rerun on the final head and the Release Verify comparison against v1.17.0. The SDK release remains pending.
