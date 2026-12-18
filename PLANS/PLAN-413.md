# PLAN: Deprecate the node static-key fallback

**Branch**: feat/413
**Issue**: https://github.com/betekk/canvastekk-workflow-sdk/issues/413
**Base**: dev

## Acceptance Criteria

- [x] Both SDKs reject a matching static key in central mode; the regression tests fail against the base implementation.
- [x] Both SDKs keep the legacy argument as an ignored, deprecated option. Only a non-null value emits a `DeprecationWarning`.
- [x] Node-token verification and explicitly selected authentication profiles retain their existing behavior.
- [x] Deployment examples and author docs no longer present the retired variable as a node credential. The docs show how an offline probe uses a loopback verifier.
- [x] Release and downstream upgrades are separate; the PR is prepared for `dev` and `minor` only, with the probe migration in its title for the generated notes.

## Dependency & Consumer Map

| Node (file/module) | Depends on | Consumers | Change risk |
| --- | --- | --- | --- |
| `python/canvastekk_workflow_sdk/auth/core.py` | Engine verify HTTP protocol | `TekkNodeAuth`, FastAPI adapter | High |
| `python/canvastekk_workflow_sdk/auth/fastapi.py`, `python/canvastekk_workflow_sdk/bootstrap.py` | Auth core | Direct dependency users, node apps and mounted services | High |
| `typescript/src/auth.ts`, `typescript/src/bootstrap.ts` | Engine verify HTTP protocol | Express apps, IFC service | High |
| `python/canvastekk_workflow_sdk/node_token.py` | Existing token contract | Engine, offline verifier tests | Low: explanatory text only |
| Both SDKs' auth/bootstrap tests and Python health app-version test | Public auth factories and verification seam | CI | Medium |
| Deployment examples, READMEs, node auth docs and bundled skill mirrors | SDK auth profiles and verify protocol | Node authors and deployment owners | Medium |

## Implementation Phases

### Phase 1: Retire the fallback in both SDKs

- [x] **1.1** Assert rejection of a matching legacy key in each runtime.
  — **Why:** Prove the tests exercise the retired acceptance path.
  — **Done when:** The targeted assertions fail against base auth code, then pass against the final implementation.
  — **Consumers affected:** Python and TypeScript node auth CI.
  — **Done:** Three focused cases per runtime failed on base and passed on the implementation; files: Python and TypeScript auth and bootstrap tests; fixes: none.
- [x] **1.2** Make the legacy option a warning-only no-op and remove the static match in both runtimes.
  — **Why:** Existing callers can still construct their apps, but environment configuration cannot re-enable the central fallback.
  — **Done when:** The default and explicit null are silent, a non-null option warns, and central token and explicit API-key profile tests pass.
  — **Consumers affected:** Direct auth factories, FastAPI and Express bootstrap, and mounted node apps.
  — **Done:** Warning tests cover default, null, and non-null options; files: Python auth core and adapter, TypeScript auth; fixes: none.
- [x] **1.3** Migrate the SDK's own bootstrap and health tests to the central verification seam.
  — **Why:** Preserve route and app-version coverage using the profile those tests exercise.
  — **Done when:** The bootstrap rejection test fails against base auth code; positive route and app-version tests pass with a verifier verdict.
  — **Consumers affected:** SDK CI and callers who depend on bootstrap routing.
  — **Done:** Bootstrap and health assertions use token verdicts; files: both bootstrap suites and Python health-version tests; fixes: typed the TypeScript fixture for its standalone typecheck.
- [x] **1.4** Replace deployment and author guidance for the retired credential with token and offline verifier guidance.
  — **Why:** Example users need a supported replacement for in-image checks.
  — **Done when:** The credential sweep finds no active documentation offering the retired variable as a node credential, mirrors match, and the loopback route is verified in both runtimes.
  — **Consumers affected:** Node authors, deployment smoke tests, and release-note readers.
  — **Done:** Both auth stacks served anonymous/invalid 401 and token-authenticated 200 in a `--network none` container using the documented verifier; files: READMEs, token and service guides, deployment example, bundled skills and mirrors; fixes: none.

## Technical Notes

The standalone, explicitly selected API-key profile keeps its existing defaults.
The loopback verifier implements the existing engine endpoint on the test
container's loopback interface. Only the probe verifier holds its signing key.

## Dependencies

Published SDK versions are stamped from tags. The pinned consumer repositories
must migrate the static-key probes and tests before upgrading. Tagging needs a
separate release-labelled PR.

## Risks & Mitigation

- SDK upgrades can block downstream deploy checks that use the fallback as an
  offline login. Document the verified replacement and list the callers in the PR.
- A warning that fires on clean startup would affect callers that already use
  central-only auth. Assert omitted and explicit null options stay silent.

## Trace

LOG Full gate: changes touch authentication and deployment configuration.
LOG TypeScript's output-size case timed out under host load, passed alone,
and the unchanged full suite passed after the load dropped, per the runbook.
GATE ee0d1b7 tier=full lint=t typecheck=t build=t unit=t e2e=n.a

Python: Ruff, Poetry build, and pytest with coverage (2,717 passed).
TypeScript: ESLint, source and test typechecks, package build and install
smoke, and Vitest with coverage (1,700 passed). No standalone Python type
checker or commitlint is configured. The verification memo is the only
change after the tested commit.
