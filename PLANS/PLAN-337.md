# PLAN: Send a valid execution request in the dry-run verifier

**Branch**: feat/337
**Issue**: https://github.com/betekk/canvastekk-workflow-sdk/issues/337
**Base**: dev

## Acceptance Criteria

- [ ] Supply valid IDs and exercise declared inputs. Accept the correct success vocabulary for the requested protocol; verify `dry_run` and zero usage. A 2xx failed or malformed envelope cannot pass.
- [ ] Tests run against Python and TypeScript nodes. No positive execution is sent when dry-run is not requested or supported.

## Dependency & Consumer Map

| Node | Depends on | Consumers | Change risk |
| --- | --- | --- | --- |
| `verify_node` | Effective contract, `NodeExecutionResponse`, protocol vocabulary | `ctk verify`, registry registration with `verify=True` | Registration uses the passive path; only authors who opt into dry-run send a valid execution payload. |
| `ctk verify` | `verify_node` | Node authors and deployment checks | Default protocol stays 1 for existing callers. Authors can request protocol 2 explicitly. |
| Python and TS endpoint tests | Existing node adapters | SDK CI | Run the verifier against a real FastAPI app and an Express node; check both response vocabularies. |

## Implementation Phases

### Phase 1: Verify the execution contract

- [ ] **1.1** Add valid dry-run IDs and validate the execution envelope.
    — **Why:** Transport success alone cannot prove that validation ran successfully.
    — **Done when:** Only the requested success word, a dry-run response and zero usage pass; skipped probes send no valid request.
    — **Consumers affected:** `verify_node`, including callers that invoke it through the CLI.
- [ ] **1.2** Expose explicit protocol selection for the verifier.
    — **Why:** Existing protocol-1 nodes and newer protocol-2 nodes must be checked against their own vocabulary.
    — **Done when:** `ctk verify --dry-run --protocol 2` requests protocol 2 and the default keeps the existing no-header behavior.
    — **Consumers affected:** Node authors and scripts invoking the CLI.
- [ ] **1.3** Verify both served adapters and malformed success responses.
    — **Why:** Mocked HTTP status cannot establish wire compatibility.
    — **Done when:** FastAPI and Express accept the seeded input and pass both protocols; failed or incomplete 2xx responses and skips are covered by tests.
    — **Consumers affected:** Python and TypeScript node developers.

## Trace
