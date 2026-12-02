# SDK release verification report — PASS

- Verdict: **PASS**
- Candidate: `dev worktree (built from source)` @ `f894938`
- Baseline: release `v1.13.0` (supported stable assets)
- Fixture cases: 28 x 2 languages x 2 versions over real loopback HTTP

## Assets under comparison

| Asset | File | sha256 | Version | Source | Module origin (served from) |
|---|---|---|---|---|---|
| candidate/python | `canvastekk_workflow_sdk-0.54.0-py3-none-any.whl` | `f91611aa098d81ca…` | 0.54.0 | built-from-source (dev worktree) | `/tmp/opencode/rv-339-final2/venv-py-candidate/lib/python3.12/site-packages/canvastekk_workflow_sdk/__init__.py` |
| baseline/python | `canvastekk_workflow_sdk-1.13.0-py3-none-any.whl` | `ad2d0e958af4cc46…` | 1.13.0 | release v1.13.0 | `/tmp/opencode/rv-339-final2/venv-py-baseline/lib/python3.12/site-packages/canvastekk_workflow_sdk/__init__.py` |
| candidate/typescript | `betekk-canvastekk-workflow-sdk-0.54.0.tgz` | `fec240c9bc81b0b1…` | 0.54.0 | built-from-source (dev worktree) | `file:///tmp/opencode/rv-339-final2/ts-candidate/node_modules/@betekk/canvastekk-workflow-sdk/dist/express.js` |
| baseline/typescript | `canvastekk-workflow-sdk-1.13.0.tgz` | `409f50eb41ee1fb1…` | 1.13.0 | release v1.13.0 | `file:///tmp/opencode/rv-339-final2/ts-baseline/node_modules/@betekk/canvastekk-workflow-sdk/dist/express.js` |

## Findings

- Fatal: **0** (break the release check)
- Warnings: 0
- Info: 2

### Info

