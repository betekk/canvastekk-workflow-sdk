# CanvasTEKK Workflow SDK

Multi-language SDK for building CanvasTEKK Workflow Engine nodes. Each language implementation is self-contained in its own directory.

## Available SDKs

| Language | Status | Package | Directory |
|----------|--------|---------|-----------|
| Python | Available | `canvastekk-workflow-sdk` | [`python/`](./python/) |
| TypeScript | Available | `@betekk/canvastekk-workflow-sdk` | [`typescript/`](./typescript/) |

> **Feature parity rule:** every new SDK feature ships to both `python/` and `typescript/` in the same change — a feature is "done" only when both stacks have it (verified by mirrored tests).

## Features

### HS Photo Assessment Outputs

The [assessment.v1 contract](schemas/workflow-output/assessment/README.md)
defines a shared node output for one-photo B2 and two-photo B1 findings.
Both SDKs expose the literal `assessment.v1` writer schema and example
outputs through the envelope APIs, while retaining the SDK v1.30 writer and reader APIs.

### SDK Version in Manifest

The `/manifest` endpoint auto-injects `sdk_version` (read from the installed package version). The engine records it as advisory drift telemetry — compatibility is judged by the served contract, not the wheel version:

```json
{
  "id": "segment-v1.0.0",
  "name": "segment",
  "version": "1.0.0",
  "sdk_version": "0.6.0",
  "mode": "dev",
  "input_schema": { ... }
}
```

`sdk_version` and `mode` are never set by node authors — they are injected at the endpoint level. Since v0.28 the manifest also carries `code_digest` — a sha256 of the handler module source computed at startup, so any code change changes the served manifest.

### X-SDK-Version Response Header

All SDK HTTP responses include `X-SDK-Version: <version>` (e.g. `0.6.0`). This enables engine-side version-aware routing and debugging without parsing response bodies. Follows the same convention as Stripe, AWS SDKs, and Twilio.

### Kubernetes Health Probes

Standard liveness and readiness endpoints for container orchestration:

| Endpoint | Purpose | Behavior |
|----------|---------|----------|
| `GET /live` | Liveness — "don't restart me" | Returns 200 if the process is alive. Kubernetes restarts the pod if this fails. |
| `GET /ready` | Readiness — "send me traffic" | Returns 200 when ready to accept traffic. Calls `node.health_check()` if defined. Kubernetes removes the pod from service if this fails. |

`GET /health` is the node's own check: `status`, `node_id`, the node's `version` and `checks`. When the deployer sets `CANVASTEKK_APP_VERSION`, it also reports that value as `app_version` (see the language READMEs, "Deployed App Version in Health").

See [`examples/deployment/`](./examples/deployment/) for Kubernetes manifest examples.

### Environment Mode

`CANVASTEKK_NODE_ENV` controls the `mode` field in `/manifest`:

| Env Value | Manifest `mode` | Use Case |
|-----------|----------------|----------|
| `dev`, `development`, `test` | `"dev"` | Local development (default) |
| `uat`, `staging` | `"uat"` | User acceptance testing |
| `production` | `"production"` | Production deployment |

The engine reads `mode` to adjust routing, test behavior, and logging verbosity.

### Structured Logging

Production-ready structured logging configured automatically at app startup:

