# PLAN: Return success when retirement clears the 25th round

**Branch**: feat/336
**Issue**: https://github.com/betekk/canvastekk-workflow-sdk/issues/336
**Base**: dev

## Acceptance Criteria

- [ ] Preserve the 25-round cap; use the final snapshot to distinguish success from remaining candidates.
- [ ] Regression tests cover exactly 25, more than 25, a stuck retirement, and no candidates. Dry-run stays non-mutating.

## Dependency & Consumer Map

| Node | Depends on | Consumers | Change risk |
| --- | --- | --- | --- |
| `converge` in `python/canvastekk_workflow_sdk/workflow_node_registry_convergence.py` | `fetch_actives`, `compute_drain`, `drain` | `main`, invoked by the `registry-convergence` CLI | Returning an earlier snapshot could misreport staged registrations. |
| `TestConverge` in `python/tests/test_convergence.py` | Existing in-memory registry and the public return contract | Python CI | Boundary tests must check both the final snapshot and the cap. |

## Implementation Phases

### Phase 1: Correct the last-round verdict

- [ ] **1.1** Cover registry state at 24, 25 and 26 revisions.
    — **Why:** The last allowed deletion can clear the final candidate.
    — **Done when:** Tests distinguish success at 24/25 from bounded failure at 26 and retain the stuck, no-op and dry-run regressions.
    — **Consumers affected:** Deployment authors using the convergence CLI.
- [ ] **1.2** Return the final snapshot when no candidates remain.
    — **Why:** `main` needs that snapshot to validate staged registrations.
    — **Done when:** The 25th delete succeeds without a 26th delete, while a remaining candidate still fails and names the slug.
    — **Consumers affected:** `main` and its staged registry check.

## Trace
