# PLAN: Detect breaking changes to existing manifest fields

**Branch**: feat/338
**Issue**: https://github.com/betekk/canvastekk-workflow-sdk/issues/338
**Base**: dev

## Acceptance Criteria

- [ ] Shared fixtures classify existing-field type changes, tightened bounds, removed enum values and incompatible output changes by their impact on callers; nested cases report the field path.
- [ ] A genuinely additive input passes. Changes only to the SDK provenance stamp do not require a node version bump. Python and TypeScript agree on the tested cases.

## Dependency & Consumer Map

| Node | Depends on | Consumers | Change risk |
| --- | --- | --- | --- |
| `diff_workflow_node_manifests` | Exported input/output JSON Schema | Python `ctk diff` and deployment checks | A missed change can approve an incompatible image; false positives block compatible updates. |
| `diffWorkflowNodeManifests` | The same manifest contract, current Node runtime | TypeScript SDK consumers | The same schema pair must give the same verdict and path on both runtimes. |
| Shared diff cases | Both APIs | Python and TypeScript CI | Tests must cover compatibility in both directions and preserve existing semver rules. |

## Implementation Phases

### Phase 1: Classify changes to the existing fields

- [ ] **1.1** Add shared breaking and additive fixtures.
    — **Why:** Both runtimes currently miss existing-field changes.
    — **Done when:** The same cases drive tests in both runtimes, including the pre-fix false pass when a string becomes an integer.
    — **Consumers affected:** Python and TypeScript SDK CI.
- [ ] **1.2** Compare schema constraints and recursively report changed paths.
    — **Why:** Inputs must keep accepting old requests; returned values must stay within what old consumers expect.
    — **Done when:** Both classifiers agree on directional type, bound and enum changes, required outputs and nested fields, and allow a new optional input with the normal version bump.
    — **Consumers affected:** `ctk diff`, deploy checks and TypeScript SDK consumers.
- [ ] **1.3** Exclude the generated SDK version stamp from node version checks.
    — **Why:** An SDK upgrade can leave the authored node contract identical.
    — **Done when:** A stamp-only same-version pair is clean and same-version authored changes still report errors.
    — **Consumers affected:** Node authors updating an SDK pin.

## Trace
