# PLAN: Deprecate the shared-secret JWT node login

**Branch**: feat/433
**Issue**: https://github.com/betekk/canvastekk-workflow-sdk/issues/433
**Base**: dev

## Acceptance Criteria

- [ ] Each entry point emits a deprecation warning on use and keeps working; its tests fail on the unmodified tree.
- [ ] No doc, docstring, README or bundled skill presents the shared-secret JWT login or its secret environment variable as a node login option (the two names are on the ticket's second acceptance line).
- [ ] The `[jwt]` extra is unchanged this release and the reason is recorded.
- [ ] Python and TypeScript suites, lint, typecheck and build pass; the pull request title carries no `!` and the change has no BREAKING CHANGE.

## Dependency & Consumer Map

Paths are relative to the repository root. Callers were read from the code
index and a `git grep` on the base (worktree at `ef8a77b`): the deprecated
factories have no caller outside `python/canvastekk_workflow_sdk/auth/` and
the two test files below.

| Node (file/module) | Depends on (must precede) | Consumers (who depends on this) | Change risk |
|---|---|---|---|
| `python/canvastekk_workflow_sdk/auth/core.py` | stdlib `warnings` (imported on the base) | `python/canvastekk_workflow_sdk/auth/__init__.py` re-exports; the FastAPI face in `auth/fastapi.py` subclasses `TekkJwtAuth`; framework-free callers | high |
| `python/canvastekk_workflow_sdk/auth/fastapi.py` | auth core | FastAPI node apps that select the JWT login; the lazy export in `auth/__init__.py` | high |
| `typescript/src/auth.ts` | Node `process.emitWarning` | package root, Express node apps | high |
| `typescript/src/index.ts` | — | package root doc comment | low |
| `python/tests/test_auth.py` | the public auth entry points | Python test gate | low |
| `typescript/tests/auth.test.ts` | `TekkNodeAuth`; `jsonwebtoken` (optional dependency) and its types (dev dependency) | TypeScript test gate; no `tsc` gate covers this file (R4) | low |
| `README.md`, `python/README.md`, `typescript/README.md`, `docs/EXTERNAL-AUTHOR-GUIDE.md`, `docs/NODE-TOKEN-CONTRACT.md`, `examples/deployment/README.md` | — | node authors, deployers | low |
| `.agents/skills/canvastekk-workflow-sdk-assistant/SKILL.md`, `.agents/skills/canvastekk-node-patterns/SKILL.md` and their copies under `python/canvastekk_workflow_sdk/data/skills/` | — | skill readers; the mirror guard (`.github/workflows/ci-python.yml:207`) fails when the copies differ | low |
| `docs/decisions.md` | — | maintainers | low |
| `python/pyproject.toml` | — | unchanged: the `[jwt]` extra stays (`python/pyproject.toml:12`) | none |

## Implementation Phases

### Phase 1: Deprecate the shared-secret JWT login

- [ ] **1.1** Pin the warning and the preserved behaviour of each deprecated entry point in the existing auth tests.
    — **Why:** Authors need a migration signal while the existing fixtures keep running; writing the assertions first shows they fail on the base.
    — **Done when:** On the unmodified source tree the edited `python/tests/test_auth.py` and `typescript/tests/auth.test.ts` fail only because the warning is absent (pytest `DID NOT WARN`, Vitest `toHaveBeenCalledExactlyOnceWith`), and pass after steps 1.2 and 1.3; no existing test, fixture or assertion is removed.
    — **Consumers affected:** Python and TypeScript test suites.
- [ ] **1.2** Emit one caller-facing warning at each Python entry point of the shared-secret login.
    — **Why:** The FastAPI factory returns a face that inherits the core constructor, so the factory warns once and a face built without the factory stays quiet, as the static-key deprecation does.
    — **Done when:** `TekkJwtAuth` and the `jwt` factory of both `NodeAuth` and `TekkNodeAuth` each raise exactly one `DeprecationWarning` that names the central factory and is attributed to the caller; the FastAPI factory path raises one warning in total; the login still returns its auth context and still raises its configured rejections; `ruff check` passes.
    — **Consumers affected:** Framework-free Python callers, FastAPI callers.
- [ ] **1.3** Emit the equivalent warning at the TypeScript factory.
    — **Why:** TypeScript authors need the same migration signal.
    — **Done when:** The `jwt` factory of `TekkNodeAuth` emits one Node `DeprecationWarning` naming the central factory and carries the `@deprecated` tag; the middleware still accepts a token signed with the configured secret and still rejects a request without a Bearer token and a token signed with another secret; ESLint and the per-file strict typecheck of `typescript/tests/auth.test.ts` (R4) pass.
    — **Consumers affected:** TypeScript middleware consumers.
- [ ] **1.4** Stop the guidance from presenting the shared-secret login as an option.
    — **Why:** New authors must find central auth, R2 moves docs with behaviour, and the mirror guard needs both skill copies in one commit.
    — **Done when:** The documentation sweep named in Technical Notes reports the login only in deprecation notices and in the skill's dependency-audit rule; `diff -r .agents/skills python/canvastekk_workflow_sdk/data/skills` prints nothing; the TypeScript package comment lists only the supported logins.
    — **Consumers affected:** Node authors, deployers, skill readers.
- [ ] **1.5** Record the decision to keep the `[jwt]` extra.
    — **Why:** Nothing else needs the extra, so a later change could drop it by accident; the reason and the removal moment belong in `docs/decisions.md`.
    — **Done when:** `docs/decisions.md` gains one dated entry above the previous newest and `git diff --numstat -- docs/decisions.md` shows no deleted line.
    — **Consumers affected:** SDK maintainers.

## Technical Notes

- Behaviour and signatures do not change. Python warns the way the static-key
  deprecation on the base does: the core constructor uses
  `skip_file_prefixes` for caller attribution, the FastAPI factory uses
  `stacklevel=2`, and the FastAPI face's constructor does not call the core
  constructor.
- Python CI installs only `-E fastapi` (`.github/workflows/ci-python.yml:72`),
  so PyJWT is absent there and the existing JWT tests stub the module lookup;
  the new framework-free check stubs it the same way.
- TypeScript CI installs with `npm ci --legacy-peer-deps`
  (`.github/workflows/ci-typescript.yml:59`), which provides the optional `jsonwebtoken`
  (`typescript/package.json:62`); its types are a dev dependency
  (`typescript/package.json:67`).
- The `keycloak` extra declares its own PyJWT pin
  (`python/pyproject.toml:13`), so no other extra or backend needs `[jwt]`;
  it stays this release because removing an extra is a packaging change that
  belongs with the login's removal.
- Documentation sweep (exit-gate leg, R2): `git grep` for the two names on
  the ticket's second acceptance line, plus a case-insensitive pass for the
  token words, over `README.md python/README.md typescript/README.md docs
  examples .agents/skills python/canvastekk_workflow_sdk/data/skills`.
  Surfaces that present the login on the base: `README.md:742`,
  `docs/EXTERNAL-AUTHOR-GUIDE.md:631` and `:640`, `typescript/README.md:54`
  and `:1354`, `examples/deployment/README.md:42`, `python/README.md:2061`,
  `SKILL.md:83`, `:106` and `:159` of the SDK assistant skill, and the login
  lists at `SKILL.md:14` of the node-patterns skill and
  `typescript/src/index.ts:7`.
- Left untouched on purpose: `python/tests/test_consumer_import_freeze.py:55`
  (the import freeze; a retirement never edits it),
  `python/TEST_PHASE2_SUMMARY.md` (a dated test report that names test
  functions) and `python/canvastekk_workflow_sdk/node_token.py` (the central
  node token is also a signed JWT; it is not this login).
- No string shorthand selects the login (`create_workflow_node_app` accepts
  only the static-key shorthand and a backend instance), and no example,
  template, release-verification fixture or workflow uses it.

## Dependencies

None. Publishing is a separate owner decision: the pull request carries the
`minor` label and no `release` label.

## Risks & Mitigation

- A duplicate warning on the FastAPI path (factory plus inherited
  constructor) is pinned by the exact-count assertion in the factory test.
- The FastAPI face's constructor re-states the core attributes; the factory
  test pins each attribute through the factory.
- An overloaded host times out full suites (runbook): run each suite once on
  the final tree with a long timeout, and rerun a single test that failed on
  a timeout before concluding anything.

## Trace
