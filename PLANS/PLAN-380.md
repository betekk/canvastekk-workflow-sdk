# PLAN: Dev-minted release alignment — in-repo publisher decision and health `app_version`

**Branch**: feat/380
**Issue**: https://github.com/betekk/canvastekk-workflow-sdk/issues/380
**Base**: dev (`d366a9c`, SDK v1.19.1)

## Acceptance Criteria
- [ ] AC1: An unlabelled merge publishes nothing. A labelled merge publishes installable wheel and npm assets for the same exact tag and SHA, retaining their existing names and consumer compatibility.
- [ ] AC2: Validate cross-repo access before switching the publisher. SDK and consumer contract tests cover the additive version field and preserve health behaviour when no version was supplied.
- [ ] AC3: Verify install and health with an existing Python node host and a TypeScript consumer before calling the SDK cutover complete.

## Dependency & Consumer Map

| Node (file/module) | Depends on (must precede) | Consumers (who depends on this) | Change risk |
|---|---|---|---|
| `.github/workflows/release.yml` — publish job gains one exact-SHA assertion (push events: the minted tag must point at the pushed commit) | Phase 1 audit; the tagger's `new_tag` / `new_version` / `is_release` outputs | every `dev` push (Release workflow); `release-verify/README.md` §CI release lane; `README.md` §Cutting a release; `ci-workflows.yml` actionlint | low: one guarded `if`; a wrong line fails the next authorized release only (PR runs never execute it) |
| `.github/workflows/reusable-release.yml` — header comment only (why the tagger stays in-repo); no step, input or output changes | — | `release.yml` (its only caller, same-repository `uses:`); `scripts/check_action_pins.py`; `LEARNINGS/decisions/release-intent-fails-closed-on-label-lookup.md` | none: comments only |
| `.github/workflows/ci-workflows.yml` — one step running the release contract check | `scripts/check_release_contract.py` | PR checks on `.github/workflows/**`; job name `lint-and-pins` unchanged | low |
| `scripts/check_release_contract.py` (new, stdlib only) — pins AC1 as a static contract over the two release workflow files | — | `ci-workflows.yml`; the release PR review | low: a wrong pin reds the PR that breaks it, never a release |
| `python/canvastekk_workflow_sdk/node_execution_response.py` — `WorkflowNodeHealthResponse.app_version` (optional, omitted when unset) | — | `/health` route (`workflow_node_app.py`); package-root export; `python/tests/test_request_response.py`, `test_rename_map.py` (name unchanged); every node host that serves `/health` through the SDK | medium: shared wire model; byte-identity while unset is the criterion |
| `python/canvastekk_workflow_sdk/workflow_node_app.py` — the `/health` handler reads `CANVASTEKK_APP_VERSION` at request time; the factory signature is unchanged | the model field | every Python node host (no call-site change); `bootstrap.py`; `multi_node_router.py`; `release-verify/nodes/python_handler.py`; `examples/echo_node` | low: one route body; the env-at-request-time path is the existing `/manifest` `mode` precedent |
| `python/tests/test_health_app_version.py` (new) | Phases 3 and 4 | CI `lint-and-test` (Python 3.12 and 3.13) | low |
| `typescript/src/node-execution-response.ts` — `WorkflowNodeHealthResponseSchema.app_version` (`z.string().optional()`) | — | `/health` route (`workflow-node-app.ts`); `index.ts` export; `typescript/tests/response.test.ts`; ifc-service-app `apps/node` (serves `/health` through `createWorkflowNodeApp`) | medium: shared wire schema |
| `typescript/src/workflow-node-app.ts` — the `/health` handler reads `CANVASTEKK_APP_VERSION` at request time; `CreateNodeAppOptions` is unchanged | the TS schema | every TypeScript node host (no call-site change); `createMultiWorkflowNodeApp`; TS node authors | low: one route body |
| `typescript/tests/app-health-version.test.ts` (new), `typescript/tests/workflow-node-health-fixture.ts` (new, listed in `tsconfig.tests.json`) | Phase 4 | CI `typecheck-test-build`; `tsc -p tsconfig.tests.json` | low |
| `release-verify/contract_fixtures.py` — new `body_keys_exact` expectation; `release-verify/fixtures/http-contract-cases.json` — `appversion` config, `health-app-version` case, exact key set on `health-probe` | Phases 3 and 4 | `release-verify/runner.py`, `compare.py`; `python/tests/test_release_verify.py`; CI `release-verify.yml`; the release lane compatibility gate | medium: the publication gate's fixture suite |
| `docs/decisions.md`, `README.md`, `python/README.md`, `typescript/README.md`, `examples/deployment/README.md`, `docs/EXTERNAL-AUTHOR-GUIDE.md`, `release-verify/README.md` | Phases 1 to 5 | node authors; deployers; release reviewers | low: docs only |

Cross-module nodes: the health model feeds two app factories, the engine's `/health` proxy, every node host and the release compatibility gate, so Step 7 runs the architecture review in-session.

Consumers inspected (2026-12-05, read-only):

