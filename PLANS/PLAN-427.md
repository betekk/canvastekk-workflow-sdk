# PLAN: TypeScript nodes leave `/hook` out of the default contract; the release check compares the default contract across languages

**Branch**: feat/427
**Issue**: https://github.com/betekk/canvastekk-workflow-sdk/issues/427
**Base**: dev

## Acceptance Criteria

From ticket #427 and the orchestrator's guidance:

- [x] AC1: Red on `dev` first — a TypeScript node with no `hook()` serves a `/manifest` whose `contract.routes` omits `/hook`.
- [x] AC2: A TypeScript node with a `hook()` override lists `/hook`, and `POST /hook` answers non-501.
- [x] AC3: An explicitly declared contract is served unchanged.
- [x] AC4: The release-verify parity check compares the Python and TypeScript default contracts for a hook-less node and for a hooked node, and it fails on the base.
- [ ] AC5 (ticket): A patch release, its version noted on the ticket — a post-merge follow-up by the orchestrator (a separate `chore(release)` pull request); not claimable before merge, and nothing in this PLAN publishes.

## Dependency & Consumer Map

| Node (file/module) | Depends on (must precede) | Consumers (who depends on this) | Change risk |
|---------------------|---------------------------|---------------------------------|-------------|
| `release-verify/fixtures/http-contract-cases.json` (`manifest-plain-routes` :96-122, `manifest-hooked-routes` :140-150, `hook-no-override` :346-359) | — | `runner.py` (four legs), `compare.py`, `report.py`; CI `release-verify.yml` (pull-request gate) and `release.yml` (publish job); `python/tests/test_release_verify.py` | med — a shared pin that the published TypeScript baseline fails: an `IMPROVEMENT`, never fatal |
| `release-verify/known_exceptions.json` (:6-11, the `ts-hook-declared-but-501` entry) | the fixture | `compare.py` (`exceptions_index`), `report.py`, `runner.py` run metadata | low — the list empties; the mechanism stays for the next tracked issue |
| `release-verify/compare.py` (:18, :32 docstrings), `report.py` (:7 docstring), `README.md` (:23, :33, :39) | — | maintainers; the job summary CI prints | low — text only |
| `release-verify/runner.py` (:856-874, the self-check) | the fixture, `compare.py` | `release-verify.yml`, `release.yml` (both pass `--self-check-incompatibility`) | low — two injections join an existing self-check |
| `typescript/src/workflow-node-manifest.ts` (`SDK_SERVED_CONTRACT_ROUTES` :317-325, `effectiveContract` :332-334; new `DEFAULT_HOOK_BRAND`, `stampedContract`) | — | `workflow-node-app.ts:263`; `workflow-node-base.ts:11` and `:662`; `workflow-node-registry.ts`, `cli.ts`, `index.ts:15-36`; 14 test files import the module | med — contract stamping; the two existing exports stay byte-identical |
| `typescript/src/workflow-node-base.ts` (`hook` :796-798) | the brand in the manifest module (already imported at :11) | every `WorkflowNodeBase` subclass in the node repositories; `index.ts:103` | low — one `defineProperty`; `hook()` keeps its behaviour |
| `typescript/src/workflow-node-app.ts` (`/manifest` :243-280, `/hook` :282-294) | `stampedContract` | readers of `GET /manifest`: the engine's registration conformance probe (engine #658), authors who export a manifest for `ctk register`; `express.ts:13`, `bootstrap.ts:14`; `createMultiWorkflowNodeApp` (same file, one app per node) | high — the wire fix; changes what every default-contract TypeScript node advertises |
| `typescript/scripts/pack-test.sh` | the built tarball | `ci-typescript.yml` ("Pack + install-without-express smoke") | low — a with-express section after the no-express assertions |
| `typescript/tests/app.test.ts`, `base-node.test.ts`, `workflow-node-manifest.test.ts` | the two source modules | vitest | low |
| `docs/decisions.md`, `AGENTS.md`, `typescript/README.md`, the bundled skill and its `.agents/skills` mirror | — | maintainers, agents, node authors; `ci-python.yml` skill-mirror guard | low |

