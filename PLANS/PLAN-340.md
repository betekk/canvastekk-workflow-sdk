# PLAN: Enforce engine-supplied output limits in TypeScript

**Branch**: feat/340
**Issue**: https://github.com/betekk/canvastekk-workflow-sdk/issues/340
**Base**: dev

## Acceptance Criteria

- [ ] Shared fixtures cover missing limit, below/at/above the limit and non-ASCII outputs. The agreed wire-size calculation and result/error vocabulary match across the two runtimes for those fixtures.
- [ ] An absent limit preserves current behavior; dry-runs perform no output work. The release notes distinguish this feature from the immutable `1.13.0` package.

## Dependency & Consumer Map

| Node | Depends on | Consumers | Change risk |
| --- | --- | --- | --- |
| `WorkflowNodeBase.run` | Already-parsed `limits`, output validation | Direct users, Express execution and uploads | A new result restriction must apply only for an explicitly supplied limit and after validation. |
| TypeScript size check | The engine's `json.dumps` convention and TypeScript wire JSON | `WorkflowNodeBase.run` | Default JSON whitespace and escaped non-ASCII change the size compared with `JSON.stringify` bytes. |
| Shared vectors and release notes | Python and TypeScript SDKs | CI and authors upgrading after `1.13.0` | Both legs must agree at the edge; the engineered limit remains authoritative after file handling. |

## Implementation Phases

### Phase 1: Enforce the supplied limit before handing off results

- [ ] **1.1** Add shared size and result fixtures.
    — **Why:** Matching boundary decisions matters for previously valid workflow outputs.
    — **Done when:** Both runtimes have identical verdicts below, at and above the bound; the pre-fix TypeScript test exposes a false pass.
    — **Consumers affected:** Node authors using either SDK.
- [ ] **1.2** Check validated TypeScript outputs and report the same failure vocabulary.
    — **Why:** The engine can reject oversized data after transport; a truthful early failure identifies the largest fields.
    — **Done when:** Only a stated limit triggers measurement; the Express route returns `FAILED / OUTPUT_TOO_LARGE` on protocol 2 and never runs dry-run handlers.
    — **Consumers affected:** `WorkflowNodeBase` users and the engine's node requests.
- [ ] **1.3** Record the upgrade behavior.
    — **Why:** Authors pinning a tagged package need to know when the new behavior starts.
    — **Done when:** The TypeScript README distinguishes `1.13.0` from the future release and describes the error and remedy.
    — **Consumers affected:** Consumers choosing their TypeScript SDK pin.

## Trace
