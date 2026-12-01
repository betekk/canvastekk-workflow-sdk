# PLAN: Send a valid execution request in the dry-run verifier

**Branch**: feat/337
**Issue**: https://github.com/betekk/canvastekk-workflow-sdk/issues/337
**Base**: dev

## Acceptance Criteria

- [x] Supply valid IDs and exercise declared inputs. Accept the correct success vocabulary for the requested protocol; verify `dry_run` and zero usage. A 2xx failed or malformed envelope cannot pass.
- [x] Tests run against Python and TypeScript nodes. No positive execution is sent when dry-run is not requested or supported.

## Dependency & Consumer Map

| Node | Depends on | Consumers | Change risk |
| --- | --- | --- | --- |
| `verify_node` | Effective contract, `NodeExecutionResponse`, protocol vocabulary | `ctk verify`, registry registration with `verify=True` | Registration uses the passive path; only authors who opt into dry-run send a valid execution payload. |
| `ctk verify` | `verify_node` | Node authors and deployment checks | Default protocol stays 1 for existing callers. Authors can request protocol 2 explicitly. |
| Python and TS endpoint tests | Existing node adapters | SDK CI | Run the verifier against a real FastAPI app and an Express node; check both response vocabularies. |

## Implementation Phases

### Phase 1: Verify the execution contract

- [x] **1.1** Add valid dry-run IDs and validate the execution envelope.
    — **Why:** Transport success alone cannot prove that validation ran successfully.
    — **Done when:** Only the requested success word, a dry-run response and zero usage pass; skipped probes send no valid request.
    — **Consumers affected:** `verify_node`, including callers that invoke it through the CLI.
    — **Done:** The positive probe sends scoped IDs and validates the typed reply, status, dry-run ID/marker, usage and error fields; files: `workflow_node_conformance.py`; fixes: none.
- [x] **1.2** Expose explicit protocol selection for the verifier.
    — **Why:** Existing protocol-1 nodes and newer protocol-2 nodes must be checked against their own vocabulary.
    — **Done when:** `ctk verify --dry-run --protocol 2` requests protocol 2 and the default keeps the existing no-header behavior.
    — **Consumers affected:** Node authors and scripts invoking the CLI.
    — **Done:** `--protocol` is optional and changes only the positive probe; files: `__main__.py`; fixes: included CLI help.
- [x] **1.3** Verify both served adapters and malformed success responses.
    — **Why:** Mocked HTTP status cannot establish wire compatibility.
    — **Done when:** FastAPI and Express accept the seeded input and pass both protocols; failed or incomplete 2xx responses and skips are covered by tests.
    — **Consumers affected:** Python and TypeScript node developers.
    — **Done:** FastAPI regression and Express adapter tests pass; the same CLI proved both protocol outcomes over a real loopback Express listener; files: `python/tests/test_conformance.py`, `typescript/tests/app.test.ts`; fixes: none.

## Trace

GATE pre-commit-tree tier=full lint=t typecheck=t build=t unit=t e2e=n.a

- Exit gate: scoped Ruff, ESLint, TypeScript source/test typecheck, Python byte-compilation, wheel/sdist and TypeScript build passed. Python: 1,473 passed, two optional-package skips; TypeScript: 634 passed. CLI/conformance recheck after the help edit: 62 passed. No frontend E2E scope.