- Engine `origin/dev` `f09ad45cf`: `NodeHealthResponse` (`fastapi_app/schemas/api/nodes.py`, the `/api/workflows/nodes/{name}/health` proxy model) is `extra="allow"` and types only `status`; `check_node_health` (`api/v2/workflows/nodes/router.py`) validates the node's `/health` JSON with it, so an additive key passes through untouched. The health sweep (`core/node_health.py`) and the contract probe (`core/node_conformance.py`) read status codes and `/manifest` only, never the `/health` body.
- frontend-nextjs `package.json` pins the `v1.18.0` tarball and imports only `.`, `./workflow-inputs` and `./surface-triangles`; nothing it imports parses a health body.
- ifc-service-app `origin/dev` `7ff447cb`: `apps/node` pins the `v1.19.0` tarball and serves `/health` through `createWorkflowNodeApp` (`src/app.ts`); its `tests/app-stack.test.ts`, `auth.test.ts` and `server.test.ts` assert on `/health`.
- workflow-nodes `origin/dev` `3143b7fe`: `apps/python` pins the `v1.17.0` wheel; each `*_http/handler.py` exports an SDK app mounted at `/nodes/<slug>/`, and the gateway's root `/health` (`main.py`) is the host's own route, not the SDK's.
- Shared deploy wiring (betekk-gha `v1.34.0`, `d45b5412`): `reusable-deploy-lambda.yml` exports `APP_VERSION` to deploy hooks and states that runtime health reporting is the caller's responsibility, so the SDK reads a namespaced runtime variable and the host carries the value.

## Implementation Phases

### Canonical step format
- [ ] **N.M** <single atomic action — verb + target + outcome>
    — **Why:** <what this unblocks / why it must precede others>
    — **Done when:** <objective, checkable completion signal>
    — **Consumers affected:** <who depends on this; none if N/A>

### Phase 1: Publisher decision — validate access, retain, bind assets to the labelled SHA
- [x] **1.1** Record the access validation and the retained publisher as a dated entry at the top of `docs/decisions.md`: a public caller reaches only public or same-repository reusable workflows, this repository is public and the org workflow repository is private, so the same-repository tagger stays with the labelled-release contract (three inputs, three outputs, fail-closed intent) and the switch condition is named
    — **Why:** acceptance criterion 2 says validate before switching; the validation result and its why must outlive this session where the repo keeps decisions
    — **Done when:** the entry carries `Created: 2026-12-05`, both repository visibilities, the documentation reference, the failed post-merge run of the earlier switch attempt and the switch condition; `grep -c "keeps its in-repo release tagger" docs/decisions.md` is 1
    — **Consumers affected:** release reviewers; the next ticket that proposes switching the publisher
    — **Done:** Added the entry at the top of docs/decisions.md with `Created: 2026-12-05`, both repository visibilities, the GitHub access-rules link, run 46869926843, the alternatives and the switch condition; `grep -c "keeps its in-repo release tagger" docs/decisions.md` prints 1; files: docs/decisions.md; fixes: none
- [x] **1.2** Add the header comment to `reusable-release.yml` (same-repository tagger, the contract it mirrors, why the org workflow cannot be called, how to switch) and the one-line comment above the `release` job in `release.yml`; no step, input, output or `if:` changes
    — **Why:** the exception must be visible where an editor would change the `uses:` line, not only in a docs file
    — **Done when:** `git diff --stat` lists both workflow files; a YAML-neutral check shows the non-comment lines of `reusable-release.yml` unchanged (`grep -v '^\s*#'` diff is empty)
    — **Consumers affected:** none (comments only)
    — **Done:** Added the header comment to reusable-release.yml and the comment above the `release` job in release.yml; the non-comment lines of reusable-release.yml differ from `origin/dev` by one blank line only; actionlint 1.7.12 with shellcheck 0.9.0 on `PATH` exits 0 on every workflow file; files: .github/workflows/reusable-release.yml, .github/workflows/release.yml; fixes: none
- [x] **1.3** Extend the publish job's existing stale-build guard (`Assert HEAD is the tagged commit`) so that on `push` events the tag must also point at `GITHUB_SHA`, the release-labelled merge commit; dispatch re-runs keep today's behaviour
    — **Why:** "the same exact tag and SHA": today the job proves it builds the tag's commit, not that the tag sits on the merge that carried the `release` label
    — **Done when:** the step fails when the tag SHA differs from the pushed SHA on a push event and passes when equal, on a dispatch event with a different head, and on a `v`-prefixed `RELEASE_VERSION`; each case shown by running the step's script locally with stubbed variables
    — **Consumers affected:** the next authorized SDK release (push path); dispatch re-runs (unchanged)
    — **Done:** The publish job's guard now refuses a push whose tag sits on a commit other than `GITHUB_SHA`; the step's script, extracted from the YAML, run in a scratch clone: push with the tag on the pushed commit exits 0, push with the tag elsewhere exits 1 naming both SHAs, dispatch from a later head exits 0, a `v`-prefixed version exits 1, a stale tree (HEAD not the tag) exits 1; files: .github/workflows/release.yml; fixes: none
