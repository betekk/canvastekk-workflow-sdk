# PLAN: Credentialed SDK calls refuse redirects; registry convergence uses the canonical collection URL

**Branch**: feat/424
**Issue**: https://github.com/betekk/canvastekk-workflow-sdk/issues/424
**Base**: dev

## Acceptance Criteria

From ticket #424:

- [ ] AC1a: A test fails on `dev` first because the convergence list URL is unslashed, and passes once it is `/api/workflows/nodes/` (one request, no redirect).
- [ ] AC1b: A test fails on `dev` first because a 3xx answer is followed, and passes once it raises an error naming the Location — for the convergence list call, and by the same rule for `_delete`, `ctk register`, the two httpx registry helpers, the node-token verify and the TypeScript registry, CLI and verify calls.
- [ ] AC2: The retired reseed route literal (the ticket's AC2 string) is left nowhere in code or README: `git grep` over the tracked tree returns nothing.
- [ ] AC3: A release is published and its version noted on the ticket — **post-merge follow-up** (see Dependencies); not claimable before merge.

## Dependency & Consumer Map

| Node (file/module) | Depends on (must precede) | Consumers (who depends on this) | Change risk |
|---------------------|---------------------------|---------------------------------|-------------|
| `python/canvastekk_workflow_sdk/_redirects.py` (new) | — | `workflow_node_registry_convergence.py`, `__main__.py::_run_register`, `auth/core.py::_remote_verify`, `workflow_node_registry.py` (message + error) | med — security path; replaces urllib's default opener for credentialed calls only |
| `python/tests/conftest.py` (new) | — | `test_redirects.py`, `test_convergence.py`, `test_cli_register.py`, `test_registry*.py`, `test_auth.py` | low — test infrastructure |
| `python/.../workflow_node_registry_convergence.py` | `_redirects.py` | node repos' deploy steps (`ctk registry-convergence`); `test_convergence.py` | high — deploy-time; the reported leak |
| `python/.../__main__.py::_run_register` | `_redirects.py` | `ctk register` in node deploy pipelines (runbooks "Deploy: the register step fails on one 502"); `test_cli_register.py` | med — exit codes unchanged; a refused redirect maps to the existing exit 5 |
| `python/.../workflow_node_registry.py` (httpx register + published fetch) | `_redirects.py` | public `register_workflow_node` (node CI), `fetch_published_workflow_node_manifest` ← `__main__._apply_registry_diff`; `test_registry.py`, `test_registry_diff.py`, `test_main.py`; parity mirror module (`test_parity.py`) | med — no new public name, so `MIRROR_PAIRS` is untouched |
| `python/.../auth/core.py::_remote_verify` | `_redirects.py` | `TekkCentralAuth` / `NodeAuth.central` (every node request under central auth); `test_auth.py` | med-high — auth path; only the transport call changes |
| `typescript/src/url-policy.ts` (new `RedirectRefused`, `fetchRefusingRedirects`) | — | `workflow-node-registry.ts`, `cli.ts`, `auth.ts`; imported by `workflow-node-app.ts` / `workflow-node-base.ts` (not a parity mirror module) | low |
| `typescript/src/workflow-node-registry.ts`, `cli.ts`, `auth.ts` | `url-policy.ts` | public `registerWorkflowNode`, `fetchPublishedWorkflowNodeManifest`; the npm `ctk` bin; `TekkNodeAuth.central()`; `registry.test.ts`, `cli.test.ts`, `auth.test.ts`; parity mirror modules (no new export) | med |
| `README.md`, `python/README.md`, `python/.../workflow/workflow_definition.py` (docstring), `docs/decisions.md` | — | every reader of the SDK docs; bundled skills are untouched (they describe presigned file downloads, which carry no credential) | low |

Cross-module consumers: **yes** — node repos run `ctk register` and `ctk registry-convergence` in their deploy workflows, so a refused redirect changes what a deploy log shows when an engine URL is not canonical.

Classified, deliberately unchanged (evidence in Technical Notes): `__main__._manifest_from_source` and the Keycloak JWKS fetch (urllib, no credential); `release-verify/contract_fixtures.py::http_exchange` (loopback-only release harness); `workflow-node-base.ts` file download (already `redirect: "manual"` with per-hop validation); the node `/execute` call and the progress ping (no credential); the two register-style URL-normalisation literals.

## Implementation Phases

### Phase 1: Python redirect policy + registry convergence (the reported leak)

- [ ] **1.1** Add `python/tests/conftest.py` with a `redirect_servers` fixture: two loopback `HTTPServer`s — `origin`, whose status, `Location` and body a test sets, and `target`, on another port, which records the method, `Authorization` header and body of every request it receives
    — **Why:** every red-first test needs a real 3xx across a real origin change, observed from the receiving side; a stub of the transport cannot show that a credential was forwarded
    — **Done when:** `poetry run pytest tests/test_convergence.py` collects unchanged with the fixture importable; ruff green on the file
    — **Consumers affected:** the tests of 1.2, 1.3 and Phase 2

- [ ] **1.2** Write the convergence tests first in `python/tests/test_convergence.py`: (a) `fetch_actives` against an origin that answers as the engine does — the unslashed nodes path gets a 307 to the slashed path, the slashed path returns one page — asserting exactly one request, to the slashed path with the `status`/`size`/`page` query; (b) an origin that answers 307 to `target`: `fetch_actives` raises `RedirectRefused` whose message names the Location, and `target` recorded no request
    — **Why:** these are AC1's two red-first tests; they must exist before the fix so the failure on the unmodified tree is recorded
    — **Done when:** on the unmodified tree both fail for the stated reasons — (a) two requests, the first to the unslashed path; (b) no exception and `target` holds the `Authorization` header
    — **Consumers affected:** `workflow_node_registry_convergence.py` consumers (node repos' deploy steps)

- [ ] **1.3** Add `python/tests/test_redirects.py` for the policy module: for each of 301, 302, 303, 307, 308 a GET with an `Authorization` header through `urlopen_refusing_redirects` raises `RedirectRefused` (an `urllib.error.HTTPError`) with `.code`, `.location` and a message naming the Location, and `target` records nothing; a 200 passes through; a 404 still raises `HTTPError`
    — **Why:** pins the policy per status, including the three codes urllib would otherwise follow for a POST
    — **Done when:** on the unmodified tree the module import fails because `_redirects` does not exist; after 1.4 every case passes
    — **Consumers affected:** none directly (test)

- [ ] **1.4** Add `python/canvastekk_workflow_sdk/_redirects.py`: `RedirectRefused`, `redirect_refused_message` and `urlopen_refusing_redirects` — an opener whose `HTTPRedirectHandler` raises for 301/302/303/307/308 instead of building the redirected request
    — **Why:** the one seam for the rule; stdlib-only, and imported only by the credentialed-call paths, so `urllib.request` stays off the package import path (`workflow_node_registry.py` and `_url.py` load at node start)
    — **Done when:** tests of 1.3 pass
    — **Consumers affected:** 1.5, Phase 2

- [ ] **1.5** In `workflow_node_registry_convergence.py` slash the list URL and send `_get_json` and `_delete` through `urlopen_refusing_redirects`; re-point the nine existing `urlopen` patch lines in `test_convergence.py` to the module's new seam name
    — **Why:** the leak itself — the engine answers the unslashed collection with a 307 to an `http://` address and urllib follows it carrying the header
    — **Done when:** tests of 1.2 pass; the whole `test_convergence.py` is green; `git grep --cached` on the staged tree finds the unslashed nodes-collection request URL nowhere outside the two register-style normalisation literals (intent: every request the SDK sends is canonical)
    — **Consumers affected:** node repos' deploy steps that run `ctk registry-convergence`

### Phase 2: Python — the other credentialed callers (three commits)

- [ ] **2.1** `ctk register`: write the test first in `python/tests/test_cli_register.py` — `--manifest <file>` against an origin that answers the POST with 301 to a `target`: exit code 5, the message names the Location, one request attempt, and `target` recorded no `Authorization` header; re-point the six existing `urllib` patch lines to the new seam
    — **Why:** urllib follows a 301 on a POST and forwards the header (measured, Technical Notes), so the register path has the same exposure as the list call
    — **Done when:** on the unmodified tree the test fails because `target` holds the `Authorization` header and the exit code is not 5 with a refused message
    — **Consumers affected:** `test_cli_register.py`

- [ ] **2.2** Route `_run_register`'s `_request` through `urlopen_refusing_redirects`
    — **Why:** closes the register path; `RedirectRefused` is an `HTTPError`, so the existing status mapping reports it as exit 5 without a retry
    — **Done when:** tests of 2.1 pass; the whole `test_cli_register.py` is green
    — **Consumers affected:** `ctk register` in node deploy pipelines

- [ ] **2.3** httpx registry helpers: write the tests first (`python/tests/test_registry.py`, `python/tests/test_registry_diff.py`) against a real origin answering 307 to a `target`: `register_workflow_node` raises `WorkflowNodeRegistrationError` with `status_code` 307 and a message naming the Location; `fetch_published_workflow_node_manifest` raises `RedirectRefused`; `ctk probe --engine-url` turns it into the registry-diff skip note; `target` records nothing
    — **Why:** httpx never follows unless asked, but a 3xx today dies as a bare JSON decode error outside every `httpx.HTTPError` handler — refused, yet not clear
    — **Done when:** on the unmodified tree the three tests fail with a JSON decode error where a named error is asserted
    — **Consumers affected:** `test_registry.py`, `test_registry_diff.py`

- [ ] **2.4** State `follow_redirects=False` at both httpx calls, raise on a 3xx answer, and let `_apply_registry_diff` catch `RedirectRefused`
    — **Why:** makes the library default an explicit, tested policy and gives the refusal the same named error as the urllib seam
    — **Done when:** tests of 2.3 pass; `test_parity.py` green (no new public name)
    — **Consumers affected:** public `register_workflow_node`, `fetch_published_workflow_node_manifest`

- [ ] **2.5** Node-token verify: write the test first in `python/tests/test_auth.py` — the verify origin answers 302 to a `target`: `authenticate` fails closed (503) and `target` records no request
    — **Why:** urllib follows a 302 on a POST as a bodiless GET, so the verdict would be read from wherever the redirect landed
    — **Done when:** on the unmodified tree `target` records one GET; after 2.6 it records none
    — **Consumers affected:** `test_auth.py`

- [ ] **2.6** Route `_remote_verify` through `urlopen_refusing_redirects`
    — **Why:** one rule for every call that carries a credential; the existing `URLError` handler already turns it into the fail-closed 503
    — **Done when:** tests of 2.5 pass; the whole `test_auth.py` is green
    — **Consumers affected:** `TekkCentralAuth` / `NodeAuth.central`

### Phase 3: TypeScript — the same rule for `fetch`

- [ ] **3.1** Write the test first in `typescript/tests/url-policy.test.ts` against a real `node:http` origin answering 307 to a `target`: `fetchRefusingRedirects` rejects with `RedirectRefused` whose message names the Location, and `target` records nothing
    — **Why:** Node's `fetch` follows redirects by default; the helper does not exist on `dev`
    — **Done when:** on the unmodified tree the import fails; after 3.2 the test passes
    — **Consumers affected:** `url-policy.ts` consumers

- [ ] **3.2** Add to `typescript/src/url-policy.ts`: `RedirectRefused`, `redirectRefusedMessage` and `fetchRefusingRedirects` (`redirect: "manual"`, then refuse a 3xx or opaque-redirect answer)
    — **Why:** one seam, mirroring `_redirects.py`; `manual` keeps the Location readable, which `redirect: "error"` discards (measured)
    — **Done when:** tests of 3.1 pass
    — **Consumers affected:** 3.4

- [ ] **3.3** Write the call-site tests first, each against real servers: in `registry.test.ts` `registerWorkflowNode` rejects with `WorkflowNodeRegistrationError` (`statusCode` 307) naming the Location and `target` sees no `Authorization`; `fetchPublishedWorkflowNodeManifest` rejects with `RedirectRefused`; in `cli.test.ts` `cliMain(["register", …])` exits 5 naming the Location; in `auth.test.ts` the verify origin answers 307 and the middleware answers 503 while `target` never receives the token body
    — **Why:** `fetch` re-sends a POST body across a 307 (measured), so the TypeScript verify path really does re-send the node token today
    — **Done when:** on the unmodified tree each fails for the stated reason (the target receives the request; no refusal is raised); after 3.4 all pass
    — **Consumers affected:** TS tests only

- [ ] **3.4** Route the five credentialed `fetch` calls (`workflow-node-registry.ts` ×2, `cli.ts` ×2, `auth.ts` ×1) through `fetchRefusingRedirects`, and map the refusal in `registerWorkflowNode` and the CLI; run the per-file `tsc` command from R4 on every edited test file
    — **Why:** closes the TypeScript side; no new export joins the parity mirror modules
    — **Done when:** tests of 3.3 pass; `tsc --noEmit`, eslint, vitest and `npm run build` green
    — **Consumers affected:** public `registerWorkflowNode`, `fetchPublishedWorkflowNodeManifest`, the npm `ctk` bin, `TekkNodeAuth.central()`

### Phase 4: Docs

- [ ] **4.1** Replace the reseed instruction in `README.md` and in the `diff` command's output in `__main__.py` with the engine's **Reconcile** workflow (name, file and input verified on engine `origin/dev` `3e29e7e19`)
    — **Why:** AC2 — the engine retired the route (tracker#3995) and the `force_upgrade` gate no longer exists anywhere in its app code, so the text is wrong twice
    — **Done when:** `git grep --cached` for the ticket's AC2 string over the staged tree returns nothing (intent: the retired route is named nowhere), and `test_main.py`'s `diff` subprocess tests stay green
    — **Consumers affected:** every reader of the SDK docs; `ctk diff` users

- [ ] **4.2** Slash the definitions collection path in the five doc sites (two in `README.md`, two in `python/README.md`, the `workflow_definition.py` docstring)
    — **Why:** the engine serves `POST /` and `GET /` on that router, so the unslashed form is a 307 — a reader copying the README would make the very call this ticket removes
    — **Done when:** `git grep --cached` on the staged tree finds the unslashed definitions-collection path nowhere (intent: documented collection URLs are canonical)
    — **Consumers affected:** readers of the docs

- [ ] **4.3** Add a dated decision entry to `docs/decisions.md`: a request that carries a credential never follows a redirect
    — **Why:** a standing rule with a reason belongs in the repo's one decision record, newest first
    — **Done when:** the entry sits above the previous newest and carries `Created: 2026-12-19`
    — **Consumers affected:** future SDK maintainers

## Technical Notes

**Measured behaviour** (local loopback servers, Python 3.12.3 and Node v24.21.0):
- urllib follows every 3xx for a GET and forwards `Authorization` to the other origin; for a POST it follows 301/302/303 the same way (body dropped) and raises on 307/308; a DELETE is never followed.
- Node `fetch` follows by default: it strips `Authorization` on a cross-origin redirect but re-sends a POST body; `redirect: "error"` rejects with an opaque `TypeError` and loses the Location; `redirect: "manual"` resolves with the 307 and a readable `location`.

**Canonical engine routes** (engine `origin/dev` `3e29e7e19`): `GET`/`POST /api/workflows/nodes/` and `GET`/`POST /api/workflows/definitions/` carry the trailing slash; `/api/workflows/nodes/by-name/{name}`, `/api/internal/definitions` and `/api/nodes/verify-token` do not. The SDK already matched every one except the convergence list URL.

**Release mechanics** (`release.yml`, `reusable-release.yml`, README "Cutting a release"): merging to `dev` publishes nothing unless the merged PR carries the `release` label; bump size comes from the `major`/`minor`/`patch` label. Practice in this repo: a fix PR carries `patch`, and a separate `chore(release): vX.Y.Z` PR carries `release` + `patch`. Latest release v1.27.0, so the expected next is **v1.27.1**.

**Engine-side observation, out of this ticket's scope:** `fastapi_app/app.py:186` on engine `origin/dev` still logs "dispatch reseed.yml", a file that no longer exists (it is `reconcile.yml`). Reported to the orchestrator; not touched here.

## Dependencies

- AC3 (release published) is a post-merge follow-up: a release PR `release/v1.27.1` off `dev` with labels `release` and `patch`, then node repos bump their SDK pin. Nothing in this PLAN publishes.
- Engine side of the redirect (proxy headers): betekk/canvastekk-workflow-engine#2190 — independent; this ticket is the consumer-side defence and does not wait for it.

## Risks & Mitigations

- **A legitimate redirect now fails loudly** (for example an operator passing a plain-`http` engine URL that the listener 301s to https): the error names the Location and says to call the canonical URL. The decision that the URL scheme is the deployer's choice still holds — nothing requires https, only that a redirect is not followed with a credential.
- **Fifteen existing test seams** patch `urllib.request.urlopen` (nine in `test_convergence.py`, six in `test_cli_register.py`); the new opener does not route through it. Re-pointed mechanically in 1.5 and 2.1; the full suite proves nothing else depended on the old seam.
- **Verify path on 301/302/303** used to follow a bodiless GET; it now fails closed. No deployed configuration redirects the verify leaf route, and the fail-closed outcome is what the auth path already guarantees for any transport failure.
- **Opaque-redirect variance in `fetch` runtimes**: the helper refuses both the Node 24 shape (real 307) and the spec's opaque shape (status 0).
- **Host load** (sibling pipelines): TypeScript tests time out above a one-minute load of 50 (runbooks) — wait and re-run the unchanged command; never raise a timeout.
