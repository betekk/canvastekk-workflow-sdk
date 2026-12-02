# PLAN: Compare built Python and TypeScript packages on HTTP (#339)

**Branch**: feat/339
**Issue**: https://github.com/betekk/canvastekk-workflow-sdk/issues/339
**Base**: dev

## Acceptance Criteria

- [x] AC1: Shared HTTP fixtures cover declared routes, valid and invalid
  execution, auth, supported protocol vocabularies, dry-run, response/error
  envelopes, and applicable file/callback behavior; the runner executes them
  against nodes built from release-candidate wheel/tarball contents and
  supported baseline artifacts (v1.13.0 wheel + tgz) over real loopback HTTP
  with safe synthetic inputs and auth. A known incompatible change makes the
  check fail.
- [x] AC2: Fixtures include nodes with and without hook overrides; the known
  default TypeScript `/hook` 501 (advertised-but-stubbed) is tracked
  explicitly via betekk/canvastekk-tracker#3745 — pinned as a known baseline
  exception whose drift fails the check, so it cannot hide a new regression
  and is not fixed here.
- [x] AC3: The release report distinguishes shared wire contracts from
  Python-only authoring features (`CheckNodeBase`, streaming check-result
  reader); deployment cleanup is explicitly not ported to TypeScript.
- [x] AC4: A narrowly scoped workflow/docs change ships the harness; it never
  cuts a release, publishes to existing releases, dispatches releases,
  deploys, or promotes.

## Dependency & Consumer Map

| Node (file/module) | Depends on (must precede) | Consumers (who depends on this) | Change risk |
|---|---|---|---|
| `release-verify/fixtures/http-contract-cases.json` | — | `contract_fixtures.py`, `runner.py`, `tests` | Low (data) |
| `release-verify/known_exceptions.json` | fixture case ids | `compare.py`, `report.py`, `tests` | Medium (fail-closed drift) |
| `release-verify/contract_fixtures.py` | fixtures schema | `runner.py`, `compare.py`, `tests` | Low |
| `release-verify/compare.py` | result records from `contract_fixtures.py` | `runner.py`, `report.py`, `tests` | High (verdict logic) |
| `release-verify/report.py` | `compare.py` outputs | `runner.py`, CI summary, humans | Low |
| `release-verify/nodes/python_handler.py` | installed candidate/baseline wheel | `runner.py` (Python legs) | Medium |
| `release-verify/nodes/ts_handler.mjs` | installed candidate/baseline tarball | `runner.py` (TS legs) | Medium |
| `release-verify/runner.py` | all above | CI workflow, operators | High |
| `python/tests/test_release_verify.py` | fixtures/compare/report modules | Python CI | Low |
| `.github/workflows/release-verify.yml` | `runner.py` | PR gating on dev | Medium (must never trigger releases) |
| `release-verify/README.md`, root README pointer | runner usage | Humans | Low |
| `release-verify/reports/` snapshot | full local run | release evidence trail | Low |

