# A read-only real-manifest corpus from sibling repos' origin/dev (CWE's seed file is empty)

**Source:** #357 re-validation · **Date:** 2026-12-03 · **Confidence:** high

`canvastekk-workflow-engine` `fastapi_app/registry/seed_workflow_nodes.yaml` is `endpoints: []` since DA-2719, so "every manifest in CWE's seed" is zero. For a classifier-parity proof, recover manifests without touching any working tree: `git -C <repo> grep -l "WorkflowNodeManifest(" origin/dev -- '*.py'`, `git show` each file, and evaluate `input_schema=` with `ast.literal_eval` plus a small evaluator for module-level constants, zero-argument helpers and dict unions. Compare the real base SDK and the PR SDK (each via `PYTHONPATH=<tree> python -P`) on the corpus.
