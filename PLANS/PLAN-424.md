# PLAN: Credentialed SDK calls refuse redirects; registry convergence uses the canonical collection URL

**Branch**: feat/424
**Issue**: https://github.com/betekk/canvastekk-workflow-sdk/issues/424
**Base**: dev

## Acceptance Criteria

From ticket #424:

- [x] AC1a: A test fails on `dev` first because the convergence list URL is unslashed, and passes once it is `/api/workflows/nodes/` (one request, no redirect).
- [x] AC1b: A test fails on `dev` first because a 3xx answer is followed, and passes once it raises an error naming the Location — for the convergence list call, and by the same rule for `_delete`, `ctk register`, the two httpx registry helpers, the node-token verify and the TypeScript registry, CLI and verify calls.
- [x] AC2: The retired reseed route literal (the ticket's AC2 string) is left nowhere in code or README: `git grep` over the tracked tree returns nothing.
- [ ] AC3: A release is published and its version noted on the ticket — **post-merge follow-up** (see Dependencies); not claimable before merge.

## Dependency & Consumer Map

| Node (file/module) | Depends on (must precede) | Consumers (who depends on this) | Change risk |
|---------------------|---------------------------|---------------------------------|-------------|
| `python/canvastekk_workflow_sdk/_redirects.py` (new) | — | `workflow_node_registry_convergence.py`, `__main__.py::_run_register`, `auth/core.py::_remote_verify` | med — security path; replaces urllib's default opener for credentialed calls only |
| `python/tests/conftest.py` (new) | — | `test_redirects.py`, `test_convergence.py`, `test_cli_register.py`, `test_registry*.py`, `test_auth.py` | low — test infrastructure |
| `python/.../workflow_node_registry_convergence.py` | `_redirects.py` | node repos' deploy steps (`ctk registry-convergence`) — **inspected: live on the `prod` refs of canvastekk-point-cloud-app, canvastekk-ifc-service-app and canvastekk-ifc-toposolid-test; gone from their dev/uat/beta refs**; `test_convergence.py` | high — deploy-time; the reported leak |
| `python/.../__main__.py::_run_register` | `_redirects.py` | `ctk register` in node deploy pipelines (inspected: point-cloud-app `register.sh` on dev/uat/beta/prod, and the `prod` refs of audio-service-app, ifc-service-app, ifc-toposolid-test, ml-service, workflow-nodes; every caller wraps the CLI in a bounded retry on any non-zero exit); runbooks "Deploy: the register step fails on one 502"; `test_cli_register.py` | med — exit codes unchanged; a refused redirect maps to the existing exit 5 |
| `python/.../workflow_node_registry.py` (httpx register + published fetch) | — (httpx refuses by default; `_redirects.py` is not imported) | public `register_workflow_node` (re-exported by `__init__.py`; no in-repo caller), `fetch_published_workflow_node_manifest` ← `__main__._apply_registry_diff`; `test_registry.py`, `test_registry_diff.py`, `test_main.py`; parity mirror module (`test_parity.py`) | med — no new public name, so `MIRROR_PAIRS` is untouched |
| `python/.../auth/core.py::_remote_verify` | `_redirects.py` | `_validated_claims` ← `authenticate` (the central-auth middleware on every node request); `test_auth.py` | med-high — auth path; only the transport call changes |
| `typescript/src/url-policy.ts` (new `RedirectRefused`, `fetchRefusingRedirects`) | — | `workflow-node-registry.ts`, `cli.ts`, `auth.ts`; already imported by `workflow-node-app.ts` / `workflow-node-base.ts` (not a parity mirror module) | low |
| `typescript/src/workflow-node-registry.ts`, `cli.ts`, `auth.ts` | `url-policy.ts` | public `registerWorkflowNode`, `fetchPublishedWorkflowNodeManifest` (inspected: canvastekk-frontend-nextjs imports only `workflow-inputs` and `surface-triangles`); the npm `ctk` bin; `TekkNodeAuth.central()` (inspected: canvastekk-ifc-service-app's TypeScript node); `registry.test.ts`, `cli.test.ts`, `auth.test.ts`; parity mirror modules (no new export) | med |
| `README.md`, `python/README.md`, `python/.../workflow/workflow_definition.py` (docstring), `docs/decisions.md`, `AGENTS.md` | — | every reader of the SDK docs; agents working in this repository load `AGENTS.md` | low |

Cross-module consumers: **yes** — node repos run `ctk register` and `ctk registry-convergence` in their deploy workflows, so a refused redirect changes what a deploy log shows when an engine URL is not canonical, and the fix reaches a lane only when that repo bumps its SDK pin there.

Classified, deliberately unchanged (evidence in Technical Notes): `__main__._manifest_from_source` and the Keycloak JWKS fetch (urllib, no credential); `release-verify/contract_fixtures.py::http_exchange` (loopback-only release harness); `workflow-node-base.ts` file download (already `redirect: "manual"` with per-hop validation); the node `/execute` call and the progress ping (no credential); the two register-style URL-normalisation literals.

## Implementation Phases

### Phase 1: Python redirect policy + registry convergence (the reported leak)

- [x] **1.1** Add `python/tests/conftest.py` with a `redirect_servers` fixture — two loopback `HTTPServer`s: `origin`, whose status, `Location` and body a test sets, and `target`, on another port, which records the method, `Authorization` header and body of every request it receives — and write the convergence tests first in `python/tests/test_convergence.py`: (a) `fetch_actives` against an origin that answers as the engine does — the unslashed nodes path gets a 307 to the slashed path, the slashed path returns one page — asserting exactly one request, to the slashed path with the `status`/`size`/`page` query; (b) an origin that answers 307 to `target`: `fetch_actives` raises `RedirectRefused` whose message names the Location, `target` recorded no request, and the credential appears nowhere in the message
    — **Why:** these are AC1's two red-first tests; they must exist before the fix so the failure on the unmodified tree is recorded, and only a real server on the receiving side can show that a credential was forwarded
    — **Done when:** on the unmodified tree both fail for the stated reasons — (a) two requests, the first to the unslashed path; (b) no exception and `target` holds the `Authorization` header
    — **Consumers affected:** `workflow_node_registry_convergence.py` consumers (node repos' deploy steps)
    — **Done:** conftest `redirect_servers` fixture and four convergence tests; red on the unmodified tree for the stated reasons (two requests, the first unslashed; the redirect target held the `Authorization` header); files: python/tests/conftest.py, python/tests/test_convergence.py; fixes: ruff N815 on the http.server method aliases (noqa with reason)

- [x] **1.2** Add `python/tests/test_redirects.py` for the policy module: for each of 301, 302, 303, 307, 308 a GET with an `Authorization` header through `urlopen_refusing_redirects` raises `RedirectRefused` (an `urllib.error.HTTPError`) with `.code`, `.location` and a message naming the Location but not the credential, and `target` records nothing; a 200 passes through; a 404 still raises `HTTPError`
    — **Why:** pins the policy per status, including the three codes urllib would otherwise follow for a POST
    — **Done when:** on the unmodified tree the module import fails because `_redirects` does not exist; after 1.3 every case passes
    — **Consumers affected:** none directly (test)
    — **Done:** eight policy tests over a real origin answering 301/302/303/307/308, a 307 without Location, a 200 and a 404; red on the unmodified tree (ModuleNotFoundError); files: python/tests/test_redirects.py; fixes: none

- [x] **1.3** Add `python/canvastekk_workflow_sdk/_redirects.py`: `RedirectRefused`, `redirect_refused_message` and `urlopen_refusing_redirects` — an opener whose `HTTPRedirectHandler` raises for 301/302/303/307/308 instead of building the redirected request
    — **Why:** one seam for the rule; stdlib-only, so the stdlib-only deploy script and the auth module can both use it without pulling in httpx, and it imports nothing from the package so no cycle can form
    — **Done when:** tests of 1.2 pass
    — **Consumers affected:** 1.4, Phase 2
    — **Done:** `RedirectRefused`, `redirect_refused_message`, `urlopen_refusing_redirects` (an opener whose redirect handler raises); files: python/canvastekk_workflow_sdk/_redirects.py; fixes: none

- [x] **1.4** In `workflow_node_registry_convergence.py` slash the list URL and send `_get_json` and `_delete` through `urlopen_refusing_redirects`; re-point the nine existing `urlopen` patch lines in `test_convergence.py` to the module's new seam name
    — **Why:** the leak itself — the engine answers the unslashed collection with a 307 to an `http://` address and urllib follows it carrying the header
    — **Done when:** tests of 1.1 pass; the whole `test_convergence.py` is green; `git grep --cached` on the staged tree finds the unslashed nodes-collection request URL nowhere outside the two register-style normalisation literals (intent: every request the SDK sends is canonical)
    — **Consumers affected:** node repos' deploy steps that run `ctk registry-convergence`
    — **Done:** list URL slashed, `_get_json` and `_delete` through the seam, nine test seams re-pointed; files: python/canvastekk_workflow_sdk/workflow_node_registry_convergence.py, python/tests/test_convergence.py; fixes: none

### Phase 2: Python — the other credentialed callers (three commits)

- [x] **2.1** `ctk register`: write the test first in `python/tests/test_cli_register.py` — `--manifest <file>` against an origin that answers the POST with 301 to a `target`: exit code 5, the message names the Location but not the credential, one request attempt, and `target` recorded no `Authorization` header; re-point the six existing `urllib` patch lines to the new seam
    — **Why:** urllib follows a 301 on a POST and forwards the header (measured, Technical Notes), so the register path has the same exposure as the list call — and today reports success
    — **Done when:** on the unmodified tree the test fails because the exit code is 0 and `target` holds the `Authorization` header
    — **Consumers affected:** `test_cli_register.py`
    — **Done:** redirect test in test_cli_register.py, red on the unmodified tree (exit 0 and the target held two Authorization headers); six seams re-pointed and the manifest fixture shared as MANIFEST_FILE; fixes: none

- [x] **2.2** Route `_run_register`'s `_request` through `urlopen_refusing_redirects`
    — **Why:** closes the register path; `RedirectRefused` is an `HTTPError`, so the existing status mapping reports it as exit 5 at the first attempt, with no retry
    — **Done when:** tests of 2.1 pass; the whole `test_cli_register.py` is green
    — **Consumers affected:** `ctk register` in node deploy pipelines
    — **Done:** `_request` through `urlopen_refusing_redirects`; the refusal reaches exit 5 at the first attempt through the existing HTTPError handling, and the docstring says so; fixes: none

- [x] **2.3** httpx registry helpers: write the tests first (`python/tests/test_registry.py`, `python/tests/test_registry_diff.py`) against a real origin answering 307 to a `target`: `register_workflow_node` raises `WorkflowNodeRegistrationError` with `status_code` 307 and a message naming the Location but not the credential; `fetch_published_workflow_node_manifest` raises `httpx.HTTPStatusError` naming the Location; the probe turns it into the registry-diff skip note; `target` records nothing; and one pin per call that `follow_redirects=False` is stated
    — **Why:** httpx never follows unless asked, and its `raise_for_status()` raises for a 3xx naming the Location (read in the 0.28.1 and the 0.29.0 sources, the ends of the supported range), so the refusal already holds and needs holding, not rebuilding — the original step planned a 3xx check on a false premise (Trace)
    — **Done when:** the refusal pins pass on the unmodified tree — they are pins of behaviour that already holds, not red-first tests — and the two kwarg pins fail on it with `KeyError`
    — **Consumers affected:** `test_registry.py`, `test_registry_diff.py`
    — **Done:** five tests over a real 307 origin: refusal, named Location, no credential forwarded, probe skip note, and the stated default per call; files: python/tests/test_registry.py, python/tests/test_registry_diff.py; fixes: none
- [x] **2.4** State `follow_redirects=False` at both httpx calls and say so in both docstrings; no 3xx check and no new error type — httpx's own error already names the Location
    — **Why:** makes the library default a visible, tested policy at the credentialed call; a parallel check would change the exception types callers catch for no gain
    — **Done when:** tests of 2.3 pass; `test_parity.py` green (no new public name)
    — **Consumers affected:** public `register_workflow_node`, `fetch_published_workflow_node_manifest`
    — **Done:** `follow_redirects=False` stated at both calls, both Raises sections name the refusal, and the `_redirects.py` module docstring now describes the httpx side accurately; files: python/canvastekk_workflow_sdk/workflow_node_registry.py, python/canvastekk_workflow_sdk/_redirects.py; fixes: none

- [x] **2.5** Node-token verify: write the test first in `python/tests/test_auth.py` — the verify origin answers 302 to a `target`: `authenticate` fails closed (503) and `target` records no request
    — **Why:** urllib follows a 302 on a POST as a bodiless GET, so the verdict would be read from wherever the redirect landed
    — **Done when:** on the unmodified tree `target` records one GET; after 2.6 it records none
    — **Consumers affected:** `test_auth.py`
    — **Done:** redirect test in test_auth.py, red on the unmodified tree (the 302 was followed as a bodiless GET to the other origin); fixes: none

- [x] **2.6** Route `_remote_verify` through `urlopen_refusing_redirects`, importing the seam the way the function already imports its stdlib modules (locally)
    — **Why:** one rule for every call that carries a credential; the existing `URLError` handler already turns it into the fail-closed 503
    — **Done when:** tests of 2.5 pass; the whole `test_auth.py` is green
    — **Consumers affected:** `TekkCentralAuth` / `NodeAuth.central`
    — **Done:** `_remote_verify` through `urlopen_refusing_redirects`, imported the way the function already imports its stdlib modules; the existing `URLError` handler yields the fail-closed 503; fixes: none

### Phase 3: TypeScript — the same rule for `fetch`

- [x] **3.1** Write the test first in `typescript/tests/url-policy.test.ts` against a real `node:http` origin answering 307 to a `target`: `fetchRefusingRedirects` rejects with `RedirectRefused` whose message names the Location but not the credential, and `target` records nothing
    — **Why:** Node's `fetch` follows redirects by default; the helper does not exist on `dev`
    — **Done when:** on the unmodified tree the import fails; after 3.2 the test passes
    — **Consumers affected:** `url-policy.ts` consumers
    — **Done:** eight tests in tests/url-policy.test.ts (five statuses, a 307 without Location, a pass-through, the `manual` pin and the opaque-redirect shape) over the new tests/redirect-servers-fixture.ts; red on the unmodified tree (helper absent); fixes: none

- [x] **3.2** Add to `typescript/src/url-policy.ts`: `RedirectRefused`, `redirectRefusedMessage` and `fetchRefusingRedirects` (`redirect: "manual"`, then refuse a 3xx or opaque-redirect answer)
    — **Why:** one seam, mirroring `_redirects.py`; `manual` keeps the Location readable, which `redirect: "error"` discards (measured)
    — **Done when:** tests of 3.1 pass
    — **Consumers affected:** 3.4
    — **Done:** `RedirectRefused`, `redirectRefusedMessage` and `fetchRefusingRedirects` in url-policy.ts; fixes: none

- [x] **3.3** Write the call-site tests first, each against real servers: in `registry.test.ts` `registerWorkflowNode` rejects with `WorkflowNodeRegistrationError` (`statusCode` 307) naming the Location while `target` sees no `Authorization`; `fetchPublishedWorkflowNodeManifest` rejects with `RedirectRefused`; in `cli.test.ts` `cliMain(["register", …])` exits 5 naming the Location but not the credential; in `auth.test.ts` the verify origin answers 307 and the middleware answers 503 while `target` never receives the token body
    — **Why:** `fetch` re-sends a POST body across a 307 (measured), so the TypeScript verify path really does re-send the node token today
    — **Done when:** on the unmodified tree each fails for the stated reason (the target receives the request; no refusal is raised); after 3.4 all pass
    — **Consumers affected:** TS tests only
    — **Done:** call-site tests in the registry, cli and auth test files, each over real servers; red on the unmodified tree for the stated reasons (the CLI exits 0 after following, both registry calls resolve, the verify token is re-sent in a POST to the other origin); fixes: the CLI test first made no redirect (red for the wrong reason, a 404) and then read a manifest directory an earlier block deletes in `afterAll`; it now owns its manifest, and `afterAll` is imported where it was only reaching the vitest global

- [x] **3.4** Route the five credentialed `fetch` calls (`workflow-node-registry.ts` ×2, `cli.ts` ×2, `auth.ts` ×1) through `fetchRefusingRedirects`, and map the refusal in `registerWorkflowNode` and the CLI; run the per-file `tsc` command from R4 on every edited test file
    — **Why:** closes the TypeScript side; no new export joins the parity mirror modules
    — **Done when:** tests of 3.3 pass; `tsc --noEmit`, eslint, vitest and `npm run build` green
    — **Consumers affected:** public `registerWorkflowNode`, `fetchPublishedWorkflowNodeManifest`, the npm `ctk` bin, `TekkNodeAuth.central()`
    — **Done:** the five `fetch` calls through `fetchRefusingRedirects`; the refusal mapped in `registerWorkflowNode` (the answer's status, not 500) and in the CLI (exit 5); fixture listed in tsconfig.tests.json; R4 per-file typecheck shows zero new errors (tests/registry.test.ts keeps five pre-existing errors on untouched lines, six on HEAD); fixes: none

### Phase 4: Docs

- [x] **4.1** Replace the reseed instruction in `README.md` and in the `diff` command's output in `__main__.py` with the engine's **Reconcile** workflow (name, file and input verified on engine `origin/dev` `3e29e7e19`)
    — **Why:** AC2 — the engine retired the route (tracker#3995) and the `force_upgrade` gate no longer exists anywhere in its app code, so the text is wrong twice
    — **Done when:** `git grep --cached` for the ticket's AC2 string over the staged tree returns nothing (intent: the retired route is named nowhere), and `test_main.py`'s `diff` subprocess tests stay green
    — **Consumers affected:** every reader of the SDK docs; `ctk diff` users
    — **Done:** README.md and the `diff` output name the engine's Reconcile workflow — name, file, input and the `gh workflow run` command read on engine `origin/dev` `3e29e7e19`; the sentence about a uat/prod `force_upgrade` gate went with the route, since nothing in the engine's app code implements it; fixes: none

- [x] **4.2** Slash the definitions collection path in the five doc sites (two in `README.md`, two in `python/README.md`, the `workflow_definition.py` docstring)
    — **Why:** the engine serves `POST /` and `GET /` on that router, so the unslashed form is a 307 — a reader copying the README would make the very call this ticket removes
    — **Done when:** `git grep --cached` on the staged tree finds the unslashed definitions-collection path nowhere (intent: documented collection URLs are canonical)
    — **Consumers affected:** readers of the docs
    — **Done:** five doc sites slashed (two in README.md, two in python/README.md, the `workflow_definition.py` docstring); fixes: none

- [x] **4.3** Add a dated decision entry to `docs/decisions.md` ("a request that carries a credential never follows a redirect") and a rule to `AGENTS.md` naming the helper every new credentialed call must use, in both runtimes
    — **Why:** a standing rule with a reason belongs in the repo's one decision record; eleven call sites defaulted to a redirect-following client, which is the repeat signal that the rule must sit in the repository gate agents load
    — **Done when:** the entry sits above the previous newest and carries `Created: 2026-12-19`; `AGENTS.md` names both helpers
    — **Consumers affected:** future SDK maintainers and agents
    — **Done:** decision entry at the top of docs/decisions.md and rule R7 in AGENTS.md naming both helpers; the register contract in python/README.md and typescript/README.md now states the refusal and its exit code; fixes: none

## Technical Notes

**Measured behaviour** (local loopback servers, Python 3.12.3 and Node v24.21.0):
- urllib follows every 3xx for a GET and forwards `Authorization` to the other origin; for a POST it follows 301/302/303 the same way (body dropped) and raises on 307/308; a DELETE is never followed.
- Node `fetch` follows by default: it strips `Authorization` on a cross-origin redirect but re-sends a POST body; `redirect: "error"` rejects with an opaque `TypeError` and loses the Location; `redirect: "manual"` resolves with the 307 and a readable `location`.
- Importing the package already loads `urllib.request` (a dependency imports it), so a lazy import of `_redirects` buys no start-up time; the module is separate for cohesion, not for import cost.

**Canonical engine routes** (engine `origin/dev` `3e29e7e19`): `GET`/`POST /api/workflows/nodes/` and `GET`/`POST /api/workflows/definitions/` carry the trailing slash; `/api/workflows/nodes/by-name/{name}`, `/api/internal/definitions` and `/api/nodes/verify-token` do not. The SDK already matched every one except the convergence list URL.

**Consumer traversal** (sibling checkouts, latest `dev`/`main`/`uat`/`beta`/`prod` refs, read-only): `registry-convergence` is invoked on the `prod` refs of canvastekk-point-cloud-app, canvastekk-ifc-service-app and canvastekk-ifc-toposolid-test; `ctk register` on point-cloud-app (all four lanes) and the `prod` refs of audio-service-app, ifc-service-app, ifc-toposolid-test, ml-service and workflow-nodes, always with `--engine-url "$CWE_API_BASE_URL"`; canvastekk-report-service-v2 removed the lane in favour of a structured publish action. No caller passes an engine path — they pass a base URL, and the SDK appends the canonical route. The literal values of the `CWE_API_BASE_URL` repository variables are not readable from a checkout (unproven); the SDK decision record states deployed values are HTTPS.

**Release mechanics** (`release.yml`, `reusable-release.yml`, README "Cutting a release"): merging to `dev` publishes nothing unless the merged PR carries the `release` label; bump size comes from the `major`/`minor`/`patch` label. Practice in this repo: a fix PR carries `patch`, and a separate `chore(release): vX.Y.Z` PR carries `release` + `patch`. Latest release v1.27.0, so the expected next is **v1.27.1**.

**Engine-side observation, out of this ticket's scope:** `fastapi_app/app.py:186` on engine `origin/dev` still logs "dispatch reseed.yml", a file that no longer exists (it is `reconcile.yml`). Reported to the orchestrator; not touched here.

## Dependencies

- AC3 (release published) is a post-merge follow-up: a release PR `release/v1.27.1` off `dev` with labels `release` and `patch`, then each node repo bumps its SDK pin — the `prod` lanes above carry the leaking call until they do. Nothing in this PLAN publishes.
- Engine side of the redirect (proxy headers): betekk/canvastekk-workflow-engine#2190 — independent; this ticket is the consumer-side defence and does not wait for it.

## Risks & Mitigations

- **A legitimate redirect now fails loudly** (for example an operator passing a plain-`http` engine URL that the listener 301s to https): the error names the Location and says to call the canonical URL. The decision that the URL scheme is the deployer's choice still holds — nothing requires https, only that a redirect is not followed with a credential.
- **Fifteen existing test seams** patch `urllib.request.urlopen` (nine in `test_convergence.py`, six in `test_cli_register.py`); the new opener does not route through it. Re-pointed mechanically in 1.4 and 2.1; the full suite proves nothing else depended on the old seam.
- **Verify path on 301/302/303** used to follow a bodiless GET; it now fails closed. No deployed configuration is known to redirect the verify leaf route, and the fail-closed outcome is what the auth path already guarantees for any transport failure.
- **Opaque-redirect variance in `fetch` runtimes**: the helper refuses both the Node 24 shape (real 307) and the spec's opaque shape (status 0).
- **Host load** (sibling pipelines): TypeScript tests time out above a one-minute load of 50 (runbooks) — wait and re-run the unchanged command; never raise a timeout.

## Trace

LOG Phase 1: full gate — anchor: credential-transport path (new `_redirects.py`).
GATE pre-commit-tree(9439eec+phase1) tier=full lint=t(py ruff) typecheck=n.a(py configures none; ts untouched) build=-(ts untouched) unit=t(py 2749 passed) e2e=n.a
GATE 03a3048 tier=full lint=t(py ruff) typecheck=n.a(py configures none; ts untouched) build=-(ts untouched) unit=t(py 2749 passed) e2e=n.a — the Phase 1 commit of the run recorded above
LOG REVISE 2.3-2.4: the planned httpx 3xx check rested on a claim taken from memory — that `raise_for_status()` lets a 3xx through. The red run showed it raises `HTTPStatusError` naming the Location; confirmed in the httpx 0.28.1 and 0.29.0 sources. Steps reduced to pins plus the stated default; no `_apply_registry_diff` change.
LOG Phase 2: full gate — anchor: auth path (`auth/core.py::_remote_verify`) and credential transport (`ctk register`).
GATE pre-commit-tree(9606c58+phase2) tier=full lint=t(py ruff) typecheck=n.a(py configures none; ts untouched) build=-(ts untouched) unit=t(py 2756 passed) e2e=n.a
GATE d792b41 tier=full lint=t(py ruff) typecheck=n.a(py configures none; ts untouched) build=-(ts untouched) unit=t(py 2756 passed) e2e=n.a — the Phase 2 head of the run recorded above (its first two commits were light-gated one by one)
LOG Phase 3: full gate — anchor: credential transport (the TypeScript registry, CLI and node-token verify calls).
GATE pre-commit-tree(d792b41+phase3) tier=full lint=t(py ruff + ts eslint) typecheck=t(ts tsc --noEmit; R4 per-file, zero new errors) build=t(ts tsup, dts pass) unit=t(ts vitest 1733 passed; py parity 15 — no python file changed since the d792b41 full run) e2e=n.a
GATE 8b83233 tier=full lint=t(py ruff + ts eslint) typecheck=t(ts tsc --noEmit; R4 per-file, zero new errors) build=t(ts tsup, dts pass) unit=t(ts vitest 1733 passed; py parity 15) e2e=n.a — the Phase 3 head of the run recorded above
LOG Phase 4: light — docs and two text-only Python files (ruff; the tests that read the CLI text, 76 passed). AC2 grep over the whole tree: no hit.
GATE pre-commit-tree(8b83233+phase4) tier=full lint=t(py ruff + ts eslint) typecheck=t(ts tsc --noEmit; R4 per-file, zero new errors) build=t(ts tsup, dts pass) unit=t(py 2756 passed; ts vitest 1733 passed) e2e=n.a — ticket exit gate
LOG review (code-review-inline, `origin/dev...18d5220`, 29 files): 0 Critical, 0 Major, 6 Minor, all fixed — the one-caller `redirect_refused_message` and `redirectRefusedMessage` were inlined (the Python docstring still claimed the httpx sites shared them), an unused `headers=None` default became required, the unread TypeScript `url` field was deleted, a three-line `httpx.post` call went back to one line, and a redirect to a non-HTTP `Location` is pinned in both runtimes. Direct-caller coverage: complete.
LOG capture triage: the decision and the repository rule landed in Phase 4 (4.3); one runbook entry survives (a `poetry` shim is invisible under a throwaway `HOME`); one candidate belongs to the pipeline skill at source and is reported to the orchestrator (a red-first test's failure *reason* must be read — two of this ticket's red runs were red for an unrelated reason).
GATE f25d629 tier=full lint=t(py ruff + ts eslint) typecheck=t(ts tsc --noEmit; R4 per-file, zero new errors) build=t(ts tsup, dts pass) unit=t(py 2757 passed; ts vitest 1734 passed) e2e=n.a — re-gate after the review fixes, on the tree of commit f25d629; the head pushed after it differs only by this trace line and one runbook entry
