# PLAN: Deprecate standalone static-key node login

**Branch**: feat/415
**Issue**: https://github.com/betekk/canvastekk-workflow-sdk/issues/415
**Base**: dev

## Acceptance Criteria

- [ ] All four Python entry points and the TypeScript factory warn once on selection and preserve standalone behavior.
- [ ] Author-facing docs and both skill copies point to central auth; `verify_node` only changes its description of the header credential.
- [ ] Release verification exercises authenticated requests without the deprecated factories or shorthand.
- [ ] Both owner decisions are recorded on 2026-12-18.
- [ ] Lint, typecheck, build, both full suites and package smoke pass; PR targets `dev` with a conventional non-breaking title and only the `minor` label.

## Dependency & Consumer Map

Paths below are relative to the repo root.

| Node | Depends on | Consumers | Change risk |
|---|---|---|---|
| `python/canvastekk_workflow_sdk/auth/core.py` | stdlib warnings | Python auth imports, FastAPI adapter, framework-free callers | high |
| `python/canvastekk_workflow_sdk/auth/fastapi.py` | auth core | NodeAuth callers, app factory, bootstrap | high |
| `python/canvastekk_workflow_sdk/workflow_node_app.py` | FastAPI auth adapter | FastAPI node apps, bootstrap, release harness | high |
| `typescript/src/auth.ts` | Node warnings | package root, Express app consumers and release handler | high |
| `python/tests/test_auth.py`, `python/tests/test_app.py`, `typescript/tests/auth.test.ts`, `typescript/tests/app.test.ts` | public auth entry points | SDK test gates | low |
| `release-verify/runner.py`, `release-verify/contract_fixtures.py`, `release-verify/fixtures/http-contract-cases.json`, `release-verify/nodes/python_handler.py`, `release-verify/nodes/ts_handler.mjs`, `python/tests/test_release_verify.py` | central auth in both packaged versions | PR and release compatibility gates | high |
| `python/canvastekk_workflow_sdk/auth/__init__.py`, `python/canvastekk_workflow_sdk/workflow_node_conformance.py`, `typescript/README.md`, `docs/NODE-TOKEN-CONTRACT.md`, `release-verify/README.md`, `.agents/skills/`, `python/canvastekk_workflow_sdk/data/skills/` | public central builders and existing transport semantics | node authors, SDK and installed skill readers | low |
| `docs/decisions.md` | owner decisions, ADR 0001 | maintainers and consumer rename checks | low |

## Implementation Phases

### Phase 1: Deprecate the standalone credential

- [ ] **1.1** Pin warning counts and compatibility on each deprecated entry point in the existing auth tests.
    — **Why:** Authors need a migration signal while existing fixtures continue to run.
    — **Done when:** The scoped warning assertions fail on the base and pass after implementation with no fixture coverage removed.
    — **Consumers affected:** Python and TypeScript test suites.
- [ ] **1.2** Emit one caller-facing warning at Python's standalone auth entry points.
    — **Why:** FastAPI inherits the core backend and the app shorthand also constructs it; internal construction must stay quiet.
    — **Done when:** Core and FastAPI warning tests assert caller attribution and no duplicate or request-time warnings.
    — **Consumers affected:** Framework-free Python and FastAPI callers.
- [ ] **1.3** Emit the equivalent warning at the TypeScript factory.
    — **Why:** TypeScript authors need the same migration guidance.
    — **Done when:** The factory emits one Node deprecation warning and still accepts the configured credential.
    — **Consumers affected:** TypeScript middleware consumers.
- [ ] **1.4** Route the guarded package probes through central auth.
    — **Why:** Both candidate and baseline legs should keep exercising SDK auth using the supported verifier.
    — **Done when:** The installed-artifact run preserves the guarded success and rejection pins and neither handler selects a deprecated backend.
    — **Consumers affected:** Release verification CI and publishing gates.
- [ ] **1.5** Update author guidance and the conformance probe docstring.
    — **Why:** New authors should find central auth and understand that the conformance probe forwards a header value.
    — **Done when:** The repo-wide documentation sweep has no standalone static-key recommendation, the skill mirror matches, and `verify_node` has a docstring-only diff.
    — **Consumers affected:** SDK authors and users of the conformance probe.
- [ ] **1.6** Record the two owner decisions.
    — **Why:** Maintainers need the rationale for the URL policy and the scope of rename tripwires.
    — **Done when:** Both dated entries precede the older decisions.
    — **Consumers affected:** SDK maintainers.

## Technical Notes

Keep backend behavior and signatures. Auth warnings use the same runtime
mechanisms as the central fallback deprecation on the base. Keep release
verification pinned to real loopback HTTP and the installed artifacts.

## Dependencies

The base already includes the central fallback deprecation. Publishing is
tracked separately.

## Risks & Mitigation

Protect the FastAPI inheritance and shorthand paths with warning-count tests.
Preserve all guarded release fixture expectations against the published
baseline as well as the candidate.

## Trace