- [x] **1.4** Commit Phase 1 (workflows, decision entry, PLAN ticks 1.1 to 1.3) as `ci(release): keep the in-repo tagger and bind published assets to the labelled merge SHA`
    — **Why:** one reversible concern: the publisher decision and its guard
    — **Done when:** `git show --stat HEAD` lists the two workflow files, `docs/decisions.md` and this PLAN only
    — **Consumers affected:** none
    — **Done:** Commit `837c9ab` on `feat/380` with the two workflow files, docs/decisions.md and this PLAN; the subject was shortened to 70 characters before anything referenced the commit; files: PLANS/PLAN-380.md; fixes: none

### Phase 2: Release contract check (AC1 pinned where PR CI can see it)
- [x] **2.1** Add `scripts/check_release_contract.py` (stdlib only, same shape as `scripts/check_action_pins.py`) asserting: `release.yml` triggers on `push` to `dev` plus `workflow_dispatch` only; the `release` job calls `./.github/workflows/reusable-release.yml` and no other job tags; the `publish` job `needs: [release]` and is gated on `is_release == 'true' && new_tag != ''`; it checks out `new_tag` and compares HEAD, the tag and `GITHUB_SHA`; the wheel, sidecar, tarball and report names equal today's; the compatibility gate step precedes every upload and publish step; `reusable-release.yml` is `workflow_call` only, wires `new_tag` / `new_version` / `is_release`, derives intent from the merged `dev` PR at the exact merge SHA and fails closed
    — **Why:** a release cannot be exercised by a PR, so the only automated evidence for "unlabelled merges publish nothing, labelled merges publish the exact tag" is a contract over the workflow text
    — **Done when:** `python3 scripts/check_release_contract.py` exits 0 on the Phase 1 tree and prints the number of contract points checked
    — **Consumers affected:** `ci-workflows.yml`; release reviewers
    — **Done:** Added scripts/check_release_contract.py (stdlib only, 38 contract points over both files); on this tree it exits 0 and prints `38 contract points checked, 0 broken`; against the `origin/dev` workflows it fails on exactly the two points Phase 1 added, and a missing file exits 1; files: scripts/check_release_contract.py; fixes: three checker bugs found by running it before trusting it (the trigger list omitted `workflow_dispatch`, fragments were not quote-normalized like the text, the order check counted one point per line)
- [x] **2.2** Run the check from `ci-workflows.yml` as a new step after the action-pin check
    — **Why:** the workflow-CI lane is the one that runs when `.github/workflows/**` changes; without the step nothing executes the check
    — **Done when:** the job's step list ends with the new step calling the script; job name `lint-and-pins` is unchanged; actionlint exits 0 with shellcheck on `PATH`
    — **Consumers affected:** PR checks on workflow changes
    — **Done:** Added the step `Verify the release-labelled publishing contract` after the pin check in ci-workflows.yml, and the script's own path to the pull-request filter so a change to the contract runs the lane; job name `lint-and-pins` unchanged; actionlint 1.7.12 with shellcheck 0.9.0 exits 0 and every workflow file parses; files: .github/workflows/ci-workflows.yml; fixes: none
- [x] **2.3** Mutation-check the script against throwaway copies of the two workflow files: drop the `is_release` clause, drop `new_tag != ''`, retarget `uses:` to an external repository, add a `release:` trigger, rename the tarball, move an upload above the compatibility gate, drop the exact-merge-SHA match in the intent lookup
    — **Why:** a contract test that passes on its first run has only shown that nothing contradicts it (repo convention: mutation-check a first-time-green suite)
    — **Done when:** every mutation exits 1 naming the broken contract point and the unmodified tree exits 0
    — **Consumers affected:** none (evidence only)
    — **Done:** 27 mutations over throwaway copies of both files: 26 killed (each exits 1 naming the broken point), 1 whitespace-only mutant equivalent by construction, 0 survivors; three early survivors were checker gaps and were fixed (asset and package names were pinned as "appears in the job" and are now pinned on the upload and install commands); the unmodified tree exits 0; files: none (harness and report under /tmp/opencode/380/p2); fixes: checker only
- [x] **2.4** Commit Phase 2 as `test(release): pin release-labelled publishing as a workflow contract`
    — **Why:** one reversible concern: the AC1 contract and its CI wiring
    — **Done when:** `git show --stat HEAD` lists the script, `ci-workflows.yml` and this PLAN only
    — **Consumers affected:** none
    — **Done:** Commit `a92dec0` on `feat/380` with the script, `ci-workflows.yml` and this PLAN; files: PLANS/PLAN-380.md; fixes: none

- [x] **2.5** Add `python/tests/test_check_release_contract.py` in the pattern of `test_check_action_pins.py`: the repository's two workflow files pass, a missing file is an error, and each of 25 mutations of a copy exits 1 naming its broken contract point
    — **Why:** the mutation check in 2.3 lives in a scratch directory and dies with the session; the suite is where the pins stay able to fail
    — **Done when:** the file passes under pytest; every mutation case is one parametrized id
    — **Consumers affected:** CI `lint-and-test`
    — **Done:** Added python/tests/test_check_release_contract.py: the repository's two workflow files pass, a missing file exits 1, and each of 25 mutations of a copy exits 1 naming its broken point (27 tests); files: python/tests/test_check_release_contract.py; fixes: none
