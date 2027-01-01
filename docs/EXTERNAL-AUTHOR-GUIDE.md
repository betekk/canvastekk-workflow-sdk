# External Author Guide

> **SDK Version:** This guide targets `canvastekk-workflow-sdk` >= 0.9.0. Features documented here may differ in earlier versions.

End-to-end guide for building, deploying, and registering a CanvasTEKK workflow node.

## Overview

The workflow has four stages:

```
1. Build      → Create a node using the Python SDK
2. Containerize → Package it as a Docker image
3. Deploy     → Push the image and run it on your infrastructure
4. Register   → Tell the engine your node exists via the registry API
```

After registration, the engine can discover your node and include it in workflows.

---

## Prerequisites

| Requirement | Version | Notes |
|-------------|---------|-------|
| Python | 3.12+ | Required by the SDK |
| Docker | 20+ | For building container images |
| `httpx` | 0.28+ | SDK dependency for file downloads and registration |
| GitHub account | — | For CI/CD (GitHub Actions) |
| Engine registry URL | — | Provided by the platform team |

---

## Step 1: Install the SDK

**Option A — `pip install` from GitHub Packages (requires PAT):**

> GitHub Packages PyPI registry requires a PAT with `read:packages` scope even for public packages. Create one at [GitHub Settings > Developer settings > Personal access tokens](https://github.com/settings/tokens).

```bash
pip install canvastekk-workflow-sdk \
  --index-url https://USERNAME:TOKEN@pypi.pkg.github.com/betekk/
```

**Option B — Direct wheel download from GitHub Releases (no auth):**

```bash
# Download the .whl from https://github.com/betekk/canvastekk-workflow-sdk/releases
pip install canvastekk_workflow_sdk-VERSION-py3-none-any.whl
```

For local development:

```bash
cd python/
python3.12 -m venv .venv
source .venv/bin/activate
pip install poetry
poetry install
```

---

## Step 2: Create Your Node

Create a file called `handler.py`. Subclass `WorkflowNodeBase`, define a `WorkflowNodeManifest`, implement `execute()`, and call `.create_app()`:

```python
# handler.py
from canvastekk_workflow_sdk import WorkflowNodeBase, WorkflowNodeManifest, NodeExecutionContext

# Module-level definition — needed for CLI validation
manifest = WorkflowNodeManifest(
    slug="my-node",
    version="1.0.0",
    name="My Node",
    description="Does something useful",
    input_schema={
        "type": "object",
        "properties": {"text": {"type": "string"}},
        "required": ["text"],
    },
    output_schema={
        "type": "object",
        "properties": {"result": {"type": "string"}},
    },
)


class MyNode(WorkflowNodeBase):
    manifest = manifest  # Class attribute the base class requires (same object)

    def execute(self, inputs: dict, context: NodeExecutionContext) -> dict:
        context.report_progress(0.5, "Processing")
        return {"result": inputs["text"].upper()}


app = MyNode().create_app()
```

### Key Requirements

1. **Subclass `WorkflowNodeBase`** — inherit from `canvastekk_workflow_sdk.WorkflowNodeBase`
2. **Define `manifest`** as both a module-level variable and a class attribute named `manifest` (the base class rejects a subclass without it; the old `definition` alias was removed in SDK 1.0.0)
3. **Implement `execute(inputs, context)`** — return a dict matching your `output_schema`
4. **Call `.create_app()`** — produces a ready-to-run FastAPI app

Declare every input a user fills with a `WorkflowInputBuilder` helper (`canvastekk_workflow_sdk.workflow_inputs`): it writes the input type (`x-input-type`), the allowed values (`x-allowed`, stated with operators) and the standard keywords together, and `description` is required. `manifest.input_warnings` must be empty. Operators, input types and rules: [Workflow Input Contract](../README.md#workflow-input-contract).

### Error fields live on the response envelope — never in `outputs`

The node protocol carries failure information on the **response envelope**, not inside your outputs: `NodeExecutionResponse` has top-level `error`, `error_type`, and `error_code` fields (populated on `status: "fail"`), while `outputs` is populated **only on `status: "pass"`** and is validated against your `output_schema`.

Consequences for contract authors:

- **`output_schema` must not list `error`, `error_type`, or `error_code` in `required`.** A passing run never produces them inside `outputs`, so such a schema can never be satisfied — requiring them in workflow contracts is what caused the #1266 outage. The SDK now **rejects these manifests at definition time** (manifest construction / CLI `validate` fails with a message naming the offending fields), so protocol-invalid schemas cannot reach the registry (#257).
- **Optional** properties with these names remain legal: the check-node contract builder (`build_check_output_schema`) deliberately keeps a nullable optional `error` property that the engine's ErrorOutputNode error-append rewrite populates.
- Workflow contracts that need failure detail should read the envelope (`error` / `error_code` on the node-call response), not node outputs.

### Node ID Format

The `id` field is automatically derived from `slug` + `version` as `{slug}-v{version}` (e.g., `my-node-v1.0.0`). Node authors must NOT provide `id` manually.

**Requirements:**
- `slug` must be a valid slug: lowercase alphanumeric characters and hyphens only
- `name` is the human-readable display name (e.g., `My Node`)

> **Migration note (DA-2627):** older SDK versions spelled identity `name=` and display `title=`. That legacy construction still works (it maps with a deprecation warning) but will be removed in a future major version — prefer `slug=` + `name=`.
- `version` must follow semantic versioning (e.g., `1.0.0`, `2.3.1`) — the engine uses this version directly for registry storage

> **Note on versioning:** The engine uses your `WorkflowNodeManifest.version` semantic version string directly. Versions are **immutable** — re-registering with the same version and changed data is rejected. You must bump the version for any schema or metadata changes.

### Marking a node deprecated

When a successor node exists and you want to steer workflow-definition authors away from an older node without breaking existing workflows, set the optional `deprecation` field. This is an **advisory migration signal** — it does not change the node's behavior and does **not** flip the registry's operational `node_status` (`active` / `inactive` / `dead`). A deprecated node stays `active` and keeps running until you separately retire it.

Because `deprecation` is additive metadata (not a schema or behavior change), setting it requires only a **patch** or **minor** version bump, not a major one — the engine's version-immutability only rejects *changed data* on the same version, so adding the field on a new version is a normal re-registration.

| Field | Required | Description |
|-------|----------|-------------|
| `deprecated_at` | no | Date deprecation took effect (RFC 9745). ISO 8601. |
| `sunset_date` | no | Planned removal date (RFC 8594). ISO 8601. Omit if there is no firm removal date yet. |
| `replacement_slug` | no | Slug of the node that replaces this one (the engine resolves it). |
| `migration_url` | no | URL to migration documentation (RFC 9745 §3 / RFC 8594 §6). |
| `notice` | **yes** | Human-readable notice shown to workflow-definition authors. |

```python
from canvastekk_workflow_sdk import WorkflowNodeBase, WorkflowNodeDeprecationInfo, WorkflowNodeManifest, NodeExecutionContext
from datetime import date

class FloorFlatnessNode(WorkflowNodeBase):
    manifest = WorkflowNodeManifest(
        slug="floor-flatness-assessment",
        version="1.4.2",  # bumped patch to register the deprecation metadata
        name="Floor Flatness Assessment (deprecated)",
        description="...",
        input_schema={...},
        output_schema={...},
        deprecation=WorkflowNodeDeprecationInfo(
            deprecated_at=date(2026, 8, 1),
            sunset_date=date(2027, 1, 1),
            replacement_slug="floor-flatness-per-check-assessment",
            migration_url="https://docs.example.com/ff-migration",
            notice="Use floor-flatness-per-check-assessment for per-check-type outputs.",
        ),
    )

    def execute(self, inputs, context):  # unchanged — behavior is frozen
        ...
```

> **`deprecation` vs `node_status`.** Use `deprecation` to *announce* a migration. Use the registry's `node_status` (managed by the platform, not node authors) to actually *retire* a node (`inactive`/`dead` stops routing). The two are orthogonal: announce first, retire later.

### SDK Types and Engine Terminology

The SDK's `WorkflowNodeManifest` maps to the engine's **registry-level node type** (called `WorkflowNodeManifest` in the engine). This is distinct from `WorkflowDefinitionNode`, which the engine uses to represent a node instance within a specific workflow definition.

| SDK Type | Engine Type | Purpose |
|----------|-------------|---------|
| `WorkflowNodeManifest` | `WorkflowNodeManifest` | Registry-level node type (schemas, metadata, styles) |
| — | `WorkflowDefinitionNode` | Node instance within a workflow definition (inputs, position, edges) |
| — | `WorkflowEdgeDefinition` | Edge instance connecting two nodes in a workflow definition |
| — | `WorkflowDefinitionSpec` | Complete workflow definition (nodes, edges, metadata) |

Node authors only interact with `WorkflowNodeManifest`. The engine handles `WorkflowDefinitionNode`, `WorkflowEdgeDefinition`, and `WorkflowDefinitionSpec` internally.

### Node Role (`WorkflowNodeRole` enum)

Every node has a `role` field (type: `WorkflowNodeRole`) that indicates its function in the workflow:

| Role | Value | Description |
|------|-------|-------------|
| `start` | `"start"` | Workflow entry point. The engine creates an implicit start node for every workflow. |
| `end` | `"end"` | Workflow terminal node. Marks a completion path. |
| `error_gate` | `"error_gate"` | Error handling node. The engine routes failures here when configured. |
| `operation` | `"operation"` | Default. A processing/transform node. |

The `role` field defaults to `"operation"` — most custom nodes do not need to set it explicitly.

### Node profile (`profile`)

The optional `profile` field says what kind of building block the node is (#371). It is separate from `role` (the graph role), from `category` (a display grouping) and from result-schema labels such as `model_check.check`. Leave it out and the manifest serializes exactly as before. Node repositories read it to tell a judging node from an analysis, merge or advisory one.

| Profile | The node | Must | Must not |
|---------|----------|------|----------|
| `check` | judges readings against limits | subclass `CheckNodeBase`; declare a non-empty `checks` map and a `result_file` output | — |
| `analysis` | gathers facts into files with a declared SDK schema | run alone from user-level inputs | carry `x-verdict` marks or a `result_file` output |
| `merge` | outputs a model or a merge plan, with provenance | — | judge |
| `advisory` | writes a non-check result file (for example `model_check.suggestion`) | declare a `result_file` output | judge |
| `transform` | converts one format to another | — | — |
| `transfer` | moves data | — | — |

```python
from canvastekk_workflow_sdk import WorkflowNodeBase, WorkflowNodeManifest

class ShoutNode(WorkflowNodeBase):
    manifest = WorkflowNodeManifest(
        slug="shout",
        version="1.0.0",
        name="Shout",
        description="Returns the message in upper case.",
        profile="transform",  # validated when the manifest is built
        input_schema={"type": "object", "properties": {"message": {"type": "string"}}},
        output_schema={"type": "object", "properties": {"message": {"type": "string"}}},
    )

    def execute(self, inputs, context):
        return {"message": inputs.get("message", "").upper()}
```

Both SDKs enforce the rules a manifest can show when the manifest is built:

- `check` needs a non-empty `checks` map and a `result_file` output. In Python the node class must also subclass `CheckNodeBase`; that is checked when the class is created.
- `analysis` must not carry `x-verdict` marks or declare a `result_file` output.
- `merge` and `advisory` must not judge: no `x-verdict` marks and no `checks` map.
- `advisory` needs a `result_file` output.

A broken rule fails with one message that names every broken rule, for example `Node profile 'merge' is invalid: must not judge (found a 'checks' map)`. The rules a manifest cannot show (running alone from user-level inputs, self-describing outputs, provenance) are proven by the node repository's own tests.

Registration carries a declared profile inside the payload's `constraints` (`constraints.profile`), as it carries a declared `contract`, until the engine's request model accepts the field. The node's `/manifest` endpoint serves it as a top-level key.

### Workflow Definition Node Fields

`WorkflowDefinitionNode` (engine-internal) includes these fields that node authors should be aware of:

| Field | Type | Description |
|-------|------|-------------|
| `workflow_node_id` | `str \| None` | Optional. References a registered `WorkflowNodeManifest` by ID (e.g., `my-node-v1.0.0`). Links the node instance to its registered definition. |
| `config_schema` | `dict \| None` | Optional. Runtime configuration schema overrides for this specific node instance within the workflow. |
| `role` | `WorkflowNodeRole` | Node function in the workflow (see above). Defaults to `operation`. |

### Naming Conventions

SDK and engine types follow a parent→child naming pattern:

| Type | Parent | Purpose |
|------|--------|---------|
| `WorkflowNodeManifest` | `WorkflowNodeRegistry` | Registration artifact stored in the engine registry |
| `WorkflowDefinitionNode` | `WorkflowDefinition` | Node instance within a specific workflow definition |
| `WorkflowEdgeDefinition` | `WorkflowDefinition` | Edge instance connecting two nodes in a workflow definition |
| `WorkflowDefinitionSpec` | `WorkflowDefinition` | Complete workflow spec containing nodes, edges, and metadata |


### File Inputs

Use `format: "file"` with `x-accept` and `x-maxSizeBytes`:

```python
input_schema={
    "type": "object",
    "properties": {
        "point_cloud": {
            "type": "string",
            "format": "file",
            "x-accept": [".ply", ".las"],
            "x-maxSizeBytes": 52428800,
        },
    },
}
```

The SDK **automatically downloads** presigned URL file inputs and validates them before calling `execute()`. Your `execute()` method receives local file paths, not URLs:

```python
from pathlib import Path

def execute(self, inputs: dict, context: NodeExecutionContext) -> dict:
    # inputs["point_cloud"] is already a local file path (auto-downloaded)
    cloud_path = Path(inputs["point_cloud"])
    data = cloud_path.read_bytes()

    # Access download metadata if needed
    meta = context.metadata.get("point_cloud", {})
    # meta contains: original_url, local_path, size_bytes

    output = context.output_path("result.json")
    output.write_text('{"count": 42}')

    return {"result_path": str(output)}
```

> **Note:** Manual download with `httpx.stream()` is only needed for non-file URLs or opt-out scenarios. Standard file inputs are handled automatically.

The HTTP server cleans each attempt's downloads after execution and uploads.
The server download path is unique per attempt: use `context.downloads_dir`
in Python or `context.downloadsDir` in TypeScript, never build a `downloads`
path under `output_dir` or `outputDir` yourself.
Successful unuploaded pass-through files are kept on custom output bases.
See [file retention](../examples/deployment/README.md#file-retention).

### Download Security Policy (v0.22+)

The auto-download pipeline enforces an SSRF protection policy:

- **HTTPS required** in production (`http://` URLs are rejected unless `CANVASTEKK_DEV_MODE` is enabled — **breaking change** if you relied on plain-HTTP input URLs; migrate your storage endpoints to HTTPS).
- **Blocked targets**: loopback, RFC1918 private, link-local (incl. cloud metadata `169.254.254.254`), CGNAT `100.64.0.0/10`, and reserved/multicast ranges — resolved before connecting, re-validated on every redirect hop (max 5).
- **Size caps enforced mid-stream**: `x-maxSizeBytes` aborts the download as soon as it is exceeded (no more post-hoc checks). When absent, `CANVASTEKK_MAX_DOWNLOAD_BYTES` (default 10 GiB) applies.
- **Total download deadline**: derived from `timeout_seconds` — a timed-out request stops in-flight downloads cooperatively (`context.cancel_event` / `context.cancelSignal`; `execute()` itself cannot be interrupted).
- **Hard runtime ceiling** (`hard_max_runtime_seconds`, default 7200): hosts enforce `min(timeout_seconds, hard_max_runtime_seconds)`, and declaring a budget above the ceiling fails registration. If a node genuinely needs longer, override the ceiling explicitly in its manifest (e.g. `hard_max_runtime_seconds: 14400` for a 4-hour budget) — the override is visible in the node repo's own PR.
- **Allowlist escape hatch**: `CANVASTEKK_URL_ALLOWLIST` (comma-separated host suffixes, e.g. `internal.minio.example.com`) bypasses IP checks for trusted internal storage.

Uploads changed too: a failed output upload now **fails the execution** with `error_code: "UPLOAD_FAILED"` instead of silently passing with a local-only path.

### Multipart Output Uploads (v0.29+, session-only since v0.36.0)

Nothing changes in **your** node code — the router, not the developer, performs output uploads. What changed underneath:

- The engine sends a **multipart upload-session descriptor** as the upload target: lazy initiate → bounded parallel part PUTs → complete, with per-part retry, resume-from-server-status, and abort-on-failure.
- Since SDK **0.36.0** (DA-3340) plain-string targets are **removed**: a legacy presigned-PUT string reaching the SDK raises `NodeIOError` ("engine sent deprecated presigned target — upgrade the engine") and fails the execution — there is no deprecation warning and no fallback. The fix is upgrading the engine (DA-3338/DA-2887), not node changes.
- `fail`/`UPLOAD_FAILED` semantics on terminal upload failure are unchanged (DA-1711).

### Account Context (v0.24.0+)

When the workflow engine invokes your node's `POST /execute`, it forwards the run's active account as the `X-Account-Id` header. The SDK surfaces it on the execution context:

```python
def execute(self, inputs: dict, context: NodeExecutionContext) -> dict:
    account_id = context.account_id  # int | None
```

Rules to rely on:

- **Routing identity, not a credential.** Use it to route account-scoped calls (e.g. forwarding `X-Account-Id` to account-gated CDS endpoints). Endpoint access is still gated by node auth.
- **Header-only, engine-asserted.** The SDK strips any body-supplied `account_id` and sets the field exclusively from the header — callers cannot forge it.
- **`None` when absent** (local runs, engines that don't send the header). Treat `None` as "no account context": either degrade gracefully or fail with a clear error if the account is required.
- **Strict parsing.** Blank headers are treated as absent; non-numeric, negative, zero, or int64-overflowing values fail with HTTP 400.

In unit tests, skip the header plumbing — construct the request directly: `NodeExecutionRequest(run_id="r1", node_id="n1", inputs={}, account_id=7)`.

### Validate Locally

Before deploying, validate your node definition offline:

```bash
python -m canvastekk_workflow_sdk validate handler:manifest
```

Exit code `0` = valid, `1` = errors.

### Probe Registration Locally (v0.28+)

`probe` runs everything `validate` runs **plus the engine-request mirror** — the
exact payload shape the engine's registration endpoint accepts (required keys,
no client-set `slug`, whitelist only). Passes locally ⇔ passes registration:

```bash
python -m canvastekk_workflow_sdk probe handler:manifest
```

Fully offline — no network calls. Exit code `0` = registration-ready.
`probe --manifest FILE` also accepts the full manifest shape written by
`export_workflow_node_manifest` and served at `/manifest`.

### Publish from CI: `register` (v0.28+)

Publish a node to the engine registry from a pipeline under a service identity:

```bash
export CANVASTEKK_NODE_REGISTRATION_KEY=<service token>
python -m canvastekk_workflow_sdk register handler:manifest \
  --engine-url https://cwe.example.com \
  --invoke-url https://nodes.example.com/my-node/execute \
  [--name-suffix -lambda] [--json]
```

The CLI maps the manifest to the engine's request vocabulary automatically
(`name` = the manifest's `slug`, `label` = the display `name`, plus schemas,
cost, timeout, constraints, deprecation), authenticates with your `ctk_`
API key (`Authorization: Bearer`), POSTs to
`{engine}/api/workflows/nodes/`, and
verifies the row via `by-name/{name}`. The credential is validated locally
(#239): a legacy or malformed key fails with a rotation/truncation hint
before any network call. Exit codes: `0` ok · `2` usage ·
`3` auth (401/403) · `4` other 4xx · `5` server · `6` network. The token is
read from the environment and never printed.

The TypeScript package ships the same CLI (`ctk register
--manifest <file.json|URL> --engine-url URL …` / `ctk
probe --manifest <file.json>`) with identical flags, mapping, and exit codes.

### `code_digest` (v0.28+)

`GET /manifest` now carries `code_digest`: a sha256 over the source bytes of
the module that defines your node (python: the module declaring the node
class; typescript: the module calling `createWorkflowNodeApp`), computed once at
startup and auto-injected next to `sdk_version`/`mode`. Any handler-code
change changes the digest — it is never author-settable (not a manifest
field). If the handler source cannot be resolved, the key is omitted and a
warning is logged.

> **Bundlers note:** if you single-file-bundle your server (esbuild/pyinstaller
> style), the digest covers the whole bundle — any byte flip changes it. The
> digest signals *deployed-code identity*, not source-line granularity.

---

## Step 3: Containerize

Create a `Dockerfile`. Choose one of two approaches for installing the SDK:

**Option A — GitHub Packages (pass PAT as build arg):**

```dockerfile
FROM python:3.12-slim

WORKDIR /app

ARG SDK_PAT
COPY pyproject.toml handler.py ./
RUN pip install . --index-url https://betekk:${SDK_PAT}@pypi.pkg.github.com/betekk/

EXPOSE 8001

CMD ["uvicorn", "handler:app", "--host", "0.0.0.0", "--port", "8001"]
```

Build with: `docker build --build-arg SDK_PAT=ghp_xxx -t my-node .`

> **Warning:** Never hardcode the PAT in the Dockerfile. Note that build args are visible in `docker history` — for production images, use Docker BuildKit secrets (`--mount=type=secret`) or a multi-stage build. Alternatively, use Option B (pre-downloaded wheel) to avoid embedding any token.

**Option B — Pre-downloaded wheel (no auth in Docker):**

```dockerfile
FROM python:3.12-slim

WORKDIR /app

# Download the wheel from GitHub Releases first:
# https://github.com/betekk/canvastekk-workflow-sdk/releases
COPY canvastekk_workflow_sdk-VERSION-py3-none-any.whl ./
COPY . ./

RUN pip install canvastekk_workflow_sdk-VERSION-py3-none-any.whl && pip install .

EXPOSE 8001

CMD ["uvicorn", "handler:app", "--host", "0.0.0.0", "--port", "8001"]
```

Create a `pyproject.toml`:

```toml
[project]
name = "my-node"
version = "1.0.0"
description = "My CanvasTEKK workflow node"
requires-python = ">=3.12"
dependencies = [
    "canvastekk-workflow-sdk>=0.9.0,<1.0.0",
]
```

> **Tip:** Pin to a specific minor version for production nodes. This prevents unexpected breakage when the SDK releases a new minor or major version.

Build and test locally:

```bash
docker build -t my-node .
docker run -p 8001:8001 my-node

# Verify
curl http://localhost:8001/health
curl http://localhost:8001/manifest
```

---

## Step 4: Deploy

Push your image to a container registry accessible by the platform:

```bash
docker tag my-node your-registry.example.com/my-node:1.0.0
docker push your-registry.example.com/my-node:1.0.0
```

The platform team will deploy it to the cluster. Once running, your node exposes:

| Endpoint | Method | Purpose |
|----------|--------|---------|
| `/execute` | POST | Run the node |
| `/health` | GET | Health check |
| `/manifest` | GET | Node self-description |
| `/hook` | POST | Webhook/callback handler (optional, override `hook()`) |
| `/metrics` | GET | Execution metrics summary |
| `/live` | GET | Liveness probe (Kubernetes) |
| `/ready` | GET | Readiness probe (Kubernetes) |

### Report the deployed version

`/health` always reports the node's own `version`. Ask the platform team to set `CANVASTEKK_APP_VERSION` to the deployed application's version on the workload: `/health` then adds it as `app_version`, so a running node can be checked for the exact version it was deployed from. Without the variable the response is unchanged.

---

## Step 5: Register with the Engine

After deployment, register your node so the engine can discover it. The engine stores your node as a `WorkflowNodeManifest` (registry-level node type) — distinct from a `WorkflowDefinitionNode`, which represents a node instance within a workflow definition.

### Authentication Methods

Registry authentication uses **`ctk_` API keys** (created in the platform's
API-key UI; 47 chars: `ctk_` + 43). One method, both runtimes:

| Method | Header | Use Case |
|--------|--------|----------|
| **ctk_ API key** | `Authorization: Bearer` | CI/CD pipelines and manual registration |

Treat the key like a password: never commit it, never paste it in issues.
The SDK validates its shape locally and fails fast with a rotation hint;
legacy `X-Service-Token` registry auth was retired at the engine (#3760).

### Using `register_workflow_node()` (Python)

```python
from canvastekk_workflow_sdk import WorkflowNodeBase, WorkflowNodeManifest
from canvastekk_workflow_sdk.workflow_node_registry import register_workflow_node

node = MyNode()

# CI/CD with your ctk_ API key (the registry credential — #239)
register_workflow_node(
    node,
    registry_url="https://engine.example.com/api/workflows/nodes/",
    invoke_url="https://my-node.example.com",
    service_token="ctk_your-key-here",
    tags=["category:utility", "team:platform"],
)

# With the optional verify probe, pass a token accepted by the node's
# central verifier. The SDK forwards it as X-API-Key on the probes.
register_workflow_node(
    node,
    registry_url="https://engine.example.com/api/workflows/nodes/",
    invoke_url="https://my-node.example.com",
    service_token="ctk_your-key-here",
    verify=True,
    api_key=node_run_token,
)

# Lambda-hosted node — still HTTP-contract: expose the function via its
# Function URL (or the shared gateway) and register like any HTTP node.
# invoke_type="lambda" (direct AWS invoke) is NOT a platform surface and
# raises ValueError (#131).
register_workflow_node(
    node,
    registry_url="https://engine.example.com/api/workflows/nodes/",
    invoke_type="http",
    invoke_url="https://my-node.lambda-url.ap-southeast-1.on.aws/",
    service_token="ctk_your-key-here",
)
```

#### Registration Parameters

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `node` | `WorkflowNodeBase` | Yes | The node instance to register |
| `registry_url` | `str` | Yes | Engine registry endpoint (e.g., `/api/workflows/nodes/`) |
| `invoke_url` | `str \| None` | No | URL where the node is reachable |
| `invoke_type` | `"http" \| "sagemaker" \| "in-process"` | No | Invocation type (default: `"http"`). `"lambda"` is rejected — not a platform surface (Function URL/gateway + `"http"` instead, [#131](https://github.com/betekk/canvastekk-workflow-sdk/issues/131)) |
| `api_key` | `str \| None` | No | Credential sent as `X-API-Key` by the optional `verify` probe |
| `service_token` | `str \| None` | Yes | Registry credential — a `ctk_` API key (`Authorization: Bearer`, validated locally) |
| `tags` | `list[str] \| None` | No | Searchable tags for the registry |
| `invoke_config` | `dict \| None` | No | Extra invocation parameters (e.g., Lambda region) |
| `timeout` | `int` | No | Request timeout in seconds (default: 30) |

### Using `curl` (manual)

```bash
# Get your node manifest
MANIFEST=$(curl -s http://localhost:8001/manifest)

# Register with your ctk_ API key
curl -X POST https://engine.example.com/api/workflows/nodes/ \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer ctk_your-key-here" \
  -d "$(echo "$MANIFEST" | jq '. + {invoke_url: "https://my-node.example.com", invoke_type: "http"}')"
```

### Replace deployment cleanup with explicit publication and retirement

If a deploy script runs `registry-convergence`, keep the publication step and
remove the cleanup call once your deployment lanes have migrated. Choose which
nodes to publish in each environment. Verify the candidate's served contract,
then register only those nodes. Omitting a node from the selection leaves its
existing registry versions in place. Installing, importing, or starting the SDK
does not change the registry.

To retire a version, use the registry in the target environment:

1. List versions with `GET /api/workflows/nodes/{slug}/versions` and select the
   exact registry UUIDs to retire.
2. Preview those IDs with `POST /api/workflows/nodes/retire-preview`, sending
   `{"node_ids":["<registry UUID>"]}` with a registry credential. The preview
   reports eligibility without changing state. Migrate live workflow references
   before trying to retire a referenced version.
3. After a separate approval, call `DELETE /api/workflows/nodes/{node_id}` for
   each approved UUID. The engine checks references again and can return `409`
   if the version became referenced after the preview. Handle that conflict
   without undoing any successful publication.

Authors can use the registry API or the optional SDK registration helpers.
Betekk repositories that opt into the shared GitHub Actions workflows can
use `publish-nodes` for explicit publication and `retire-nodes` separately
for preview and apply. The released Python 1.x `registry-convergence` command
continues to work during its support window.

---

## Required Secrets

Secrets are **never stored in code**. Use your CI/CD provider's secrets store.

| Secret | When Required | Description |
|--------|--------------|-------------|
| `CANVASTEKK_NODE_REGISTRATION_KEY` (deprecated alias: `CANVASTEKK_REGISTRY_TOKEN`, removed at fleet purge tracker#3838) | CI/CD registration | Registry credential for automated registration: a `ctk_` API key riding `Authorization: Bearer` (validated locally by the SDK, #239). Issued by the platform team. |
| `CWE_API_BASE_URL` | Node auth (central token mode) | Workflow engine base URL for [node-token verification](NODE-TOKEN-CONTRACT.md). |
| `CANVASTEKK_KEYCLOAK_SERVER_URL` | Node auth (Keycloak mode) | Keycloak base URL. Only needed if using Keycloak auth. |
| `CANVASTEKK_KEYCLOAK_REALM` | Node auth (Keycloak mode) | Keycloak realm name. |

### Auth Mode Summary

| Auth Mode | Secrets Required | Typical Use Case |
|-----------|-----------------|------------------|
| None | None | Local development (`CANVASTEKK_DEV_MODE=true`) |
| Central token | `CWE_API_BASE_URL` (base URL, no shared secret on the node) | Engine-dispatched workflow nodes |
| Keycloak | `CANVASTEKK_KEYCLOAK_SERVER_URL` + `CANVASTEKK_KEYCLOAK_REALM` | Production SSO integration |

For CI probes of a central-auth node, [run a loopback verifier in the test
container](NODE-TOKEN-CONTRACT.md#offline-authenticated-probes).

---

## CI/CD Pipeline Example (GitHub Actions)

This workflow builds, pushes, and registers your node automatically:

```yaml
name: Build and Register Node

on:
  push:
    branches: [main]
    tags: ["v*"]

env:
  REGISTRY: your-registry.example.com
  IMAGE_NAME: my-node
  ENGINE_URL: https://engine.example.com/api/workflows/nodes/

jobs:
  build-and-register:
    runs-on: ubuntu-latest

    steps:
      - uses: actions/checkout@v4

      - name: Build Docker image
        run: docker build -t ${{ env.REGISTRY }}/${{ env.IMAGE_NAME }}:${{ github.sha }} .

      - name: Push to registry
        run: |
          echo "${{ secrets.REGISTRY_PASSWORD }}" | docker login ${{ env.REGISTRY }} -u "${{ secrets.REGISTRY_USERNAME }}" --password-stdin
          docker push ${{ env.REGISTRY }}/${{ env.IMAGE_NAME }}:${{ github.sha }}

      - name: Install SDK
        run: pip install canvastekk-workflow-sdk --index-url https://betekk:${{ secrets.GITHUB_TOKEN }}@pypi.pkg.github.com/betekk/

      - name: Register node with engine
        env:
          CANVASTEKK_NODE_REGISTRATION_KEY: ${{ secrets.CANVASTEKK_NODE_REGISTRATION_KEY }}
        run: |
          python -c "
          import os
          from handler import MyNode
          from canvastekk_workflow_sdk.workflow_node_registry import register_workflow_node

          register_workflow_node(
              MyNode(),
              registry_url='${{ env.ENGINE_URL }}',
              invoke_url='https://my-node.example.com',
              service_token=os.environ['CANVASTEKK_NODE_REGISTRATION_KEY'],
              tags=['ci-cd', 'auto-registered'],
          )
          print('Registration successful')
          "

      - name: Validate registration
        run: |
          HTTP_STATUS=$(curl -s -o /dev/null -w "%{http_code}" \
            -H "Authorization: Bearer ${{ secrets.CANVASTEKK_NODE_REGISTRATION_KEY }}" \
            "${{ env.ENGINE_URL }}/my-node-v1.0.0")
          if [ "$HTTP_STATUS" != "200" ]; then
            echo "Registration verification failed (HTTP $HTTP_STATUS)"
            exit 1
          fi
          echo "Registration verified"
```

### Required GitHub Secrets

Configure these in **Settings > Secrets and variables > Actions**:

| Secret | Description |
|--------|-------------|
| `CANVASTEKK_NODE_REGISTRATION_KEY` | Service token for engine registration |
| `REGISTRY_USERNAME` | Container registry username |
| `REGISTRY_PASSWORD` | Container registry password |

---

## Error Handling Reference

When calling the registry API, you may encounter these errors:

| HTTP Status | Error Meaning | Cause | Fix |
|-------------|--------------|-------|-----|
| **401** | Unauthorized | Missing or invalid `ctk_` API key | Check your `service_token` value (a well-formed `ctk_` key, 47 chars). The SDK validates the shape locally — a local shape error means a truncated or rotated key. |
| **403** | Forbidden | Wrong owner — the node is registered under a different owner | Contact the platform team to transfer ownership, or use a different node ID. |
| **404** | Not Found | Node not found in registry (GET/PUT/DELETE) or registry endpoint doesn't exist | Verify the `registry_url` and node ID. |
| **409** | Conflict | Node already exists with a different owner, **or** same version registered with different content (immutability violation) | Use a unique node ID, or **bump your version** if you changed the schema or metadata. |
| **422** | Validation Error | Invalid manifest payload | Validate locally first: `python -m canvastekk_workflow_sdk validate handler:manifest` |
| **500** | Internal Server Error | Engine-side failure | Retry after a few seconds. Contact the platform team if persistent. |

### Handling Errors in Python

```python
from canvastekk_workflow_sdk.workflow_node_registry import register_workflow_node, WorkflowNodeRegistrationError

try:
    result = register_workflow_node(
        node,
        registry_url="https://engine.example.com/api/workflows/nodes/",
        invoke_url="https://my-node.example.com",
        service_token="svs_your-token-here",
    )
    print(f"Registered: {result['name']} v{result['version']}")
except WorkflowNodeRegistrationError as e:
    if e.status_code == 401:
        print("Authentication failed: check your service token")
    elif e.status_code == 403:
        print("Forbidden: this node belongs to another owner")
    elif e.status_code == 409:
        print("Conflict: node already registered with different owner")
        print("  OR: same version with changed data — bump your version to resolve")
    else:
        print(f"Registration failed ({e.status_code}): {e}")
```

---

## Quick Reference: Complete Minimal Node

```
my-node/
├── handler.py
├── pyproject.toml
├── Dockerfile
└── tests/
    └── test_handler.py
```

**handler.py** — see [Step 2](#step-2-create-your-node)

**pyproject.toml**:

```toml
[project]
name = "my-node"
version = "1.0.0"
requires-python = ">=3.12"
dependencies = ["canvastekk-workflow-sdk>=0.9.0,<1.0.0"]
```

**Dockerfile** — see [Step 3](#step-3-containerize)

**tests/test_handler.py**:

```python
from fastapi.testclient import TestClient
from handler import app

client = TestClient(app)


def test_execute():
    resp = client.post("/execute", json={
        "run_id": "test", "node_id": "test", "inputs": {"text": "hello"},
    })
    assert resp.status_code == 200
    assert resp.json()["status"] == "pass"
    assert resp.json()["outputs"]["result"] == "HELLO"


def test_manifest():
    resp = client.get("/manifest")
    assert resp.status_code == 200
    assert resp.json()["name"] == "my-node"
```

---

## Template Variable Substitution

The workflow engine automatically resolves `{{variable}}` placeholders in **string** node inputs after edge resolution.

### How It Works

When the engine executes a workflow, it resolves each node's inputs via edges (connecting upstream outputs to downstream inputs). After this resolution, the engine scans all **string** values for `{{key}}` patterns and substitutes them using the same node's resolved input dict.

**Your node receives fully resolved strings.** You do not need to handle `{{}}` syntax in your `execute()` method — the engine handles substitution before your node runs.

```
Engine: resolve edges → resolve {{templates}} → POST /execute to your node
```

### Syntax

| Pattern | Behavior |
|---------|----------|
| `{{variable}}` | Replaced with `str(inputs["variable"])` |
| `{variable}` | **Literal** — single braces are not substituted |
| `{{unknown_key}}` | Left as-is if the key is not in the node's inputs (logged at DEBUG) |

**Key rules:**
- Only `{{double_braces}}` trigger substitution — single braces `{like_this}` are literal
- Substitution is **single-pass** (no recursive resolution — `{{foo}}` in a resolved value is not re-processed)
- Non-string inputs (integers, booleans, arrays, objects) pass through unchanged
- Unresolved placeholders are left as-is and logged at DEBUG level

### Availability

> Template substitution requires an engine version that includes [DA-1037](https://betekk.atlassian.net/browse/DA-1037). On older engines, `{{...}}` placeholders pass through as literal text.

### Examples

**Path construction:**

Workflow definition configures the node with template inputs:

```json
{
  "folder_path": "{{report_id}}/runs/{{run_id}}/output/zip/",
  "report_id": 13,
  "run_id": "a1b2c3d4-e5f6-7890-abcd-ef1234567890"
}
```

Your node receives the resolved string:

```json
{
  "folder_path": "13/runs/a1b2c3d4-e5f6-7890-abcd-ef1234567890/output/zip/",
  "report_id": 13,
  "run_id": "a1b2c3d4-e5f6-7890-abcd-ef1234567890"
}
```

**URL construction:**

```json
{
  "download_url": "https://api.example.com/reports/{{report_id}}/export?format=pdf",
  "report_id": 42
}
```

After substitution: `"https://api.example.com/reports/42/export?format=pdf"`

### Common Variables

| Variable | Source | Description |
|----------|--------|-------------|
| `run_id` | `__start__` node (via edges) | Workflow run identifier — always available when connected via edges |
| `report_id` | Upstream node output | Report identifier from a preceding node |
| `node_id` | Engine-injected | Node instance ID within the workflow |

Variables must be present in the same node's resolved inputs (from edges, defaults, or overrides). The `run_id` is available when the `__start__` node connects to your node via an edge.

### Design Considerations

#### Input Schema Constraints

Your `input_schema` constraints (`pattern`, `format`, `minLength`, `maxLength`) validate against the **resolved** value, not the template syntax. Design your constraints to match the expected resolved output:

```python
input_schema={
    "type": "object",
    "properties": {
        "folder_path": {
            "type": "string",
            # This pattern must match the RESOLVED value, e.g. "13/runs/abc/output/"
            # NOT the template "{{report_id}}/runs/{{run_id}}/output/"
            "pattern": "^[a-zA-Z0-9/_-]+$",
        },
    },
}
```

#### Security

Template substitution is single-pass, which prevents recursive injection — if a resolved value contains `{{another_key}}`, it is **not** re-substituted. However, node authors should still validate resolved string values before using them in file paths, URLs, or shell commands, as the resolved content depends on upstream node outputs.

#### Avoiding Conflicts

If your node naturally produces or consumes strings containing `{{` and `}}` (e.g., LaTeX templates, Mustache/Handlebars syntax), be aware that the engine will attempt substitution on any string input containing `{{...}}`. To avoid unintended substitution:

- Use single braces `{...}` instead of `{{...}}` where possible
- Structure your workflow so conflicting string fields receive their values from non-edge sources (defaults, overrides)

---

## Testing

### Testing File Download with `LocalFileServer`

The SDK's auto-download pipeline only triggers on `http://`/`https://` URLs — passing a plain local path bypasses the download entirely. To test the full presigned URL download pipeline end-to-end, use `LocalFileServer`:

```python
from canvastekk_workflow_sdk import LocalFileServer, NodeExecutionRequest

def test_downloads_and_processes_file(tmp_path):
    # Create a test file
    (tmp_path / "scan.las").write_bytes(b"fake las data")

    # Serve it over HTTP (simulates a presigned URL)
    with LocalFileServer(tmp_path) as server:
        url = server.url_for("scan.las")

        response = MyNode().run(NodeExecutionRequest(
            run_id="test",
            node_id="n1",
            inputs={"point_cloud": url},
        ))

    assert response.status == "pass"
```

This exercises the complete download → validate → execute path without S3, mocking, or external services.

### Testing with the Local Workflow Runner

Use `WorkflowRunner` with `InProcessNodeExecutor` to test multi-node pipelines:

```python
from canvastekk_workflow_sdk import WorkflowRunner, WorkflowBuilder
from canvastekk_workflow_sdk.workflow.node_executor import InProcessNodeExecutor

executor = InProcessNodeExecutor()
executor.register("my-node-v1.0.0", MyNode())

# With a shared output_dir — node A writes, node B reads
runner = WorkflowRunner(executor)
result = runner.run(spec, inputs={"input_file": "/data/scan.las"})

# With user-supplied output_dir — preserved after run
import tempfile
with tempfile.TemporaryDirectory() as tmp:
    runner = WorkflowRunner(executor, output_dir=tmp)
    result = runner.run(spec, inputs={"input_file": "/data/scan.las"})
    assert result.output_dir == tmp  # still exists

# Default behavior — auto-created temp dir is cleaned up
runner = WorkflowRunner(executor)
result = runner.run(spec)
assert result.output_dir is None  # cleaned up
```

---

## Further Reading

- [SDK Python README](../python/README.md) — full API reference
- [Echo Node Example](../examples/echo_node/) — minimal reference implementation
- [Root README](../README.md) — SDK overview and architecture

---

## OpenAPI Reconciliation

Your manifest can emit a standard interface document — `WorkflowNodeManifest.to_openapi()` produces an **OpenAPI 3.2.0** description of your node's declared routes and schemas.

**The rule: the manifest document is canonical.** When a framework-served artifact (e.g. FastAPI's `/docs` schema) and your manifest disagree, the manifest wins — it is what the engine's registration gate, the SDK verifier, and gateways consume. The framework-served doc is the live server's view; reconcile field-level differences toward the manifest.

Versions differ by design: framework-served OpenAPI tracks the framework (FastAPI serves 3.1 today), while the manifest document pins `3.2.0`. The manifest leads; the served doc catches up.

To expose the document itself over HTTP, declare an `/openapi` route in your contract (optional, non-minimum — the SDK adapters do not mount it):

```python
contract = WorkflowNodeManifestContract(
    routes=["/execute", "/health", "/manifest", "/openapi"],
)
```