Cross-module consumers: **yes**. Every TypeScript node repository that bumps its SDK pin serves a different default contract afterwards, and the engine refuses a same-version re-registration whose data changed (`NodeVersionImmutabilityError`, HTTP 409; engine `dev @ 529fe5d49`, `fastapi_app/core/exceptions.py:680-696`, `core/node_registry.py:1160-1165`). Those nodes publish a higher version when they adopt it.

Classified, deliberately unchanged:

- `effectiveContract` and `SDK_SERVED_CONTRACT_ROUTES`: Python's `effective_contract` (`workflow_node_manifest.py:430-442`) is likewise whole since #139, and the two other readers (`workflow-node-base.ts:662`, the registry and CLI imports) read `capabilities` or nothing from it.
- The `/hook` route and its 501: both runtimes keep the stub mounted.
- `buildWorkflowNodeRegistryPayload` (`workflow-node-registry.ts:140-141`) and its Python twin (`workflow_node_registry.py:371-372`): both forward a declared contract only.
- `release-verify/reports/`: a committed snapshot of the #346 run at `752fc8c`, never refreshed by #389, #395, #399 or #417.
- `python/README.md`: no sentence in it about the served contract becomes false.
- Python `to_openapi()` (`workflow_node_manifest.py:765`): Python-only, see Technical Notes.

## Implementation Phases

### Phase 1: Release verification — the default contract becomes a shared pin

The harness changes first, while the TypeScript adapter is still unfixed, so its failing verdict on this tree is the end-to-end proof that AC4's check catches the bug.

- [x] **1.1** Write the tests first in `python/tests/test_release_verify.py`: a hook-less node whose TypeScript legs advertise `/hook` fails the check; the fix measured against the published release is an improvement plus a convergence and passes; a hooked node that loses `/hook` is a regression; two suite guards (the two default-contract cases carry no per-language overlay or divergence marker and pin the full route lists; no shipped exception covers them); and rewrite the five tests that lean on the shipped exception to use a synthetic exceptions document, so the comparator's exception mechanism stays covered
    — **Why:** a parity check that already passes on `dev` proves nothing; the red run must be on record before the pin moves, and the old tests would otherwise pin the retired exception
    — **Done when:** on the unmodified tree seven tests fail for the stated reasons (the advertising case returns `pass`; the improvement case is a fatal known-exception drift under the old per-language pin; the two suite guards find the overlay and the exception entry, and the shared body carries no contract pin; the all-green test still sees `KNOWN_EXCEPTION_PINNED`; the report test still finds the exception listed), the hooked regression test and the synthetic-exception tests pass, and nothing else in the file fails; after 1.2 every test in the file passes
    — **Consumers affected:** the harness's comparison contract (`release-verify.yml`, the `release.yml` publish job)
    — **Done:** seven tests red on the unmodified harness, each for its stated reason (verdict `pass`; the fixed candidate classified as a known-exception drift; `carries a per-language pin`; `KeyError: 'contract'`; the entry covers both cases; `KNOWN_EXCEPTION_PINNED` listed; the report lists the exception), 51 passing; files: python/tests/test_release_verify.py; fixes: the first red run left every other case without an outcome, so two tests failed on `LEG_UNAVAILABLE` — red for the wrong reason; the helper now fills the other cases green and the reasons were re-read