- [x] **2.6** Commit step 2.5 as `test(release): unit-test the release contract check`
    — **Why:** one reversible concern: the contract check's own tests
    — **Done when:** `git show --stat HEAD` lists the new test file and this PLAN only
    — **Consumers affected:** none
    — **Done:** Commit `7d6311f` on `feat/380` with the new test file and this PLAN; files: PLANS/PLAN-380.md; fixes: none

### Phase 3: Python `app_version`
- [x] **3.1** Add `app_version: str | None = None` to `WorkflowNodeHealthResponse`, declared after `version` (a plain nullable field: unset means absent on the wire, and the `/health` route makes the omission, step 3.2); update the docstring and add a supplied example beside the existing one
    — **Why:** "where supplied" must leave the unconfigured body byte-identical; the field itself carries no serializer, because one on a FastAPI response model erases the served OpenAPI schema
    — **Done when:** the served OpenAPI component keeps the four properties it had, in order, and gains an optional nullable `app_version`; with `app_version="1.2.3"` served, the key follows `version`
    — **Consumers affected:** `/health` route; hosts that dump the model themselves
    — **Done:** Added `app_version` as a plain nullable field after `version` (no serializer), updated the docstring and added a supplied example beside the unconfigured one; the served OpenAPI component keeps `status`, `node_id`, `version`, `checks` in order and gains an optional nullable `app_version`, pinned by `test_the_served_openapi_keeps_every_property_and_gains_an_optional_app_version`; files: python/canvastekk_workflow_sdk/node_execution_response.py; fixes: the planned wrap serializer was dropped after the OpenAPI probe (Phase 3 log line below)
