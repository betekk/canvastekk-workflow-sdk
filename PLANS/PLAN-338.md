# PLAN: Detect breaking changes to existing manifest fields

**Branch**: feat/338
**Issue**: https://github.com/betekk/canvastekk-workflow-sdk/issues/338
**Base**: dev

## Acceptance Criteria

- [x] Shared fixtures classify existing-field type changes, tightened bounds, removed enum values and incompatible output changes by their impact on callers; nested cases report the field path.
- [x] A genuinely additive input passes. Changes only to the SDK provenance stamp do not require a node version bump. Python and TypeScript agree on the tested cases.

## Dependency & Consumer Map

| Node | Depends on | Consumers | Change risk |
| --- | --- | --- | --- |
| `diff_workflow_node_manifests` | Exported input/output JSON Schema | Python `ctk diff` and deployment checks | A missed change can approve an incompatible image; false positives block compatible updates. |
| `diffWorkflowNodeManifests` | The same manifest contract, current Node runtime | TypeScript SDK consumers | The same schema pair must give the same verdict and path on both runtimes. |
| Shared diff cases | Both APIs | Python and TypeScript CI | Tests must cover compatibility in both directions and preserve existing semver rules. |

## Implementation Phases

### Phase 1: Classify changes to the existing fields

- [x] **1.1** Add shared breaking and additive fixtures.
    — **Why:** Both runtimes currently miss existing-field changes.
    — **Done when:** The same cases drive tests in both runtimes, including the pre-fix false pass when a string becomes an integer.
    — **Consumers affected:** Python and TypeScript SDK CI.
    — **Done:** Both old classifiers failed the string-to-integer vector; both now use 16 common cases; files: `schemas/node-manifest/vectors/compatibility.json`, Python and TypeScript diff tests; fixes: none.
- [x] **1.2** Compare schema constraints and recursively report changed paths.
    — **Why:** Inputs must keep accepting old requests; returned values must stay within what old consumers expect.
    — **Done when:** Both classifiers agree on directional type, bound and enum changes, required outputs and nested fields, and allow a new optional input with the normal version bump.
    — **Consumers affected:** `ctk diff`, deploy checks and TypeScript SDK consumers.
    — **Done:** Both implementations agree on breaking and additive cases and exact paths; the real `ctk diff` exits 1 on the original repro; files: both manifest diff modules; fixes: shared cases for additional properties.
- [x] **1.3** Exclude the generated SDK version stamp from node version checks.
    — **Why:** An SDK upgrade can leave the authored node contract identical.
    — **Done when:** A stamp-only same-version pair is clean and same-version authored changes still report errors.
    — **Consumers affected:** Node authors updating an SDK pin.
    — **Done:** `sdk_version`-only changes produce no node version error; authored changes still do; files: both manifest diff modules and shared vectors; fixes: none.

## Trace

GATE pre-commit-tree tier=full lint=t typecheck=t build=t unit=t e2e=n.a

- Exit gate: scoped Ruff, ESLint, TypeScript source/test typecheck, Python byte-compilation, wheel/sdist and TypeScript build passed. Python: 1,483 passed and two optional-dependency skips; TypeScript: 649 passed. Compared the full results across all 16 shared vectors using the built TypeScript package and exercised the Python CLI. No frontend E2E scope.