Out of scope (parent/other lanes): `workflow_node_conformance.py` +
`test_conformance.py` (#337), `workflow_node_manifest_diff.py` + diff tests
(#338), `typescript/tests/app.test.ts`. Point Cloud untouched.

## Implementation Phases

### Phase 1: Shared fixture data

- [x] **1.1** Author `release-verify/fixtures/http-contract-cases.json` —
  language-neutral fixture suite (guarded + devmode configs; cases for
  routes, auth, execute success/failure/validation envelopes, protocol
  vocabularies, dry-run supported/unsupported, hook with/without override,
  unknown route, method mismatch, file-input policy block, file download,
  callback progress ping, manifest mode/sdk_version/routes).
    — **Why:** AC1 — one fixture suite shared by all four legs
      (py/ts × candidate/baseline) is the comparison substrate.
    — **Done:** 28-case language-neutral suite (guarded + devmode configs) covering routes, auth, execute success/failure/validation envelopes, protocol vocabularies, dry-run both ways, hook with/without override, unknown route, method mismatch, file policy block, file download, callback ping, manifest mode/routes; files: release-verify/fixtures/http-contract-cases.json; fixes: none
- [x] **1.2** Author `release-verify/known_exceptions.json` — TS `/hook`
  501 + `/manifest` route-declaration divergence pinned to
  betekk/canvastekk-tracker#3745, plus the Python-only authoring feature list
  (CheckNodeBase, streaming check-result reader, deployment cleanup — not
  ported to TS).
    — **Why:** AC2/AC3 — explicit, reviewable tracking of the known baseline
      exception and the language scope split.
    — **Done:** TS /hook 501 + route-declaration divergence pinned to tracker #3745 (case ids hook-no-override, manifest-plain-routes) plus the Python-only authoring feature list; files: release-verify/known_exceptions.json; fixes: none

### Phase 2: Harness library (pure logic)

- [x] **2.1** Implement `release-verify/contract_fixtures.py` — dataclasses,
  fixture loading, request templating (`$VAR` substitution), expectation

- [x] **2.1** Implement `release-verify/contract_fixtures.py` — dataclasses,
  fixture loading, request templating (`$VAR` substitution), expectation
  evaluation (status, body subset, body keys, headers, receiver assertions),
  observed-evidence capture.
    — **Why:** AC1 — the evaluator both legs share; pure so it is unit
      testable without network.
    — **Done when:** `evaluate_case(case, http_result, ctx)` returns
      pass/fail + reasons + captured observation; 4.2 covers it.
    — **Consumers affected:** `runner.py`, `compare.py`, tests.
    — **Done:** evaluator with $VAR templating, per-language overlay merge, token pins (SEMVER/PREFIX) recorded as wildcards, receiver assertions, pinned-observation capture; files: release-verify/contract_fixtures.py; fixes: none
- [x] **2.2** Implement `release-verify/compare.py` — leg-result records;
  candidate-vs-baseline per case (regression = fail, improvement = record);
  known-exception drift = fail (update exceptions file with the tracker);
  cross-language divergence stability (stable → warning, changed → fail);
  verdict aggregation.
    — **Why:** AC1/AC2 — the gate that makes a known incompatible change fail
      while pinned exceptions cannot hide new regressions.
    — **Done when:** 4.3 proves: synthetic incompatible change → verdict
      fail; known-exception drift → fail; pinned exception match → info.
    — **Consumers affected:** `runner.py`, `report.py`, tests.
    — **Done:** REGRESSION/EXPECTATION_UNMET/KNOWN_EXCEPTION_DRIFT/CONTRACT_CHANGE/NEW|STABLE|CHANGED_DIVERGENCE/LEG_UNAVAILABLE findings with verdict aggregation, wildcard-stripped comparison scope, exception-index classification; files: release-verify/compare.py; fixes: none
- [x] **2.3** Implement `release-verify/report.py` — JSON + Markdown release
  report: assets table (file, sha256, source, version, tag), per-case
  evidence matrix, findings with severities + tracker links, intentional
  language differences, Python-only scope section.
    — **Why:** AC3 — the report ties exact assets to evidence.
    — **Done when:** renders both formats from a comparison result; 4.5
      asserts asset table, evidence and the #3745 reference appear.
    — **Consumers affected:** `runner.py`, CI summary, humans.
    — **Done:** JSON + Markdown renderers with asset table (sha256 + module origin), findings, known exceptions with tracker links, intentional-differences section, python-only scope section, evidence matrix; files: release-verify/report.py; fixes: none

### Phase 7: Release-lane integration (requirements-gap fix on PR #346)

- [x] **7.1** Extend the runner to verify exact pre-built release artifacts
  (`--candidate-wheel` / `--candidate-tarball`, no source build) and to
  resolve the baseline excluding the tag being published
  (`--exclude-tag`).
    — **Why:** The release lane must gate on the byte-exact artifacts it is
      about to publish, against the previously supported release (the new
      release already exists when the publish job runs).
    — **Done when:** a provided-artifact run verifies sha256-identical
      bytes (proven: f91611aa… matches the provided wheel) and
      `--exclude-tag v1.13.0` resolves v1.12.0; both exercised locally.
    — **Consumers affected:** release workflow publish job.
- [x] **7.2** Fold the harness into `.github/workflows/release.yml`: build
  the candidate wheel and tarball first, run the compatibility gate before
  ANY asset upload or registry publish (a failing verdict blocks candidate
  asset publication), then attach the verified JSON/Markdown report to the
  same release with the package assets; attach steps assert the report
  files exist (order guarantee); dispatch steps untouched.
    — **Why:** PR-review gap — the ticket requires the results and
      intentional language differences to ship WITH the package release;
      a PR-run artifact or a static local snapshot does not satisfy that.
    — **Done when:** the publish job's step order is build → gate →
      attach → publish, action pins green, YAML valid, repository-dispatch
      behavior unchanged.
    — **Consumers affected:** every future SDK release.

## Trace

GATE 694821c tier=light lint=n.a typecheck=n.a build=- unit=n.a e2e=n.a

### Phase 3: Runner + synthetic nodes

- [x] **3.1** Author `release-verify/nodes/python_handler.py` — synthetic
  node module (kinds: echo, dryrun, failing, hooked, filecat, progress) that
  imports only the installed SDK, boots uvicorn on an ephemeral port,
  supports auth=api-key and dev-mode configs via env.
    — **Why:** AC1 — nodes built from installed wheel contents over real
      loopback HTTP with safe synthetic inputs/auth.
    — **Done when:** `python python_handler.py --port-file <f> --kind echo`
      serves and writes the bound port; the boot handshake asserts
      `canvastekk_workflow_sdk.__file__` resolves inside the venv
      (site-packages) and reports the resolved path — LEARNINGS
      `artefact-smoke-from-source-dir-tests-the-source-tree` (#303): no
      source-tree imports, proven not assumed.
    — **Consumers affected:** `runner.py` Python legs.
    — **Done:** six node kinds as class-attribute manifests, uvicorn boot on ephemeral port with venv module-origin handshake; files: release-verify/nodes/python_handler.py; fixes: manifest must be a class attribute (__init_subclass__ validation)
- [x] **3.2** Author `release-verify/nodes/ts_handler.mjs` — same six node
  kinds importing only `@betekk/canvastekk-workflow-sdk` (+ `/express`
  subpath) from the installed tarball, ephemeral port, auth middleware via
  `TekkNodeAuth.apiKey()`.
    — **Why:** AC1 — TypeScript leg parity of 3.1.
    — **Done when:** `node ts_handler.mjs --port-file <f> --kind echo`
      serves and writes the bound port; the boot handshake asserts the
      resolved `@betekk/canvastekk-workflow-sdk` module URL is inside the
      isolated `node_modules` install directory (mirrors the Python
      origin-proof from #303's anti-pattern).
    — **Consumers affected:** `runner.py` TS legs.
    — **Done:** mirrored six kinds, Express boot on ephemeral port with node_modules origin handshake (RV_EXPECTED_NODE_MODULES_PREFIX); files: release-verify/nodes/ts_handler.mjs; fixes: ESM fs imports, boot from the isolated install copy not the repo copy
- [x] **3.3** Implement `release-verify/runner.py` — CLI orchestration:
  build candidate wheel (`poetry build`) + tarball (`npm ci && npm run build
  && npm pack`), fetch baseline assets from the published release tag
  (sha256-verify the wheel), install each into isolated venvs/npm dirs, boot
  leg servers, run fixtures (stdlib HTTP client; loopback file server +
  callback receiver threads), evaluate, compare, render report, exit
  non-zero on fail verdict.
    — **Why:** AC1 — the release verification runner that ties exact assets
      to evidence.
    — **Done when:** a full local run over v1.13.0 vs built dev artifacts
      produces `release-verify/reports/release-report.{json,md}` with asset
      SHA256s and per-case evidence, and a forced incompatibility
      (self-check flag) flips the exit code to 1.
    — **Consumers affected:** CI workflow, operators.
    — **Done:** full CLI runner: poetry build + npm pack candidate, gh baseline download with wheel sha256 verify, isolated venvs/npm installs, 4 legs x 2 configs, loopback file server + callback receiver, comparator + report + self-check flag; full local run 112/112 executed, 112 passed pins, verdict PASS, self-check OK; files: release-verify/runner.py, release-verify/contract_fixtures.py (header-dict fix), fixtures calibration (2 stable-divergence pins); fixes: origin ordering KeyError, dict header iteration, TS handler path, file-server directory, manifest class-attribute requirement

### Phase 4: Unit tests

- [x] **4.1** Add `python/tests/test_release_verify.py` — fixture-suite
  structural validation (schema, unique ids, referenced case ids exist,
  per-language overrides well-formed).
    — **Why:** fixtures are data; structural drift must be a red test.
    — **Done when:** pytest passes; malformed fixture fixtures (in-test
      dicts) are rejected.
    — **Consumers affected:** Python CI.
- [x] **4.2** Expectation-evaluator tests (subset match, keys, headers,
  receiver assertion, evidence capture).
    — **Why:** the shared evaluator is the comparison substrate.
    — **Done when:** pass/fail cases with reasons asserted.
    — **Consumers affected:** Python CI.
- [x] **4.3** Comparator tests — regression → fail; improvement → recorded
  non-fatal; known-exception drift → fail; pinned match → info; stable
  cross-language divergence → warning, changed → fail; verdict aggregation.
    — **Why:** AC1/AC2 — proves a known incompatible change fails the check
      and the #3745 exception cannot hide a new regression.
    — **Done when:** each behavior asserted with synthetic leg results.
    — **Consumers affected:** Python CI.
- [x] **4.4** known-exceptions contract test — #3745 pinned values present,
  tracker reference resolvable text, python-only feature list includes
  CheckNodeBase/streaming reader/deployment cleanup.
    — **Why:** AC2/AC3 — explicit tracking requirement.
    — **Done when:** assertions on the shipped JSON pass.
    — **Consumers affected:** Python CI.
- [x] **4.5** Report-renderer tests (asset table, evidence matrix, tracker
  link, python-only section present in Markdown).
    — **Why:** AC3 — report shape is a contract.
    — **Done when:** rendered Markdown contains the required sections.
    — **Consumers affected:** Python CI.

### Phase 5: Workflow + docs

- [x] **5.1** Add `.github/workflows/release-verify.yml` — PR-gated
  (paths: `python/**`, `typescript/**`, `release-verify/**`, the workflow
  file) + manual dispatch with baseline-tag input; runs the runner, uploads
  the report as a workflow-run artifact, writes the job summary; pinned
  action SHAs only; no release triggers, no release-asset writes, no
  dispatches, no deployments.
    — **Why:** AC4 — narrowly scoped workflow that ships the check without
      release powers.
    — **Done when:** actionlint + `check_action_pins.py` pass; workflow
      contains no `gh release`, publish, or dispatch steps.
    — **Consumers affected:** PR gating on dev.
    — **Done:** pull_request (paths: python/typescript/release-verify/workflow) + workflow_dispatch with baseline_tag; runs the runner with GH_TOKEN, uploads the report as a workflow-run artifact, writes the job summary; pinned action SHAs only, permissions contents:read, no release/dispatch/deploy steps; action pins check green (6 workflows); files: .github/workflows/release-verify.yml; fixes: none
- [x] **5.2** Write `release-verify/README.md` + a short root-README pointer
  — usage, report format, known-exception policy (fail-closed drift), how
  the report accompanies a release, Python-only scope note.
    — **Why:** AC4 — docs for operators and release cutters.
    — **Done when:** docs describe runner invocation and the report
      contract; root README links the section.
    — **Consumers affected:** humans.
    — **Done:** harness README (what it does, report contract, failure classes, #3745 exception policy, #340 scope boundary, usage, CI powers note) + root README pointer under Utilities; files: release-verify/README.md, README.md; fixes: none

### Phase 6: Verification run + evidence

- [x] **6.1** Run the full comparison locally in the worktree: build
  candidate wheel+tarball, download v1.13.0 baseline assets, execute all
  legs over loopback HTTP, calibrate per-language expectations ONLY where
  divergence is stable across both versions (never calibrating away a
  candidate-vs-baseline regression), re-run to green, commit the report
  snapshot under `release-verify/reports/`.
    — **Why:** AC1/AC3 — the release report that ties exact assets to
      evidence; calibration rule keeps the gate honest.
    — **Done when:** runner exit 0; report contains both asset sha256s and
      per-case evidence; #3745 appears as a pinned known exception; the
      committed snapshot matches the final run.
    — **Consumers affected:** PR reviewers, release process.

## Technical Notes

- The runner uses only the Python stdlib (urllib, http.server, venv,
  subprocess) plus the `gh` CLI for baseline download (curl fallback with
  `GH_TOKEN`); no new runtime dependencies in `python/pyproject.toml` or
  `typescript/package.json`.
- **Artifact-origin proof (LEARNINGS #303 class):** every leg's boot
  handshake reports the resolved SDK module path; the runner fails the leg
  unless the Python module resolves inside the verification venv and the TS
  module inside the isolated `node_modules`. The report records the resolved
  origin per leg, tying each asset to the code actually exercised.
- **Comparison scope:** within- and cross-language comparisons use only
  expectation-relevant fields (status, pinned body fields, header values) —
  never unpinned fields like `duration_ms` or `execution_id`.
- Subprocess and npm invocations use absolute paths and explicit `cwd=`
  (LEARNINGS `pwd-evaluated-inside-cd-subshell`).
- Loopback file downloads need `CANVASTEKK_DEV_MODE=1` (URL policy tolerates
  http only in dev mode); auth fixtures run in a separate guarded config
  because dev mode bypasses authentication. The policy-block fixture runs
  guarded (plain http file URL must fail).
- Progress pings are fire-and-forget daemon threads; the runner's receiver
  asserts with a bounded wait.
- Python CI lint scope (`python/`) does not cover `release-verify/`; ruff is
  run over the new Python files locally in the gate (same rules as
  `python/pyproject.toml`).
- The wheel `[fastapi]` extra + uvicorn are installed into the throwaway
  verification venvs, never into the repo environment.

## Dependencies

- Baseline assets exist: GitHub release v1.13.0
  (`canvastekk_workflow_sdk-1.13.0-py3-none-any.whl` + `.sha256`,
  `canvastekk-workflow-sdk-1.13.0.tgz`) — verified present.
- Local toolchain: poetry, node ≥ 24, npm, gh — verified present.

## Risks & Mitigation

- **Fixture calibration drift** (expectations bent to pass): mitigated by
  the calibration rule (only stable cross-version divergences become
  per-language pins) and comparator unit tests that fail on synthetic
  incompatibilities.
- **CI runner variance** (self-hosted pool): workflow degrades gracefully
  like existing pick-runner jobs are not needed here — the job is
  ubuntu-only, hermetic, and network-bound (npm registry + release assets),
  matching existing release lanes.
- **Baseline asset unavailability** (gh auth in PR context): GH_TOKEN is
  available to pull_request workflows in this repo (release lanes already
  use gh in CI); curl fallback covers local runs without gh.
- **TS/Express 5 subtleties** (no auto-405, body-parse error shape): pinned
  as per-language expectations once observed stable in both versions.
GATE fd293f6 tier=light lint=t(ruff scoped) typecheck=n.a build=- unit=n.a e2e=n.a
GATE 601dfa0 tier=light lint=t(ruff scoped) typecheck=n.a build=t(poetry build + npm pack via runner) unit=n.a e2e=n.a — full 4-leg loopback run: 112/112 executed, 112 pins passed, verdict PASS, self-check OK
LOG 6.1-early calibration: execute-account-id-malformed restructured (shared pin conflicted with overlay) and TS file-policy-block error_code pinned to IO_ERROR — both stable across baseline v1.13.0 and candidate (observed in runs 3-5); no candidate-vs-baseline regression was calibrated away
GATE 787376d tier=light lint=t(ruff tests) typecheck=n.a build=- unit=t(35 passed, poetry env) e2e=n.a
GATE e9370fa tier=full lint=t(ruff+actionlint-via-CI-workflow-gate) typecheck=n.a build=- unit=t(35 release-verify + full suite pending on CI) e2e=n.a — full tier: CI-config file touched (critical-area anchor)
GATE 982e1bb tier=full lint=t(ruff scoped + eslint full) typecheck=t(tsc + tsc tests) build=t(tsup + poetry build) unit=t(py 1547 + ts 633) e2e=n.a — exit gate; release verification PASS 112/112 with self-check OK on this tree
LOG commit-grouping deviation: Phase 3 commit carried Phase 4/5 files (pathspec-less git add -A staged the tree); content and PLAN ticks are correct, squash merge collapses the grouping — noted, not rewritten (no force-push)
GATE 8d9987d tier=full lint=t(ruff+eslint) typecheck=t(tsc) build=t(runner builds) unit=t(py 1547 + ts 633 + rv 35) e2e=n.a — review-fix re-gate: loopback file-server path confinement (Minor); release verification re-run PASS 112/112 + self-check OK
GATE ed5b3a3 tier=full lint=t(ruff+eslint) typecheck=t(tsc) build=t(runner builds + provided-artifact path) unit=t(py 1547 + ts 633 + rv 35) e2e=n.a — Phase 7 re-gate: release-lane integration; from-source run PASS 112/112, provided-artifact run PASS with sha-identical candidate, self-check OK