- [x] **1.2** Make the default contract a shared pin: move the six-route list into `manifest-plain-routes`'s shared body and delete its `expect_by_language` overlay and `known_divergence` marker; drop the inert `known_issue` marker from `hook-no-override` (no harness code reads that key); rewrite both descriptions; remove the `ts-hook-declared-but-501` entry from `known_exceptions.json`; take the retired tracker reference out of the `compare.py` and `report.py` docstrings and rewrite the three `release-verify/README.md` passages
    — **Why:** AC4 — the harness has encoded the bug as an intention since #346; the comparator skips cross-language detection for any case with an overlay or a divergence marker (`compare.py:196`), so the pin must be shared for the comparison to run
    — **Done when:** every test in `test_release_verify.py` passes; a grep for the retired tracker reference and the retired exception id over `release-verify/` finds them only under the committed `reports/` snapshots (intent: no harness text still describes the split as known); `ruff check` over the CI paths is clean
    — **Consumers affected:** `release-verify.yml` (the candidate TypeScript leg now fails this pin until Phase 2 lands; the published baseline fails it until the next release)
    — **Done:** the six-route list is the shared pin of `manifest-plain-routes`, its overlay and divergence marker and the inert `known_issue` marker are gone, both descriptions rewritten; the exception entry removed; the tracker reference out of the `compare.py` and `report.py` docstrings and the three README passages rewritten; 58 tests passing at this step, the retired names only under `reports/`, `ruff check` clean; files: release-verify/fixtures/http-contract-cases.json, release-verify/known_exceptions.json, release-verify/compare.py, release-verify/report.py, release-verify/README.md; fixes: none

- [x] **1.3** Extend the runner's self-check (`runner.py:856-874`): one table of injected outcomes — the existing Python execution failure, a failed `manifest-plain-routes` on the TypeScript candidate, a failed `manifest-hooked-routes` on the TypeScript candidate — and one pure function that fails each in turn and returns the labels whose doctored run did **not** fail the check; `main` prints one line per injection; add the unit tests for the function
    — **Why:** the flag is what CI runs (`release-verify.yml:65`), so the parity check proves on every run that it bites for both node kinds; the logic is a pure function so it can be tested without a network
    — **Done when:** on the unmodified tree both new tests fail because the runner has no such function; after the change a green suite yields no reported label, and the committed negative fixture (a cases list with the injected case removed, where the comparator cannot fail) is reported; `ruff check` is clean
    — **Consumers affected:** `release-verify.yml`, `release.yml`
    — **Done:** `SELF_CHECK_INJECTIONS` (the Python execution failure and the two default-contract cases on the TypeScript candidate) and `self_check_incompatibilities()`, a pure function returning the labels whose doctored run did not fail; `main` prints one line per injection and exits 1 when any survived (a missing outcome now fails the self-check instead of skipping it); both tests red on the unmodified runner (`no attribute 'self_check_incompatibilities'`), 60 passing after; files: release-verify/runner.py, python/tests/test_release_verify.py; fixes: none