- [x] **3.2** Read `CANVASTEKK_APP_VERSION` in the `/health` handler at request time (the `/manifest` `mode` precedent), trimmed, with an empty result treated as unset, and serve it as `app_version`; declare `response_model_exclude_none=True` on that route so an unset value leaves no key (a wrap `model_serializer` instead makes FastAPI derive the response schema from the serializer's return type and the served OpenAPI loses every property); the factory signature, `/ready`, `/live`, `/metrics` and `/manifest` are unchanged
    — **Why:** the deployed application's version is a property of the process, not of one node; the host supplies it through the environment its deploy wiring already sets, and no handler call site has to change
    — **Done when:** an app built with the variable unset serves today's four keys; setting it serves five keys in the Python order; empty and whitespace-only values are unset; one app asked twice, before and after the variable changes, answers differently; the four other routes return today's bodies
    — **Consumers affected:** every Python node host (no call-site change); `bootstrap.py`; `multi_node_router.py`
    — **Done:** `/health` reads `CANVASTEKK_APP_VERSION` on each request, trimmed, blank as unset, and the route sets `response_model_exclude_none=True`; unset serves `{"status":"healthy","node_id":"app-version-v1.0.0","version":"1.0.0","checks":{}}` byte for byte; files: python/canvastekk_workflow_sdk/workflow_node_app.py; fixes: none
- [x] **3.3** Pin criteria in `python/tests/test_health_app_version.py`: unconfigured exact key list and raw bytes; variable-supplied; empty and whitespace are unset; trimmed; read per request on one app; status logic unchanged with checks; `/ready`, `/live` and `/manifest` byte-equal with and without; the served OpenAPI component keeps every property it had; a mounted node reports it while the multi-node root `/health` stays `{status, nodes}`; apps built through `create_authed_workflow_node_app` and `mount_workflow_node` serve it; the served OpenAPI schema gains an optional nullable `app_version`; source-text parity pins that the TypeScript schema declares `app_version` optional and reads the same variable name
    — **Why:** acceptance criterion 2 names SDK tests; the parity pins keep the two stacks on one name
    — **Done when:** the new file passes and the full Python suite passes with `PYTHONPATH` on the worktree
    — **Consumers affected:** CI `lint-and-test`
    — **Done:** Added python/tests/test_health_app_version.py (14 cases at this commit: unconfigured keys and bytes, supplied order and bytes, three blank values, trimming, per-request read, three status cases, `/live` `/ready` `/manifest` byte-equal, served OpenAPI properties, mounted node with unchanged root, bootstrap factories); full Python suite 2259 passed with `PYTHONPATH` on the worktree (ruff clean); files: python/tests/test_health_app_version.py; fixes: one assertion of mine (the served document sorts keys inside `examples`)
- [ ] **3.4** Commit Phase 3 as `feat(health): optional app_version in the Python node health response`
    — **Why:** one reversible concern: the Python side of the field
    — **Done when:** `git show --stat HEAD` lists the two Python source files, the new test file and this PLAN only
    — **Consumers affected:** none

### Phase 4: TypeScript mirror
- [x] **4.1** Add `app_version: z.string().optional()` to `WorkflowNodeHealthResponseSchema` (`.optional()` outermost, no transform); in the `/health` handler read `process.env.CANVASTEKK_APP_VERSION` at request time, trimmed, empty as unset, and emit the key only when resolved, after `version`; `CreateNodeAppOptions` is unchanged
    — **Why:** the two SDKs are one contract in two languages; an unset value must leave every existing response byte-identical
    — **Done when:** `tsc --noEmit` passes; an unset variable serves `/health` with today's four keys; a set variable serves five keys in the Python order; one app answers differently before and after the variable changes
    — **Consumers affected:** every TypeScript node host (no call-site change); `createMultiWorkflowNodeApp`
    — **Done:** Added `app_version: z.string().optional()` to `WorkflowNodeHealthResponseSchema`; the `/health` handler reads `process.env.CANVASTEKK_APP_VERSION` on each request, trimmed, blank as unset, and emits the key only when resolved; `CreateNodeAppOptions` is unchanged; `tsc --noEmit` exits 0; files: typescript/src/node-execution-response.ts, typescript/src/workflow-node-app.ts; fixes: none
- [x] **4.2** Add `typescript/tests/app-health-version.test.ts` (the Phase 3 cases) and `typescript/tests/workflow-node-health-fixture.ts`, a typed health literal without `app_version`, listed in `tsconfig.tests.json`
    — **Why:** vitest does not type-check, so the inferred type's optional key needs a compile-time pin (the #371 lesson)
    — **Done when:** vitest passes the new file; `tsc -p tsconfig.tests.json` passes the fixture
    — **Consumers affected:** CI `typecheck-test-build`
    — **Done:** Added typescript/tests/app-health-version.test.ts (13 cases: unconfigured keys and bytes, supplied order and bytes, three blank values, trimming, per-request read, three status cases, `/live` `/ready` `/manifest` byte-equal, the schema parse, a mounted node with the unchanged root) and typescript/tests/workflow-node-health-fixture.ts listed in tsconfig.tests.json; the fixture fails TS2741 when `app_version` is made required and passes when restored; the source-text parity pin was added to python/tests/test_health_app_version.py; vitest 1261 passed and 1 skipped of 1262, `tsc -p tsconfig.tests.json` 0, eslint 0, tsup build 0; files: typescript/tests/app-health-version.test.ts, typescript/tests/workflow-node-health-fixture.ts, typescript/tsconfig.tests.json, python/tests/test_health_app_version.py; fixes: one unused import caught by eslint
- [ ] **4.3** Commit Phase 4 as `feat(health): TypeScript mirror of the optional app_version`
    — **Why:** one reversible concern: the TypeScript side of the field
    — **Done when:** `git show --stat HEAD` lists the two TypeScript source files, the two new test files, `tsconfig.tests.json` and this PLAN only
    — **Consumers affected:** none

### Phase 5: Consumer contract in the release compatibility gate
- [x] **5.1** Add `body_keys_exact` to `release-verify/contract_fixtures.py`: the JSON body's key set must equal the listed set (order-free); record the observed sorted key list so a later key-set change is a `CONTRACT_CHANGE` between releases
    — **Why:** subset pins cannot see an added key, so "no version supplied keeps today's shape" is unprovable across releases without an exact key-set pin
    — **Done when:** unit cases in `python/tests/test_release_verify.py` show equal sets pass, an extra key fails, a missing key fails and a non-object body fails; a candidate that adds a key on a passing baseline yields a fatal `REGRESSION`
    — **Consumers affected:** `runner.py`, `compare.py` (both read `observed`); the release lane
    — **Done:** Added `body_keys_exact` to release-verify/contract_fixtures.py (validated by `load_suite`, recorded as the observed sorted key set) and an optional per-config `auth` that runner.py reads (the defaults keep the two existing configs' behaviour); unit cases: equal sets pass in any order, an extra key fails, a missing key fails, array and non-JSON bodies fail, malformed pins and an unknown auth are rejected; comparator cases built from real bodies: an unconfigured `/health` that gains or loses a key is a fatal `REGRESSION` on both languages and the same body on both releases passes; five mutations of the new logic each fail at least one test; files: release-verify/contract_fixtures.py, release-verify/runner.py; fixes: none
- [x] **5.2** Extend the fixture suite: `body_keys_exact` on `health-probe` (`status`, `node_id`, `version`, `checks`); a third config `appversion` (the `guarded` environment plus `CANVASTEKK_APP_VERSION=9.9.9`) with case `health-app-version` pinning status 200, the value and the five-key set
    — **Why:** acceptance criterion 2 names consumer contract tests; this suite compares the candidate against the previously published release over real HTTP from installed artifacts
    — **Done when:** the suite loads (28 cases become 29, 2 configs become 3); `python/tests/test_release_verify.py` passes; `release-verify/README.md` states the new expectation, config and counts
    — **Consumers affected:** CI `release-verify.yml`; the release lane (one more boot per leg)
    — **Done:** Fixture suite is schema 2 with 29 cases and 3 configs: `body_keys_exact` on `health-probe` (the four unconfigured keys), config `appversion` (the `guarded` environment plus `CANVASTEKK_APP_VERSION=9.9.9`, `auth: api-key`) with case `health-app-version`; the comparator test built from real bodies shows the older baseline failing that pin and the candidate passing it as `IMPROVEMENT` on both languages with verdict `pass`; release-verify/README.md documents the expectation, the config and the counts; files: release-verify/fixtures/http-contract-cases.json, python/tests/test_release_verify.py, release-verify/README.md; fixes: none
- [ ] **5.3** Commit Phase 5 as `test(release-verify): exact health key-set pins and the supplied app version`
    — **Why:** one reversible concern: the compatibility gate's fixtures
    — **Done when:** `git show --stat HEAD` lists `contract_fixtures.py`, the fixture JSON, `test_release_verify.py`, `release-verify/README.md` and this PLAN only
    — **Consumers affected:** none

### Phase 6: Documentation
- [x] **6.1** Document the field where its readers look: `CANVASTEKK_APP_VERSION` in the deployer table of `examples/deployment/README.md`; the variable and the supplied body beside the health response in `python/README.md` and `typescript/README.md`; a short "Deployed app version in health" note in `docs/EXTERNAL-AUTHOR-GUIDE.md`; one pointer sentence in the root `README.md` beside "Cutting a release" naming the in-repo tagger decision
    — **Why:** a host cannot supply a value it cannot find, and the root README is swept in the same change by repo convention
    — **Done when:** every name and snippet in the new text exists in both SDKs (the snippets run); the grep over the five files finds each entry
    — **Consumers affected:** node authors; deployers
    — **Done:** Added the deployer row to examples/deployment/README.md; a "Deployed App Version in Health" section with a runnable snippet in python/README.md and typescript/README.md (plus the environment-table row there); "Report the deployed version" in docs/EXTERNAL-AUTHOR-GUIDE.md; one sentence under "Kubernetes Health Probes" and two paragraphs under "Cutting a release" ("Exact tag and SHA", "One tagger, in this repository") in README.md; both snippets were run against the quickstart node over real HTTP (uvicorn on 8001, node on 8000 through `createWorkflowNodeApp`) and the served body equals the documented line; files: README.md, python/README.md, typescript/README.md, examples/deployment/README.md, docs/EXTERNAL-AUTHOR-GUIDE.md; fixes: the TypeScript snippet was rewritten onto `createWorkflowNodeApp` after the first draft did not start (the README's own quickstart calls the async `createApp()` and exports a Promise; pre-existing, not changed here)
- [ ] **6.2** Commit Phase 6 as `docs(health): document CANVASTEKK_APP_VERSION`
    — **Why:** docs ride their own commit so they can be dropped or cherry-picked alone
    — **Done when:** `git show --stat HEAD` lists the five documentation files and this PLAN only
    — **Consumers affected:** none

### Phase 7: Verification and handoff
- [ ] **7.1** Snapshot-diff the unconfigured routes through the `origin/dev` package and the branch (Python in-process against a base extract; TypeScript against the `tsup` build of a base extract): raw bodies of `/health`, `/ready`, `/live`, `/metrics`, `/manifest` and the served OpenAPI document
    — **Why:** "preserve health behaviour when no version was supplied" says "today's bytes"; tests written after the change only show the new tree passing
    — **Done when:** after the harness proves path-independence (a base copy against a second base copy is identical), base and branch differ only in the OpenAPI document, which gains `app_version`
    — **Consumers affected:** none (evidence only)
- [ ] **7.2** Run `release-verify/runner.py --self-check-incompatibility` with a candidate built from the branch against the latest published release
    — **Why:** this is the publication gate's own verdict on consumer compatibility, run before a release depends on it
    — **Done when:** the verdict is `pass`; `health-app-version` reports `IMPROVEMENT` on both languages (baseline lacks the field, candidate serves it); no `REGRESSION`, `CONTRACT_CHANGE` or `EXPECTATION_UNMET`; the self-check fails the injected incompatibility
    — **Consumers affected:** the PR's `release-verify` job; the release lane
- [ ] **7.3** Verify a Python node host locally: export `canvastekk-workflow-nodes` `apps/python` at its `origin/dev` into scratch, install the candidate wheel built from the branch in place of its pinned release, boot the gateway and read `/health` and a mounted node's `/health` with and without `CANVASTEKK_APP_VERSION`, then invoke one mounted node
    — **Why:** acceptance criterion 3 asks for install and health with an existing Python node host; what cannot run locally is reported as a concrete blocker
    — **Done when:** the gateway boots on the candidate wheel; the mounted node's health carries `app_version` only when the variable is set; one `/execute` answers `pass`; or the report names the exact failing step
    — **Consumers affected:** none (evidence only)
- [ ] **7.4** Verify a TypeScript consumer locally: export `canvastekk-ifc-service-app` `apps/node` at its `origin/dev` into scratch, install the candidate tarball in place of its pinned release, run its typecheck and its `/health` tests, then boot its app and read `/health` with and without the variable
    — **Why:** acceptance criterion 3 asks the same for a TypeScript consumer
    — **Done when:** typecheck and the three health test files pass against the candidate; the served `/health` carries `app_version` only when the variable is set; or the report names the exact failing step
    — **Consumers affected:** none (evidence only)
- [ ] **7.5** Check the engine proxy contract read-only: validate both health shapes through the engine's `NodeHealthResponse` at its `origin/dev` and confirm the additive key passes through and the unconfigured shape validates as before
    — **Why:** the engine is the consumer between the node and the frontend; its model is the contract a paraphrase could drift from
    — **Done when:** `extra_fields` contains `app_version` for the supplied shape and is empty for the unconfigured shape
    — **Consumers affected:** none (evidence only)
- [ ] **7.6** Run the ticket exit gate with the CI commands and record the memo under `## Trace`; the Phase 7 ticks and the memo ride the next PLAN-touching commit, never an amend
    — **Why:** the exit gate is full and unconditional; a memo cannot cite the commit that carries it
    — **Done when:** ruff, pytest, both tsc runs, eslint, vitest, the tsup build, `scripts/pack-test.sh`, the skill-mirror `diff -r`, actionlint with shellcheck, `check_action_pins.py` and `check_release_contract.py` exit 0; `## Trace` carries the `GATE <short-sha> tier=full` line
    — **Consumers affected:** the PR's gate citation

## Technical Notes
- Publisher decision: this repository is public and the org workflow repository is private. GitHub's reference states that a `public` caller reaches only `public` workflow repositories (same-repository calls aside); the earlier switch attempt (#349, commit `a8c9c5a`) failed post-merge with zero jobs (run 46869926843) and was restored byte-for-byte by #350. The dependency betekk-gha#301 is delivered (`v1.34.0` at `d45b5412`, its `release_label_on_dev` mode matches this repo's tagger) but cannot be called from here. Nothing in this plan switches the publisher.
- "Thin compatible": the in-repo tagger keeps the labelled-release contract — inputs `tag_prefix`, `cliff_config`, `runner_pool`; outputs `new_tag`, `new_version`, `is_release`; intent from one label lookup of the merged `dev` PR at the exact merge SHA, failing closed. A switch is one `uses:` line plus `release_label_on_dev: true`, allowed only once the callee is public or this repository is private.
- Field name: the existing `version` is the node's manifest version; the deployed application's version is a separate key, `app_version`. Free-form text as supplied (bare semver, a `v` tag or a date-sha build stamp), trimmed, never validated.
- Supply: one path, `CANVASTEKK_APP_VERSION`, read in the `/health` handler at request time, trimmed, empty or whitespace-only unset. This is the existing precedent for an environment-derived wire field (`/manifest` reads `CANVASTEKK_NODE_ENV` there for `mode`), and the deployed application's version is a property of the process, so no per-node argument exists: the canonical host mounts handler-built apps it never constructs, and an argument could not reach them without editing every handler. Namespaced like every other SDK variable and unused in every sibling repository (grepped 2026-12-05); a host's deploy wiring carries `APP_VERSION` into it.
- Omission mechanism: the `/health` route sets `response_model_exclude_none=True` (the only nullable field on the model is `app_version`). A wrap `model_serializer` returning a dict kept the wire right but made FastAPI 0.162.4 serve `WorkflowNodeHealthResponse` as `{"type": "object", "additionalProperties": true}`, and annotating the serializer `-> Self` crashed schema generation; both shown by a probe against the installed FastAPI before any test was written to the serializer design.
- Scope: the per-node `/health` response in both SDKs, which is also what each mounted node serves in a multi-node app. The multi-node root `/health` (`{status, nodes}`) reports no per-node data and is unchanged; no sibling repository calls that factory.
- Consumer compatibility: the engine's proxy model is `extra="allow"`, so `app_version` reaches the frontend without an engine change. The engine's probes never read the `/health` body.
- Fixture semantics: on the current release as baseline, `health-app-version` fails on the baseline (no field) and passes on the candidate, which `compare.py` reports as `IMPROVEMENT` (info, non-fatal). From the next release on, both pass and any drift in the value or key set is a `CONTRACT_CHANGE`.
- Documented defaults for acceptance criterion 3 (the ticket names no host or consumer): Python node host = canvastekk-workflow-nodes (the canonical host, blocked by this ticket); TypeScript consumer = ifc-service-app `apps/node` (serves SDK `/health`). "Before calling the SDK cutover complete" is read as a deployed check: this change proves install and health locally against candidate artifacts and leaves the criterion open for the authorized release and the consumers' pin bumps.
- No version bump and no `CHANGELOG.md` edit: git-cliff writes the changelog and the release stamps the version.
- Sidecar name is consumer-visible and unchanged: the `.whl.sha256` file lists `dist/<wheel>` as its path (the release lane computes it from `python/`), and the release-verify runner reads the first token.

## Dependencies
- betekk/betekk-gha#301 (closed; delivered as `v1.34.0`): read for contract parity only, not consumed by this repository.
- Downstream, in order: canvastekk-workflow-nodes#812 (blocked by this ticket) sets `CANVASTEKK_APP_VERSION` or passes `app_version` and bumps its wheel pin; ifc-service-app bumps its tarball pin; frontend-nextjs bumps its tarball pin.
- The live half of acceptance criterion 3 waits on the next authorized SDK release.

## Risks & Mitigation
- **A supplied value changes an unconfigured response** → the key is omitted by the `/health` route in Python and by object construction in TypeScript, pinned by exact-key-set tests in both SDKs, the fixture suite and the 7.1 snapshot diff, which also covers the served OpenAPI document.
- **A consumer rejects the new key** → the engine proxy is `extra="allow"` (inspected at `origin/dev`); the release compatibility gate compares the candidate against the published release over HTTP before anything is uploaded.
- **A contract pin is too brittle for routine workflow edits** → it pins behaviour (gate expression, names, order), not formatting; a deliberate change updates the pin in the same PR, and the mutation check (2.3) proves each pin can fail.
- **The exact-SHA assertion breaks a recovery re-run** → it applies to `push` events only; dispatch re-runs keep today's behaviour, shown by the 1.3 dry-run.
- **A TypeScript typed literal gains a required key** → `app_version` is `.optional()` with no transform; `workflow-node-health-fixture.ts` compiles a literal without it under `tsc -p tsconfig.tests.json`.
- **A consumer gate strict on SDK warnings turns red** → this change adds no warning; the handler reads one variable silently.

## Trace

- Step 5 (re-validation, 2026-12-05): the ticket is unchanged against `origin/dev` `d366a9c` (v1.19.1). Four deltas for the main session to relay: cross-repo reuse is unavailable (public caller, private callee), so the ticket's fallback branch applies; the existing `version` key is the node's manifest version, so the deployed version ships as a separate `app_version` key; the dependency betekk-gha#301 is delivered but not consumable here; the deployed half of acceptance criterion 3 cannot be proven before an authorized release and stays open.
- Step 6b: no `docs/brd/` or `docs/srs/` drafts exist; nothing linked.
- Step 7 (plan review, inline, 2026-12-05): requirements detection gate ran the interrogation route on acceptance criterion 3 (no verifiable predicate: it names no host or consumer and does not say local or deployed); this session has no question channel, so the defaults are documented under Technical Notes and the questions go to the main session. Architecture review selected (cross-module nodes) and run in-session against the map: one Major finding, applied before this PLAN's first commit — the draft added an explicit `app_version` / `appVersion` argument beside the variable (a speculative second supply path); the `/manifest` `mode` field is the precedent for an environment-derived wire field (`workflow_node_app.py:542`, `workflow-node-app.ts:244`, read at request time), and the canonical host mounts handler-built apps it never constructs with arguments, so the draft now reads the variable in the handler only. Consumer traversal: engine proxy model and probes, frontend import surface, ifc-service-app `apps/node`, workflow-nodes `apps/python`, five sibling `create_workflow_node_app(` call sites (all `node` plus keywords), and the release-verify runner; none reads a fixed `/health` key set. UI/UX review not selected (no frontend signal). Blast-radius ladder, before implementation: the one safety fact — a process without the variable serves today's `/health` bytes — will rest on the model-level omission (Phase 3), the exact-key-set tests (3.3, 4.2), the fixture pins (5.2) and the 7.1 snapshot diff.
- Release workflow audit (before planning, read-only): last 14 Release runs on `dev` — the publish job ran (`success`) only for release-labelled merges and was `skipped` for every unlabelled merge (`484a822`, `572b1ab`, `cb089b4`, `8d3167c`, `52a0371`, `ca7806c`, `8b8b5ed`); v1.19.1's tag resolves to its labelled merge `a4f71e3`; its assets are the wheel, the sidecar, the tarball and the two report files, and the wheel checksum matches the sidecar.
- Step 4 note: the main checkout has a `.codegraph/` index, but no CodeGraph tool is callable in this session, so the index was not built here and every traversal below is grep-based (the skill's documented fallback); `.codegraph/` is gitignored either way.
- Step 4 note: GitHub issue — the start transition is a no-op; the ticket stays open through this run (push, PR and close stay with the main session).
- LOG, Phase 3 (2026-12-05): step 3.1 was replanned before implementation finished. The draft used the manifest's wrap `model_serializer` to omit an unset `app_version`; a base-vs-branch comparison of the served OpenAPI document (run from a neutral directory with `python -P` after a first attempt imported the worktree package for both trees) showed the branch serving `WorkflowNodeHealthResponse` as `{"type": "object", "additionalProperties": true}` while the base listed all four properties. A probe on FastAPI 0.162.4 / pydantic 2.14.1 compared three mechanisms: the route flag keeps every property and omits the key; the wrap serializer returning a dict erases the properties; the wrap serializer annotated `-> Self` raises `LookupError` in schema generation. The route flag is used, and the served schema is pinned by a test.
- LOG, Phase 2 (2026-12-05): the 2.3 mutation check found three gaps in the first draft of the contract check (asset and package names pinned as "appears in the job"); they are now pinned on the upload and install commands. The surviving mutation harness was then promoted into `python/tests/test_check_release_contract.py` (new step 2.5), following `test_check_action_pins.py`.
