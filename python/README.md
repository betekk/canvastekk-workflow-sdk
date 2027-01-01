# CanvasTEKK Workflow SDK — Python

> Part of [canvastekk-workflow-sdk](../) monorepo

Node SDK for CanvasTEKK Workflow Engine. Handles HTTP endpoint boilerplate so node authors can focus on business logic.

> Bundled agent skills (node creation / SDK Q&A / node audit) ship with the wheel and install straight from the repo — see [AI Agent Setup](../README.md#ai-agent-setup) in the root README.

For the [HS `assessment.v1` output contract](../schemas/workflow-output/assessment/README.md),
import `canvastekk_workflow_sdk.photo_assessment`. Use
`load_photo_assessment_envelope_schema` for new writer manifests,
`read_photo_assessment_envelope` to read results, and
`load_photo_assessment_envelope_examples` for canonical examples.

## Installation

### From GitHub Packages (requires PAT)

> GitHub Packages PyPI requires a PAT with `read:packages` scope. See the [root README](../README.md#python) for setup instructions.

```bash
pip install canvastekk-workflow-sdk \
  --index-url https://USERNAME:TOKEN@pypi.pkg.github.com/betekk/
```

### From GitHub Releases (no auth)

```bash
# Download the .whl from https://github.com/betekk/canvastekk-workflow-sdk/releases
pip install canvastekk_workflow_sdk-VERSION-py3-none-any.whl
```

### For Development

All commands run from this `python/` directory. The `.venv` lives here too.

```bash
cd python/
python3.12 -m venv .venv
source .venv/bin/activate
pip install poetry
poetry install
```

### Linting & Testing

```bash
# Lint
poetry run ruff check canvastekk_workflow_sdk/ tests/

# Test
poetry run pytest -v

# Test with coverage report
poetry run pytest --cov=canvastekk_workflow_sdk --cov-report=term-missing
```

### Runtime Dependencies

| Package | Version | Purpose |
|---------|---------|---------|
| Python | ^3.12 | Runtime |
| FastAPI | ^0.135 | HTTP framework |
| Pydantic | ^2.12 | Data validation |
| Uvicorn | ^0.43 | ASGI server |
| httpx | ^0.28 | HTTP client (auto-download pipeline, registry, uploads) |

### Dev Dependencies

| Package | Version | Purpose |
|---------|---------|---------|
| pytest | ^9.0 | Test runner |
| pytest-asyncio | ^1.3 | Async test support |
| pytest-cov | ^7.1 | Coverage reporting |
| ruff | ^0.15 | Linter & formatter |

---

## Creating Your First Node

### Step 1: Install the SDK

```bash
# From GitHub Packages (requires PAT with read:packages scope)
pip install canvastekk-workflow-sdk \
  --index-url https://USERNAME:TOKEN@pypi.pkg.github.com/betekk/

# Or from GitHub Releases (no auth — download the .whl first)
# https://github.com/betekk/canvastekk-workflow-sdk/releases
pip install canvastekk_workflow_sdk-VERSION-py3-none-any.whl
```

Or for local development, see the [For Development](#for-development) section above.

### Step 2: Define Your Node

Create a file (e.g. `handler.py`) and subclass `WorkflowNodeBase`:

```python
# handler.py
from canvastekk_workflow_sdk import WorkflowNodeBase, WorkflowNodeManifest, NodeExecutionContext


class UppercaseNode(WorkflowNodeBase):
    manifest = WorkflowNodeManifest(
        slug="uppercase",
        version="1.0.0",
        name="Uppercase",
        description="Converts text to uppercase",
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

    def execute(self, inputs: dict, context: NodeExecutionContext) -> dict:
        context.report_progress(0.5, "Processing text")
        return {"result": inputs["text"].upper()}


app = UppercaseNode().create_app()
```

The four requirements:

1. **Subclass `WorkflowNodeBase`** — inherit from `canvastekk_workflow_sdk.WorkflowNodeBase`
2. **Define `definition`** — a `WorkflowNodeManifest` with all required fields (`slug`, `version`, `name`, `description`, `input_schema`, `output_schema`). Note: `id` is auto-derived from `slug` + `version` and must NOT be provided manually.
3. **Implement `execute(inputs, context)`** — return a dict matching your `output_schema`
4. **Call `.create_app()`** — get a ready-to-run FastAPI application

### Step 3: Run It

```bash
# Development
uvicorn handler:app --reload --port 8001

# Production
uvicorn handler:app --host 0.0.0.0 --port 8001 --workers 4
```

### Step 4: Test the Endpoints

```bash
# Health check
curl http://localhost:8001/health
# {"status":"healthy","node_id":"uppercase-v1.0.0","version":"1.0.0","checks":{}}

# Node manifest
curl http://localhost:8001/manifest
# {"id":"uppercase-v1.0.0","name":"uppercase","version":"1.0.0","sdk_version":"0.9.0","mode":"dev",...}

# Execute the node
curl -X POST http://localhost:8001/execute \
  -H "Content-Type: application/json" \
  -d '{"run_id":"run-1","node_id":"node-1","inputs":{"text":"hello world"}}'
# {"execution_id":"...","status":"pass","outputs":{"result":"HELLO WORLD"},...}

# Metrics
curl http://localhost:8001/metrics
# {"total_executions":1,"pass_count":1,"fail_count":0,...}
```

---

## FastAPI Endpoint Deep Dive

For an engine-dispatched node, use `NodeAuth.central()` or
`create_authed_workflow_node_app(node)`. Omit the deprecated
`legacy_key_env_var` argument. An [offline authenticated probe](../docs/NODE-TOKEN-CONTRACT.md#offline-authenticated-probes)
can use `CWE_API_BASE_URL` to point the app at a loopback verifier.

### How It Works

When you call `node.create_app()`, the SDK creates a FastAPI application with these endpoints:

| Endpoint | Method | Handler | Purpose |
|----------|--------|---------|---------|
| `/execute` | POST | `node.run(request)` | Execute the node's business logic |
| `/health` | GET | `node.health_check()` | Health status |
| `/manifest` | GET | `node.definition.to_dict()` | Node self-description |
| `/hook` | POST | `node.hook(payload)` | Webhook/callback handler |
| `/metrics` | GET | `node._metrics_collector.get_summary()` | Execution metrics |

### Request/Response Lifecycle

When `POST /execute` receives a request:

```
NodeExecutionRequest
        |
        v
  Input Validation  ──(fail)──>  NodeExecutionResponse(status="fail", error_code="VALIDATION_ERROR")
        |
     (pass)
        v
  NodeExecutionContext created
        |
        v
  Middleware: on_before_execute(inputs, context)
        |
        v
  node.execute(inputs, context)  ──(exception)──>  Middleware: on_error(...)
        |                                            |
     (returns)                                    NodeExecutionResponse(status="fail")
        v
  Middleware: on_after_execute(inputs, outputs, context, duration_ms)
        |
        v
  NodeExecutionResponse(status="pass", outputs=...)
```

### NodeExecutionRequest

The payload sent to `POST /execute`:

```json
{
  "run_id": "workflow-run-abc123",
  "node_id": "node-instance-456",
  "inputs": { "text": "hello" },
  "callback_url": "https://orchestrator.example.com/callback",
  "output_upload_url": {
    "result_path": "https://s3.amazonaws.com/bucket/file?signature=..."
  },
  "limits": { "node_output_max_bytes": 1000000 }
}
```

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `run_id` | `str` | Yes | Workflow run identifier |
| `node_id` | `str` | Yes | Node instance ID in the workflow |
| `inputs` | `dict` | No | Input values (validated against `input_schema`) |
| `callback_url` | `str` | No | URL to POST result to (for async execution) |
| `output_upload_url` | `dict[str, str \| dict]` | No | Mapping of output field name to an upload target: pre-signed S3 PUT URL string (legacy, deprecated) or multipart upload-session descriptor (see [Output Upload](#output-upload)) |
| `account_id` | `int \| None` | No | Active account ID — **engine-controlled**: the SDK sets it exclusively from the `X-Account-Id` request header; any body-supplied value is stripped. Bounds: 1…2⁶³−1 |
| `limits` | `dict \| None` | No | Limits the engine states. `node_output_max_bytes` is the per-node outputs ceiling in bytes. `None` when the engine sends none (see [Output size check](#output-size-check)) |

### Output size check

When the engine states `limits.node_output_max_bytes`, the SDK measures the outputs of a passing execution the way the engine does (the UTF-8 length of `json.dumps(outputs, default=str)`) and fails the execution with `error_type` `NodeOutputTooLarge` when they exceed it. The error names the total, the limit and the three largest fields. With no stated limit the SDK runs no check.

The check is best effort, and the engine stays the authority. The SDK measures before the engine swaps file paths for `s3://` URIs, so the two counts can differ by a few bytes per file field, and an output that passes here can still fail at the engine. Route large data through a file output field instead (`output_upload_url`). The TypeScript request model carries `limits` for parity and does not enforce it.

### X-Account-Id header (v0.24.0+)

When the workflow engine invokes `POST /execute`, it forwards the run's active
account as the `X-Account-Id` header (`canvastekk-workflow-engine`
`fastapi_app/temporal/activities.py`). The SDK captures it and surfaces it as
`context.account_id`:

```python
def execute(self, inputs: dict, context: NodeExecutionContext) -> dict:
    account_id = context.account_id  # int | None
```

Semantics:

- **Routing identity, not a credential.** It tells your node which account the
  run belongs to (e.g. which `X-Account-Id` header to forward when calling
  account-gated CDS endpoints). Endpoint access is still gated by node auth.
- **Header-only source.** A body-supplied `account_id` is stripped before
  validation — nodes always see the engine-asserted value, never a
  caller-forged one.
- **`None` when absent.** Local runs (`WorkflowRunner`, direct `WorkflowNodeBase.run()`
  in tests) and engines that don't send the header get `None`. Nodes should
  treat `None` as "no account context" and keep working (or fail with a clear
  error if the account is required).
- **Strict parsing.** Blank/whitespace-only headers are treated as absent;
  non-numeric, negative, zero, or int64-overflowing values fail the request
  with HTTP 400.

Unit-test pattern — construct the request directly, no header plumbing needed:

```python
req = NodeExecutionRequest(run_id="r1", node_id="n1", inputs={}, account_id=7)
ctx = NodeExecutionContext(req)
assert ctx.account_id == 7
```

### NodeExecutionResponse

The response from `POST /execute`:

```json
{
  "execution_id": "a1b2c3d4-e5f6-7890-abcd-ef1234567890",
  "status": "pass",
  "outputs": { "result": "HELLO" },
  "token_usage": 0.0,
  "duration_ms": 12,
  "error": null,
  "error_type": null,
  "error_code": null
}
```

On failure:

```json
{
  "execution_id": "...",
  "status": "fail",
  "outputs": null,
  "token_usage": 0.0,
  "duration_ms": 5,
  "error": "Intentional failure for testing",
  "error_type": "ValueError",
  "error_code": null
}
```

### Error Types and HTTP Status Codes

The SDK provides structured exceptions. When raised inside `execute()`, they produce specific error codes in the response:

| Exception | Error Code | HTTP Status (when unhandled) | When to Use |
|-----------|-----------|------------------------------|-------------|
| `NodeExecutionError` | `EXECUTION_ERROR` | 500 | Generic execution failure |
| `NodeValidationError` | `VALIDATION_ERROR` | 422 | Input validation failure |
| `NodeTimeoutError` | `TIMEOUT` | 408 | Execution exceeded time limit |
| `NodeIOError` | `IO_ERROR` | 500 | File read/write failure |
| `NodeConfigurationError` | `CONFIGURATION_ERROR` | 500 | Invalid node configuration |
| `WorkflowDefinitionValidationError` | `WORKFLOW_VALIDATION_ERROR` | 422 | Workflow spec validation failure (cycle, orphan, missing START/END) |
| `WorkflowRunError` | `WORKFLOW_EXECUTION_ERROR` | 500 | Local workflow execution failure |

Note: When raised inside `execute()`, the SDK catches them and returns `status: "fail"` with HTTP 200. The structured error codes appear in the `error_code` field. When exceptions escape to the FastAPI exception handler, they produce the HTTP status codes above.

Usage example:

```python
from canvastekk_workflow_sdk import WorkflowNodeBase, WorkflowNodeManifest, NodeExecutionContext
from canvastekk_workflow_sdk.exceptions import NodeIOError, NodeExecutionError


class FileProcessorNode(WorkflowNodeBase):
    manifest = WorkflowNodeManifest(
        slug="file-proc",
        version="1.0.0",
        name="File Processor",
        description="Processes a file",
        input_schema={"type": "object", "properties": {"path": {"type": "string"}}},
        output_schema={"type": "object", "properties": {"line_count": {"type": "integer"}}},
    )

    def execute(self, inputs: dict, context: NodeExecutionContext) -> dict:
        from pathlib import Path

        file_path = Path(inputs.get("path", ""))
        if not file_path.exists():
            raise NodeIOError(f"File not found: {file_path}", path=str(file_path))

        content = file_path.read_text()
        return {"line_count": len(content.splitlines())}


app = FileProcessorNode().create_app()
```

---

## File Handling Guide

### Declaring File Inputs

Mark input fields as files using `"format": "file"` in `input_schema`. Use `x-accept` and `x-maxSizeBytes` extensions to specify accepted file types and size limits:

```python
manifest = WorkflowNodeManifest(
    slug="segment",
    version="1.0.0",
    name="Segment",
    description="Segments a point cloud",
    input_schema={
        "type": "object",
        "properties": {
            "point_cloud": {
                "type": "string",
                "format": "file",
                "description": "Point cloud file",
                "x-accept": [".ply", ".pcd"],
                "x-maxSizeBytes": 52428800,  # 50 MB
            },
            "confidence": {"type": "number", "default": 0.5},
        },
    },
    output_schema={
        "type": "object",
        "properties": {
            "instances": {"type": "string"},
        },
    },
)
```

When the SDK detects `format: "file"`, the field becomes a file input (`definition.file_input_fields` returns `["point_cloud"]`).

### How File Inputs Work

When the workflow engine executes your node, file input values are presigned GET URLs (strings). The SDK **automatically downloads** them to `context.downloads_dir` before calling `execute()`:

- URL inputs (`https://` or `http://`) are downloaded to a local file
- Local path inputs are passed through unchanged
- Downloaded files are auto-validated against `x-accept` and `x-maxSizeBytes`
- Download metadata is available via `context.metadata[field_name]`

```python
def execute(self, inputs: dict, context: NodeExecutionContext) -> dict:
    # inputs["point_cloud"] is now a LOCAL FILE PATH (auto-downloaded by SDK)
    cloud_path = Path(inputs["point_cloud"])
    cloud_data = cloud_path.read_bytes()

    confidence = inputs.get("confidence", 0.5)

    # Check download metadata if needed
    meta = context.metadata.get("point_cloud", {})

    # ... process the point cloud ...
    return {"instances": "42 objects found"}
```

> **Note:** You no longer need to manually download with `httpx` or call `validate_file_input()` for standard file inputs — the SDK handles this automatically. Manual download is only needed for non-file URLs or opt-out scenarios.

### Runtime Validation

The SDK **automatically validates** downloaded file inputs against the constraints defined in `x-accept` and `x-maxSizeBytes`. This happens before `execute()` is called, so you can trust that file inputs are valid.

If you need to validate additional files (e.g., files you generate or download manually), use:

```python
def execute(self, inputs: dict, context: NodeExecutionContext) -> dict:
    # Auto-validated inputs are guaranteed to pass constraints
    cloud_path = Path(inputs["point_cloud"])

    # Validate additional files manually if needed
    extra_file = context.output_path("extra.dat")
    self.definition.validate_file_input("point_cloud", extra_file)

    # ...
```

### Writing Output Files

Use `context.output_path(filename)` for output files:

```python
def execute(self, inputs: dict, context: NodeExecutionContext) -> dict:
    # Write output to the context's output directory
    output_file = context.output_path("result.json")
    output_file.write_text('{"status": "done"}')

    return {"result_path": str(output_file)}
```

`context.output_dir` is created at `${CANVASTEKK_OUTPUT_DIR:-/tmp}/{run_id}/{node_id}`.
The server cleans attempt-owned downloads after the worker and uploads finish.
Server download folders are unique per attempt, so use `context.downloads_dir`
rather than `context.output_dir / "downloads"`.
On a base resolving to `/tmp`, normal completion or failure removes the
whole node directory; a timeout cleans only that attempt's downloads.
On a custom base, deployers clear retained outputs, including successful
unuploaded pass-through files. Explicit `output_dir` stays caller-owned.

#### v0.22+ security & behavior changes

- **SSRF policy**: file-input URLs must be `https://` (production); loopback/private/link-local/metadata/CGNAT IPs are blocked, re-validated per redirect hop. Escape hatches: `CANVASTEKK_URL_ALLOWLIST` (trusted host suffixes), `CANVASTEKK_DEV_MODE` (dev only — also lifts auth).
- **Mid-stream size caps**: `x-maxSizeBytes` aborts downloads as soon as exceeded; undeclared fields fall back to `CANVASTEKK_MAX_DOWNLOAD_BYTES` (default 10 GiB).
- **Download deadlines**: derived from `timeout_seconds`; timed-out requests cancel in-flight downloads cooperatively (`context.cancel_event`).
- **Upload failures fail the execution** (`error_code: "UPLOAD_FAILED"`) instead of silently passing.
- **Body limits & validation**: request bodies are capped (50 MB default, `CANVASTEKK_MAX_BODY_BYTES`); `run_id`/`node_id` must be slug-safe (no `..`); `context.output_path()` rejects path traversal.
- **Auth posture**: startup logs warn loudly when no auth is configured or dev-mode is active.
- **Local `WorkflowRunner` (BREAKING)**: each node now gets `run_output_dir/<node_id>/` for outputs/downloads (previously all nodes shared the run root). Inter-node file hand-off via absolute-path strings is unchanged; code globbing the run root must adapt. Seeded `run(spec, inputs={...})` START inputs now merge with (not clobber) static start inputs, and mis-wired edges fail one node instead of crashing the run.

### Output Upload

The engine provides upload targets via the `output_upload_url` field in the request. The SDK uploads file outputs automatically after successful execution and accepts both descriptor kinds:

- `multipart-upload-session` — the original Postgres-backed session contract and the engine default.
- `multipart-upload-capability` — the stateless `cwup_v1.` capability contract (engine #971). The SDK feature-detects `kind`; node code needs **zero changes**.

Both contracts use the same initiate/part-PUT/complete flow and S3 `ListParts`-backed resume. A legacy presigned-PUT string reaching the SDK raises `NodeIOError` ("engine sent deprecated presigned target — upgrade the engine") — there is no fallback; the fix is upgrading the engine (DA-3338/DA-2887).

| Operation | Legacy session | Capability single-file | Capability array |
|-----------|----------------|------------------------|------------------|
| Initiate | `{"size", "content_type"}`; arrays add `element` | Same | Same |
| Complete | `{"upload_id", "parts"}` | Same | Adds `element` |
| Abort | `{"upload_id"}` | Same | Adds `element` |
| Status | Bare GET | `?upload_id=...` | `?upload_id=...&index=...&suffix=...` |

Array outputs still upload one MPU per element, and `element.suffix` must match `^(\.[A-Za-z0-9_-]{1,15})?$` on both contracts. Replay differs by contract: a second legacy single-file initiate receives the engine's `409`, unless it repeats the same declared `suffix`, size and content type, in which case the engine resumes the upload it already opened; a capability may mint a fresh MPU and has no 409 expectation — the SDK does not convert replay into success, and the engine's 7-day incomplete-MPU lifecycle remains the orphan backstop.

**Multi-format scalar outputs** (engine #2100). When an output accepts several formats, the engine's descriptor carries `scalar_suffixes`, the extensions the file may be stored under, for example `[".las", ".laz"]`. If the file the node wrote has one of them, the SDK names it with a top-level `suffix` on initiate and the engine stores the file under that extension. Node code needs no change; the SDK decides from the descriptor and the file's name.

| Operation | Legacy session | Capability |
|-----------|----------------|------------|
| Initiate | adds `suffix` | adds `suffix` |
| Complete | unchanged | adds `suffix` |
| Abort | unchanged | adds `suffix` |
| Status | Bare GET | `?upload_id=...&suffix=...` |

A file whose extension the descriptor does not list uploads to the key minted before the run, as does every output whose descriptor has no `scalar_suffixes`: a single-format output, or an engine that predates the contract. `upload_via_cds_multipart_session` returns the `s3_uri` of the completion response, which for a declared suffix is the key the engine stored the file under.

**Rollout rule:** old SDKs reject capability descriptors at request parsing. Upgrade every node in an environment to this dual-contract SDK **before** the engine's `upload_capability_enabled` flag is turned on there. Legacy remains supported after the flip, so flip-back needs no node change.

Session descriptor example (legacy shown; capabilities differ only in `kind`):

```json
{
  "kind": "multipart-upload-session",
  "session_token": "<opaque, TTL-bound>",
  "initiate_url": "POST {size, content_type} -> {upload_id, part_size, part_urls: [...]}",
  "complete_url": "POST {upload_id, parts: [{part_number, etag}]} -> 200 {s3_uri}",
  "abort_url": "POST {upload_id} (best-effort)",
  "status_url": "GET -> {upload_id, uploaded_parts: [...]}",
  "expires_at": "<ISO-8601, informational>",
  "scalar_suffixes": "<optional, multi-format scalar outputs only: [\".las\", \".laz\"]>"
}
```

Failure semantics are unchanged from DA-1711: a terminal upload failure produces `fail`/`UPLOAD_FAILED` at the router layer (outside `ErrorOutputNode`).

```python
manifest = WorkflowNodeManifest(
    slug="converter",
    version="1.0.0",
    name="Converter",
    description="Converts file format",
    input_schema={
        "type": "object",
        "properties": {
            "input_file": {"type": "string", "format": "file"},
        },
    },
    output_schema={
        "type": "object",
        "properties": {
            "converted": {"type": "string", "format": "file"},
            "metadata": {"type": "object"},
        },
    },
)
```

Client request:

```json
{
  "run_id": "run-1",
  "node_id": "node-1",
  "inputs": {
    "input_file": "https://s3.amazonaws.com/bucket/input.ply?X-Amz-Signature=..."
  },
  "output_upload_url": {
    "converted": "https://s3.amazonaws.com/bucket/result.ply?X-Amz-Signature=..."
  }
}
```

After successful execution, the SDK uploads the file at `outputs["converted"]` to the pre-signed PUT URL. If execution fails (`status: "fail"`), the upload is skipped.

### Complete Example

```python
from canvastekk_workflow_sdk import WorkflowNodeBase, WorkflowNodeManifest, NodeExecutionContext
from pathlib import Path


class PointCloudSegmenter(WorkflowNodeBase):
    manifest = WorkflowNodeManifest(
        slug="segment",
        version="1.0.0",
        name="Segment",
        description="Segments a point cloud",
        input_schema={
            "type": "object",
            "properties": {
                "point_cloud": {
                    "type": "string",
                    "format": "file",
                    "description": "Point cloud file",
                    "x-accept": [".ply", ".pcd"],
                    "x-maxSizeBytes": 52428800,
                },
                "confidence": {"type": "number", "default": 0.5},
            },
        },
        output_schema={
            "type": "object",
            "properties": {
                "instances": {"type": "string", "format": "file"},
                "count": {"type": "integer"},
            },
        },
    )

    def execute(self, inputs: dict, context: NodeExecutionContext) -> dict:
        # File inputs are auto-downloaded to local paths by the SDK
        cloud_path = Path(inputs["point_cloud"])
        cloud_data = cloud_path.read_bytes()

        # Process the point cloud
        confidence = inputs.get("confidence", 0.5)
        result_data = b"Processed point cloud data..."

        # Write output file
        output_file = context.output_path("instances.ply")
        output_file.write_bytes(result_data)

        return {
            "instances": str(output_file),
            "count": 42,
        }


app = PointCloudSegmenter().create_app()
```

### Testing with Presigned URLs

```bash
curl -X POST http://localhost:8001/execute \
  -H "Content-Type: application/json" \
  -d '{
    "run_id": "run-1",
    "node_id": "node-1",
    "inputs": {
      "point_cloud": "https://s3.amazonaws.com/bucket/scan.ply?X-Amz-Signature=...",
      "confidence": 0.8
    }
  }'
```

---

### Result files (#278)

Write a run's result as one standard JSON file with `write_result_file(...)` and declare the output with `result_file_output_schema()`. The writer validates the header and `summary` before saving. Full guide: [`docs/RESULT-FILE.md`](../docs/RESULT-FILE.md).

### Point Cloud Checker result body (#353)

The SDK publishes the `point_cloud_check.check` 2.0.0, 2.1.0 and 3.0.0 body schemas, the header `summary` definition and the shared histogram edges. The validators default to 2.0.0; pass the file's `result_schema_version` for any other (`version="2.1.0"` adds LAZ and COPC result layers, `version="3.0.0"` is the minimal body below).

```python
from canvastekk_workflow_sdk.point_cloud_check import (
    DEVIATION_HISTOGRAM_BINS_MM,          # the 501 shared signed edges (mm)
    deviation_histogram_bin_index,        # signed mm -> bin 0..501 (None when not measured)
    validate_point_cloud_check_body,      # raises PointCloudCheckError, naming the path
    validate_point_cloud_check_summary,
)
```

A 2.x deviation-report has no verdict and no tolerance, records `parameters.scan_file_ids` as a list and holds one `measurements[]` row per element or surface on the shared bins; the Absolute Deviation old-input path validates in the same shape. Never per-point data. Examples and vectors: [`schemas/result-body/point_cloud_check.check/`](../schemas/result-body/README.md).

Body 3.0.0 (#419) is a new major, not additive with 2.x, and the shape every new check should publish: `check` and one `files[]` entry are required, a `measurements[]` row carries `points` and `max_abs_mm` on the row, every object accepts extra keys, and no statistic is defined. `actual` equals `max_abs_mm` when present; the validator refuses a differing value at `measurements/<i>/actual`. A producer opts in per call:

```python
from canvastekk_workflow_sdk.point_cloud_check import (
    POINT_CLOUD_CHECK_SCHEMA_VERSION_3_0_0,
    validate_point_cloud_check_body,
    validate_point_cloud_check_summary,
)

validate_point_cloud_check_body(body, POINT_CLOUD_CHECK_SCHEMA_VERSION_3_0_0)
validate_point_cloud_check_summary(summary, "3.0.0")
```

### Contour result body (#400)

The SDK publishes the `point_cloud.contours` 1.0.0 body schema and the header `summary` definition, with validators that state the schema plus the rules a schema cannot:

```python
from canvastekk_workflow_sdk.point_cloud_contours import (
    validate_point_cloud_contours_body,      # raises PointCloudContoursError, naming the path
    validate_point_cloud_contours_summary,
)
```

One run stores its contour lines as one CDS GeoJSON and the body names it by `file_id` — never geometry in the body. The body records the scan (an E57 source is recorded as E57), the parameters with optional noise removal (off by default), the spatial frames and the `wgs84` / `local` / `needs_review` placement, the grid statistics and the line counts. No verdict: a contour run does not pass or fail. Examples and vectors: [`schemas/result-body/point_cloud.contours/`](../schemas/result-body/README.md).

### Surface bundle metadata (#353)

The triangles a deviation run measures against travel between nodes as a surface bundle: one metadata document the SDK validates, plus node-owned array files it describes (no numpy in the SDK):

```python
from canvastekk_workflow_sdk.surface_bundle import validate_surface_bundle_metadata

validate_surface_bundle_metadata(metadata)   # raises SurfaceBundleError, naming the path
```

Schema, examples and vectors: [`schemas/surface-bundle/`](../schemas/surface-bundle/README.md).

### Split a surface into triangles (#353)

A user surface is split using only its own points, in the given order; the TypeScript SDK gives the same triangles, so the frontend preview and the backend calculation agree:

```python
from canvastekk_workflow_sdk.surface_triangles import split_into_triangles

split_into_triangles([{"x": 0, "y": 0, "z": 0}, {"x": 1, "y": 0, "z": 0}, {"x": 1, "y": 1, "z": 0}, {"x": 0, "y": 1, "z": 0}])
# [(0, 1, 2), (0, 2, 3)]  — index triples, each in the outline's order
```

Too few or too many points, a bad point, a repeated point, points on one line or a crossing outline raise `SurfaceSplitError` with a `code`. Rule and vectors: [`schemas/surface-triangles/`](../schemas/surface-triangles/README.md).

### IFC federation artifacts (#372)

The federation nodes write the files they hand each other in canonical JSON, so a file means the same whoever wrote it and in whichever language; the TypeScript SDK gives the same bytes for the same document:

```python
from canvastekk_workflow_sdk.canonical_json import canonical_json
from canvastekk_workflow_sdk.federation import IFC_IDENTITY_MATCHES_SCHEMA, validate_federation_document

canonical_json({"delta_mm": 1.234567, "ratio": 0.3333333333333333})
# '{"delta_mm":1.2,"ratio":0.3333333333333333}'  — a length is rounded to 0.1 mm, a ratio is not

document = {
    "units": [{"unit_id": "step:0/within", "step": 0, "scope": "within", "guid_groups": [], "soft_duplicate": []}],
    "header": {
        "schema": IFC_IDENTITY_MATCHES_SCHEMA,
        "schema_version": "1.0.0",
        "files": [{"priority": 0, "file_id": 4101, "sha256": "0" * 64}],
        "frame": {
            "length_unit": "m",
            "origin_m": [0.0, 0.0, 0.0],
            "crs": None,
            "files": [
                {
                    "unit_scale": 1.0,
                    "crs": None,
                    "alignment": {
                        "rotation": [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]],
                        "translation_m": [0.0, 0.0, 0.0],
                    },
                    "alignment_reason": "run_frame",
                }
            ],
        },
    },
}
validate_federation_document(document, IFC_IDENTITY_MATCHES_SCHEMA)  # passes
document["units"][0]["step"] = 1
validate_federation_document(document, IFC_IDENTITY_MATCHES_SCHEMA)
# FederationSchemaError: federation document is invalid at units/0/step:
#   step is 1 but unit_id step:0/within belongs to step 0
```

`write_canonical_json(path, document)` writes the canonical bytes, and `read_federation_document(path, schema)` parses a file and validates it. The writer rounds a number under a key ending in `mm`, `m`, `m2` or `m3`, and only when writing, so compare before you write. The schemas are `ifc.preflight`, `ifc.identity_matches`, `ifc.merge_plan`, `ifc.property_diff`, `ifc.geometry_diff`, `ifc.clash`, `ifc.element_index` and `ifc.reconciliation`; the envelope and the vectors are in [`schemas/federation/`](../schemas/federation/README.md).

## Template Variable Substitution

The workflow engine automatically resolves `{{variable}}` placeholders in string node inputs after edge resolution. Your `execute()` method receives fully resolved strings — you do not handle `{{}}` syntax in your node code.

### Syntax

| Pattern | Behavior |
|---------|----------|
| `{{variable}}` | Replaced with `str(inputs["variable"])` |
| `{variable}` | Literal — single braces are not substituted |
| `{{unknown_key}}` | Left as-is if key not in inputs (logged at DEBUG) |

Rules:
- Only `{{double_braces}}` trigger substitution
- Single-pass — no recursive resolution
- Non-string values pass through unchanged
- Requires engine version with [DA-1037](https://betekk.atlassian.net/browse/DA-1037)

### Example

Workflow defines inputs with templates:

```json
{
  "folder_path": "{{report_id}}/runs/{{run_id}}/output/zip/",
  "report_id": 13,
  "run_id": "a1b2c3d4-..."
}
```

Node receives resolved values:

```json
{
  "folder_path": "13/runs/a1b2c3d4-.../output/zip/",
  "report_id": 13,
  "run_id": "a1b2c3d4-..."
}
```

### Input Schema Constraints

`input_schema` constraints (`pattern`, `format`, etc.) validate against the **resolved** value, not the template syntax. Design constraints to match the expected resolved output.

### Security

Single-pass substitution prevents recursive injection. Node authors should still validate resolved values before using them in file paths, URLs, or shell commands.

For the full guide including common variables, design considerations, and conflict avoidance, see [EXTERNAL-AUTHOR-GUIDE: Template Variable Substitution](../docs/EXTERNAL-AUTHOR-GUIDE.md#template-variable-substitution).

---

## Workflow Input Contract

Inputs a user fills declare their type, their allowed values and a checked default (#357). The `WorkflowInputBuilder` helpers in `canvastekk_workflow_sdk.workflow_inputs` write `x-input-type`, `x-allowed` and the standard keywords together, so they cannot disagree. `description` is required.

```python
from canvastekk_workflow_sdk import WorkflowNodeManifest, WorkflowNodeBase
from canvastekk_workflow_sdk.workflow_inputs import (
    TekkWorkflowInputTypeEnum,
    WorkflowInputBuilder,
    workflow_input_type_of,
    workflow_input_warnings,
)

manifest = WorkflowNodeManifest(
    slug="room-check",
    version="1.0.0",
    name="Room Check",
    description="Checks rooms against a guideline.",
    input_schema={
        "type": "object",
        "properties": {
            "min_confidence": WorkflowInputBuilder.number(       # NUMBER  -> exclusiveMinimum, maximum
                description="Smallest confidence a finding needs.",
                allowed={"GT": 0, "LTE": 1}, default=0.6,
            ),
            "max_rooms": WorkflowInputBuilder.integer(           # INTEGER
                description="Most rooms to check.", allowed={"GTE": 1, "LTE": 50}, default=10,
            ),
            "verbose": WorkflowInputBuilder.boolean(             # BOOLEAN
                description="Print progress for every room.", default=False,
            ),
            "level": WorkflowInputBuilder.choice(                # CHOICE  -> enum
                description="How strict the check is.", choices=("low", "high"), default="low",
            ),
            "run_label": WorkflowInputBuilder.text(              # TEXT    -> not: {const: ""}
                description="A name for the run.", allowed={"NE": ""}, default="Run",
            ),
            "rooms": WorkflowInputBuilder.text_list(             # TEXT_LIST -> items.enum
                description="Rooms to include.", allowed={"IN": ["kitchen", "bath"]}, default=["kitchen"],
            ),
            "model_file": WorkflowInputBuilder.file(             # FILE: a CDS file ID the user picks. No default.
                description="The model to check.",
            ),
        },
        "required": ["model_file"],
    },
    output_schema={"type": "object", "properties": {"ok": {"type": "boolean"}}},
)

assert workflow_input_warnings(manifest.input_schema) == []   # also: manifest.input_warnings
assert workflow_input_type_of({"type": ["number", "null"]}) is TekkWorkflowInputTypeEnum.NUMBER
```

| Operator | Meaning | Keyword it restates | Input types |
|---|---|---|---|
| `GT` | more than (`>`) | `exclusiveMinimum` | `NUMBER`, `INTEGER` |
| `GTE` | at least (`≥`) | `minimum` | `NUMBER`, `INTEGER` |
| `LT` | less than (`<`) | `exclusiveMaximum` | `NUMBER`, `INTEGER` |
| `LTE` | at most (`≤`) | `maximum` | `NUMBER`, `INTEGER` |
| `EQ` | exactly (`=`) | `const` (a fixed input is not really an input; it warns) | any |
| `NE` | not (`≠`) | `not: {const}` | `NUMBER`, `INTEGER`, `TEXT` |
| `IN` | one of (`∈`) | `enum`, or `items.enum` on a `TEXT_LIST` | `CHOICE`, `TEXT_LIST` |
| `NOT_IN` | none of (`∉`) | `not: {enum}` | `NUMBER`, `INTEGER`, `TEXT` |

- **Warnings only.** `workflow_input_warnings(input_schema)` never raises and no validator reads the new keys: a manifest that validates today keeps validating. `WorkflowNodeManifest.input_warnings` is a plain property and never appears in `model_dump()`, `/manifest` or the registration payload.
- **Default check.** The default is checked against the input type, then `x-allowed`, then the property's own keywords via Draft 7. `FILE` and `FILE_LIST` take no default (file IDs belong to one project). `nullable=True` lets an input be empty.
- **Who is checked.** Platform-filled inputs (`project_id`, `report_id`, `run_id`, `started_at`) and `"x-engine-injected": true` inputs get the description and default checks only. A node's own file (`"format": "file"`) has no input type.
- **Wiring.** `workflow_input_contract_differences(start_property, node_property)` compares shared limits and types when both resolve. Keyword and `x-allowed` forms of the same limit compare as equal when their values match. Descriptions are excluded so START and the node can use their own wording. `workflow_input_contract_to_copy(node_property)` returns only declared contract keys, including `description` when present. Merge the result over the START property, merging any `items` patch into its existing `items` schema separately.
- **Definition warnings.** Since contract 1.2.0, `workflow_definition_input_warnings(spec, node_input_schemas)` lints a whole workflow definition: `workflow_input_warnings(input_schema, start=True)`, cross-input requirements included, then one `wired_input_mismatch` per direct START-to-node edge whose declarations differ. `node_input_schemas` maps each spec node id to the node's `slug` and `input_schema`, or `None` for a node the registry did not resolve; pass `None` to lint START alone. Edges with generic names (`output`, `default`, `input`), a `literal:` prefix, a dotted path or `edge_type: failure` are skipped, exactly as the workflow engine skips them. It never raises. Details: the root README, "Definition input warnings".
- **Definition versioning.** `workflow_definition_minimum_bump(previous_input_schema, next_input_schema)` compares two START input schemas and returns the minimum bump and the affected inputs. See the [rule table](../README.md#minimum-version-bump-for-start-inputs).
- **CLI.** `validate` and `probe` print input warnings as `INPUT:` lines. In JSON, read `input_warnings`; the existing `warnings` list and exit code are unchanged. `python -m canvastekk_workflow_sdk survey <dir> [--json]` surveys a directory of definitions or exported manifests. It reports counts and files it couldn't read without failing on warnings.
- **Versioning.** Upgrading the SDK alone needs no node version bump. Adopting `x-input-type` or `x-allowed`, or adding descriptions, changes manifest data: bump the node version. The manifest diff treats both keys as annotations, not breaking.
- **`x-verdict`** classifies by the schema's shape and ignores `x-input-type`, so declaring a type never changes which manifests validate.

## Deploying a Node

### Uvicorn (Production)

```bash
# Single worker (development)
uvicorn handler:app --host 0.0.0.0 --port 8001

# Multiple workers (production)
uvicorn handler:app --host 0.0.0.0 --port 8001 --workers 4

# With SSL
uvicorn handler:app --host 0.0.0.0 --port 8443 --ssl-keyfile=key.pem --ssl-certfile=cert.pem

# With timeout and access log
uvicorn handler:app --host 0.0.0.0 --port 8001 --timeout-keep-alive 30 --access-log
```

### Docker

```dockerfile
FROM python:3.12-slim

WORKDIR /app

COPY pyproject.toml poetry.lock ./
RUN pip install poetry && \
    poetry config virtualenvs.create false && \
    poetry install --without dev --no-interaction --no-ansi

COPY handler.py .

EXPOSE 8001

CMD ["uvicorn", "handler:app", "--host", "0.0.0.0", "--port", "8001"]
```

Build and run:

```bash
docker build -t my-node .
docker run -p 8001:8001 my-node
```

### Docker Compose

```yaml
services:
  my-node:
    build: .
    ports:
      - "8001:8001"
    environment:
      - LOG_LEVEL=info
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:8001/health"]
      interval: 30s
      timeout: 10s
      retries: 3
```

---

## Testing Your Node

### Unit Testing with `node.run()`

Test business logic directly without HTTP:

```python
# tests/test_my_node.py
from my_node import MyNode
from canvastekk_workflow_sdk import NodeExecutionRequest


def test_execute_returns_uppercase():
    node = MyNode()
    request = NodeExecutionRequest(
        run_id="test-run",
        node_id="test-node",
        inputs={"text": "hello"},
    )
    response = node.run(request)

    assert response.status == "pass"
    assert response.outputs == {"result": "HELLO"}
    assert response.duration_ms >= 0


def test_execute_failure_returns_fail_status():
    node = MyNode()
    request = NodeExecutionRequest(
        run_id="test-run",
        node_id="test-node",
        inputs={},  # missing required "text"
    )
    response = node.run(request)

    assert response.status == "fail"
    assert response.error_type == "NodeValidationError"
    assert response.error_code == "VALIDATION_ERROR"
```

### Integration Testing with FastAPI TestClient

Test the full HTTP stack including multipart uploads:

```python
# tests/test_my_node_api.py
from fastapi.testclient import TestClient
from my_node import app


client = TestClient(app)


def test_execute_endpoint():
    response = client.post(
        "/execute",
        json={
            "run_id": "test-run",
            "node_id": "test-node",
            "inputs": {"text": "hello"},
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "pass"
    assert data["outputs"]["result"] == "HELLO"


def test_health_endpoint():
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert data["node_id"] == "my-node-v1.0.0"


def test_manifest_endpoint():
    response = client.get("/manifest")
    assert response.status_code == 200
    data = response.json()
    assert data["name"] == "my-node"
    assert "input_schema" in data


def test_metrics_endpoint():
    # Execute first to generate metrics
    client.post("/execute", json={
        "run_id": "r1", "node_id": "n1", "inputs": {"text": "test"},
    })

    response = client.get("/metrics")
    assert response.status_code == 200
    data = response.json()
    assert data["total_executions"] >= 1


def test_presigned_url_file_input():
    # Create a local test file
    test_file = tmp_path / "scan.ply"
    test_file.write_bytes(b"test point cloud data")

    response = client.post(
        "/execute",
        json={
            "run_id": "test-run",
            "node_id": "test-node",
            "inputs": {
                "point_cloud": str(test_file),  # Local path passes through
                "confidence": 0.8,
            },
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "pass"
```

### Running Tests

```bash
# From python/ directory
poetry run pytest

# With verbose output
poetry run pytest -v

# Specific test file
poetry run pytest tests/test_my_node.py
```

---

## SDK Components

### WorkflowNodeManifest

Defines what a node is. Maps to the engine's **registry-level node type** (`WorkflowNodeManifest` in engine terminology). This is distinct from `WorkflowDefinitionNode`, which the engine uses for node instances within a workflow definition.

**Required fields:** `slug`, `version`, `name`, `description`, `input_schema`, `output_schema`. Note: `id` is auto-derived from `slug` + `version` and must NOT be provided manually.

**Versioning:** The `version` field is a semantic version string (e.g., `"1.0.0"`) validated against the X.Y.Z pattern. The engine uses this version directly and enforces immutability: re-registering with the same version and changed data is rejected. Bump the version for any schema or metadata changes.

```python
from canvastekk_workflow_sdk import WorkflowNodeManifest, WorkflowNodeRetryConfig, WorkflowNodeStyles
from canvastekk_workflow_sdk.workflow_node_manifest import WorkflowNodeColorPreset

manifest = WorkflowNodeManifest(
    slug="my-node",
    version="1.0.0",
    name="My Node",
    description="Does something useful",
    input_schema={
        "type": "object",
        "properties": {"input": {"type": "string"}},
    },
    output_schema={
        "type": "object",
        "properties": {"output": {"type": "string"}},
    },
    token_cost=0.5,
    default_retry=WorkflowNodeRetryConfig(max_attempts=3, initial_delay_ms=1000),
    category="ai",
    timeout_seconds=60,
    styles=WorkflowNodeStyles(icon="Brain", color="emerald"),
)
```

Optional fields with defaults:

| Field | Default | Description |
|-------|---------|-------------|
| `token_cost` | 0.0 | Cost per execution |
| `default_retry` | `WorkflowNodeRetryConfig(1 attempt)` | Retry policy |
| `category` | `"utility"` | Engine-accepted category: `control`, `utility`, `io`, `conversion`, `measurement`, `geometry`, `inspection`, `ai`, `custom`. |
| `timeout_seconds` | 30 | Max execution time |
| `role` | `WorkflowNodeRole.OPERATION` | Node role (`start`, `end`, `error_gate`, `operation`) |
| `styles` | `None` | Icon/color for UI |
| `deprecation` | `None` | Optional `WorkflowNodeDeprecationInfo` — advisory migration signal (RFC 9745/8594). Omitted from serialization when `None`. Distinct from the registry's `node_status`; a deprecated node stays `active` until retired. |
| `profile` | `None` | What kind of building block the node is (#371): `check`, `analysis`, `merge`, `advisory`, `transform` or `transfer`. Its must and must-not rules are validated when the manifest is built. Omitted from serialization when `None`. Rules: [Node profile](../docs/EXTERNAL-AUTHOR-GUIDE.md#node-profile-profile). |

### WorkflowNodeDeprecationInfo

Mark a node deprecated so workflow-definition authors get a migration signal.
`deprecation` is **additive metadata** — setting it does not change the node's
behavior and does not require a `major` version bump (a `patch`/`minor` bump is
sufficient, since engine version-immutability only rejects *changed data* on
the same version — adding the field on a new version is a normal registration).

```python
from canvastekk_workflow_sdk import WorkflowNodeDeprecationInfo, WorkflowNodeManifest
from datetime import date

manifest = WorkflowNodeManifest(
    slug="floor-flatness-assessment",
    version="1.4.2",
    # ...required fields...
    deprecation=WorkflowNodeDeprecationInfo(
        deprecated_at=date(2026, 8, 1),          # RFC 9745 — when deprecation took effect
        sunset_date=date(2027, 1, 1),            # RFC 8594 — planned removal date
        replacement_slug="floor-flatness-per-check-assessment",
        migration_url="https://docs.example.com/ff-migration",
        notice="Use floor-flatness-per-check-assessment for per-check-type outputs.",
    ),
)
```

| Field | Default | Description |
|-------|---------|-------------|
| `deprecated_at` | `None` | Date deprecation took effect (RFC 9745) |
| `sunset_date` | `None` | Planned removal date (RFC 8594); `None` = no firm date |
| `replacement_slug` | `None` | Slug of the replacement node |
| `migration_url` | `None` | URL to migration docs (RFC 9745 §3 / RFC 8594 §6) |
| `notice` | *(required)* | Human-readable notice shown to workflow-def authors |

### NodeExecutionContext

Provided to `execute()` method:

```python
def execute(self, inputs: dict, context: NodeExecutionContext) -> dict:
    # Identifiers
    context.run_id    # "workflow-run-abc123"
    context.node_id   # "node-instance-456"

    # File outputs
    context.output_dir                 # Path("/tmp/run-abc123/node-456")
    output_file = context.output_path("result.json")  # Path("/tmp/run-abc123/node-456/result.json")

    # Logging
    context.logger.info("Processing started")

    # Progress reporting (0.0 - 1.0)
    context.report_progress(0.5, "Halfway done")

    # Token usage (for LLM nodes)
    context.record_token_usage(prompt_tokens=100, completion_tokens=50, total_tokens=150)
    context.token_usage  # {"prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150}

    return {}
```

### Data Contracts

Standard data formats for passing structured data between nodes:

#### InstanceSet — Detected Objects

Field constraints enforced at construction time:
- `instance_id`, `class_id`: `ge=0` (non-negative)
- `point_indices`: all values must be non-negative
- `point_count`: `ge=0`
- `BoundingBox3D`: `min_point <= max_point` on each axis (x, y, z)

```python
from canvastekk_workflow_sdk.node_io_data_contracts import InstanceSet, Instance, BoundingBox3D, Point3D

# Producing instances
instance_set = InstanceSet(
    instances=[
        Instance(
            instance_id=1,
            class_id=4,
            class_name="vent",
            confidence=0.95,
            point_indices=[0, 1, 2, 3],
            centroid=Point3D(x=100.0, y=200.0, z=50.0),
            bounding_box=BoundingBox3D(
                min_point=Point3D(x=80.0, y=180.0, z=30.0),
                max_point=Point3D(x=120.0, y=220.0, z=70.0),
            ),
        ),
    ],
    class_names=["floor", "ceiling", "wall", "door", "vent"],
    point_count=10000,
    source_node="segment",
    source_file="scan.ply",
)

# Save to file
instance_set.save_json("/tmp/instances.json")

# Consuming instances in another node
instances = InstanceSet.load_json(inputs["instances_path"])
vents = instances.get_instances_by_class("vent")
for vent in vents:
    print(f"Vent {vent.instance_id}: {vent.num_points} points, confidence={vent.confidence}")
```

#### MeasurementSet — Measurements

```python
from canvastekk_workflow_sdk.node_io_data_contracts import MeasurementSet, Measurement, Point3D

measurements = MeasurementSet(
    measurements=[
        Measurement(
            name="ceiling_height",
            value=2800.0,
            unit="mm",
            method="plane_to_plane",
            confidence=0.98,
            points=[Point3D(x=0, y=0, z=0), Point3D(x=0, y=0, z=2800)],
        ),
        Measurement(
            name="vent_width",
            value=300.0,
            unit="mm",
            method="bounding_box",
        ),
    ],
    source_node="measure",
)

# Access measurements
height = measurements.get_value("ceiling_height")  # 2800.0
```

#### PlaneSet — Detected Planes

```python
from canvastekk_workflow_sdk.node_io_data_contracts import PlaneSet, Plane, Point3D

planes = PlaneSet(
    planes=[
        Plane(
            point=Point3D(x=0, y=0, z=0),
            normal=Point3D(x=0, y=0, z=1),
            label="floor",
        ),
        Plane(
            point=Point3D(x=0, y=0, z=2800),
            normal=Point3D(x=0, y=0, z=-1),
            label="ceiling",
        ),
    ],
    source_node="plane_detect",
)

floor = planes.get_plane_by_label("floor")
```

#### Serialization

All contracts extend `NodeIoDataContract` which provides:

```python
# Save to JSON
instance_set.save_json("output.json")

# Load from JSON
loaded = InstanceSet.load_json("output.json")

# Access metadata
print(loaded.contract_version)  # "1.0.0"
print(loaded.source_node)       # "segment"
print(loaded.source_file)       # "scan.ply"
```

### NodeExecutionRequest

Request payload for `POST /execute`:

| Field | Type | Description |
|-------|------|-------------|
| `run_id` | `str` | Workflow run identifier |
| `node_id` | `str` | Node instance ID |
| `inputs` | `dict` | Input values |
| `callback_url` | `str \| None` | For async execution (optional) |
| `output_upload_url` | `dict[str, str] \| None` | Pre-signed S3 URLs for file outputs (optional) |

### NodeExecutionResponse

Response from `POST /execute`:

| Field | Type | Description |
|-------|------|-------------|
| `execution_id` | `str` | Unique execution ID |
| `status` | `"pass" \| "fail"` | Execution result |
| `outputs` | `dict \| None` | Output values (if pass) |
| `token_usage` | `float` | Tokens consumed |
| `duration_ms` | `int` | Execution time |
| `error` | `str \| None` | Error message (if fail) |
| `error_type` | `str \| None` | Error class name (if fail) |
| `error_code` | `str \| None` | Structured error code (e.g. `TIMEOUT`) |

---

## Utilities

### CLI: register + probe (v0.28+)

```bash
# Offline registration probes (validate + engine-request mirror)
python -m canvastekk_workflow_sdk probe my_node.handler:manifest
# …or straight from a manifest file (same probes, no import needed)
ctk probe --manifest manifest.json --engine-url https://cwe.example.com
# manifest.json can be a canonical manifest or the full served/exported shape

# Publish to the engine registry from CI (service identity)
export CANVASTEKK_NODE_REGISTRATION_KEY=<ctk_ key>
ctk register my_node.handler:manifest \
  --engine-url https://cwe.example.com [--invoke-url URL] [--name-suffix -lambda]
```

`register` maps the manifest to the engine vocabulary (`name`=slug, `label`=display),
authenticates with your `ctk_` API key (`Authorization: Bearer`), POSTs to `{engine}/api/workflows/nodes/`, and
verifies via `by-name/{name}`. A redirect answer is refused, never followed, so the credential cannot
reach another scheme or host (#424). Exit codes: 0 ok · 2 usage · 3 auth · 4 4xx · 5 5xx or a refused
redirect · 6 network. See the External Author Guide for the full contract.

**Registry credentials are `ctk_` API keys** — your key starts with `ctk_` (47
chars: `ctk_` + 43). Treat it like a password: never commit it, never paste it in
issues. The SDK validates its shape locally and fails fast with a rotation hint
(`ctk` is also the TypeScript bin name, so both lanes type the same command).

`GET /manifest` also serves `code_digest` (sha256 of the handler module source,
computed at startup, never author-settable) next to `sdk_version`/`mode`.

### CLI Manifest Validation

Validate your node definition offline without starting the server:

```bash
# Basic validation
python -m canvastekk_workflow_sdk validate my_node.handler:manifest

# Structured JSON output (for CI)
python -m canvastekk_workflow_sdk validate my_node.handler:manifest --json
```

The validator checks:
- All file fields use `format: "file"` (rejects `format: "binary"`)
- File fields have `type: "string"` (not `"object"` or `"array"`)
- Warns on file fields missing `x-accept` or `x-maxSizeBytes` extensions
- Reports detected file input/output fields and their constraints
- `output_schema` `required` lists no envelope fields (`error` / `error_type` / `error_code` — response-envelope fields, never outputs; #257)

Exit codes: `0` = valid, `1` = validation errors.

### Echo Node Example

A minimal reference node with file I/O is available at [`examples/echo_node/`](../examples/echo_node/).

It demonstrates:
- File input/output with `format: "file"` and `x-*` extensions
- Auto-download of presigned URL file inputs (SDK handles this automatically)
- Runtime validation with `validate_file_input()` (auto-called after download)
- CLI manifest validation
- Unit and integration tests
- Docker build

---

## Registry & Registration

The SDK provides utilities for registering nodes with the CanvasTEKK Workflow Engine registry. These are typically used in CI/CD pipelines after deployment.

### SDK vs Engine Type Mapping

| SDK Type | Engine Type | Purpose |
|----------|-------------|---------|
| `WorkflowNodeManifest` | `WorkflowNodeManifest` | Registry-level node type (schemas, metadata, styles) |
| `workflow.WorkflowDefinitionNode` | `WorkflowDefinitionNode` | Node instance within a workflow (inputs, position, edges) |
| `workflow.WorkflowDefinitionSpec` | `WorkflowDefinitionSpec` | Complete workflow definition (nodes + edges as a DAG) |

Node authors only interact with `WorkflowNodeManifest`. The engine handles `WorkflowDefinitionNode` internally.

The SDK's `workflow` module provides a local equivalent: `WorkflowBuilder` creates `WorkflowDefinitionSpec` objects that serialize to engine-compatible JSON, and `WorkflowRunner` executes them locally.

### Naming Convention Table

| Artifact | Name | Parent Concept |
|----------|------|----------------|
| Node registration manifest | `WorkflowNodeManifest` | `WorkflowNodeRegistry` (engine) |
| Workflow DAG | `WorkflowDefinition` | — |
| Node in DAG | `WorkflowDefinitionNode` | `WorkflowDefinition` |
| Edge in DAG | `WorkflowEdgeDefinition` | `WorkflowDefinition` |
| Full spec | `WorkflowDefinitionSpec` | `WorkflowDefinition` |


### Versioning

The `WorkflowNodeManifest.version` field (semantic version string) is the node's authoritative version. The engine stores and enforces this version — re-registering with the same version and changed data is rejected (HTTP 409). Node authors must bump the version for any changes.

### `register_workflow_node()`

Register a node with the workflow engine registry via `POST /api/workflows/nodes/`:

```python
from canvastekk_workflow_sdk.workflow_node_registry import register_workflow_node

node = MyNode()
result = register_workflow_node(
    node,
    registry_url="https://engine.example.com/api/workflows/nodes/",
    invoke_url="https://my-node.example.com",
    service_token="svs_your-token-here",
    tags=["category:utility", "team:platform"],
)

print(result.action)         # "created"
print(result.revision_id)    # "rev-abc123"
print(result["name"])        # dict-like access for backward compat
```

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `node` | `WorkflowNodeBase` | Yes | The node instance to register |
| `registry_url` | `str` | Yes | Engine registry endpoint |
| `invoke_url` | `str \| None` | No | URL where the node is reachable |
| `invoke_type` | `InvokeType` | No | `"http"`, `"lambda"`, `"sagemaker"`, or `"in-process"` (default: `"http"`) |
| `api_key` | `str \| None` | No | Credential sent as `X-API-Key` by the optional `verify` probe |
| `service_token` | `str \| None` | Yes | Registry credential — a `ctk_` API key (`Authorization: Bearer`, validated locally) |
| `tags` | `list[str] \| None` | No | Searchable tags for the registry |
| `invoke_config` | `dict \| None` | No | Extra invocation parameters (e.g., Lambda region) |
| `timeout` | `int` | No | Request timeout in seconds (default: 30) |

### `WorkflowNodeRegistrationResult`

The return type of `register_workflow_node()`. Contains the node data and registration metadata:

```python
class WorkflowNodeRegistrationResult(BaseModel):
    node: dict[str, Any]             # Registered node definition
    action: str | None               # "created", "updated", or "unchanged"
    revision_id: str | None          # Engine revision ID
    previous_version: str | None     # Previous version (if updated)
    changes: list[str] | None        # Changed fields (if updated)
```

Supports dict-like access (`result["name"]`, `"name" in result`, `result.get("name")`) for backward compatibility.

### `build_workflow_node_registry_payload()`

Build a registry-compatible payload dict from a `WorkflowNodeManifest`. Used internally by both `register_workflow_node()` and `export_workflow_node_manifest()` to ensure consistent field mapping:

```python
from canvastekk_workflow_sdk.workflow_node_registry import build_workflow_node_registry_payload

payload = build_workflow_node_registry_payload(
    node.definition,
    invoke_type="lambda",
    invoke_url="arn:aws:lambda:ap-southeast-1:123456789:function:my-node",
    invoke_config={"region": "ap-southeast-1"},
    tags=["ml", "segmentation"],
)
```

**Field mapping** (SDK → Engine `RegisterNodeRequest` / `WorkflowNode`):

| SDK Field | Engine API Field | Notes |
|-----------|-----------------|-------|
| `definition.slug` | `name` | Renamed (engine identity) |
| `definition.name` (display) | `label` | Renamed |
| `definition.default_retry` | `retry` | Renamed |
| `definition.id` (computed) | — | Omitted from payload |
| — | `tags` | New optional field |
| — | `invoke_config` | New optional field |

### `export_workflow_node_manifest()`

Export a `WorkflowNodeManifest` as a registry-compatible JSON file:

```python
from canvastekk_workflow_sdk.workflow_node_manifest import export_workflow_node_manifest

path = export_workflow_node_manifest(
    node.definition,
    "node-manifest.json",
    invoke_url="https://my-node.example.com",
    tags=["ci-cd"],
)
```

### `InvokeType`

A `Literal` type for valid invocation types:

```python
from canvastekk_workflow_sdk.workflow_node_registry import InvokeType

# Valid values: "http", "lambda", "sagemaker", "in-process"
```

`register_workflow_node()` validates `invoke_type` at runtime and raises `ValueError` for invalid values.

### `WorkflowNodeRegistrationError`

Raised when registration fails. Contains `status_code` and `body` attributes for debugging:

```python
from canvastekk_workflow_sdk.workflow_node_registry import register_workflow_node, WorkflowNodeRegistrationError

try:
    result = register_workflow_node(node, registry_url=url, service_token="svs_xxx")
except WorkflowNodeRegistrationError as e:
    print(f"Status: {e.status_code}, Body: {e.body}")
```

---

## Workflow Builder & Local Runner

Build, validate, and test-run workflow DAGs locally — without the engine, Temporal, S3, or distributed orchestration.

### Intentional Differences from Engine

| Feature | Engine | SDK Runner |
|---------|--------|------------|
| Orchestration | Temporal (distributed) | In-process (BFS levels, asyncio) |
| Node execution | HTTP calls to deployed services | Direct `.execute()` or HTTP calls |
| File handling | S3 presigned URLs | Local file paths (passthrough) |
| Credentials | Encrypted credential store | Not needed locally |
| Durability | Workflow state persisted | Ephemeral, in-memory |
| Callbacks | Async HTTP callbacks | Synchronous execution |

### Quick Start

```python
from canvastekk_workflow_sdk import WorkflowBuilder, WorkflowRunner
from canvastekk_workflow_sdk.workflow.node_executor import InProcessNodeExecutor

# Build a workflow
spec = (
    WorkflowBuilder()
    .add_start("start", outputs=["point_cloud"])
    .add_node("segment", slug="segmentation-v1.0.0", inputs={"method": "dbscan"})
    .add_node("measure", slug="measurement-v1.0.0")
    .add_end("end")
    .connect("start", "segment", from_output="point_cloud", to_input="input_file")
    .connect("segment", "measure", from_output="instances", to_input="instance_set")
    .connect("measure", "end", from_output="measurements", to_input="result")
    .build()  # validates the DAG
)

# Test run locally with WorkflowNodeBase instances
executor = InProcessNodeExecutor()
executor.register("segmentation-v1.0.0", MySegmentNode())
executor.register("measurement-v1.0.0", MyMeasurementNode())

runner = WorkflowRunner(executor)
result = runner.run(spec, inputs={"point_cloud": "/data/scan.las"})

print(result.status)          # "completed" or "failed"
print(result.final_outputs)   # {"result": ...}
print(result.duration_ms)     # total execution time

# Export for engine — produces JSON POSTable to /api/workflows/definitions/
import json
payload = {"name": "my-pipeline", "spec": spec.model_dump(mode="json")}
```

### WorkflowBuilder

Fluent API for constructing workflow definitions. All methods return `self` for chaining (except `build()`).

#### `add_start(node_id="start", *, outputs=None, config_schema=None)`

Add a START node (workflow entry point). Exactly one allowed.

```python
builder.add_start("start", outputs=["point_cloud", "metadata"])
```

If `outputs` is provided (list of field names), sets `config_schema` with string properties for each field. These become the START node's output fields that downstream nodes can connect to.

#### `add_end(node_id="end")`

Add an END node (workflow terminal). Multiple allowed.

```python
builder.add_end("end")
```

#### `add_node(node_id, *, slug, name=None, inputs=None, version=None, config_schema=None, workflow_node_id=None)`

Add a user node with a registry slug reference. Slug `"__start__"` and `"__end__"` are reserved.

```python
builder.add_node("segment", slug="segmentation-v1.0.0", inputs={"method": "dbscan"}, version="1.0.0")
```

The created `WorkflowDefinitionNode` includes:
- `workflow_node_id` — optional str, a separate identifier for the node within the workflow
- `config_schema` — optional dict, a JSON Schema describing the node's configuration UI

#### `connect(from_node, to_node, *, from_output="", to_input="", edge_type=EdgeType.DEFAULT, condition=None)`

Add an edge connecting two nodes. Validates that both node IDs exist and rejects self-loops (`from_node == to_node`).

```python
builder.connect("start", "segment", from_output="point_cloud", to_input="input_file")
```

#### `build(*, validate=True)`

Construct the `WorkflowDefinitionSpec`. If `validate=True` (default), validates the graph and raises `WorkflowDefinitionValidationError` on failure.

### WorkflowRunNodeExecutor Strategy

The runner accepts a `WorkflowRunNodeExecutor` via constructor — choose how nodes execute:

#### `InProcessNodeExecutor` — Direct Execution

Runs `WorkflowNodeBase.execute()` directly via `asyncio.to_thread()` (non-blocking):

```python
from canvastekk_workflow_sdk.workflow.node_executor import InProcessNodeExecutor

executor = InProcessNodeExecutor()
executor.register("segmentation-v1.0.0", MySegmentNode())
executor.register("measurement-v1.0.0", MyMeasurementNode())

runner = WorkflowRunner(executor)
```

#### `HttpNodeExecutor` — HTTP Calls

Calls node `/execute` endpoints via `httpx`. Posts `NodeExecutionRequest`-compatible payloads:

```python
from canvastekk_workflow_sdk.workflow.node_executor import HttpNodeExecutor

executor = HttpNodeExecutor()
executor.register_url("segmentation-v1.0.0", "http://localhost:8001")
executor.register_url("measurement-v1.0.0", "http://localhost:8002")

runner = WorkflowRunner(executor)
```

### WorkflowRunner

```python
from canvastekk_workflow_sdk import WorkflowRunner

runner = WorkflowRunner(executor, error_policy=WorkflowRunErrorPolicy.FAIL_FAST)
result = runner.run(spec, inputs={"point_cloud": "/data/scan.las"})
```

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `executor` | `WorkflowRunNodeExecutor` | required | Execution strategy (InProcess or HTTP) |
| `error_policy` | `WorkflowRunErrorPolicy` | `FAIL_FAST` | `FAIL_FAST` stops on first error; `CONTINUE` skips downstream of failed nodes |

### WorkflowRunResult

| Field | Type | Description |
|-------|------|-------------|
| `status` | `"completed" \| "failed"` | Overall workflow status |
| `final_outputs` | `dict` | Outputs collected from END nodes |
| `node_results` | `list[WorkflowRunNodeResult]` | Per-node execution results |
| `duration_ms` | `int` | Total execution time |

### WorkflowRunNodeResult

| Field | Type | Description |
|-------|------|-------------|
| `node_id` | `str` | Node instance ID |
| `slug` | `str` | Node type slug |
| `status` | `"completed" \| "failed" \| "skipped"` | Node execution status |
| `outputs` | `dict \| None` | Output values (if completed) |
| `duration_ms` | `int` | Execution time |
| `error` | `str \| None` | Error message (if failed) |
| `skipped_reason` | `str \| None` | Why skipped (e.g. `"upstream_failed"`) |

### Graph Validation

The builder validates automatically on `build()`. Checks:

- Exactly 1 `__start__` node, at least 1 `__end__` node
- START has no incoming edges, END has no outgoing edges
- No cycles (Kahn's algorithm)
- No orphan nodes (unreachable from START)
- No dead-end nodes (no path to any END)
- All edge references point to existing node IDs
- No duplicate node IDs

### Edge Types

Matching engine routing semantics:

| Type | When it fires |
|------|--------------|
| `DEFAULT` | Always fires on successful execution |
| `SUCCESS` | Fires only on success result |
| `FAILURE` | Fires only on failure result |
| `CONDITIONAL` | Fires based on CEL expression evaluation |

### Engine Compatibility

`WorkflowDefinitionSpec.model_dump(mode="json")` produces JSON compatible with the engine's `SaveWorkflowRequest.spec`:

```python
spec_json = spec.model_dump(mode="json")
payload = {"name": "my-pipeline", "spec": spec_json}
# POST payload to https://engine.example.com/api/workflows/definitions/
```

---

## Structured Logging

The SDK provides production-ready structured logging out of the box. It is configured automatically at app startup — no setup required.

### How It Works

`create_workflow_node_app()` calls `configure_logging()` during startup. This reads two environment variables:

| Variable | Default | Values | Description |
|----------|---------|--------|-------------|
| `CANVASTEKK_LOG_FORMAT` | `console` | `console`, `text`, `json` | `console` is human-readable; `text` is its legacy alias. `json` opts into one JSON object per line (CloudWatch/Datadog/ELK). |
| `CANVASTEKK_LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL` | SDK-wide log level. |

### JSON Format (opt-in)

```json
{"timestamp":"2026-05-16T12:34:56.789000+00:00","level":"INFO","logger":"node.ff-1","message":"Processing started","run_id":"run-abc123","node_id":"ff-1"}
```

Every log line includes:
- `timestamp` — ISO 8601 UTC
- `level` — `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL`
- `logger` — logger name (e.g. `node.ff-1`, `canvastekk_workflow_sdk.workflow_node_app`)
- `message` — the log message
- `run_id` / `node_id` — correlation IDs (when set by middleware)
- Any extra fields passed via `extra={}`

### Console Format (default)

```
2026-05-16 12:34:56 [   INFO] node.ff-1: Processing started
[run-abc1] 2026-05-16 12:34:57 [   INFO] node.ff-1: Downloaded 1.2 MB
```

Leave `CANVASTEKK_LOG_FORMAT` unset for the default `console` output. `text` is
a legacy alias for `console`; set `json` to opt into JSON output.

### Using the Logger in `execute()`

The `NodeExecutionContext` provides a pre-configured logger:

```python
def execute(self, inputs: dict, context: NodeExecutionContext) -> dict:
    context.logger.info("Processing started")

    # With extra structured fields
    context.logger.info("File downloaded", extra={
        "file_size_bytes": len(data),
        "file_name": "scan.ply",
    })

    # → JSON: {"message":"File downloaded","file_size_bytes":1200000,"file_name":"scan.ply",...}

    return {"result": "done"}
```

### Getting a Logger Outside `execute()`

Use `get_node_logger()` for background tasks or setup code:

```python
from canvastekk_workflow_sdk import get_node_logger

logger = get_node_logger("my-node")

logger.info("Background task started")
logger.error("Upload failed", extra={"url": presigned_url})
```

### Manual Configuration (tests, scripts)

Call `configure_logging()` explicitly when running outside the HTTP server:

```python
from canvastekk_workflow_sdk import configure_logging
import logging

# Use defaults (reads env vars)
configure_logging()

# Or override explicitly
configure_logging(level=logging.DEBUG, fmt="console")
```

### Deployment Examples

**Docker (opt into JSON):**
```dockerfile
ENV CANVASTEKK_LOG_FORMAT=json
ENV CANVASTEKK_LOG_LEVEL=INFO
```

**Docker (keep the default console format):**
```dockerfile
ENV CANVASTEKK_LOG_LEVEL=DEBUG
```

**Kubernetes (opt into JSON):**
```yaml
env:
  - name: CANVASTEKK_LOG_FORMAT
    value: json
  - name: CANVASTEKK_LOG_LEVEL
    value: info
```

**CloudWatch Logs Insights query example:**
```
filter @message like /"level":"ERROR"/
| parse @message '{"message":"*","level":"*","run_id":"*"}' as msg, lvl, rid
| stats count() by msg
```

---

## Advanced: Middleware, Health Checks, and Hooks

### Custom Middleware

Middleware provides hooks around `execute()` for cross-cutting concerns:

```python
from typing import Any
from canvastekk_workflow_sdk import WorkflowNodeBase, NodeExecutionContext, WorkflowNodeManifest
from canvastekk_workflow_sdk.middleware import NodeMiddleware


class AuditMiddleware:
    def on_before_execute(
        self, inputs: dict[str, Any], context: NodeExecutionContext
    ) -> dict[str, Any]:
        context.logger.info(f"Audit: execution started for {context.node_id}")
        return inputs

    def on_after_execute(
        self,
        inputs: dict[str, Any],
        outputs: dict[str, Any],
        context: NodeExecutionContext,
        duration_ms: int,
    ) -> None:
        context.logger.info(f"Audit: execution completed in {duration_ms}ms")

    def on_error(
        self,
        inputs: dict[str, Any],
        error: Exception,
        context: NodeExecutionContext,
        duration_ms: int,
    ) -> None:
        context.logger.error(f"Audit: execution failed: {error}")


# Register middleware (supports chaining)
node = MyNode()
node.add_middleware(AuditMiddleware())
app = node.create_app()
```

Built-in middleware:

| Middleware | Description |
|-----------|-------------|
| `LoggingMiddleware` | Logs execution lifecycle with correlation IDs (added by default) |
| `TimingMiddleware` | Records execution timing as structured data |

### Custom Health Checks

Override `health_check()` to report on external dependencies:

```python
class ModelInferenceNode(WorkflowNodeBase):
    manifest = WorkflowNodeManifest(...)

    def __init__(self):
        super().__init__()
        self.model = None

    def health_check(self) -> dict[str, bool]:
        return {
            "model_loaded": self.model is not None,
            "gpu_available": self._check_gpu(),
        }

    def _check_gpu(self) -> bool:
        try:
            import torch
            return torch.cuda.is_available()
        except ImportError:
            return False

    def execute(self, inputs: dict, context: NodeExecutionContext) -> dict:
        if self.model is None:
            self.model = self._load_model()
        # ...
```

Health status logic:
- All checks `True` → `"healthy"`
- Some checks `True` → `"degraded"`
- All checks `False` → `"unhealthy"`
- No checks defined → `"healthy"`

### Deployed App Version in Health

`GET /health` reports the node's own `version` (from the manifest). When the deployer sets `CANVASTEKK_APP_VERSION`, the same response also carries that value as `app_version`, so a running node can be checked for the exact application version it was deployed from:

```bash
CANVASTEKK_APP_VERSION=1.19.0 uvicorn handler:app --port 8001
curl http://localhost:8001/health
# {"status":"healthy","node_id":"uppercase-v1.0.0","version":"1.0.0","app_version":"1.19.0","checks":{}}
```

The variable is read on each request and trimmed; it is never validated, so a `v`-prefixed tag or a date-stamped build number works as well as bare semver. A blank value counts as not supplied: without it the response has exactly `status`, `node_id`, `version` and `checks`, as before. `/live`, `/ready` and `/manifest` do not carry it.

### Webhook Hooks

Override `hook()` to handle async callbacks:

```python
class AsyncTaskNode(WorkflowNodeBase):
    manifest = WorkflowNodeManifest(...)

    def execute(self, inputs: dict, context: NodeExecutionContext) -> dict:
        # Start a long-running task, return immediately
        task_id = self._start_task(inputs)
        return {"task_id": task_id, "status": "processing"}

    def hook(self, payload: dict) -> dict | None:
        # Handle callback when task completes
        task_id = payload.get("task_id")
        result = payload.get("result")

        if task_id and result:
            return {"task_id": task_id, "status": "completed", "result": result}

        return None
```

By default, `hook()` returns `None` which produces a `501 Not Implemented` response.

### Custom Metrics Collector

```python
from canvastekk_workflow_sdk import WorkflowNodeBase
from canvastekk_workflow_sdk.observability import NodeExecutionMetricsCollector, NodeExecutionMetric


class RemoteMetricsCollector(NodeExecutionMetricsCollector):
    def record(self, metric: NodeExecutionMetric) -> None:
        super().record(metric)
        # Forward to external system (e.g. Prometheus, Datadog)
        self._push_to_monitoring(metric)

    def _push_to_monitoring(self, metric: NodeExecutionMetric) -> None:
        # Send metric.to_dict() to your monitoring backend
        pass


node = MyNode()
node.set_metrics_collector(RemoteMetricsCollector())
app = node.create_app()
```

---

## Endpoints

Every node exposes these endpoints automatically:

| Endpoint | Method | Purpose |
|----------|--------|---------|
| `/execute` | POST | Run the node (JSON body) |
| `/health` | GET | Health check |
| `/manifest` | GET | Node self-description (WorkflowNodeManifest) + `sdk_version` + `mode` |
| `/hook` | POST | Webhook/callback handler (override `hook()`) |
| `/metrics` | GET | Execution metrics summary |
| `/live` | GET | Liveness probe — returns 200 if the process is alive (Kubernetes) |
| `/ready` | GET | Readiness probe — returns 200 if ready to accept traffic (Kubernetes) |

All SDK responses include the `X-SDK-Version` header (e.g. `X-SDK-Version: 0.9.0`).

---

## Philosophy

The SDK is a convenience layer, not a hard dependency. Nodes can "eject" by copying SDK code if true independence is needed.

**When to eject:**
- Node needs behavior the SDK doesn't support
- Node is in a different language
- Team wants zero shared dependencies
- SDK abstraction is fighting you more than helping

---

## Releasing

Releases are cut by merging a pull request, and the notes are generated by [git-cliff](https://git-cliff.org/) from conventional commits. The root README's ["Cutting a release"](../README.md#cutting-a-release) has the short version. This section has the details.

### How it works

1. Every PR merges to `dev`. Merging never releases by itself.
2. A release is cut by merging a PR that carries the `release` label. Its `patch`, `minor` or `major` label sets the size of the bump (`patch` if there is none). A feature PR can carry both labels itself, or a separate release PR can hold one empty commit.
3. On that merge, the Release workflow (`release.yml` calling `reusable-release.yml`) runs these steps in order:
   1. Mints the `vX.Y.Z` tag from the previous tag and the bump size.
   2. Generates the notes for everything since the previous tag.
   3. Creates the GitHub Release with those notes.
   4. Records the same section at the top of `CHANGELOG.md` on `dev`.
   5. Builds the wheel and TypeScript tarball with tag-derived versions, runs the HTTP compatibility gate on those exact assets, then attaches the assets and report to the release and publishes the packages.
4. Version files are never committed. The stamping happens only in the build, across `pyproject.toml`, `__init__.py`, `_version.py`, `package.json` and `version.ts`.

Release intent fails closed. It comes from one lookup of the merged PR's labels: if the lookup fails, or the push has no PR, nothing is released. A missed release is a retry; an accidental one is an incident.

Each node author explicitly updates their own SDK pin and chooses when and
where to publish nodes. Releasing the SDK does not redeploy consumers.

The `CHANGELOG.md` step is best effort. If it fails, the Release and the publish still happen, the run shows a warning, and the next release's run refuses to write until the file is updated by hand.

### Version bump rules

| Label on the merged PR | Bump | Example |
|------------------------|------|---------|
| `major` | Major | 1.9.0 → 2.0.0 |
| `minor` | Minor | 1.9.0 → 1.10.0 |
| `patch`, or no bump label | Patch | 1.9.0 → 1.9.1 |

The `release` label decides whether a release happens, and the bump label decides which version it gets. Commit prefixes decide neither.

### Conventional commit examples

Commit prefixes decide how a change appears in the release notes:

```bash
git commit -m "feat: add retry middleware support"       # Features
git commit -m "fix: handle missing input schema"          # Bug Fixes
git commit -m "docs: explain the retry policy"            # Documentation
git commit -m "feat!: change execute() signature"         # Features, marked BREAKING
```

---

## Roadmap

- [x] Signed URL handling for file inputs/outputs (v0.6.0 — presigned URL pipeline)
- [ ] Idempotency checks (S3 output exists?)
- [ ] Async callback support
- [x] Input validation against JSON Schema (Draft7Validator)
- [x] CLI manifest validation (v0.6.0 — `python -m canvastekk_workflow_sdk validate`)
- [x] File field constraint validation (v0.6.0 — `validate_file_input()` with `x-accept`, `x-maxSizeBytes`)
- [x] Auto-download of presigned URL file inputs (v0.7.0 — SDK auto-downloads file inputs before execute())
- [x] Node definition versioning with auto-derived `id` field (v0.8.0 — `id` computed from `name` + `version`)
- [x] Registry field mapping for new engine API (v0.9.0 — `title`→`label`, `default_retry`→`retry`, `WorkflowNodeRegistrationResult`, `InvokeType` validation, `tags`, `invoke_config`)
- [x] SDK naming convention alignment with engine WorkflowNode/WorkflowDefinitionNode model (v0.10.0 — docstrings, versioning semantics, type mapping documentation)
- [x] Template variable substitution documentation for node authors (DA-1038 — `{{variable}}` syntax, schema constraints, security notes)
- [x] Workflow Builder & Local Runner (DA-1087 — `WorkflowBuilder`, `WorkflowRunner`, `InProcessNodeExecutor`, `HttpNodeExecutor`, graph validation, engine-compatible JSON export)