- **KNOWN_EXCEPTION_PINNED** — case `hook-no-override` (tracked: betekk/canvastekk-tracker#3745): known exception 'ts-hook-declared-but-501' holds: pinned behavior unchanged (hook-no-override, manifest-plain-routes)
- **KNOWN_EXCEPTION_PINNED** — case `manifest-plain-routes` (tracked: betekk/canvastekk-tracker#3745): known exception 'ts-hook-declared-but-501' holds: pinned behavior unchanged (hook-no-override, manifest-plain-routes)

## Known baseline exceptions

- **ts-hook-declared-but-501** — tracked: betekk/canvastekk-tracker#3745
  - The default TypeScript node advertises /hook in the served contract (SDK_SERVED_CONTRACT_ROUTES) while the default hook() serves 501 Not Implemented, so the engine's registration presence gate (every declared route answers non-5xx) rejects SDK-served TypeScript nodes without a hook() override. Python filters /hook from the declared contract for nodes without an override (since 0.67.0) but still mounts the route; both languages answer 501 on POST /hook when the override is absent.
  - Follow-up: Tracked in betekk/canvastekk-tracker#3745: stamp /hook into the served contract only when the node class overrides BaseNode.hook(). When that lands, manifest-plain-routes pins and this entry must be updated in the same change; until then the pinned values keep the divergence visible in every release report and any drift beyond the pinned values fails the check.

## Intentional language differences

- `manifest-plain-routes` (tracked: betekk/canvastekk-tracker#3745): TypeScript advertises /hook in the served contract while the default hook() serves 501; Python filters the declaration for nodes without an override. The engine's registration presence gate rejects declared routes answering 5xx.
- `execute-missing-run-id`: Validation-framework difference: pydantic 422 vs zod 400 with an issues array. Status class and presence of detail are shared; exact code and errors shape are language-specific.
- `execute-malformed-json`: Malformed JSON handling differs: FastAPI's route-level try/except answers 400; Express 5 hands the body-parse error to the SDK error middleware which answers 500. Stable across baseline and candidate.
- `execute-account-id-malformed`: X-Account-Id parsing exists only in the Python adapter (DA-2242 adoption); the TypeScript adapter ignores the header. Engine callers send a valid numeric header, so the wire difference only surfaces on malformed input.
- `method-not-allowed`: Framework difference: FastAPI derives 405 from the route table; Express without an explicit handler answers 404.
- `file-input-policy-block`: Python surfaces the URL-policy violation as a generic execution failure (raw ValueError from the policy guard); TypeScript wraps it as NodeIOError with error_code IO_ERROR and a URL_POLICY_BLOCKED sub_code detail. Both fail closed; the envelope detail differs. Pinned from observed baseline v1.13.0 and candidate behavior (stable across both).

## Shared wire contracts vs Python-only authoring features

The fixture suite compares the **shared wire contracts** — the HTTP behavior both SDKs serve. The following are Python-only authoring surfaces, deliberately not part of the wire comparison and not ported to TypeScript for parity:
- **CheckNodeBase** — Python-only authoring base class for check-style nodes; an authoring surface, not a wire contract. Not ported to TypeScript.
- **streaming check-result reader** — Python-only authoring/reader API for streaming check results; not part of the HTTP node contract compared by this suite.
- **deployment cleanup command** — Python-only deployment cleanup; explicitly not ported to TypeScript to satisfy parity (issue #339 acceptance criterion).

## Evidence matrix

Per-case pinned observation per leg (`PASS` = pinned expectation met).

| Case | Config | Node | py/candidate | py/baseline | ts/candidate | ts/baseline |
|---|---|---|---|---|---|---|
| `live-probe` | guarded | echo | PASS | PASS | PASS | PASS |
| `ready-probe` | guarded | echo | PASS | PASS | PASS | PASS |
| `health-probe` | guarded | echo | PASS | PASS | PASS | PASS |
| `metrics-probe` | guarded | echo | PASS | PASS | PASS | PASS |
| `sdk-version-header` | guarded | echo | PASS | PASS | PASS | PASS |
| `manifest-plain-routes` | guarded | echo | PASS | PASS | PASS | PASS |
| `manifest-explicit-contract-routes` | guarded | dryrun | PASS | PASS | PASS | PASS |
| `manifest-hooked-routes` | guarded | hooked | PASS | PASS | PASS | PASS |
| `auth-missing-key` | guarded | echo | PASS | PASS | PASS | PASS |
| `auth-wrong-key` | guarded | echo | PASS | PASS | PASS | PASS |
| `execute-success` | guarded | echo | PASS | PASS | PASS | PASS |
| `execute-protocol2` | guarded | echo | PASS | PASS | PASS | PASS |
| `execute-protocol3-capped` | guarded | echo | PASS | PASS | PASS | PASS |
| `execute-protocol-junk` | guarded | echo | PASS | PASS | PASS | PASS |
| `execute-missing-run-id` | guarded | echo | PASS | PASS | PASS | PASS |
| `execute-malformed-json` | guarded | echo | PASS | PASS | PASS | PASS |
| `execute-node-failure` | guarded | failing | PASS | PASS | PASS | PASS |
| `execute-account-id-malformed` | guarded | echo | PASS | PASS | PASS | PASS |
| `execute-dryrun-unsupported` | guarded | echo | PASS | PASS | PASS | PASS |
| `execute-dryrun-supported` | guarded | dryrun | PASS | PASS | PASS | PASS |
| `hook-no-override` | guarded | echo | PASS | PASS | PASS | PASS |
| `hook-override` | guarded | hooked | PASS | PASS | PASS | PASS |
| `unknown-route` | guarded | echo | PASS | PASS | PASS | PASS |
| `method-not-allowed` | guarded | echo | PASS | PASS | PASS | PASS |
| `file-input-policy-block` | guarded | filecat | PASS | PASS | PASS | PASS |
| `manifest-mode-dev` | devmode | echo | PASS | PASS | PASS | PASS |
| `file-input-download` | devmode | filecat | PASS | PASS | PASS | PASS |
| `callback-progress-ping` | devmode | progress | PASS | PASS | PASS | PASS |

## Scope and compliance

- This check builds release-candidate artifacts from source, downloads the supported baseline release assets, installs each into isolated environments, and compares them over loopback HTTP only.
- It cuts no release, publishes nothing to existing releases, dispatches no workflows, deploys and promotes nothing, and touches no production system or Point Cloud.
- Report regeneration: `python release-verify/runner.py --baseline-tag <tag> --report-dir <dir>` (see release-verify/README.md).