- [x] **1.4** Run the full harness on this tree, with the TypeScript adapter still unfixed
    — **Why:** AC4's "fails on the base" proven end to end on built and installed artifacts, not only in the comparator's unit tests
    — **Done when:** `python3 release-verify/runner.py --self-check-incompatibility --work-dir <scratch> --report-dir <scratch> --keep-work-dir` exits 1; its report carries exactly one fatal finding, `EXPECTATION_UNMET` on `manifest-plain-routes` for typescript, and every self-check line reads OK; `git status` shows no change under `release-verify/reports/` (the runner's default report directory would overwrite the committed snapshots)
    — **Consumers affected:** none (evidence; no commit)
    — **Done:** exit 1 against baseline `v1.27.1` (wheel sha256 verified); 116/116 legs executed, 114 pins passed; exactly one fatal finding, `EXPECTATION_UNMET` on `manifest-plain-routes` for typescript ("unmet on BOTH versions", the served routes still listing `/hook`), beside one `STABLE_DIVERGENCE` warning on that case; both TypeScript legs fail the case and both Python legs pass it; all three self-check lines OK; no change under `release-verify/reports/`; files: none; fixes: the self-check labels were reworded after the run printed "an injected an execution that fails fails the check"

### Phase 2: TypeScript — the served default contract

- [x] **2.1** Write the tests first in `typescript/tests/app.test.ts`: rewrite the D8 pin (:141-149) to expect the default without `/hook`; add a hooked node whose manifest lists `/hook` and whose `POST /hook` answers 200 with the handler's body; add a node declaring a contract with `/hook` and no override, served exactly as declared; in `typescript/tests/base-node.test.ts` add the brand tests, read through `stampedContract`: the base default and an inherited `hook` leave `/hook` out; a prototype-method override and an instance-field override keep it
    — **Why:** AC1 to AC3 — the rewritten pin is the red-first test, and the other four pin behaviour the fix must not change
    — **Done when:** on the unmodified tree the rewritten pin fails because the served routes still list `/hook`, and the brand tests fail at import because the manifest module exports no such names; the hooked and declared tests pass; the R4 per-file `tsc` reports no error for either file
    — **Consumers affected:** `app.test.ts`, `base-node.test.ts`
    — **Done:** on the unmodified source the rewritten pin fails (seven routes served where six are expected) and both brand tests fail with `stampedContract is not a function`; the hooked test (seven routes, `POST /hook` 200 with the handler's body) and the declared-contract test pass, 61 passing in the two files; files: typescript/tests/app.test.ts, typescript/tests/base-node.test.ts; fixes: none — the R4 clause is evaluated at 2.3 (see the Trace)

- [x] **2.2** Extend `typescript/scripts/pack-test.sh` with a with-express section after the no-express assertions: install `express` into the scratch install, then for ESM (`dist/index.js` + `dist/express.js`) and CommonJS (`dist/index.cjs` + `dist/express.cjs`) boot a hook-less node and a hooked node from the installed tarball and read `/manifest` and `POST /hook`
    — **Why:** the published CommonJS bundle holds two copies of every SDK module (Technical Notes), so the property that decides this fix exists only in the installed artifact, where `vitest` cannot look
    — **Done when:** run against the unfixed source (before 2.3) the new section fails because the installed hook-less node lists `/hook`; after 2.3 it passes and the script still ends with exit 0
    — **Consumers affected:** `ci-typescript.yml`
    — **Done:** on the unfixed source the script exits 1 in the new section (the ESM hook-less node serves seven routes, `/hook` included) with the earlier sections green; on the fixed source it exits 0 and prints the line for both formats; files: typescript/scripts/pack-test.sh; fixes: none

- [x] **2.3** Implement the fix: in `workflow-node-manifest.ts` add `DEFAULT_HOOK_BRAND` (a registry symbol) and `stampedContract` (`effectiveContract`, minus `/hook` when the manifest rides the default and `hook` is the base stub; a declared contract returned as is; the predicate that reads the brand stays module-private, since no consumer outside the module needs it); in `workflow-node-base.ts` brand `WorkflowNodeBase.prototype.hook` after the class; in `workflow-node-app.ts` stamp `stampedContract(def, node.hook)` and update the two route comments; add the `stampedContract` unit tests to `workflow-node-manifest.test.ts` and the two-copies test to `app.test.ts` (`vi.resetModules()`, then a node on the first module copy served through a freshly imported adapter)
    — **Why:** the port of the Python serving-time stamp (`workflow_node_app.py:575-580`); the brand rather than an identity check because the CommonJS entry gives the adapter a second copy of the base class
    — **Done when:** the tests of 2.1 and 2.2 pass; the two-copies test fails on an identity implementation (shown by the experiment in Technical Notes) and passes here; `tsc --noEmit`, eslint, vitest and `npm run build` are green; the R4 per-file `tsc` reports no new error on the three edited test files; the diff leaves `SDK_SERVED_CONTRACT_ROUTES` byte-identical and `effectiveContract`'s code unchanged (only its doc comment now points at `stampedContract`)
    — **Consumers affected:** every `GET /manifest` reader (the Consumer Map's cross-module row)
    — **Done:** `DEFAULT_HOOK_BRAND` (a registry symbol), a module-private `isDefaultHook`, and `stampedContract` in the manifest module; the base brands its default `hook()` after the class; the adapter stamps `stampedContract(def, node.hook)` and the two route comments say what is served; four `stampedContract` unit tests, two brand tests read through it, and the two-copies test; 130 tests green in the three files, `tsc --noEmit` and eslint clean, `npm run build` green through the pack smoke and the harness, R4 at the `dev` counts (14, 52, 0); files: typescript/src/workflow-node-manifest.ts, typescript/src/workflow-node-base.ts, typescript/src/workflow-node-app.ts, typescript/tests/app.test.ts, typescript/tests/base-node.test.ts, typescript/tests/workflow-node-manifest.test.ts; fixes: the `Function` cast (TS2352) and two new per-file errors in `app.test.ts` (TS2322, TS2729)

- [x] **2.4** Run the full harness on the fixed tree (same command as 1.4)
    — **Why:** proves the installed candidate now serves the shared pin while the published baseline still does not, and that the comparator classifies that as non-fatal
    — **Done when:** the command exits 0; the findings for `manifest-plain-routes` are `IMPROVEMENT` for typescript and `CONVERGENCE`, with no fatal finding; the evidence matrix shows `ts/baseline` failing that case and `ts/candidate` passing it; every self-check line reads OK
    — **Consumers affected:** none (evidence; no commit)
    — **Done:** exit 0 against baseline `v1.27.1`; 116/116 legs executed, 115 pins passed; verdict PASS (0 fatal, 0 warnings, 2 info): `CONVERGENCE` and `IMPROVEMENT` for typescript, both on `manifest-plain-routes`; `ts/baseline` is the only failing cell of the matrix and `ts/candidate` passes; the case is in neither divergence list and the report says "Known baseline exceptions: None."; all three self-check lines OK; no change under `release-verify/reports/`; files: none; fixes: none

### Phase 3: Docs and memory

- [x] **3.1** Add a dated decision entry at the top of `docs/decisions.md` (a served contract names only routes the node can answer: the stamp, the brand, why the alternatives were rejected) and rule R8 in `AGENTS.md` (an adapter never identifies a node method by identity with an imported class: the CommonJS bundle duplicates every module, so brand the function or ask the instance, and name the two-copies test and the pack smoke as the guards)
    — **Why:** the choice has a reason worth keeping: Python fixed its own side in #139 and the harness then pinned the remaining split as a known exception (#346), which is how a half-fix survives; and the bundle-duplication lesson must apply to every future adapter edit
    — **Done when:** the entry sits above the previous newest and carries `Created: 2026-12-19`; `AGENTS.md` carries R8 naming the brand, the two-copies test and `scripts/pack-test.sh`
    — **Consumers affected:** maintainers and agents working in this repository
    — **Done:** the decision entry at the top of `docs/decisions.md` (the stamp, the brand, the consequence for nodes registered under the old default, three alternatives with their reasons); rule R8 in `AGENTS.md` naming the brand, the two-copies test and the pack smoke; files: docs/decisions.md, AGENTS.md; fixes: none

- [x] **3.2** Move the shipped text with the behaviour: the `/hook` row of the endpoint table in `typescript/README.md:173` and of the bundled skill table (`canvastekk-workflow-sdk-assistant/SKILL.md:136`), in both copies (`.agents/skills/` and `python/canvastekk_workflow_sdk/data/skills/`)
    — **Why:** R2 — these two rows are the only shipped text that tells an author what `POST /hook` does; after this change the route is also left out of the served contract until `hook()` is overridden, which is what makes such a node registrable
    — **Done when:** `diff -r .agents/skills python/canvastekk_workflow_sdk/data/skills` prints nothing; both rows name the served contract; a grep for the two new symbol names over the root and package READMEs and `docs/` hits only the places this PLAN adds (intent: every doc that names the mechanism landed in this change)
    — **Consumers affected:** readers of the TypeScript README; agents that load the bundled skill
    — **Done:** both rows say the route is 501 and left out of the served contract until `hook()` is overridden; the mirror guard prints nothing; the two symbol names reach the READMEs and `docs/` only through the decision entry; files: typescript/README.md, .agents/skills/canvastekk-workflow-sdk-assistant/SKILL.md, python/canvastekk_workflow_sdk/data/skills/canvastekk-workflow-sdk-assistant/SKILL.md; fixes: none

## Technical Notes

**What `dev` serves today** (read at `c14d2e4`): `SDK_SERVED_CONTRACT_ROUTES` lists seven routes (`workflow-node-manifest.ts:317-325`), `effectiveContract` returns it for a manifest without a declared contract (:332-334), the adapter stamps it on `/manifest` (`workflow-node-app.ts:263`), and `POST /hook` answers 501 (:283-288). The test at `typescript/tests/app.test.ts:141-149` pins that list, bug included.

**Where Python fixed it, and what this port mirrors:** at the serving point, not in `effective_contract`. `workflow_node_app.py:575-580` drops `/hook` from the stamped contract when `manifest.contract is None` and `type(node).hook is WorkflowNodeBase.hook`; `effective_contract` (`workflow_node_manifest.py:430-442`) still returns the whole default. The ticket locates the fix in `effective_contract`; that is a wording delta, not a stale one. The Python tests to mirror are `TestManifestContractStamping` (`python/tests/test_app.py:1481-1499`).

**Measured — why the port is a brand and not an identity check** (throwaway edit on this worktree, restored; tsup 9.0.0, esbuild 0.28.2): with the adapter value-importing `WorkflowNodeBase` and comparing `node.hook === WorkflowNodeBase.prototype.hook`, a node built on the root entry and served through `./express` reports `identity: true` in ESM (esbuild moves the base class into one shared chunk) and `identity: false` in CommonJS (`index.cjs` and `express.cjs` are each self-contained; the base class is defined once in each). So the literal port passes under `vitest` and for ESM consumers and leaves every CommonJS node advertising `/hook`. The brand travels on the function object, which the node inherited, so it holds across copies; it is a registry symbol because each bundle holds its own copy of the constant too.

**How the harness classifies the pin** (`compare.py`, read): a case with an overlay or a divergence marker skips cross-language detection (:196). With the shared pin, on the unfixed tree both TypeScript legs fail it, so the finding is `EXPECTATION_UNMET` (:269-282; fatal) and the candidate keeps the baseline's split, a `STABLE_DIVERGENCE` warning. On the fixed tree the TypeScript baseline fails and the candidate passes: `IMPROVEMENT` (:258-267; info), and the baseline's split is gone in the candidate: `CONVERGENCE` (:362-370; info).

**Harness run, local** (established by PLAN-339): the runner needs `poetry` on `PATH` and an authenticated `gh`. The poetry on `PATH` is invisible under a throwaway `HOME` (runbooks), so the scratch poetry venv is prepended to `PATH`; `gh` reads its configuration through `GH_CONFIG_DIR`. `--work-dir` and `--report-dir` go to the scratch directory: the default report directory is `release-verify/reports/`. Latest release at authoring time: `v1.27.1` (published 2026-12-19T04:10Z), the baseline every run in this PLAN compares against.

**Commit validation:** the repository configures no commitlint (no `commitlint.config.*`, no `.commitlintrc*`, no `commitlint` key in either `package.json`). Each message is validated from a scratch install with `@commitlint/cli` 21.3.0, `--strict`, against `@commitlint/config-conventional` 21.3.0, the message on stdin.

**Consumer traversal, siblings** (read-only, fetched refs plus the GitHub API; plan review, Step 7): `canvastekk-frontend-nextjs` imports the `workflow-inputs` and check-result subpaths only (no served node); `canvastekk-ifc-service-app`'s TypeScript node (`apps/node/src/node.ts:207-209`, on its checkout and on `origin/dev`) declares a six-route contract without `/hook`, so the default cannot reach it; `canvastekk-cad-service-app`'s `cad-dxf-preflight-node` (`apps/node/index.mjs:6-11`, ESM) overrides no `hook()` and declares no `contract`, so it rides the default and is the node this fix unblocks.

**What a node author sees after upgrading:** `ctk diff` treats `contract` as a metadata key (`workflow_node_manifest_diff.py:26`, `:299-302`), so it reports `metadata 'contract' changed`, and at an unchanged version it adds "publish a higher semver" (:306-307).

**Release mechanics** (`release.yml`, `reusable-release.yml`, README "Cutting a release"; as PLAN-424 recorded): merging to `dev` publishes nothing unless the merged pull request carries the `release` label; practice is a fix pull request with `patch` and a separate `chore(release)` pull request with `release` and `patch`. Expected next: **v1.27.2**, cut by the orchestrator after merge.

**Python-side observation, out of this ticket's scope:** `WorkflowNodeManifest.to_openapi()` (`workflow_node_manifest.py:756-814`) derives its paths from the author's manifest, so it still lists `POST /hook` for a node without an override while `/manifest` omits it. The SDK's own prober (`workflow_node_conformance.py:123`) reads the served `/manifest` and so probes the stamped contract; only the emitted document disagrees. Reported to the orchestrator; not touched here.

## Dependencies

- AC5 is a post-merge follow-up: the orchestrator cuts `chore(release): v1.27.2` after merge. Until a node repository bumps its SDK pin it keeps serving the old default.
- Parent: betekk/canvastekk-tracker#4491. This fix unblocks canvastekk-cad-service-app#15 (`cad-dxf-preflight-node`, to re-register at a higher version).
- Retired tracker exception: betekk/canvastekk-tracker#3745 is the harness's known exception for this bug; closing it is the orchestrator's call after merge.

## Risks & Mitigations

- **A published contract changes on upgrade.** A TypeScript node registered under the old default carries `/hook` in its stored contract; after upgrading it serves a different one, and the engine refuses the same-version re-registration as immutable (HTTP 409). Mitigation: the pull request title and body say plainly that a node bumps its version when it adopts this; release notes are the squash-merge subjects (decisions, 2026-12-01).
- **The identity trap in future edits.** A later refactor back to an imported-class comparison passes every same-copy test. Mitigation: the two-copies unit test, the installed-artifact smoke in both module formats, the harness's shared pin, and rule R8.
- **The published baseline fails the new pin** until the next release becomes the baseline: an `IMPROVEMENT` (info), non-fatal by the comparator; verified by the 2.4 run before the pull request.
- **`vi.resetModules()` in a shared test file** re-evaluates the SDK modules for later dynamic imports; the test keeps its own freshly imported copies in local variables and the file's top-level `app` is built before the reset.
- **An overloaded host times out TypeScript tests** (runbooks): confirm the box, wait for the one-minute load to fall below 50, re-run the unchanged command with `TMPDIR` unset; never raise a timeout.

## Trace

LOG authoring (pre-PLAN, worktree `c14d2e4`): bundling experiment measured — value-imported base class, `node.hook === WorkflowNodeBase.prototype.hook` → ESM `true`, CommonJS `false`; restored, `git status` clean. CodeGraph init soft-skipped: the CLI refuses a directory that is a parent of the throwaway `HOME` the brief requires (rg/grep fallback used).
LOG plan review (architecture, inline, PLAN target): success; 0 Critical, 0 Major, 2 Minor notes — the brand predicate made module-private (applied to 2.1, 2.3 and the map), and a declared-contract-with-`/hook` harness case left as a follow-up. Requirements detection gate: skip (five ACs, each with a pass/fail predicate; one reviewer selected).
LOG REVISE 1.1: the Done-when's count was an authoring estimate (six); the red set is seven once the suite guard is parametrized over both default-contract cases. The first red run was read, not just counted: two tests failed on `LEG_UNAVAILABLE` because the new helper left the other cases without outcomes; fixed before any harness file changed, and the reasons re-read.
LOG Phase 1: full gate — anchor: the release-verification pin that the `release.yml` publish job consumes (a Dependency & Consumer Map node with cross-module consumers).
GATE pre-commit-tree(c23d8dc+phase1) tier=full lint=t(py ruff + ts eslint) typecheck=t(ts tsc --noEmit; R4 n.a — no TypeScript test edited in this phase) build=t(poetry build + npm pack, through the 1.4 harness run on the same sources) unit=t(py 2767 passed; ts vitest 1734 passed) e2e=n.a
GATE 8bd0df1 tier=full lint=t(py ruff + ts eslint) typecheck=t(ts tsc --noEmit; R4 n.a — no TypeScript test edited in this phase) build=t(poetry build + npm pack, through the 1.4 harness run on the same sources) unit=t(py 2767 passed; ts vitest 1734 passed) e2e=n.a — the Phase 1 head of the run recorded above (two commits: the shared pin, then the self-check)
LOG REVISE 2.1: the Done-when's R4 per-file clause cannot hold at this step. The brand tests import a name that exists only once 2.3 lands, so `tsc` on `base-node.test.ts` must error here; the clause is evaluated at 2.3, where this PLAN repeats it. Read from the red run: the brand tests fail with a `TypeError` at call, not a load failure (vitest does not typecheck, so the missing named import arrives as `undefined`).
LOG 2.2 red: `bash scripts/pack-test.sh` on the unfixed source exits 1 in the new section — the ESM hook-less node's served routes list `/hook` (seven where six are expected) — with every earlier smoke section green.
LOG FIX 2.3 (source typecheck): `tsc --noEmit` rejected a `Function` to `Record<symbol, unknown>` cast (TS2352); the predicate now reads the brand through `unknown`, the idiom `workflow-node-app.ts:42` already uses for the auth marker.
LOG FIX 2.3 (R4 per-file, `app.test.ts` 14 → 16 errors, both on new lines): an `as const` contract was not assignable to the contract type (TS2322, a readonly tuple where a mutable array is required), and `...this.manifest` in a field initializer is used before its initialization (TS2729). The constant is typed `WorkflowNodeManifestContract` and the declared node spreads a validated plain manifest. The three edited files are back at their `dev` counts: 14, 52 and 0.
LOG 2.3 mutation check: with the registry symbol replaced by a per-module `Symbol()` for one run of `app.test.ts`, exactly one test fails, the two-copies test (the served list still includes `/hook`), and the 32 same-copy tests pass; restored and re-verified.
LOG Phase 2: full gate — anchor: the served contract every TypeScript node advertises (a Dependency & Consumer Map node with cross-module consumers: the node repositories and the engine's registration).
GATE pre-commit-tree(8bd0df1+phase2) tier=full lint=t(py ruff + ts eslint) typecheck=t(ts tsc --noEmit; R4 per-file, zero new errors on the three edited test files: 14, 52 and 0, as on dev) build=t(ts tsup, dts pass — `npm run build` through the pack smoke and the 2.4 harness; py poetry build through the harness) unit=t(ts vitest 1743 passed; py 2767 passed at 8bd0df1 — python/ and release-verify/ byte-identical since, not re-run) e2e=n.a
LOG commit-message gate (the Phase 2 fix commit): rejected under `--strict` with `footer-leading-blank`, and no commit was made. A wrapped body line began with a date, which the parser reads as a footer starting mid-paragraph. Reworded so no body line starts with a `token:`-shaped fragment; passed on the re-run.
LOG Phase 3: light — docs, a README row and the bundled skill in both copies; no Python or TypeScript source changed. The tests that read the changed text ran.
GATE pre-commit-tree(dcd63d2+phase3) tier=light lint=t(ruff over the CI paths) typecheck=n.a(no source changed) build=- unit=t(the three test files that read the changed text: 12 passed) e2e=n.a
GATE cae5ea7 tier=full lint=t(py ruff + ts eslint) typecheck=t(ts tsc --noEmit) build=t(poetry build + npm run build, both built) unit=t(py 2767 passed; ts vitest 1743 passed) e2e=n.a — ticket exit gate on the final tree
