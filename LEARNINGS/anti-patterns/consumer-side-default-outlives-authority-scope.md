# A Consumer-Side Default Re-Enforces What the Authority Scoped Out

**Category**: anti-pattern
**Confidence**: 0.85
**Scope**: project
**Date**: 2026-11-29
**Source**: SDK#308 plan review (Mode R gap), against the CWE#1629 scope decision of the same day

## Anti-pattern

SDK#308 planned a 1,000,000-byte fallback for a missing `limits` key, so a node
would fail an oversized output even when the engine stated no limit. The same
day CWE#1629 scoped the engine's limit to workflow runs: the direct proxy
endpoint, the finding-statements service and the dry-run probes must not start
failing on outputs over 1 MB.

The fallback would have lived in `WorkflowNodeBase.run()`
(`python/canvastekk_workflow_sdk/workflow_node_base.py`), which every caller of
a Python node shares: the `/execute` host (`workflow_node_app.py:416`) and the
testing harness (`testing.py:60`), besides direct callers. None of those sends
`limits`. The default would have applied the unscoped rule to exactly the
callers the sender had excluded.

## Rule

When a sender decides who receives a policy, check every consumer-side default
for the same policy. A default applies to all of a shared consumer's callers,
not to the ones the sender had in mind. In a shared path prefer "no stated
value, no enforcement", and let the sender state the value.
