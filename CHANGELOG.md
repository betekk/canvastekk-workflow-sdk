# Changelog

All notable changes to this project will be documented in this file.

## [2.0.1] - 2027-01-01

### Bug Fixes

- **runtime**: Delete downloaded inputs after a run (#458)


## [2.0.0] - 2026-12-21

### Features

- **sdk**: Add the literal assessment.v1 envelope API (#452) (**BREAKING**)


### Miscellaneous Tasks

- **skills**: Install project-local workflow skills (#451)


## [1.30.0] - 2026-12-21

### Features

- **sdk**: Publish the HS photo assessment output contract (#448)


## [1.29.0] - 2026-12-21

### Features

- **uploads**: Upload multi-format scalar outputs under their real suffix (#443)


## [1.28.0] - 2026-12-19

### Features

- **auth**: Deprecate the shared-secret NodeAuth.jwt node login (#435)


### Documentation

- **uploads**: Upload docs name cds_multipart_upload.py (SDK docstrings, TypeScript header, bundled skill) (#436)


## [1.27.2] - 2026-12-19

### Bug Fixes

- **sdk**: TypeScript nodes list /hook only with a hook() override; adopting nodes must bump their version (#431)


### Miscellaneous Tasks

- **workflows**: Move release-verify off routine PRs, wire echo tests (#429)


## [1.27.1] - 2026-12-19

### Bug Fixes

- **sdk**: Credentialed engine calls refuse redirects; registry convergence uses the canonical URL (#425)


### Documentation

- **sdk**: Align log formats and node categories (#423)


## [1.27.0] - 2026-12-19

### Features

- **point-cloud-check**: Add result body 3.0.0, a minimal structure with no statistics (#420)


## [1.26.0] - 2026-12-18

### Features

- **auth**: Deprecate key; probe CWE_API_BASE_URL=http://127.0.0.1:18081 (#414)
- **auth**: Deprecate the standalone static-key node login (#417)


## [1.25.0] - 2026-12-17

### Features

- **point-cloud-check**: Add result body 2.1.0 with LAZ and COPC layers (#411)


## [1.24.1] - 2026-12-08

### Bug Fixes

- **python**: Restore HTTPX 0.28 compatibility (#404)


## [1.24.0] - 2026-12-08

### Features

- **results**: Publish the standard contour contract (#401)


### Documentation

- **changelog**: Note workflow input contract 1.2.0 in v1.22.0 (#396)
- **verdict**: Clarify empty applies_to targets (#397) (#398)


### Miscellaneous Tasks

- **memory**: Retire LEARNINGS into AGENTS.md, runbooks and decisions (#395)


### Deps

- Bump opentelemetry-api from 1.45.1 to 1.45.2 in /python (#253)
- Bump the minor-and-patch group across 1 directory with 6 updates (#254)
- Bump cross-spawn from 7.0.6 to 7.1.2 in /typescript (#347)
- Bump actions/setup-node (#399)
- Bump the minor-and-patch group across 1 directory with 6 updates (#324)


## [1.23.0] - 2026-12-05

### Features

- **federation**: Add IFC element index and clash schemas (#375) (#394)


## [1.22.0] - 2026-12-05

### Features

- **workflow-inputs**: Add definition input warnings (#386) (#391)
- **workflow-inputs**: Classify the minimum START input bump (#387) (#392)
- **workflow-inputs**: Publish workflow input contract `1.2.0` with the `wired_input_mismatch` warning code.
- **federation**: Add the ifc.reconciliation schema and readers (#376) (#393)


## [1.21.0] - 2026-12-05

### Features

- **federation**: Add IFC property and geometry diff schemas (#374) (#390)


## [1.20.0] - 2026-12-05

### Features

- **health**: Report the deployed version in node health (#389)


## [1.19.1] - 2026-12-05

### Bug Fixes

- **skills**: Route node creation to the skills the SDK bundles (#382) (#384)


## [1.19.0] - 2026-12-05

### Features

- **cli**: Add init --only to copy selected bundled skills (#373) (#377)
- **manifest**: Add node profile field, validated when built (#371) (#379)
- **sdk**: IFC federation schemas, header, canonical JSON writer (#372) (#381)


### Miscellaneous Tasks

- Run all CI and release jobs on GitHub-hosted runners (#370)


## [1.18.0] - 2026-12-03

### Features

- **workflow-inputs**: Validate cross-input requirements (#367)


## [1.17.0] - 2026-12-03

### Features

- **workflow-inputs**: Share START wiring and ship the survey CLI (#364)


## [1.16.0] - 2026-12-03

### Features

- **typescript**: Publish browser-safe surface-triangles subpath (#360) (#361)


## [1.15.0] - 2026-12-03

### Features

- **workflow-inputs**: Workflow input contract in Python and TypeScript (#357) (#358)


## [1.14.0] - 2026-12-03

### Features

- **node**: Enforce engine output limits in TypeScript (#340) (#345)
- **release-verify**: Compare published Python and TS node HTTP contracts, gate the release (#339) (#346)
- **point-cloud-check**: Publish result body 2.0.0, surface bundle metadata, split-into-triangles (#354)


### Bug Fixes

- **registry**: Accept convergence on the last round (#336) (#342)
- **verify**: Validate dry-run requests and results (#337) (#343)
- **manifest**: Detect incompatible schema field changes (#338) (#344)
- **release**: Let node authors choose when to deploy an SDK (#348)
- **release**: Restore the same-repository SDK tagger (#350)
- **release**: Clean up the local dev-only tagger (#351)


### Documentation

- **registry**: Explain explicit deployment and retirement (#352)


### Miscellaneous Tasks

- **release**: Adopt the shared tagger for SDK releases (#349)


## [1.13.0] - 2026-12-01

### Features

- **convergence**: Drain every version of a removed slug (#333) (#334)


## [1.12.0] - 2026-12-01

### Features

- **model-check**: Publish model_check.suggestion 0.2.0/0.3.0 schemas for frontend, ifc validator/assembler, CWE


### Miscellaneous Tasks

- **workflows**: Check workflow files and action pins on pull requests (#329)


## [1.11.0] - 2026-11-30

### Features

- **bundle**: Standard file bundle format 1.0.0 (Python and TypeScript) (#327)


### Bug Fixes

- **release**: Pin github-script to the full commit SHA (#322)


### Documentation

- **readme**: Describe the current release flow (#320)


### Miscellaneous Tasks

- **release**: Record each release in CHANGELOG.md (#318)
- **learnings**: Dry-run a github-script step before it ships (#321)
- **learnings**: A hand-typed action pin fails every run at job setup (#323)


## [1.10.0] - 2026-11-29

### Features

- **node**: Fail an oversized output before returning it (#314)


### Documentation

- **changelog**: Add v1.1.0 through v1.9.0 (#312)


### Miscellaneous Tasks

- **release**: Generate notes for the tag being released (#310)
- **learnings**: Keep hand-written tails when regenerating notes (#313)
- **release**: V1.10.0 (#315)


## [1.9.0] - 2026-11-29

### Features

- **model-check**: Publish and read result body 2.3.0 (#306)


### Miscellaneous Tasks

- **config**: Remove Atlassian MCP server from opencode.json (#305)
- **release**: V1.9.0 (#307)


## [1.8.0] - 2026-11-28

### Features

- **result-body**: Add the ifc.consolidation body schema (#300) (#301)


### Miscellaneous Tasks

- **release**: V1.8.0 (#302)


## [1.7.0] - 2026-11-27

### Features

- **model-check**: Publish and read result body 2.2.0 (#299)


### Documentation

- **schema**: Document plan band padding in model_check.check 2.1.0 (#296) (#298)


## [1.6.0] - 2026-11-26

### Features

- **result-file**: Support Model Checker body 2.1.0 (#294)


### Miscellaneous Tasks

- **release**: V1.6.0 (#295)


## [1.5.0] - 2026-11-25

### Features

- **result-file**: Read nested model check findings (#291)


### Miscellaneous Tasks

- **release**: V1.5.0 (#292)


## [1.4.0] - 2026-11-23

### Features

- **result-file**: Streaming reader for model_check.check bodies (#289)


## [1.3.0] - 2026-11-22

### Features

- **check-verdict**: Body extra evidence and cross-referenced checks (#285) (#287)


## [1.2.0] - 2026-11-22

### Features

- **run-context**: RunContext on the node execution context (#281) (#282)
- **check-verdict**: X-verdict, CheckNodeBase and result-file layout 1.1.0 (#283) (#284)


### Documentation

- **result-file**: Examples use the model_check.check label (#280)


## [1.1.0] - 2026-11-20

### Features

- **result-file**: Result file standard — layout schema, writer, header reader, manifest convention (#279)


## [1.0.0] - 2026-11-20

### Breaking Changes

- **naming**: Deprecated name aliases removed — the explicit names are the only API (#272)

### Migration note (0.67.x → 1.0.0)

Every deprecated module path, public name, and the legacy `definition` class
attribute from the 0.67.0 compatibility layer (ADR 0001, #271) is **gone**:

- **Old module paths no longer import.** Use the explicit modules:
  `definition` → `workflow_node_manifest`, `diff` → `workflow_node_manifest_diff`,
  `registry` → `workflow_node_registry`, `base` → `workflow_node_base`,
  `app` → `workflow_node_app`, `router` → `multi_node_router`,
  `request`/`response`/`context` → `node_execution_{request,response,context}`,
  `protocol` → `node_call_protocol`, `uploads` → `node_output_uploads`,
  `multipart` → `cds_multipart_upload`, `contracts` → `node_io_data_contracts`,
  `workflow.models` → `workflow.workflow_definition`,
  `workflow.executor` → `workflow.node_executor` (TypeScript twins identical:
  kebab-case of the same names).
- **Old public names no longer resolve** from the package root, the express
  subpath, or their old home modules. The complete old → new table is
  [`docs/adr/0001-explicit-node-naming.md`](./docs/adr/0001-explicit-node-naming.md)
  (module map + renamed-symbol clusters). Highlights: `BaseNode` →
  `WorkflowNodeBase`, `ExecutionContext` → `NodeExecutionContext`,
  `RetryConfig` → `WorkflowNodeRetryConfig`, `register_node` →
  `register_workflow_node`, `create_node_app` → `create_workflow_node_app`,
  `export_definition` → `export_workflow_node_manifest`,
  `NodeExecutionStatus` → `WorkflowNodeCallOutcome`, TS `NodeAuth` →
  `TekkNodeAuth`.
- **Node classes must name their manifest `manifest`.** The legacy
  `definition` class attribute (descriptor/getter) is removed — a class
  declaring only `definition` fails loudly instead of migrating silently.
- **Kept by design:** `NodeValidationError` stays the public base class of
  `WorkflowNodeManifestValidationError` / `NodeInputValidationError`, and the
  wire `error_type` strings keep their historical values — no wire or
  behavior change rides this release.

Guard tests fail if any removed alias returns. Consumers were verified
migrated before removal (evidence on #272).

## [0.54.0] - 2026-10-17

### Features

- **auth**: Central-validation node auth + run-token contract (v0.54.0) (#149)


## [0.53.3] - 2026-10-15

### Miscellaneous Tasks

- Ignore local .opencode state
- **release**: Prepare v0.53.3


## [0.53.2] - 2026-10-14

### Documentation

- Correct the registry-token dispatch contract in the author guide (#147)


### Miscellaneous Tasks

- **release**: Prepare v0.53.2


## [0.53.1] - 2026-10-14

### Bug Fixes

- **installer**: Project scope is the default, -g opts into user scope (#146)


### Miscellaneous Tasks

- **release**: Prepare v0.53.1


## [0.53.0] - 2026-10-14

### Features

- **skills**: SDK assistant skill, npx installer, bundled-skill scrub (#145)


### Miscellaneous Tasks

- **release**: Prepare v0.53.0


## [0.52.5] - 2026-10-14

### Bug Fixes

- **sdk**: Read CANVASTEKK_REGISTRY_TOKEN in convergence fallback (#142) (#143)


### Miscellaneous Tasks

- **release**: Prepare v0.52.5


## [0.52.4] - 2026-10-13

### Documentation

- **sdk**: Record temp-lane node-contract decision — no-change (#140) (#141)


### Miscellaneous Tasks

- **release**: Prepare v0.52.4


## [0.52.3] - 2026-10-12

### Bug Fixes

- **app**: Manifest stamps default contract without unanswerable /hook (#139)


### Miscellaneous Tasks

- **release**: Prepare v0.52.3


## [0.52.2] - 2026-10-12

### Miscellaneous Tasks

- **learnings**: Red-verdict discipline, toolcache triage, env-drift false reds, wheel-pin triple
- **learnings**: Blanket version-replace corrupts pinned artifact URLs
- **release**: Prepare v0.52.2


## [0.52.1] - 2026-10-11

### Bug Fixes

- **ci**: Sha-pin floating third-party action tags (#137)


### Miscellaneous Tasks

- **release**: Prepare v0.52.1


## [0.52.0] - 2026-10-11

### Features

- **ts-sdk**: Ctk_ credentials ride Authorization Bearer (#135) (#136)


### Miscellaneous Tasks

- **release**: Prepare v0.52.0


## [0.51.0] - 2026-10-11

### Features

- **registry**: Ctk_ credentials ride Authorization Bearer — dispatch on prefix (#133) (#134)


### Miscellaneous Tasks

- **release**: Prepare v0.51.0


## [0.50.0] - 2026-10-11

### Features

- **contract**: Reject invoke_type lambda — not a platform surface (#131) (#132)


### Miscellaneous Tasks

- **release**: Prepare v0.50.0


## [0.49.0] - 2026-10-11

### Features

- **ci**: Fold quality lanes onto betekk-gha reusables (#101) (#127)


### Miscellaneous Tasks

- **release**: Prepare v0.49.0


## [0.48.1] - 2026-10-11

### Documentation

- **readme**: Link the public Node HTTP Contract spec (engine #666) (#126)


### Miscellaneous Tasks

- **release**: Prepare v0.48.1


## [0.48.0] - 2026-10-11

### Features

- **manifest**: Remove sdk version range fields + kill dual-write (#123) (#125)


### Miscellaneous Tasks

- **release**: Prepare v0.48.0


## [0.47.2] - 2026-10-11

### Miscellaneous Tasks

- **learnings**: Pipeline run order rebuilt from stale summary after restart
- **release**: Prepare v0.47.2


## [0.47.1] - 2026-10-11

### Documentation

- **readme**: Deployment ladder — three rungs, who-calls-invoke_url, sequence diagram (#122)


### Miscellaneous Tasks

- **release**: Prepare v0.47.1


## [0.47.0] - 2026-10-11

### Features

- **sdk**: To_openapi() 3.2.0 emission + 2020-12 schema-dialect lint + /openapi vocabulary (#121)


### Miscellaneous Tasks

- **release**: Prepare v0.47.0


## [0.46.0] - 2026-10-11

### Features

- **sdk**: Dry_run execution semantics — validation-only pass, both stacks + contract doc (#120)


### Miscellaneous Tasks

- **release**: Prepare v0.46.0


## [0.45.1] - 2026-10-11

### Documentation

- **skill**: Node-builder registration auth + verify section (#119)


### Miscellaneous Tasks

- **release**: Prepare v0.45.1


## [0.45.0] - 2026-10-11

### Features

- **sdk**: Verifier derives probes from manifest + capability-gated dry-run positive probe (#118)


### Miscellaneous Tasks

- **release**: Prepare v0.45.0


## [0.44.1] - 2026-10-11

### Miscellaneous Tasks

- **workflows**: Pin runner image to ubuntu-24.04 + bump create-github-app-token to v3 (#117)
- **release**: Prepare v0.44.1


## [0.44.0] - 2026-10-11

### Features

- **manifest**: Manifest declares its serving contract (ContractSpec) (#110) (#116)


### Miscellaneous Tasks

- **release**: Prepare v0.44.0


## [0.43.1] - 2026-10-11

### Miscellaneous Tasks

- **config**: Allow civiltekk-pr-workflow-skill in project config
- **release**: Prepare v0.43.1


## [0.43.0] - 2026-10-10

### Features

- Framework-optional core + registration-time route verifier (#109) (**BREAKING**)


### Miscellaneous Tasks

- **release**: Prepare v0.43.0


## [0.42.0] - 2026-10-10

### Bug Fixes

- **deps**: Migrate zod 3.25 to ^4.6 (#108) (**BREAKING**)


### Miscellaneous Tasks

- **release**: Prepare v0.42.0


## [0.41.1] - 2026-10-10

### Miscellaneous Tasks

- **pyproject**: Migrate metadata to PEP 621 [project] tables (#107)
- **release**: Prepare v0.41.1


## [0.41.0] - 2026-10-10

### Bug Fixes

- **deps**: Adopt express ^5.3, repair extras, demote uvicorn (#103) (**BREAKING**)


### Miscellaneous Tasks

- **release**: Prepare v0.41.0


## [0.40.1] - 2026-10-07

### Bug Fixes

- **sdk**: Clamp TS download deadline to the effective runtime bound (#99)


### Miscellaneous Tasks

- **release**: Prepare v0.40.1


## [0.40.0] - 2026-10-07

### Features

- **sdk**: Host runtime ceiling TS parity → release v0.40.0 (#98)


### Miscellaneous Tasks

- **release**: Prepare v0.40.0


## [0.39.0] - 2026-10-07

### Features

- **sdk**: Execution_id propagation (python + TS legs) — progress pings carry the dispatcher's id (#97)


### Miscellaneous Tasks

- **release**: Prepare v0.39.0


## [0.38.0] - 2026-10-07

### Features

- **sdk**: Hard runtime ceiling + effective bound + host-ceiling probe (#96)


### Miscellaneous Tasks

- **release**: Prepare v0.38.0


## [0.37.5] - 2026-10-06

### Testing

- **parity**: Verify SDK is unaffected by engine scope rename (DA-3588) (#95)


### Miscellaneous Tasks

- **release**: Prepare v0.37.5


## [0.37.4] - 2026-10-05

### Bug Fixes

- **publish**: Move package namespace to betekk after org rename (DA-3490) (#94)


### Miscellaneous Tasks

- **release**: Prepare v0.37.4


## [0.37.3] - 2026-10-02

### Bug Fixes

- **sdk**: Tolerate extension-less file inputs in x-accept validation (DA-3429) (#93)


### Miscellaneous Tasks

- **release**: Prepare v0.37.3


## [0.37.2] - 2026-10-01

### Bug Fixes

- **scripts**: Stamp _version.py leaf in release bump (DA-3425) (#92)


### Miscellaneous Tasks

- **release**: Prepare v0.37.2


## [0.37.1] - 2026-10-01

### Bug Fixes

- **ts-sdk**: Drop unsigned Content-MD5 from multipart part PUTs (DA-3341) (#91)


### Miscellaneous Tasks

- **release**: Prepare v0.37.1


## [0.37.0] - 2026-10-01

### Features

- Sdk 0.37.0 — stamped manifests, contract builder, support horizon (py+ts) (DA-3359) (#90)


### Miscellaneous Tasks

- **release**: Prepare v0.37.0


## [0.36.0] - 2026-09-30

### Features

- **sdk**: Session-only uploads — remove legacy presigned PUT target (DA-3340) (#89) (**BREAKING**)


### Miscellaneous Tasks

- **release**: Prepare v0.36.0


## [0.35.2] - 2026-09-30

### Bug Fixes

- **sdk**: Drop unsigned Content-MD5 from multipart part PUTs (DA-3341)


### Miscellaneous Tasks

- **release**: Prepare v0.35.2


## [0.35.1] - 2026-09-29

### Bug Fixes

- **ts-sdk**: DA-3314 red-CI fix — unused helper + dead resume code (#87)


### Miscellaneous Tasks

- **release**: Prepare v0.35.1


## [0.35.0] - 2026-09-29

### Features

- **ts-sdk**: Multipart upload-session support (DA-2886 parity, DA-3314) (#86)


### Miscellaneous Tasks

- **release**: Prepare v0.35.0


## [0.34.0] - 2026-09-29

### Features

- **auth**: Accept CANVASTEKK_API_KEY_NEXT alongside the current key (rotation window) (#85)


### Miscellaneous Tasks

- **release**: Prepare v0.34.0


## [0.33.0] - 2026-09-28

### Features

- **sdk-py**: BaseNode.report_progress via ambient contextvars (DA-3230) (#84)


### Miscellaneous Tasks

- **release**: Prepare v0.33.0


## [0.32.0] - 2026-09-28

### Features

- **sdk-ts**: BaseNode.reportProgress mid-run progress pings (DA-3232) (#83)


### Miscellaneous Tasks

- **release**: Prepare v0.32.0


## [0.31.3] - 2026-09-28

### Miscellaneous Tasks

- **docs**: Remove AGENTS.md
- **release**: Prepare v0.31.3


## [0.31.2] - 2026-09-28

### Miscellaneous Tasks

- Convert workflow-sdk CI + release to local-if-idle pool via canonical pick-runner (DA-3160) (#82)
- **release**: Prepare v0.31.2


## [0.31.1] - 2026-09-26

### Miscellaneous Tasks

- Remove accidentally committed .venv-gates; gitignore .venv*/ (DA-3086) (#81)
- **release**: Prepare v0.31.1


## [0.31.0] - 2026-09-26

### Features

- **cli**: Registry-convergence subcommand (DA-3086) (#80)


### Miscellaneous Tasks

- **release**: Prepare v0.31.0


## [0.30.3] - 2026-09-26

### Miscellaneous Tasks

- Standardize poetry — >=2.2 floor + python -m poetry module invocation (DA-3036) (#79)
- **release**: Prepare v0.30.3


## [0.30.2] - 2026-09-25

### Documentation

- **typescript**: WASM worker pattern for heavy nodes (DA-3010) (#78)


### Miscellaneous Tasks

- **release**: Prepare v0.30.2


## [0.30.1] - 2026-09-25

### Miscellaneous Tasks

- **skills**: Add skill-mirror drift guard; canonical example cleanup (DA-3026) (#77)
- **release**: Prepare v0.30.1


## [0.30.0] - 2026-09-25

### Features

- **python**: Return freed heap to OS at end of node invocation (DA-3009) (#76)


### Miscellaneous Tasks

- **release**: Prepare v0.30.0


## [0.29.4] - 2026-09-25

### Documentation

- **skills**: Document UploadSession upload-target lane in node skills (DA-3005) (#75)


### Miscellaneous Tasks

- **release**: Prepare v0.29.4


## [0.29.3] - 2026-09-25

### Testing

- **cli**: Pin sdk init scaffold destination to .agents/skills (DA-3004) (#74)


### Miscellaneous Tasks

- **release**: Prepare v0.29.3


## [0.29.2] - 2026-09-25

### Miscellaneous Tasks

- **skills**: Resync repo mirrors from bundled canonical, fix 2 canonical errors (DA-3003) (#73)
- **release**: Prepare v0.29.2


## [0.29.1] - 2026-09-25

### Miscellaneous Tasks

- **skills**: Move .opencode/skills to .agents/skills for cross-harness discovery (DA-2982) (#72)
- **release**: Prepare v0.29.1


## [0.29.0] - 2026-09-23

### Features

- **uploads**: Multipart session uploader + legacy single-PUT deprecation [DA-2886] (#71)


### Miscellaneous Tasks

- **release**: Prepare v0.29.0


## [0.28.2] - 2026-09-18

### Miscellaneous Tasks

- **release**: Attach TypeScript tarball to GitHub Releases [DA-2677]
- **release**: Prepare v0.28.2


## [0.28.1] - 2026-09-18

### Bug Fixes

- **cli**: Register --manifest <file|URL> input, ts parity [DA-2604]


### Miscellaneous Tasks

- **release**: Prepare v0.28.1


## [0.28.0] - 2026-09-18

### Features

- **manifest**: Serve handler code_digest computed at startup [DA-2603]
- **cli**: Register subcommand + offline probe harness [DA-2603]
- **cli,manifest**: Ts code_digest + register/probe CLI parity [DA-2603]


### Refactoring

- **cli**: Delegate to build_registry_payload, probe value domain [DA-2603] (**BREAKING**)


### Documentation

- **plan**: Add PLAN-DA-2603.md for DA-2603
- **guide,readmes**: Code_digest, register CLI, probe harness [DA-2603]
- **plan**: Tick DA-2603 ACs with live-engine register evidence


### Style

- **tests**: Rename TestClient alias to satisfy ruff N814 [DA-2603]


### Testing

- **cli**: Scope manifestPath in appended ts describe [DA-2603]
- **cli**: Hoist manifest fixtures to module scope [DA-2603]


### Miscellaneous Tasks

- **release**: Prepare v0.28.0


## [0.27.0] - 2026-09-18

### Features

- **definition**: Manifest identity is slug, display is name [DA-2627] (#67) (**BREAKING**)


### Miscellaneous Tasks

- **release**: Prepare v0.27.0


## [0.26.4] - 2026-09-14

### Bug Fixes

- **config**: Replace V1 atlassian MCP stub with full v2 servers entry


### Miscellaneous Tasks

- **release**: Prepare v0.26.4


## [0.26.3] - 2026-09-03

### Documentation

- **plan**: Tick DA-2337 phases 4.2 and 5.1 (DA-2337) (#63)


### Miscellaneous Tasks

- **release**: Prepare v0.26.3


## [0.26.2] - 2026-09-03

### Testing

- **sdk**: Make deprecation tests timezone-independent (DA-2337) (#62)


### Miscellaneous Tasks

- **release**: Prepare v0.26.2


## [0.26.1] - 2026-09-03

### Bug Fixes

- **sdk**: Fail node when declared file output is not a local file (DA-2337) (#61)


### Miscellaneous Tasks

- **release**: Prepare v0.26.1


## [0.26.0] - 2026-09-03

### Features

- **deprecation**: Sunset validator + runtime lifecycle parity with Python v0.25.0 [DA-2312] (#60)


### Miscellaneous Tasks

- **release**: Prepare v0.26.0


## [0.25.0] - 2026-09-03

### Features

- **sdk**: Emit deprecation in registry payload + sunset lifecycle enforcement [DA-2305] (#59)


### Miscellaneous Tasks

- **release**: Prepare v0.25.0


## [0.24.0] - 2026-09-01

### Features

- **sdk**: Propagate X-Account-Id into node execution context (DA-2242) (#58)


### Miscellaneous Tasks

- **release**: Prepare v0.24.0


## [0.23.1] - 2026-08-24

### Bug Fixes

- **lint**: Commit eslint 9 flat config so npm run lint gates CI [DA-1968] (#57)


### Miscellaneous Tasks

- **release**: Prepare v0.23.1


## [0.23.0] - 2026-08-24

### Features

- Diff CLI compat fields typed errors and robustness [DA-1955]


### Miscellaneous Tasks

- **release**: Prepare v0.23.0


## [0.22.3] - 2026-08-22

### Testing

- **uploads**: Pin fixed-length identity PUT contract — DA-1900
- **uploads**: Drop inert DEV_MODE setenv; correct plan release narrative
- **uploads**: Pin fixed-length identity PUT contract — DA-1900 (#55)


### Miscellaneous Tasks

- **release**: Prepare v0.22.3


## [0.22.2] - 2026-08-19

### Bug Fixes

- **uploads**: Send fixed-length identity PUT for S3 presigned uploads [DA-1811]


### Miscellaneous Tasks

- **release**: Prepare v0.22.2


## [0.22.1] - 2026-08-19

### Bug Fixes

- **uploads**: Set duplex half for stream bodies in S3 output upload [DA-1811]
- **node**: Guard download write stream against late open errors [DA-1811]


### Miscellaneous Tasks

- **release**: Prepare v0.22.1


## [0.22.0] - 2026-08-15

### Features

- **runner**: Per-node output subdirs in local WorkflowRunner (DA-1711 2.3) (**BREAKING**)


### Bug Fixes

- **security**: Implement Phase 1 download hardening (DA-1711)
- **runner**: Merge START inputs and isolate resolver errors (DA-1711 2.1-2.2)
- **security**: Request validation, body limits, auth posture (DA-1711 Ph3)
- **uploads/executors**: Fail on upload failure, proto-pollution guards, executor hardening (DA-1711 Ph4)


### Documentation

- **plan**: Add PLAN-DA-1711 for security & robustness hardening
- **plan**: Amend PLAN-DA-1711 per plan-review findings PLAN-1..12
- **examples**: Fix echo double-download, sync docs for v0.22 security changes, add parity manifest (DA-1711 Ph5)
- Add missing docstrings across SDK modules


### Miscellaneous Tasks

- Remove completed plan files
- Add opencode repo config and AGENTS rule blocks
- **release**: Prepare v0.22.0


## [0.21.0] - 2026-08-02

### Features

- Add deprecation metadata field to WorkflowNodeManifest (DA-1582) (#51)


### Miscellaneous Tasks

- **release**: Prepare v0.21.0


## [0.20.0] - 2026-07-20

### Features

- **ci**: DA-1546 manifest schema stability check (#50)


### Documentation

- DA-1546 add dispatch contract to AGENTS.md (#49)


### Miscellaneous Tasks

- **release**: Prepare v0.20.0


## [0.19.0] - 2026-07-20

### Features

- **ci**: DA-1546 dispatch sdk-released to nodes repo on release (#48)


### Miscellaneous Tasks

- **release**: Prepare v0.19.0


## [0.18.2] - 2026-07-12

### Bug Fixes

- **ci**: Make PyPI publish non-blocking until org registry is enabled (#47)


### Miscellaneous Tasks

- **release**: Prepare v0.18.2


## [0.18.1] - 2026-07-12

### Bug Fixes

- **ci**: Switch to twine for GitHub Packages PyPI publish (poetry 404) (#46)


### Miscellaneous Tasks

- **release**: Prepare v0.18.1


## [0.18.0] - 2026-07-12

### Features

- **ci**: Publish Python SDK to GitHub Packages PyPI registry (#45)


### Miscellaneous Tasks

- **release**: Prepare v0.18.0


## [0.17.2] - 2026-07-12

### Bug Fixes

- **ci**: Scope TS package name for GitHub Packages + make publish non-blocking (#44)


### Miscellaneous Tasks

- **release**: Prepare v0.17.2


## [0.17.1] - 2026-07-12

### Bug Fixes

- **ci**: Make post-publish smoke tests non-blocking (continue-on-error) (#43)


### Miscellaneous Tasks

- **release**: Prepare v0.17.1


## [0.17.0] - 2026-07-12

### Features

- **ts**: DA-1461 TypeScript SDK parity fixes — wire-format, security, resolver, robustness (#40) (**BREAKING**)


### Bug Fixes

- **ci**: Fix release.yml indentation + add TypeScript CI + multi-version matrix + TS publish (#41)
- **ci**: Extract bump script to standalone file to fix indentation errors (#42)


### Miscellaneous Tasks

- **release**: Prepare v0.17.0


## [0.16.0] - 2026-06-14

### Features

- Remove backward-compat aliases and harden release pipeline [DA-1302] (#39) (**BREAKING**)


### Miscellaneous Tasks

- **release**: Prepare v0.16.0


## [0.15.0] - 2026-06-09

### Features

- SDK model renames with parent→child naming convention [DA-1230] (#38) (**BREAKING**)


### Miscellaneous Tasks

- **release**: Prepare v0.15.0


## [0.14.1] - 2026-05-29

### Documentation

- **DA-1162**: Add docstrings/JSDoc coverage + fix exception handling (#37)


### Miscellaneous Tasks

- **release**: Prepare v0.14.1


## [0.14.0] - 2026-05-28

### Features

- **typescript**: Add TypeScript SDK with full feature parity (DA-1148) (#36)


### Miscellaneous Tasks

- **release**: Prepare v0.14.0


## [0.13.0] - 2026-05-26

### Features

- **sdk**: Add WorkflowRunner output_dir support and LocalFileServer test utility (DA-1102) (#34)


### Miscellaneous Tasks

- **release**: Prepare v0.13.0


## [0.12.0] - 2026-05-25

### Features

- Add workflow builder and local runner (DA-1087) (#33)


### Miscellaneous Tasks

- **release**: Prepare v0.12.0


## [0.11.0] - 2026-05-22

### Features

- **sdk**: Align SDK docs with engine semver versioning [DA-1041] (#32)


### Miscellaneous Tasks

- **release**: Prepare v0.11.0


## [0.10.1] - 2026-05-22

### Documentation

- **sdk**: Document {{variable}} template substitution behavior for node authors [DA-1038] (#31)


### Miscellaneous Tasks

- **release**: Prepare v0.10.1


## [0.10.0] - 2026-05-22

### Features

- **docs**: Align SDK naming with engine WorkflowNode/WorkflowDefinitionNode model [DA-1028]


### Miscellaneous Tasks

- **release**: Prepare v0.10.0


## [0.9.1] - 2026-05-21

### Bug Fixes

- **registry**: Align register_node() payload with engine RegisterNodeRequest schema [DA-1016] (#29)


### Miscellaneous Tasks

- **release**: Prepare v0.9.1


## [0.9.0] - 2026-05-21

### Features

- Enforce node definition versioning and auto-derive id field (DA-1014) (#28) (**BREAKING**)


### Miscellaneous Tasks

- **release**: Prepare v0.9.0


## [0.8.0] - 2026-05-20

### Features

- **sdk**: Auto-download presigned URL file inputs before execute() [DA-996] (#26)


### Miscellaneous Tasks

- **release**: Prepare v0.8.0


## [0.7.2] - 2026-05-17

### Documentation

- Add EXTERNAL-AUTHOR-GUIDE.md for node registration [DA-943]


### Miscellaneous Tasks

- **release**: Prepare v0.7.2


## [0.7.1] - 2026-05-17

### Style

- Apply ruff formatter to existing codebase


### Miscellaneous Tasks

- **release**: Prepare v0.7.1


## [0.7.0] - 2026-05-17

### Features

- **registry**: Add service_token auth support to register_node() [DA-931]


### Miscellaneous Tasks

- **release**: Prepare v0.7.0


## [0.6.0] - 2026-05-16

### Features

- **DA-910**: Add opencode skill scaffolding CLI for AI agent node creation
- **DA-910**: Add opencode skill scaffolding CLI for AI agent node creation (#DA-910)


### Miscellaneous Tasks

- **release**: Prepare v0.6.0


## [0.5.2] - 2026-05-16

### Documentation

- **DA-898**: Separate deployment concerns from SDK documentation (#21)


### Miscellaneous Tasks

- **release**: Prepare v0.5.2


## [0.5.1] - 2026-05-16

### Bug Fixes

- Resolve ruff N812 and I001 lint errors in test files


### Miscellaneous Tasks

- **release**: Prepare v0.5.1


## [0.5.0] - 2026-05-16

### Features

- **sdk**: V0.5.0 — public-endpoint hardening with auth, timeout enforcement, and DX improvements (#14)
- Migrate format:binary to format:file, remove multipart, add CLI validate (**BREAKING**)
- Add industry-standard SDK enhancements, structured logging, env vars docs
- Migrate format:binary to format:file, add SDK enhancements (DA-894) (**BREAKING**)


### Bug Fixes

- Address code review findings — P0/P1/P2 fixes
- Use sys.executable instead of hardcoded .venv path in test_main.py (CI fix)
- Revert manual version bump to 0.4.9, let release workflow handle bump


### Documentation

- **plan**: Add PLAN-DA-894 for format:binary → format:file migration
- **plan**: Revise PLAN-DA-894 with architecture review findings
- **plan**: Add end-to-end file flow, release coordination, and reference docs
- **plan**: Simplify file flow to CDS-only — remove MODE A browser upload
- **plan**: Add file field validation helper and x-* extensions
- **plan**: Hard break — remove dual detection, promote httpx
- **plan**: Add manifest format enforcement via Pydantic validator
- **plan**: Add full workflow diagram and manifest enforcement diagram
- **plan**: Clarify HTTP client choice in publisher, add CLI validate utility
- **plan+readme+example**: Add utilities section, architecture decisions, echo node example
- Add logging section to Python README, expand root README features, update plan checkboxes


### Style

- Remove unused SDKVersionMiddleware import in test_middleware
- Fix ruff N812 and I001 in test files — use __version__ directly


### Miscellaneous Tasks

- Add workflow_dispatch and __init__.py bump to release workflow
- Regenerate poetry.lock (remove python-multipart, promote httpx to main)
- Configure git-cliff to not bump major on breaking for 0.x
- **release**: Prepare v0.5.0


## [0.4.9] - 2026-05-14

### Bug Fixes

- **release**: Upload Python SDK as release assets instead of GitHub Packages


### Miscellaneous Tasks

- **release**: Prepare v0.4.9


## [0.4.8] - 2026-05-14

### Bug Fixes

- **release**: Use twine for GitHub Packages publish


### Miscellaneous Tasks

- **release**: Prepare v0.4.8


## [0.4.7] - 2026-05-14

### Bug Fixes

- **release**: Use GH_PAT for GitHub Packages publish


### Miscellaneous Tasks

- **release**: Prepare v0.4.7


## [0.4.6] - 2026-05-14

### Bug Fixes

- **release**: Configure poetry publish repository URL for GitHub Packages


### Miscellaneous Tasks

- **release**: Prepare v0.4.6


## [0.4.5] - 2026-05-14

### Bug Fixes

- **release**: Unconditional version bump, detect only for publish gate
- **release**: Restore pull-requests read permission for git-cliff GitHub API
- **release**: Remove --no-update flag incompatible with Poetry 2.x


### Miscellaneous Tasks

- **release**: Prepare v0.4.5


## [0.4.4] - 2026-05-14

### Bug Fixes

- **release**: Export version variable for Python bump and sync poetry.lock


### Miscellaneous Tasks

- **release**: Prepare v0.4.4


## [0.4.3] - 2026-05-14

### Refactoring

- Combine release and publish into single workflow (#5)


### Miscellaneous Tasks

- **release**: Prepare v0.4.3


## [0.4.2] - 2026-05-14

### Bug Fixes

- Prevent release workflow from re-triggering on changelog commits (#4)


### Miscellaneous Tasks

- **release**: Prepare v0.4.2


## [0.4.1] - 2026-05-14

### Features

- Add git-cliff semantic versioning and automated release workflow (#2)


### Bug Fixes

- Unified monorepo versioning with per-language selective publish (#3)


### Refactoring

- Restructure as polyglot monorepo with GitHub Packages CI/CD (#1)


<!-- generated by git-cliff -->
