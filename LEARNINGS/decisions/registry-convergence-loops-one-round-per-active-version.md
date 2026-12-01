# registry-convergence drains in rounds, one per active version

**Source:** canvastekk-workflow-sdk#333 · **Date:** 2026-12-02 · **Confidence:** high

`registry-convergence` loops fetch, compute, delete until the registry lists no
drain candidate, at most `DRAIN_ROUNDS` (25). Reason: the engine's
`GET /api/workflows/nodes` answers with each node's latest revision only
(`all_versions` is never set) and the by-name `DELETE` soft-deletes that one
version and promotes the next active one, so a single pass retired one version
per slug (canvastekk-point-cloud-app#521: four versions, four deploy re-runs).
25 because the combined floor node lists 8 active versions on dev today and a
round costs one list call and one delete. A run that still sees a candidate
after the bound exits non-zero and names it; a dry run makes one pass; no
candidate is still a single list call.