- **Console format** (default): human-readable lines. `text` is a legacy alias for `console`.
- **JSON format** (opt-in): one JSON object per line for CloudWatch Logs Insights, Datadog, or ELK.
- **Correlation IDs**: `run_id` and `node_id` automatically included in structured logs
- **Zero config**: override the defaults with the [logging environment variables](#core).

See [`python/README.md`](./python/) for the full logging guide.

### Auto-Download Pipeline

The SDK automatically downloads presigned URL file inputs before calling `execute()`:

- URL inputs (`https://`/`http://`) are downloaded to `context.downloads_dir`
- Downloaded files are auto-validated against `x-accept` and `x-maxSizeBytes`
- `execute()` receives local file paths, not URLs
- Download metadata available via `context.metadata[field_name]`

```python
def execute(self, inputs, context):
    cloud_path = Path(inputs["point_cloud"])  # already a local file
    data = cloud_path.read_bytes()
```

### Test Utilities (`LocalFileServer`)

Test the full presigned URL download pipeline without S3 or mocking. Uses `ThreadingHTTPServer` for concurrent request support:

```python
from canvastekk_workflow_sdk import LocalFileServer, NodeExecutionRequest

with LocalFileServer(tmp_path) as server:
    url = server.url_for("scan.las")
    response = MyNode().run(NodeExecutionRequest(
        run_id="test", node_id="n1",
        inputs={"input_file": url},
    ))
    assert response.status == "pass"
```

The SDK's auto-download only triggers on `http://`/`https://` values — a plain local path bypasses the pipeline. `LocalFileServer` serves real HTTP so the full download → validate → execute path runs end-to-end.

### CLI Manifest Validation

Offline validation without starting the server (also checks that `input_schema` / `output_schema` are structurally valid draft-7 JSON schemas):

```bash
python -m canvastekk_workflow_sdk validate my_node.handler:manifest --json
```

### Registration Pre-flight (registry diff)

`ctk probe` runs the offline registration probes and — with `--engine-url` — additionally fetches the published definition by name and applies the engine's registration gate locally (#233): same-version data drift (the deploy-time 409 `node_version_immutable`) and version downgrades fail in seconds instead of at minute 20 of a deploy. Requires `CANVASTEKK_NODE_REGISTRATION_KEY` (or `CANVASTEKK_REGISTRY_TOKEN`) in the environment; without the flag, the credential, or with the engine unreachable, the registry diff is skipped with a warning and the offline probes stay authoritative. The bump level (major/minor/patch) is never judged — that stays the author's declaration.

```bash
python -m canvastekk_workflow_sdk probe my_node.handler:manifest --engine-url https://cwe-dev.canvastekk.com --json
```

### Manifest Diff (breaking-change classification)

Classify changes between two manifest exports before publishing a new version:

```bash
python -m canvastekk_workflow_sdk diff old.json new.json
```

### Workflow Input Contract

Inputs a user fills declare their type, their allowed values and a checked default, from one data file shared by both SDKs (#357):

- `x-input-type`: one of `NUMBER`, `INTEGER`, `BOOLEAN`, `CHOICE`, `TEXT`, `TEXT_LIST`, `FILE`, `FILE_LIST`. The type the frontend shows.
- `x-allowed`: the allowed values stated with the `x-verdict` operators (`{"GT": 0, "LTE": 1}`), restating the standard keywords that validators keep enforcing.
- `WorkflowInputBuilder` helpers write both keys and the keywords together; `description` is required.
- `workflow_input_warnings` lists a missing or mismatching type, `x-allowed` that disagrees with the keywords, a missing description and an invalid default (checked against the type, then `x-allowed`, then the keywords). Warnings only: nothing that validates today starts failing, and `WorkflowNodeManifest.input_warnings` never reaches the wire.

```python
from canvastekk_workflow_sdk.workflow_inputs import WorkflowInputBuilder, workflow_input_warnings

input_schema = {
    "type": "object",
    "properties": {
        "min_confidence": WorkflowInputBuilder.number(
            description="Smallest confidence a finding needs before the check reports it.",
            allowed={"GT": 0, "LTE": 1},  # also writes exclusiveMinimum 0 and maximum 1
            default=0.6,
        ),
        "model_file": WorkflowInputBuilder.file(description="The model to check."),  # a CDS file ID; no default
    },
    "required": ["model_file"],
}
assert workflow_input_warnings(input_schema) == []
```

```ts
// Browser-safe subpath: imports only zod, so no transpilePackages is needed.
import { WorkflowInputBuilder, workflowInputWarnings } from "@betekk/canvastekk-workflow-sdk/workflow-inputs";

const minConfidence = WorkflowInputBuilder.number("Smallest confidence a finding needs.", { allowed: { GT: 0, LTE: 1 }, default: 0.6 });
workflowInputWarnings({ type: "object", properties: { min_confidence: minConfidence } }); // []
```

Python's `ctk validate` and both SDKs' `ctk probe` print input warnings as `INPUT:` lines. With `--json`, read `input_warnings`; the existing `warnings` list and exit code are unchanged, so existing validation gates keep working on upgrade. Upgrading the SDK alone needs no node version bump; adopting the keys or adding descriptions changes manifest data, so bump the node version (the manifest diff treats both keys as annotations, not breaking). Registry maintainers can survey definitions or exported manifests with `python -m canvastekk_workflow_sdk survey <dir> [--json]`.

For inputs wired directly from START to a node, `workflow_input_contract_differences` / `workflowInputContractDifferences` compares the limits both sides declare and the input types when both resolve. Equivalent keyword and `x-allowed` forms match. Descriptions may use different wording and are never compared. `workflow_input_contract_to_copy` / `workflowInputContractToCopy` returns only the node's declared contract keys, including its description when present. Merge the returned keys over the START input and merge any nested `items` patch into the existing `items` schema. See the `canvastekk-node-patterns` skill, "Declaring inputs", for the operator table and wiring rules.

#### Cross-input requirements

Since `workflow-input-types` 1.1.0, START's `input_schema` can declare how its user inputs must be filled together. At the schema root, alongside `properties`:

```json
{
  "anyOf": [{"required": ["zone"]}, {"required": ["level"]}],
  "dependentRequired": {"level": ["datum"]}
}
```

This accepts a zone, a level with a datum, or both. Use `oneOf` in place of `anyOf` if exactly one group must be filled. A group matches when all its inputs are filled; a dependency applies only when its trigger is filled. Every referenced name must be declared in `properties` and available for the user to fill.

The SDK checks the supplied values: missing and null are empty, while `0`, `false`, `""` and `[]` count as filled. Defaults are not applied by the SDK's rule reader. Continue to validate property types and bounds separately. Plain JSON Schema `required` tests key presence (so it counts null), and Draft 7 does not evaluate `dependentRequired`; use the SDK validator for the fill semantics above.

- Lint the START schema with `workflow_input_warnings(schema, start=True)` or `workflowInputWarnings(schema, { start: true })`.
- Read rules for a form with `read_workflow_input_requirements(schema, values)` or `readWorkflowInputRequirements(schema, values)`. Each group lists its required and missing inputs by name and title (falling back to the name). Rule status is `met`, `missing`, `conflict` (multiple `oneOf` matches), or `inactive` (dependency trigger is empty).
- Validate the rules with `validate_workflow_input_requirements(schema, values)` or `validateWorkflowInputRequirements(schema, values)`. Check `valid` to accept the value set, `warnings` for declaration problems and `unmet` for missing or conflicting rules.

The Python functions are in `canvastekk_workflow_sdk.workflow_inputs`; TypeScript offers the same API on `@betekk/canvastekk-workflow-sdk/workflow-inputs` for browser use.

#### Definition input warnings

Since `workflow-input-types` 1.2.0, one call lints a whole workflow definition: `workflow_definition_input_warnings(spec, node_input_schemas)` in `canvastekk_workflow_sdk.workflow_inputs`, and `workflowDefinitionInputWarnings(spec, nodeInputSchemas)` on `@betekk/canvastekk-workflow-sdk/workflow-inputs`. It returns `workflow_input_warnings` entries in a fixed order:

1. Every warning of the START input schema, linted with `start=True`, so cross-input requirement problems are included.
2. One `wired_input_mismatch` per direct START-to-node edge whose START input and node input declare different limits or input types, by the `workflow_input_contract_differences` rules. Its `input` is the START input name; its message reads `Start input 'limit' differs from 'check.threshold' in x-allowed, minimum.`

```python
from canvastekk_workflow_sdk import workflow_definition_input_warnings

warnings = workflow_definition_input_warnings(
    spec,
    {
        "start": {"slug": "__start__"},
        "check": {"slug": "width-check", "input_schema": node_input_schema},
    },
)
```

```ts
import { workflowDefinitionInputWarnings } from "@betekk/canvastekk-workflow-sdk/workflow-inputs";

const warnings = workflowDefinitionInputWarnings(spec, {
  start: { slug: "__start__" },
  check: { slug: "width-check", input_schema: nodeInputSchema },
});
```

`spec` is the definition spec (`input_schema`, `nodes`, `edges`). `node_input_schemas` maps each spec node id to that node's `slug` and `input_schema` as the registry resolved them, or `None` (`null`) for a node that did not resolve; other keys are ignored. Pass no map to lint the START schema alone.

An edge is not compared when its source node's slug is not `__start__` or its target node's slug is `__end__`; when `from_output` is `output` or `default`; when `to_input` is `input` or `default`; when `from_output` starts with `literal:`; when either name contains a dot; or when `edge_type` is `failure`. A node missing from the map, a node without an input schema and an input that either side does not declare skip their edge. The function never raises on a malformed spec or edge; edge structure stays with the engine's own validation. These are the workflow engine's skip rules, so call this function instead of copying them.

`wired_input_mismatch` is part of `WORKFLOW_INPUT_WARNING_CODES`. `workflow_input_warnings` never emits it, so node manifests, the `validate` and `probe` reports and the survey command are unchanged. Contracts 1.1.0 and 1.0.0 stay in the package.

#### Minimum version bump for START inputs

Compare the previous deployed definition's START `input_schema` with the draft's START `input_schema`:

```python
from canvastekk_workflow_sdk import workflow_definition_minimum_bump

result = workflow_definition_minimum_bump(previous_input_schema, next_input_schema)
```

```ts
import { workflowDefinitionMinimumBump } from "@betekk/canvastekk-workflow-sdk/workflow-inputs";

const result = workflowDefinitionMinimumBump(previousInputSchema, nextInputSchema);
```

The result has a `bump` and `reasons`, each with `code`, `input` and `message`. If changes call for different bumps, the result gives the highest bump and the input reasons for it. For a changed rule that applies to the START object, a reason can use one affected input to identify the object.

| Minimum | Change |
|---|---|
| `major` | Remove a declared input, make an input required, or add a required input. Remove or narrow a type, including `number` to `integer` or removing `null`. Remove an accepted choice, forbid a value, add a pattern, or tighten a numeric, length, size, uniqueness, or divisibility limit. Reject a previously accepted combination under `anyOf`, `oneOf`, or `dependentRequired`. |
| `minor` | Add an optional input, make an input optional, widen a type or allow `null`. Add a choice, remove a forbidden value or pattern, or loosen a limit. Accept more combinations without rejecting an old one. Change a default or another input behavior annotation without narrowing validation. |
| `patch` | Change only display metadata such as the input title, description, or examples. |
| `none` | Identical or equivalent supported declarations: for example, reordered choices, an equivalent nullable branch, a restated `x-allowed` mirror, or an equivalent set of cross-input requirements. |

The same validation rules apply to homogeneous array `items`; those reasons name the containing input. Ordinary constraints use JSON Schema keywords. Cross-input requirements consider a value filled when it is present and non-null; defaults are not applied to this comparison. The classifier handles supported START declarations and errs toward `major` when it cannot establish compatibility for a changed validation keyword or complex schema. It does not decide a first deploy's version or compare nodes, edges, or outputs. For an existing definition, the engine can take the larger of this result and its structural bump.

### Template Variable Substitution

The workflow engine automatically resolves `{{variable}}` placeholders in string node inputs after edge resolution. Node authors receive fully resolved strings — no code changes needed.

```json
{"folder_path": "{{report_id}}/runs/{{run_id}}/output/zip/"}
```

After engine resolution: `"13/runs/abc-123/output/zip/"`. See [EXTERNAL-AUTHOR-GUIDE](./docs/EXTERNAL-AUTHOR-GUIDE.md#template-variable-substitution) for the full guide.

## Quick Start

### Python

**Option A — `pip install` from GitHub Packages (requires PAT):**

> GitHub Packages PyPI registry requires a Personal Access Token (PAT) with `read:packages` scope even for public packages. Create one at [GitHub Settings > Developer settings > Personal access tokens](https://github.com/settings/tokens).

```bash
# URL-embedded credentials (quick start)
pip install canvastekk-workflow-sdk \
  --index-url https://USERNAME:TOKEN@pypi.pkg.github.com/betekk/

# Or use ~/.netrc (recommended for repeated use):
# machine pypi.pkg.github.com
#   login USERNAME
#   password TOKEN
pip install canvastekk-workflow-sdk \
  --index-url https://pypi.pkg.github.com/betekk/
```

**Option B — Direct wheel download from GitHub Releases (no auth):**

```bash
# Download from https://github.com/betekk/canvastekk-workflow-sdk/releases
pip install canvastekk_workflow_sdk-VERSION-py3-none-any.whl
```

**Develop locally:**

```bash
cd python/
python3.12 -m venv .venv
source .venv/bin/activate
pip install poetry
poetry install
```

All commands (`poetry run pytest`, `poetry run ruff check`, etc.) run from `python/`.

See [`python/README.md`](./python/) for full documentation.

### TypeScript

**Install from GitHub Packages:**

```bash
npm install @betekk/canvastekk-workflow-sdk \
  --registry https://npm.pkg.github.com/betekk
```

**Develop locally:**

```bash
cd typescript/
npm install
```

All commands (`npx vitest run`, `npx tsc --noEmit`, `npx tsup`, etc.) run from `typescript/`.

See [`typescript/README.md`](./typescript/) for full documentation.

## Workflow Builder & Local Runner

Build, validate, and test-run workflow DAGs locally without the engine:

```python
from canvastekk_workflow_sdk import WorkflowBuilder, WorkflowRunner
from canvastekk_workflow_sdk.workflow.node_executor import InProcessNodeExecutor

# Build a workflow
spec = (
    WorkflowBuilder()
    .add_start("start", outputs=["point_cloud"])
    .add_node("segment", slug="segmentation-v1.0.0", inputs={"method": "dbscan"})
    .add_end("end")
    .connect("start", "segment", from_output="point_cloud", to_input="input_file")
    .connect("segment", "end", from_output="instances", to_input="result")
    .build()  # validates the DAG
)

# Test run locally with WorkflowNodeBase instances
executor = InProcessNodeExecutor()
executor.register("segmentation-v1.0.0", MySegmentNode())

runner = WorkflowRunner(executor)
result = runner.run(spec, inputs={"point_cloud": "/data/scan.las"})
print(result.status)          # "completed" or "failed"
print(result.final_outputs)   # {"result": ...}
print(result.output_dir)      # Path or None (auto-cleaned temp dir)

# Export for engine
spec.model_dump(mode="json")  # POSTable to /api/workflows/definitions/
```

See [`python/README.md`](./python/) for the full workflow builder guide.

### Wire-Format Convention (snake_case)

Both SDKs use **snake_case** for wire-format field names — matching the CanvasTEKK Workflow Engine's `SaveWorkflowRequest.spec` schema. The TypeScript SDK uses a dual-layer approach:

- **Builder API** (`connect()`, `addNode()`, etc.) uses **camelCase** parameters — idiomatic TypeScript
- **Wire-format types** (`WorkflowEdgeDefinition`, `Instance`, `BoundingBox3D`, etc.) use **snake_case** fields — matching the Python SDK and engine

See [`typescript/README.md`](./typescript/) for the full migration guide with old → new field name tables.

## Deployment Ladder

Three ways to put a node on the engine's map. Pick the rung that matches where your code lives — climb only as far as you need.

### Rung 1 — SDK-served (recommended)

The SDK mounts your HTTP contract for you: `create_workflow_node_app` serves `/execute`, `/health`, `/manifest` (plus the optional routes), stamps the manifest's effective contract, and implements `dry_run` for free.

Node servers clean each attempt's downloads after execution and uploads.
Server download folders are unique per attempt, so use `context.downloads_dir`
(Python) or `context.downloadsDir` (TypeScript) rather than constructing the
path from the output directory.
On a custom `CANVASTEKK_OUTPUT_DIR`, deployers clear retained outputs,
including successful unuploaded pass-through files. Python also removes the
whole node folder on normal completion or failure on a `/tmp` base. See
[file retention](examples/deployment/README.md#file-retention).

```python
from canvastekk_workflow_sdk import create_workflow_node_app
from my_node.handler import MyNode

app = create_workflow_node_app(MyNode())  # contract stamped from the manifest (D8)
```

Deploy the container, then register (see [External Author Guide, step 5](./docs/EXTERNAL-AUTHOR-GUIDE.md#step-5-register-with-the-engine) for the registry credential and parameters):

```python
from canvastekk_workflow_sdk.workflow_node_registry import register_workflow_node

register_workflow_node(
    MyNode(),
    registry_url="https://engine.example.com/api/workflows/nodes/",
    invoke_url="https://my-node.example.com",
    service_token="svs_xxx",
    verify=True,  # probes the served contract before registering
)
```

### Rung 2 — Self-hosted (Flask, Django, anything)

You serve the contract yourself; the SDK still validates, verifies, and registers. The full public specification — routes, payloads, status semantics, dry-run rules — lives in the engine repo: **[The Node HTTP Contract](https://github.com/betekk/canvastekk-workflow-engine/blob/dev/fastapi_app/docs/node-http-contract.md)** (every route with examples + the conformance bar the engine's registration gate enforces). Declare what you mount, implement the routes (including `dry_run` if you declare it — see [`docs/dry-run-contract.md`](./docs/dry-run-contract.md)), and let the verifier judge the deployment:

```python
from flask import Flask, jsonify, request

app = Flask(__name__)

@app.get("/health")
def health():
    return jsonify(status="healthy")

@app.get("/manifest")
def manifest():
    return jsonify(MY_MANIFEST)  # WorkflowNodeManifest.to_dict() — declares your routes

@app.post("/execute")
def execute():
    payload = request.get_json(force=True)
    if payload.get("dry_run"):
        return jsonify(status="pass", execution_id=f"dryrun-{payload['run_id']}",
                       outputs={}, token_usage=0.0, dry_run=True)
    return jsonify(run(payload["inputs"]))
```

Same registration call as Rung 1 — `verify=True` probes whatever your manifest declares, so a route you declared but didn't mount fails loudly at registration, not in production.

### Rung 3 — No HTTP (in-process only)

No server, no `invoke_url`, no HTTP probes. Register with
`invoke_type="in-process"` (an engine-side admin-gated surface — first-party
seeds and terminal nodes only); `verify=True` is unavailable by definition
(nothing to probe):

```python
register_workflow_node(
    MyNode(),
    registry_url="https://engine.example.com/api/workflows/nodes/",
    invoke_type="in-process",
)
```

> **`invoke_type="lambda"` is not a platform surface** (removed 2026-10,
> [#131](https://github.com/betekk/canvastekk-workflow-sdk/issues/131)):
> the engine never invokes AWS Lambda functions directly — every node is an
> HTTP-contract node. A Lambda-hosted node is reached via its **Function
> URL** (or the shared gateway) and registers exactly like Rung 1/2 with
> `invoke_type="http"`. Passing `"lambda"` raises a `ValueError` at
> registration.

### Who calls `invoke_url`?

| Caller | When | Credential | Where the credential comes from |
|--------|------|------------|--------------------------------|
| SDK verifier (registration-time probes) | `register_workflow_node(..., verify=True)` | `X-API-Key` | the `api_key` parameter you pass to `register_workflow_node` — never serialized into the registry payload |
| Engine (execution time) | every workflow run that reaches your node | engine-issued run token in `X-API-Key` | minted by the engine for each dispatch and checked by the node's central auth |
| Gateway / workflow consumers | when a workflow step targets your node | same as engine execution time | same channel |

The registration `service_token` authenticates **the engine registry only** — it never travels to your node.

### Serve → verify → register → probes

```mermaid
sequenceDiagram
    participant A as Author / CI
    participant N as Node (invoke_url)
    participant SDK as SDK verifier
    participant E as Engine registry

    A->>N: deploy (serve the declared contract)
    A->>SDK: register_workflow_node(verify=True)
    SDK->>N: GET /manifest (derives the probe set)
    N-->>SDK: manifest (contract routes)
    SDK->>N: probe each declared route (+ dry-run positive if declared)
    N-->>SDK: per-route PASS/FAIL
    alt all routes conform
        SDK->>E: POST manifest (service_token)
        E-->>SDK: created / updated
        E->>N: execution-time invokes at run time
    else any route fails
        SDK-->>A: WorkflowNodeRegistrationError (per-route report; nothing registered)
    end
```

## Architecture

The SDK provides registry-level node definition tools and a local workflow builder. In the engine's terminology:

| SDK Type | Engine Type | Purpose |
|----------|-------------|---------|
| `WorkflowNodeManifest` | `WorkflowNodeManifest` | Registry-level node type (schemas, metadata, styles, invocation config) |
| `workflow.WorkflowDefinitionNode` | `WorkflowDefinitionNode` | Node instance within a workflow definition (inputs, position, edges) |
| `workflow.WorkflowDefinitionSpec` | `WorkflowDefinitionSpec` | Complete workflow definition (nodes + edges as a DAG) |

Node authors define `WorkflowNodeManifest`. The engine handles `WorkflowDefinitionNode` internally when building workflow definitions.

The SDK's `workflow` module lets end users build, validate, and test-run complete workflow DAGs locally without the engine. `WorkflowDefinitionSpec.model_dump(mode="json")` produces JSON directly POSTable to the engine's `/api/workflows/definitions/` endpoint (the canonical slashed path — the unslashed form is a redirect).

**Versioning:** `WorkflowNodeManifest.version` is the node's semantic version string (e.g., `"1.0.0"`). The engine uses this version directly and enforces immutability — re-registering with the same version and changed data is rejected. Bump the version for any schema or metadata changes.

Project structure:

| Directory | Purpose |
|-----------|---------|
| `python/` | Python SDK source, tests, and package config |
| `typescript/` | TypeScript SDK source, tests, and package config |
| `docs/` | External-facing documentation |
| `examples/` | Reference node implementations and deployment templates |
| `PLANS/` | Implementation plan files per ticket |
| `.github/workflows/` | CI/CD and release workflows |

Each language SDK follows the same pattern:

```
<language>/
├── src/                  # SDK source code
├── tests/                # Test suite
├── <package-config>      # package.json, pyproject.toml, etc.
├── README.md             # Language-specific documentation
└── .github/workflows/    # CI/CD (in repo root)
```

### Adding a New Language

1. Create a new directory at the repo root (e.g., `typescript/`)
2. Initialize with language-appropriate package manager
3. Mirror the same API surface as existing SDKs:
   - `WorkflowNodeBase` class with `execute()` method
   - `WorkflowNodeManifest` with schema validation
   - HTTP endpoints: `/execute`, `/health`, `/manifest`, `/hook`, `/metrics`
   - Error handling with structured error codes
4. Add CI workflow at `.github/workflows/ci-<lang>.yml`
5. Add publish workflow at `.github/workflows/publish-<lang>.yml`
6. Update this README with the new language entry

## Utilities

### Release Verification

Before a release, the SDK's HTTP contracts are compared between the release-candidate artifacts and the supported baseline release over real loopback HTTP — same fixtures, both languages, installed artifacts only. See [`release-verify/README.md`](./release-verify/README.md); the report from each run lands as a workflow-run artifact and job summary on pull requests to `dev`.

### CLI Manifest Validation

Node authors can validate their node definition offline without starting the server:

```bash
# Validate a node definition
python -m canvastekk_workflow_sdk validate my_node.handler:manifest

# Structured JSON output for CI
python -m canvastekk_workflow_sdk validate my_node.handler:manifest --json

# Exit codes: 0 = valid, 1 = validation errors
```

The validator checks:
- `format: "file"` enforcement (rejects `format: "binary"`)
- File fields use `type: "string"` (not `"object"` or `"array"`)
- Warns on file fields missing `x-accept` or `x-maxSizeBytes` extensions
- `input_schema` / `output_schema` are structurally valid draft-7 JSON schemas
- `output_schema` `required` lists no envelope fields (`error` / `error_type` / `error_code` — they travel on the response envelope, never in outputs; #257)

### CLI Manifest Diff

Compare two manifest JSON exports and classify the changes (mirrors the engine's
registration-time gate signal-for-signal):

```bash
# Human-readable report
python -m canvastekk_workflow_sdk diff old.json new.json

# Machine-readable JSON for CI
python -m canvastekk_workflow_sdk diff old.json new.json --json

# Exit codes: 0 = clean, 1 = breaking changes or errors, 2 = load failure
```

Classification rules:
- Removed output property — **breaking**
- Newly required input property — **breaking**
- New optional input, new output, metadata-only changes — non-breaking
- Same version + any change — error (publish a higher semver)
- Breaking changes with a non-MAJOR version bump — error
- Node name mismatch — error (publish a new node instead)

Breaking changes require a MAJOR version bump before registering. The engine
applies published definitions through its **Reconcile** workflow, not through
the retired reseed endpoint. Node deploys trigger it (`nodes-deployed`); to
run it yourself for an environment:

```bash
gh workflow run reconcile.yml -R betekk/canvastekk-workflow-engine -f environment=uat
```

It converges the definitions, restarts the engine, and verifies public
health, the definitions and a real workflow.

### SDK Provenance & Docs Fields

Node manifests carry a **stamped** `sdk_version` (computed from the installed SDK at instantiation — authors never set it) plus optional docs links. Both are exported through the registration payload's `constraints` channel:

```python
manifest = WorkflowNodeManifest(
    ...,
    docs_url="https://docs.example.com/my-node",
    changelog_url="https://docs.example.com/my-node/changelog",
)
```

The former `minimum_sdk_version` / `maximum_sdk_version` manifest fields were **removed** (v0.48, #123 / epic D16 *contract over versions*): versions are provenance metadata for the engine's drift report, never admission gates — node admission is judged by behavior (the live contract probe). Old manifests still declaring the legacy keys parse cleanly; the keys are silently dropped.

### Node Profile

An optional manifest field says what kind of building block a node is: `check`, `analysis`, `merge`, `advisory`, `transform` or `transfer` (#371). It is validated when the manifest is built, both SDKs enforce the same rules, and a manifest without it serializes as before. Vocabulary, rules and the registration wire: [Node profile](./docs/EXTERNAL-AUTHOR-GUIDE.md#node-profile-profile).

```python
manifest = WorkflowNodeManifest(
    ...,
    profile="merge",  # omitted from every serialized form when left out
)
```

### Central Token Auth

Org nodes authenticate engine calls with run-scoped tokens verified by the
engine. Nodes hold no platform credential:

```python
from canvastekk_workflow_sdk.auth import NodeAuth

app = create_workflow_node_app(node, auth=NodeAuth.central())  # reads CWE_API_BASE_URL
```

Verdicts are cached for up to 60 seconds, bounded by token expiry. If the
verifier is unreachable, the node returns 503. The deprecated
`legacy_key_env_var` option is ignored. For authenticated image checks
without external network access, point `CWE_API_BASE_URL` at a
[loopback verifier](docs/NODE-TOKEN-CONTRACT.md#offline-authenticated-probes).

### Output Upload Retry

Session-based output uploads retry transient part failures with backoff and
resume from server-reported state before completing (see `multipart.py`).
Terminal failures fail the execution — they are deterministic.

### AI Agent Setup

The SDK bundles portable agent skills (Agent Skills standard) that teach coding agents how to create CanvasTEKK workflow nodes correctly — without reading docs.

**Install from the repo (no Python needed) — project scope by default, like `npx skills add`:**

```bash
# List the bundled skills
npx github:betekk/canvastekk-workflow-sdk list

# Install into THIS project (./.agents/skills — default scope)
npx github:betekk/canvastekk-workflow-sdk add canvastekk-workflow-sdk-assistant

# Install to user scope (~/.agents/skills — all projects)
npx github:betekk/canvastekk-workflow-sdk add canvastekk-workflow-sdk-assistant -g
```

Pinned install / rollback: append `#v0.53.0` to the repo spec. Unreleased tree: `--ref main`. Preview targets without writing: `--dry-run`. Upgrade = re-run `add`. Each installed skill carries a `.skill-source.json` provenance stamp; `npx github:betekk/canvastekk-workflow-sdk list installed` shows what the project has vs the latest release (`--global` for user scope).

**Wheel users** (`pip install`-ed SDK) — one command in your node project:

```bash
# Copy skills + create AGENTS.md with routing rules
python -m canvastekk_workflow_sdk init --agents-md

# Copy skills only (skip AGENTS.md)
python -m canvastekk_workflow_sdk init

# Copy only the named skill(s), comma-separated
python -m canvastekk_workflow_sdk init --only canvastekk-workflow-sdk-assistant
python -m canvastekk_workflow_sdk init --only canvastekk-workflow-sdk-assistant,canvastekk-node-patterns --agents-md

# Overwrite existing files
python -m canvastekk_workflow_sdk init --agents-md --force
```

`init` without `--only` copies every bundled skill. `--only <skill>[,<skill>]` copies just the named ones; an unknown name exits 2 before anything is written and prints the bundled list. `--agents-md` and `--force` combine with either form.

This creates:

```
my-node-project/
├── .agents/skills/
│   ├── canvastekk-workflow-sdk-assistant/SKILL.md  # Entry point: contract gate, SDK Q&A, node audit
│   └── canvastekk-node-patterns/SKILL.md   # Domain pattern library
└── AGENTS.md                               # Skill routing + conventions
```

**Two bundled skills:**

| Skill | Purpose |
|-------|---------|
| `canvastekk-workflow-sdk-assistant` | Entry point — enforces the node contract on creation, answers SDK questions, audits existing nodes (version, dependencies, change classification) |
| `canvastekk-node-patterns` | 10 complete code examples — segmentation, measurement, plane detection, inference, auth, middleware, webhooks, testing |

**How it works:** After setup, your coding agent automatically discovers the skills. When you say *"create a workflow node that segments point clouds"*, the assistant skill gates the request on the node contract, then the patterns skill generates the correct SDK patterns — proper schemas, file I/O, Dockerfile, tests.

**Global setup** (works across all projects):

```bash
# -g installs straight to ~/.agents/skills (OpenCode and pi discover it)
npx github:betekk/canvastekk-workflow-sdk add canvastekk-workflow-sdk-assistant -g
npx github:betekk/canvastekk-workflow-sdk add canvastekk-node-patterns -g
```

> **Upgrading from an SDK version that scaffolded `.opencode/skills/`?**
> Remove the legacy copy first (`rm -rf .opencode/skills`), otherwise both
> copies stay discoverable and coding agents see each skill twice.

> The skills live in the Agent Skills standard layout (`.agents/skills/`), so
> the repo is also installable by ecosystem tooling built on that standard —
> no extra plumbing required.

## Examples

| Example | Directory | Description |
|---------|-----------|-------------|
| Echo Node | [`examples/echo_node/`](./examples/echo_node/) | Minimal node with file input/output and auto-download pipeline |
| Deployment | [`examples/deployment/`](./examples/deployment/) | Kubernetes manifest templates for deployers (not part of the SDK) |

## Environment Variables

The SDK reads the following environment variables. None are required by default — nodes work out of the box with no configuration.

### Core

| Variable | Default | Description |
|----------|---------|-------------|
| `CANVASTEKK_NODE_ENV` | `dev` | Node environment mode. `dev`/`development`/`test` → `"mode": "dev"`. `uat`/`staging` → `"mode": "uat"`. `production` → `"mode": "production"`. The engine reads this from `/manifest` to adjust routing and test behaviour. |
| `CANVASTEKK_LOG_LEVEL` | `INFO` | SDK-wide log level: `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL`. |
| `CANVASTEKK_LOG_FORMAT` | `console` | `console` gives human-readable output; `text` is its legacy alias. Set `json` to opt into one JSON object per line (CloudWatch/Datadog/ELK). |
| `CANVASTEKK_SDK_ALLOW_UNSUPPORTED` | unset | DA-3359 break-glass: set to `1` to keep running past the SDK support horizon (entrypoints otherwise raise; the horizon warns at import). |

### Authentication

Auth environment variables are only read when the corresponding `NodeAuth` backend is configured. If no auth is configured, none of these are needed.

| Variable | Auth Layer | Description |
|----------|-----------|-------------|
| `CWE_API_BASE_URL` | Central (`NodeAuth.central()`) | Base URL of the node-token verifier. |
| `CANVASTEKK_KEYCLOAK_SERVER_URL` | Keycloak (`NodeAuth.keycloak()`) | Keycloak base URL (e.g., `https://keycloak.example.com`). Requires `PyJWT` + `cryptography`. |
| `CANVASTEKK_KEYCLOAK_REALM` | Keycloak | Keycloak realm name. |
| `CANVASTEKK_KEYCLOAK_AUDIENCE` | Keycloak | Expected `aud` claim in JWT tokens. Optional — skip if tokens don't include `aud`. |

### Dev Mode

| Variable | Description |
|----------|-------------|
| `CANVASTEKK_DEV_MODE` | Set to `true`, `1`, or `yes` to **bypass all authentication**. Useful for local development. **Never enable in production.** |

## Local Development Logging (DA-3359)

Running a node locally prints one structured execution line per run:

```
execution slug=ifc-consolidate-lambda status=pass duration_ms=1420
```

- Output defaults to human-readable `console`. `text` is a legacy alias.
  Set `CANVASTEKK_LOG_FORMAT=json` to opt into one JSON object per line for
  log shippers.
- `CANVASTEKK_LOG_LEVEL` (default `INFO`) controls verbosity.
- If your host application configures its own logging handlers, the SDK
  leaves them untouched.

## Result Files

One standard JSON result file per run, written by the producing node through the SDK writer (Python `write_result_file`, TypeScript `writeResultFile`). Layout, manifest convention and header reader: [`docs/RESULT-FILE.md`](./docs/RESULT-FILE.md). The SDK also publishes the body schemas of the checks whose result both a producer and a reader must agree on (`model_check.check`, `model_check.suggestion`, `ifc.consolidation`, `point_cloud_check.check`, `point_cloud.contours`) under [`schemas/result-body/`](./schemas/result-body/README.md), each with a validator.

## Surface deviation (#353)

Three published pieces let the backend nodes and the frontend treat a deviation surface the same way (Python and TypeScript, mirrored tests):

| Piece | Python | TypeScript | Published at |
|---|---|---|---|
| Split a user surface into triangles using only its own points, in the given order | `from canvastekk_workflow_sdk.surface_triangles import split_into_triangles` | `import { splitIntoTriangles } from "@betekk/canvastekk-workflow-sdk"` | [`schemas/surface-triangles/`](./schemas/surface-triangles/README.md) |
| Validate a surface bundle's metadata (the triangles a run measures against) | `from canvastekk_workflow_sdk.surface_bundle import validate_surface_bundle_metadata` | `validateSurfaceBundleMetadata` | [`schemas/surface-bundle/`](./schemas/surface-bundle/README.md) |
| Validate a Point Cloud Checker result body (2.0.0, 2.1.0 or the minimal 3.0.0) and its summary; the shared 2.x histogram bins | `from canvastekk_workflow_sdk.point_cloud_check import validate_point_cloud_check_body, validate_point_cloud_check_summary, DEVIATION_HISTOGRAM_BINS_MM` | `validatePointCloudCheckBody`, `validatePointCloudCheckSummary`, `DEVIATION_HISTOGRAM_BINS_MM` | [`schemas/result-body/point_cloud_check.check/`](./schemas/result-body/README.md) |

A convex outline is the fan from its first point (A, B, C, D gives (A, B, C) and (A, C, D)); every triangle keeps the outline's winding, so its normal points to the positive side. A 2.x result body holds one row per element or surface on fixed signed histogram bins and never per-point data. Body 3.0.0 (#419) is the minimal structure any point-cloud check can use: the required core only, open to a check's own keys, and with no statistic defined. Guide: [`docs/RESULT-FILE.md`](./docs/RESULT-FILE.md#point_cloud_checkcheck-body-200-353).

## IFC federation artifacts (#372)

The IFC federation nodes hand each other files that any node can read, in any language and with or without a hand-off. "Same output" means the same canonical JSON, so both SDKs write and read these files the same way (Python and TypeScript, mirrored tests):

| Piece | Python | TypeScript | Published at |
|---|---|---|---|
| Write an artifact in canonical JSON: keys and units sorted, lengths rounded to 0.1 mm only when written, numbers printed as JavaScript prints them | `from canvastekk_workflow_sdk.canonical_json import canonical_json, write_canonical_json` | `import { canonicalJson, writeCanonicalJson } from "@betekk/canvastekk-workflow-sdk"` | [`schemas/federation/`](./schemas/federation/README.md) |
| Validate the shared header of a federation artifact on its own | `from canvastekk_workflow_sdk.federation import validate_federation_header` | `validateFederationHeader` | [`schemas/federation/header/`](./schemas/federation/README.md) |
| Validate or read an `ifc.preflight`, `ifc.identity_matches`, `ifc.merge_plan`, `ifc.property_diff`, `ifc.geometry_diff`, `ifc.clash`, `ifc.element_index` or `ifc.reconciliation` file | `from canvastekk_workflow_sdk.federation import validate_federation_document, read_federation_document, IFC_MERGE_PLAN_SCHEMA` | `validateFederationDocument`, `readFederationDocument`, `IFC_MERGE_PLAN_SCHEMA` | [`schemas/federation/`](./schemas/federation/README.md) |

Every artifact is `{"header": {...}, "units": [...]}`: the header names its schema, the files and their SHA-256 in priority order and the run frame; the output is keyed by unit of work. The two writers reproduce the shared vectors byte for byte, and the two validators refuse the same files at the same paths. A verdict never comes from a written value: rounding can move a comparison only within half a step of a threshold, so compare before you write. Design: `docs/ifc-federation.md` in canvastekk-ifc-service-app.

## External Author Guide

Building and deploying a node for the first time? See the **[EXTERNAL AUTHOR GUIDE](./docs/EXTERNAL-AUTHOR-GUIDE.md)** for a step-by-step walkthrough covering:

- Creating a node with the SDK
- Containerizing with Docker
- Deploying and registering with the engine
- CI/CD pipeline examples (GitHub Actions)
- Error handling reference (401, 403, 409, etc.)

## Architecture Decisions

Key decisions recorded as the SDK evolves. See [`PLANS/PLAN-DA-894.md`](./PLANS/PLAN-DA-894.md) for full context on the file pipeline migration.

### v0.6.0 — File Pipeline Migration (DA-894)

| Decision | Rationale |
|----------|-----------|
| `format: "binary"` replaced with `format: "file"` | Aligns with engine (DA-889) presigned URL pipeline. `binary` implied multipart upload; `file` correctly describes "this field receives a URL string" |
| Hard break — no backward compat | Not in production yet. Dual detection adds complexity for zero benefit |
| `httpx` promoted to runtime dependency | Replaces `urllib.request` in `uploads.py` and `registry.py`. Async-capable, timeout/redirect support, already a de facto standard in FastAPI projects |
| `python-multipart` removed | JSON-only `/execute` endpoint. File data never hits the SDK — engine sends presigned URLs, node downloads directly |
| `WorkflowNodeManifest.model_validator` rejects `format: "binary"` | Definition-time validation. Node authors discover errors on app startup, not at runtime |
| `WorkflowNodeManifest` rejects envelope fields in `output_schema` `required` | Definition-time validation (#257). `error`/`error_type`/`error_code` travel on the response envelope, never in `outputs` — a schema requiring them can never be satisfied by a passing run (the #1266 outage class). Optional `error` properties stay legal (ErrorOutputNode error-append) |
| `validate_file_input()` helper on `WorkflowNodeManifest` | Validates downloaded files against `x-accept` (extensions) and `x-maxSizeBytes` (size). Node authors call after download |
| `x-*` JSON Schema extensions | Custom keys (`x-accept`, `x-maxSizeBytes`, `x-description`) ignored by `Draft7Validator`, consumed by frontend and node. Follows JSON Schema extension convention |
| CLI `python -m canvastekk_workflow_sdk validate` | Offline manifest validation for node authors during development. Fast feedback without server startup |
| Echo node example (`examples/echo_node/`) | Reference implementation showing file I/O, validation, CLI usage, Docker build |
| SDK version = manifest format contract | `pip install canvastekk-workflow-sdk==0.6.0` enforces `format: "file"`. Engine reads `/manifest` to determine presigned URL treatment |
| `sdk_version` auto-injected in `/manifest` | Engine can verify SDK compatibility. Node authors never set it — injected at endpoint level |
| `X-SDK-Version` response header | Industry standard (Stripe, AWS, Twilio). Enables debugging and version-aware routing without parsing body |
| `GET /live` and `GET /ready` | Kubernetes-standard health probes. `/live` = process alive, `/ready` = ready for traffic |
| `CANVASTEKK_NODE_ENV` → `mode` field | Maps env (`dev`/`uat`/`production`) to manifest `mode`. Engine adjusts behavior per environment |
| Structured JSON logging (opt-in) | One JSON object per line with `timestamp`, `level`, `run_id`, `node_id`. CloudWatch/Datadog/ELK compatible |
| `CANVASTEKK_LOG_FORMAT` / `CANVASTEKK_LOG_LEVEL` env vars | Format defaults to `console`; `text` is its legacy alias and `json` opts into structured output. Log level defaults to `INFO`. |

### v0.7.0 — Auto-Download Pipeline (DA-996)

| Decision | Rationale |
|----------|-----------|
| Auto-download as built-in pipeline step (not middleware) | Core infrastructure — guarantees ordering, prevents user removal. `NodeMiddleware` protocol lacks `definition` access |
| `request.inputs` copied before mutation | Avoids side effects on the original request object |
| `context.metadata[field_name]` stores download info | Node authors can access `original_url`, `local_path`, `size_bytes` |
| `context.downloads_dir` for temporary inputs | Created lazily for local contexts and per attempt for server requests |
| Field-prefixed filenames (`{field}_{name}`) | Prevents filename collisions when multiple file inputs are present |
| Partial download cleanup on failure | Downloaded files removed if download or validation fails |

### v0.13.0 — WorkflowRunner output_dir (DA-1102)

| Decision | Rationale |
|----------|-----------|
| Shared `output_dir` per run (not per-node) | Enables file passing between nodes in multi-step pipelines — node A writes, node B reads from the same directory |
| `output_dir: Path | None = None` parameter | Default creates a temp dir transparently; existing tests unaffected. User-supplied dirs are never cleaned up |
| `cleanup: bool = True` parameter | Auto-created temp dirs are removed after the run. `cleanup=False` preserves intermediate outputs for debugging |
| `WorkflowRunResult.output_dir` field | Exposes the output directory path on the result (set to `None` if auto-cleaned) |
| `finally`-style cleanup | Temp dirs cleaned up even when nodes raise exceptions, preventing leaks |
| `LocalFileServer` test utility | Serves local files over HTTP so the full presigned URL download pipeline can be tested without S3 or mocking |
| `HttpNodeExecutor` limitation documented | Shared `output_dir` only effective with `InProcessNodeExecutor` — remote nodes don't share the local filesystem |

## Repository

[github.com/betekk/canvastekk-workflow-sdk](https://github.com/betekk/canvastekk-workflow-sdk)

## Versioning

All languages share a single version counter (PEP 440). Version files are never committed for a release — the pipeline stamps them tag-derived at publish time across all five sources: `pyproject.toml`, `__init__.py`, `package.json`, `version.ts`, and the `_version.py` release-date leaf. See [`python/README.md`](./python/) for details.

### Cutting a release

All PRs merge to `dev` (the default and only long-lived branch). **Merging never releases by itself** — a release is cut by merging a *release PR*:

```bash
# 1. Branch off the trunk with one trivial commit (GitHub needs a diff to merge)
git switch -c release/v0.66.0 origin/dev
git commit --allow-empty -m "chore(release): v0.66.0"
git push -u origin release/v0.66.0

# 2. Open a PR: base `dev`, head release/v0.66.0
#    Labels: `release`          <- the trigger: merging this PR cuts the release
#            `patch`|`minor`|`major`  <- the bump size (defaults to patch if absent)

# 3. Merge the PR. The Release workflow then, in order:
#    mints the vX.Y.Z tag -> git-cliff changelog -> GitHub Release
#    -> records that section at the top of CHANGELOG.md on dev
#    -> builds and verifies the wheel and npm tarball
#    -> attaches both assets and the compatibility report, then publishes the packages
```

Node authors choose the SDK version in their dependency lock and when to
deploy it. An SDK release does not trigger a consumer deployment or change
the node registry.

**Fail-closed, always.** Release intent comes from one lookup of the merged PR's labels; if the lookup fails, or the push has no PR, **no release happens** — a missed release is a retry, an accidental one is an incident. Direct pushes to `dev` (no PR) can never release. The changelog body itself is generated by git-cliff from conventional commits, but the *version bump* is decided by the PR's semver label, not by commit prefixes.

**Exact tag and SHA.** The publish job builds from the minted tag only, and on a push it refuses a tag that sits on any commit other than the release-labelled merge, so the wheel, the npm tarball and the compatibility report all come from the one commit that carried the label.

**One tagger, in this repository.** `reusable-release.yml` lives in this repository on purpose: the repository is public, and GitHub lets a public repository call reusable workflows only from public repositories or from its own. The file keeps the same inputs, outputs and fail-closed intent as the organization's shared labelled-release workflow; [`docs/decisions.md`](./docs/decisions.md) records the evidence and the condition for switching.
