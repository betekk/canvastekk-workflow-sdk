# CanvasTEKK Workflow SDK — TypeScript

> Part of [canvastekk-workflow-sdk](../) monorepo

Node SDK for CanvasTEKK Workflow Engine. Handles HTTP endpoint boilerplate so node authors can focus on business logic.

For the [HS `assessment.v1` output contract](../schemas/workflow-output/assessment/README.md),
import `@betekk/canvastekk-workflow-sdk/photo-assessment`. Use
`loadPhotoAssessmentEnvelopeSchema` for new writer manifests,
`readPhotoAssessmentEnvelope` to read results, and
`loadPhotoAssessmentEnvelopeExamples` for canonical examples.

## Installation

### From GitHub Packages (recommended)

```bash
npm install canvastekk-workflow-sdk --registry https://npm.pkg.github.com/@betekk
```

### For Development

All commands run from this `typescript/` directory.

```bash
cd typescript/
npm install
```

### Linting, Testing & Building

```bash
# Lint
npm run lint

# Typecheck
npm run typecheck

# Test
npm test

# Test (watch mode)
npm run test:watch

# Test with coverage report
npx vitest run --coverage

# Build
npm run build
```

### Runtime Dependencies

| Package | Version | Purpose |
|---------|---------|---------|
| Node.js | >=24 | Runtime (native fetch, ESM-first) |
| Express | ^4.21 | HTTP framework |
| Zod | ^3.25 | Data validation |
| Ajv | ^8 | JSON Schema Draft 7 validation |
| jsonwebtoken | ^9 (optional) | Keycloak authentication; the deprecated JWT login loads it too |

### Dev Dependencies

| Package | Version | Purpose |
|---------|---------|---------|
| TypeScript | ^5.8 | Compiler (strict mode) |
| tsup | ^8 | Bundler (ESM + CJS dual output) |
| Vitest | ^3 | Test runner |
| @vitest/coverage-v8 | ^3.2.4 | Coverage reporting |
| Supertest | ^7 | HTTP integration testing |
| ESLint | ^9 | Linter |

---

## Creating Your First Node

### Step 1: Install the SDK

```bash
npm install canvastekk-workflow-sdk --registry https://npm.pkg.github.com/@betekk
```

### Step 2: Define Your Node

Create a file (e.g. `handler.ts`) and extend `WorkflowNodeBase`:

```typescript
import {
  WorkflowNodeBase,
  WorkflowNodeManifest,
  NodeExecutionContext,
} from "canvastekk-workflow-sdk";

class UppercaseNode extends WorkflowNodeBase {
  static override definition: WorkflowNodeManifest = {
    slug: "uppercase",
    version: "1.0.0",
    name: "Uppercase",
    description: "Converts text to uppercase",
    input_schema: {
      type: "object",
      properties: { text: { type: "string" } },
      required: ["text"],
    },
    output_schema: {
      type: "object",
      properties: { result: { type: "string" } },
    },
  };

  override async execute(
    inputs: Record<string, unknown>,
    context: NodeExecutionContext,
  ): Promise<Record<string, unknown>> {
    context.reportProgress(0.5, "Processing text");
    return { result: (inputs["text"] as string).toUpperCase() };
  }
}

const app = new UppercaseNode().createApp();
export default app;
```

The four requirements:

1. **Extend `WorkflowNodeBase`** — inherit from `canvastekk-workflow-sdk`'s `WorkflowNodeBase`
2. **Define `definition`** — a `WorkflowNodeManifest` with all required fields (`slug`, `version`, `name`, `description`, `input_schema`, `output_schema`). Note: `id` is auto-derived from `slug` + `version` and must NOT be provided manually. The schema parse rejects `output_schema` entries that list `error` / `error_type` / `error_code` in `required` — those are response-envelope fields, never outputs (#257).
3. **Implement `execute(inputs, context)`** — return an object matching your `output_schema`
4. **Call `.createApp()`** — get a ready-to-run Express application

### Step 3: Run It

```bash
# Development (with tsx)
npx tsx handler.ts

# Production (compiled)
node dist/handler.js

# With custom port
PORT=8001 node dist/handler.js
```

### Step 4: Test the Endpoints

```bash
# Health check
curl http://localhost:8001/health
# {"status":"healthy","node_id":"uppercase-v1.0.0","version":"1.0.0","checks":{}}

# Node manifest
curl http://localhost:8001/manifest
# {"id":"uppercase-v1.0.0","name":"uppercase","version":"1.0.0","sdk_version":"0.13.0",...}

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

## Express Endpoint Deep Dive

### How It Works

When you call `node.createApp()`, the SDK creates an Express application with these endpoints:

| Endpoint | Method | Handler | Purpose |
|----------|--------|---------|---------|
| `/execute` | POST | `node.run(request)` | Execute the node's business logic |
| `/health` | GET | `node.healthCheck()` | Health status |
| `/manifest` | GET | Node definition | Node self-description |
| `/hook` | POST | `node.hook(payload)` | Webhook/callback handler; 501, and left out of the served contract, unless you override `hook()` |
| `/metrics` | GET | Metrics summary | Execution metrics |
| `/live` | GET | Liveness probe | Returns 200 if process is alive (Kubernetes) |
| `/ready` | GET | Readiness probe | Returns 200 if ready to accept traffic |

### Request/Response Lifecycle

When `POST /execute` receives a request:

```
NodeExecutionRequest
        |
        v
  Input Validation  --(fail)-->  NodeExecutionResponse(status="fail", error_code="VALIDATION_ERROR")
        |
     (pass)
        v
  NodeExecutionContext created
        |
        v
  Middleware: onBeforeExecute(inputs, context)
        |
        v
  node.execute(inputs, context)  --(exception)-->  Middleware: onError(...)
        |                                            |
     (returns)                                    NodeExecutionResponse(status="fail")
        v
  Middleware: onAfterExecute(inputs, outputs, context, durationMs)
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
  }
}
```

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `run_id` | `string` | Yes | Workflow run identifier |
| `node_id` | `string` | Yes | Node instance ID in the workflow |
| `inputs` | `object` | No | Input values (validated against `input_schema`) |
| `callback_url` | `string` | No | URL to POST result to (for async execution) |
| `output_upload_url` | `Record<string, string>` | No | Mapping of output field name to pre-signed S3 PUT URL |
| `limits` | `object \| undefined` | No | The engine may supply `node_output_max_bytes`; an absent or null limit leaves execution unchanged |

**Output-size limits after SDK 1.13.0 (unreleased):** TypeScript 1.13.0 reads
the limit but leaves enforcement to the engine. This change adds the same early
check as the Python SDK, after output validation and before file upload. A result
that exceeds the supplied limit returns HTTP 200 with `error_type: "NodeOutputTooLarge"`,
`error_code: "OUTPUT_TOO_LARGE"` and `status: "fail"` (protocol 2: `"FAILED"`).
The message names the largest fields; move large payloads to file outputs.
Dry-runs skip output work. The engine still checks the final result.

### NodeExecutionResponse

The response from `POST /execute`:

```json
{
  "execution_id": "a1b2c3d4-e5f6-7890-abcd-ef1234567890",
  "status": "pass",
  "outputs": { "result": "HELLO" },
  "token_usage": 0,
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
  "token_usage": 0,
  "duration_ms": 5,
  "error": "Intentional failure for testing",
  "error_type": "Error",
  "error_code": null
}
```

### Error Types and HTTP Status Codes

The SDK provides structured exceptions. When thrown inside `execute()`, they produce specific error codes in the response:

| Exception | Error Code | HTTP Status | When to Use |
|-----------|-----------|-------------|-------------|
| `NodeExecutionError` | `EXECUTION_ERROR` | 500 | Generic execution failure |
| `NodeValidationError` | `VALIDATION_ERROR` | 422 | Input validation failure |
| `NodeOutputValidationError` | `OUTPUT_VALIDATION_ERROR` | 422 | Output validation failure |
| `NodeTimeoutError` | `TIMEOUT` | 408 | Execution exceeded time limit |
| `NodeIOError` | `IO_ERROR` | 500 | File read/write failure |
| `NodeConfigurationError` | `CONFIGURATION_ERROR` | 500 | Invalid node configuration |
| `WorkflowRunError` | `WORKFLOW_EXECUTION_ERROR` | 500 | Local workflow execution failure |
| `WorkflowDefinitionValidationError` | `WORKFLOW_VALIDATION_ERROR` | 422 | Workflow spec validation failure |

Note: When thrown inside `execute()`, the SDK catches them and returns `status: "fail"` with HTTP 200. The structured error codes appear in the `error_code` field.

Usage example:

```typescript
import {
  WorkflowNodeBase,
  WorkflowNodeManifest,
  NodeExecutionContext,
  NodeIOError,
} from "canvastekk-workflow-sdk";
import { existsSync } from "node:fs";

class FileProcessorNode extends WorkflowNodeBase {
  static override definition: WorkflowNodeManifest = {
    slug: "file-proc",
    version: "1.0.0",
    name: "File Processor",
    description: "Processes a file",
    input_schema: {
      type: "object",
      properties: { path: { type: "string" } },
    },
    output_schema: {
      type: "object",
      properties: { line_count: { type: "integer" } },
    },
  };

  override async execute(
    inputs: Record<string, unknown>,
    context: NodeExecutionContext,
  ): Promise<Record<string, unknown>> {
    const filePath = inputs["path"] as string;
    if (!existsSync(filePath)) {
      throw new NodeIOError(`File not found: ${filePath}`);
    }
    const content = await import("node:fs/promises").then((fs) =>
      fs.readFile(filePath, "utf-8"),
    );
    return { line_count: content.split("\n").length };
  }
}
```

---

## File Handling Guide

### Declaring File Inputs

Mark input fields as files using `"format": "file"` in `input_schema`. Use `x-accept` and `x-maxSizeBytes` extensions to specify accepted file types and size limits:

```typescript
const definition: WorkflowNodeManifest = {
  slug: "segment",
  version: "1.0.0",
  name: "Segment",
  description: "Segments a point cloud",
  input_schema: {
    type: "object",
    properties: {
      point_cloud: {
        type: "string",
        format: "file",
        description: "Point cloud file",
        "x-accept": [".ply", ".pcd"],
        "x-maxSizeBytes": 52428800,
      },
      confidence: { type: "number", default: 0.5 },
    },
  },
  output_schema: {
    type: "object",
    properties: {
      instances: { type: "string" },
    },
  },
};
```

### How File Inputs Work

When the workflow engine executes your node, file input values are presigned GET URLs (strings). The SDK **automatically downloads** them to `context.downloadsDir` before calling `execute()`:

- URL inputs (`https://` or `http://`) are downloaded to a local file
- Local path inputs are passed through unchanged
- Downloaded files are auto-validated against `x-accept` and `x-maxSizeBytes`

```typescript
override async execute(
  inputs: Record<string, unknown>,
  context: NodeExecutionContext,
): Promise<Record<string, unknown>> {
  // inputs["point_cloud"] is now a LOCAL FILE PATH (auto-downloaded by SDK)
  const cloudPath = inputs["point_cloud"] as string;
  const data = await import("node:fs/promises").then((fs) =>
    fs.readFile(cloudPath),
  );

  const confidence = (inputs["confidence"] as number) ?? 0.5;

  return { instances: "42 objects found" };
}
```

### Writing Output Files

Use `context.outputPath(filename)` for output files:

```typescript
override async execute(
  inputs: Record<string, unknown>,
  context: NodeExecutionContext,
): Promise<Record<string, unknown>> {
  const outputFile = context.outputPath("result.json");
  const { writeFileSync } = await import("node:fs");
  writeFileSync(outputFile, JSON.stringify({ status: "done" }));

  return { result_path: outputFile };
}
```

`context.outputDir` is created automatically.

**v0.22+ security & behavior changes**

- **SSRF policy**: file-input URLs must be `https://` (production); loopback/private/link-local/metadata/CGNAT IPs are blocked, re-validated per redirect hop (max 5). Escape hatches: `CANVASTEKK_URL_ALLOWLIST` (trusted host suffixes), `CANVASTEKK_DEV_MODE` (dev only — also lifts auth).
- **Streamed downloads with mid-stream size caps**: responses stream to disk (no whole-body RAM buffering); `x-maxSizeBytes` aborts as soon as exceeded; undeclared fields fall back to `CANVASTEKK_MAX_DOWNLOAD_BYTES` (default 10 GiB).
- **Download deadlines**: derived from `timeout_seconds`; timed-out requests cancel in-flight downloads via `context.cancelSignal`.
- **Streamed uploads**: output files upload via `createReadStream` (multi-GB safe, 600 s timeout); upload failures **fail the execution** with `error_code: "UPLOAD_FAILED"`.
- **Request validation**: `run_id`/`node_id` must be slug-safe (no `..`); `context.outputPath()` rejects path traversal.
- **Auth posture**: startup warns loudly when no auth middleware is configured or dev-mode is active.
- **Local `WorkflowRunner` (BREAKING)**: each node now gets `runOutputDir/<node_id>/` (previously shared the run root). Absolute-path hand-off via edge outputs is unchanged. Seeded start inputs merge with static start inputs; mis-wired edges fail one node instead of crashing the run. Resolver rejects `__proto__`/`constructor`/`prototype` keys.

### Output Upload

The engine provides upload targets via the `output_upload_url` field in the request, and the SDK accepts both descriptor kinds by feature-detecting `kind`: `multipart-upload-session` (the engine default) and `multipart-upload-capability` (the stateless `cwup_v1.` contract from engine #971). The SDK uploads file outputs automatically after successful execution (initiate → parallel part PUTs → complete, with per-part retry and S3 `ListParts`-backed resume). If execution fails (`status: "fail"`), the upload is skipped. A legacy presigned-PUT string reaching the SDK throws `NodeIOError` ("engine sent deprecated presigned target — upgrade the engine") — the fix is upgrading the engine (DA-3338/DA-2887), not node changes.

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

A file whose extension the descriptor does not list uploads to the key minted before the run, as does every output whose descriptor has no `scalar_suffixes`: a single-format output, or an engine that predates the contract. `uploadViaCdsMultipartSession` resolves to the `s3_uri` of the completion response, which for a declared suffix is the key the engine stored the file under.

**Rollout rule:** old SDKs reject capability descriptors at request parsing. Upgrade every node in an environment to this dual-contract SDK **before** the engine's `upload_capability_enabled` flag is turned on there. Legacy remains supported after the flip, so flip-back needs no node change.

### Complete Example

```typescript
import {
  WorkflowNodeBase,
  WorkflowNodeManifest,
  NodeExecutionContext,
} from "canvastekk-workflow-sdk";
import { readFileSync, writeFileSync } from "node:fs";

class PointCloudSegmenter extends WorkflowNodeBase {
  static override definition: WorkflowNodeManifest = {
    slug: "segment",
    version: "1.0.0",
    name: "Segment",
    description: "Segments a point cloud",
    input_schema: {
      type: "object",
      properties: {
        point_cloud: {
          type: "string",
          format: "file",
          description: "Point cloud file",
          "x-accept": [".ply", ".pcd"],
          "x-maxSizeBytes": 52428800,
        },
        confidence: { type: "number", default: 0.5 },
      },
    },
    output_schema: {
      type: "object",
      properties: {
        instances: { type: "string", format: "file" },
        count: { type: "integer" },
      },
    },
  };

  override async execute(
    inputs: Record<string, unknown>,
    context: NodeExecutionContext,
  ): Promise<Record<string, unknown>> {
    const cloudPath = inputs["point_cloud"] as string;
    const cloudData = readFileSync(cloudPath);
    const confidence = (inputs["confidence"] as number) ?? 0.5;

    const resultData = Buffer.from("Processed point cloud data...");
    const outputFile = context.outputPath("instances.ply");
    writeFileSync(outputFile, resultData);

    return { instances: outputFile, count: 42 };
  }
}

const app = new PointCloudSegmenter().createApp();
export default app;
```

---

### Result files (#278)

Write a run's result as one standard JSON file with `writeResultFile(context, ...)` and declare the output with `resultFileOutputSchema()`. The writer validates the header and `summary` before saving. Full guide: [`docs/RESULT-FILE.md`](../docs/RESULT-FILE.md).

### Point Cloud Checker result body (#353)

The SDK publishes the `point_cloud_check.check` 2.0.0, 2.1.0 and 3.0.0 body schemas, the header `summary` definition and the shared histogram edges. The validators default to 2.0.0; pass the file's `result_schema_version` as the second argument for any other (`"2.1.0"` adds LAZ and COPC result layers, `"3.0.0"` is the minimal body below).

```ts
import {
  DEVIATION_HISTOGRAM_BINS_MM,          // the 501 shared signed edges (mm)
  deviationHistogramBinIndex,           // signed mm -> bin 0..501 (null when not measured)
  validatePointCloudCheckBody,          // throws PointCloudCheckError, naming the path
  validatePointCloudCheckSummary,
} from "@betekk/canvastekk-workflow-sdk";
```

A 2.x deviation-report has no verdict and no tolerance, records `parameters.scan_file_ids` as a list and holds one `measurements[]` row per element or surface on the shared bins; the Absolute Deviation old-input path validates in the same shape. Never per-point data. Examples and vectors: [`schemas/result-body/point_cloud_check.check/`](../schemas/result-body/README.md).

Body 3.0.0 (#419) is a new major, not additive with 2.x, and the shape every new check should publish: `check` and one `files[]` entry are required, a `measurements[]` row carries `points` and `max_abs_mm` on the row, every object accepts extra keys, and no statistic is defined. `actual` equals `max_abs_mm` when present; the validator refuses a differing value at `measurements/<i>/actual`. A producer opts in per call:

```ts
import {
  POINT_CLOUD_CHECK_SCHEMA_VERSION_3_0_0,
  validatePointCloudCheckBody,
  validatePointCloudCheckSummary,
} from "@betekk/canvastekk-workflow-sdk";

validatePointCloudCheckBody(body, POINT_CLOUD_CHECK_SCHEMA_VERSION_3_0_0);
validatePointCloudCheckSummary(summary, "3.0.0");
```

### Contour result body (#400)

The SDK publishes the `point_cloud.contours` 1.0.0 body schema and the header `summary` definition, with validators that state the schema plus the rules a schema cannot:

```ts
import {
  validatePointCloudContoursBody,          // throws PointCloudContoursError, naming the path
  validatePointCloudContoursSummary,
} from "@betekk/canvastekk-workflow-sdk";
```

One run stores its contour lines as one CDS GeoJSON and the body names it by `file_id` — never geometry in the body. The body records the scan (an E57 source is recorded as E57), the parameters with optional noise removal (off by default), the spatial frames and the `wgs84` / `local` / `needs_review` placement, the grid statistics and the line counts. No verdict: a contour run does not pass or fail. Examples and vectors: [`schemas/result-body/point_cloud.contours/`](../schemas/result-body/README.md).

### Surface bundle metadata (#353)

The triangles a deviation run measures against travel between nodes as a surface bundle: one metadata document the SDK validates, plus node-owned array files it describes:

```ts
import { validateSurfaceBundleMetadata } from "@betekk/canvastekk-workflow-sdk";

validateSurfaceBundleMetadata(metadata); // throws SurfaceBundleError, naming the path
```

Schema, examples and vectors: [`schemas/surface-bundle/`](../schemas/surface-bundle/README.md).

### Split a surface into triangles (#353)

A user surface is split using only its own points, in the given order; the Python SDK gives the same triangles, so the frontend preview and the backend calculation agree:

```ts
import { splitIntoTriangles, SURFACE_TRIANGLE_TEST_VECTORS } from "@betekk/canvastekk-workflow-sdk";

splitIntoTriangles([
  { x: 0, y: 0, z: 0 }, { x: 1, y: 0, z: 0 }, { x: 1, y: 1, z: 0 }, { x: 0, y: 1, z: 0 },
]);
// [[0, 1, 2], [0, 2, 3]]  — index triples, each in the outline's order
```

Too few or too many points, a bad point, a repeated point, points on one line or a crossing outline throw `SurfaceSplitError` with a `code`. `SURFACE_TRIANGLE_TEST_VECTORS` exports the shared vectors for a preview's own tests. Rule and vectors: [`schemas/surface-triangles/`](../schemas/surface-triangles/README.md).

### IFC federation artifacts (#372)

The federation nodes write the files they hand each other in canonical JSON, so a file means the same whoever wrote it and in whichever language; the Python SDK gives the same bytes for the same document:

```ts
import { canonicalJson, IFC_IDENTITY_MATCHES_SCHEMA, validateFederationDocument } from "@betekk/canvastekk-workflow-sdk";

canonicalJson({ delta_mm: 1.234567, ratio: 0.3333333333333333 });
// '{"delta_mm":1.2,"ratio":0.3333333333333333}'  — a length is rounded to 0.1 mm, a ratio is not

const document = {
  units: [{ unit_id: "step:0/within", step: 0, scope: "within", guid_groups: [], soft_duplicate: [] }],
  header: {
    schema: IFC_IDENTITY_MATCHES_SCHEMA,
    schema_version: "1.0.0",
    files: [{ priority: 0, file_id: 4101, sha256: "0".repeat(64) }],
    frame: {
      length_unit: "m",
      origin_m: [0, 0, 0],
      crs: null,
      files: [
        {
          unit_scale: 1,
          crs: null,
          alignment: { rotation: [[1, 0, 0], [0, 1, 0], [0, 0, 1]], translation_m: [0, 0, 0] },
          alignment_reason: "run_frame",
        },
      ],
    },
  },
};
validateFederationDocument(document, IFC_IDENTITY_MATCHES_SCHEMA); // passes
document.units[0].step = 1;
validateFederationDocument(document, IFC_IDENTITY_MATCHES_SCHEMA);
// FederationSchemaError: federation document is invalid at units/0/step:
//   step is 1 but unit_id step:0/within belongs to step 0
```

`writeCanonicalJson(path, document)` writes the canonical bytes, and `readFederationDocument(path, schema)` parses a file and validates it. The writer rounds a number under a key ending in `mm`, `m`, `m2` or `m3`, and only when writing, so compare before you write. The schemas are `ifc.preflight`, `ifc.identity_matches`, `ifc.merge_plan`, `ifc.property_diff`, `ifc.geometry_diff`, `ifc.clash`, `ifc.element_index` and `ifc.reconciliation`; the envelope and the vectors are in [`schemas/federation/`](../schemas/federation/README.md).

## Workflow Inputs (`/workflow-inputs` subpath)

Inputs a user fills declare their type (`x-input-type`), their allowed values (`x-allowed`, stated with the `x-verdict` operators) and a checked default (#357). The same contract as the Python SDK, read from one shared data file. Import it from the **browser-safe subpath**: that module imports only `zod`, so a frontend needs no `transpilePackages` (the root export pulls in Node-only modules).

```ts
import {
  WorkflowInputBuilder,
  TekkWorkflowInputTypeEnum,
  workflowInputTypeOf,
  workflowInputWarnings,
} from "@betekk/canvastekk-workflow-sdk/workflow-inputs";

const minConfidence = WorkflowInputBuilder.number("Smallest confidence a finding needs.", {
  allowed: { GT: 0, LTE: 1 }, // writes x-allowed and also exclusiveMinimum 0, maximum 1
  default: 0.6,
});
const modelFile = WorkflowInputBuilder.file("The model to check."); // a CDS file ID; no default

workflowInputTypeOf({ type: "number" }); // "NUMBER" (inferred when x-input-type is absent)
workflowInputWarnings({ type: "object", properties: { min_confidence: minConfidence, model_file: modelFile } }); // []
workflowInputWarnings({
  type: "object",
  properties: { ratio: { type: "integer", default: 2.5, description: "Ratio.", "x-input-type": "INTEGER" } },
});
// [{ code: "default_wrong_type", input: "ratio", message: "Input 'ratio' default 2.5 is not a valid INTEGER value (expected a whole number)." }]
```

| Input type | Helper | Operators it accepts |
|---|---|---|
| `NUMBER` | `WorkflowInputBuilder.number` | `GT`, `GTE`, `LT`, `LTE`, `NOT_IN`, `EQ`, `NE` |
| `INTEGER` | `WorkflowInputBuilder.integer` | `GT`, `GTE`, `LT`, `LTE`, `NOT_IN`, `EQ`, `NE` |
| `BOOLEAN` | `WorkflowInputBuilder.boolean` | `EQ` |
| `CHOICE` | `WorkflowInputBuilder.choice` (`choices`) | `IN`, `EQ` |
| `TEXT` | `WorkflowInputBuilder.text` | `NOT_IN`, `EQ`, `NE` |
| `TEXT_LIST` | `WorkflowInputBuilder.textList` | `IN`, `EQ` |
| `FILE` | `WorkflowInputBuilder.file` | `EQ` |
| `FILE_LIST` | `WorkflowInputBuilder.fileList` | `EQ` |

Options are `{ allowed, default, nullable }` plus any other JSON Schema keyword (`title`, `minLength`, ...). The keywords an operator restates, `default` and `description` are refused: state them through the options. `description` is required.

`workflowInputWarnings(inputSchema)` returns `{ code, input, message }` entries: a missing or mismatching `x-input-type`, `x-allowed` that disagrees with the keywords, an `x-verdict` operator that does not fit, a missing description, an invalid default (checked against the type, then `x-allowed`, then the Draft 7 keywords the eight input types carry). It never throws. A default is additionally checked with `Draft7Validator` by the Python SDK.

Upgrading the SDK alone needs no node version bump; adopting the keys or adding descriptions changes manifest data, so bump the node version (the manifest diff treats both keys as annotations). `ctk probe` prints input warnings as `INPUT:` lines, or under `input_warnings` with `--json`. The existing `warnings` list and exit code are unchanged.

For a direct START-to-node connection, pass the two property schemas to `workflowInputContractDifferences(startProperty, nodeProperty)`. It compares shared limits and types when both resolve, recognizes equivalent keyword and `x-allowed` limits, and ignores descriptions so each schema can use its own wording. The result contains keys such as `x-input-type` and `items.enum`. `workflowInputContractToCopy(nodeProperty)` returns only declared contract keys, including the node description when present. Merge the result over START and merge any nested `items` patch separately.
Since contract 1.2.0, `workflowDefinitionInputWarnings(spec, nodeInputSchemas)` lints a whole workflow definition: `workflowInputWarnings(inputSchema, { start: true })`, cross-input requirements included, then one `wired_input_mismatch` per direct START-to-node edge whose declarations differ. `nodeInputSchemas` maps each spec node id to the node's `slug` and `input_schema`, or `null` for a node the registry did not resolve; omit it to lint START alone. Edges with generic names (`output`, `default`, `input`), a `literal:` prefix, a dotted path or `edge_type: "failure"` are skipped, exactly as the workflow engine skips them. It never throws and reaches no Node built-in. Details: the root README, "Definition input warnings".

The same browser subpath exports `workflowDefinitionMinimumBump(previousInputSchema, nextInputSchema)`. Compare two START input schemas to get the minimum bump and the affected inputs. See the [rule table](../README.md#minimum-version-bump-for-start-inputs).

The same browser subpath exports `TekkCheckRoleEnum`, its type `TekkCheckRole`, and `VERDICT_MARK` (`"x-verdict"`). Registry surveys use the Python command `python -m canvastekk_workflow_sdk survey <dir> [--json]`.

## SDK Components

### WorkflowNodeManifest

Defines what a node is. Maps to the engine's **registry-level node type** (`WorkflowNodeManifest` in engine terminology).

**Required fields:** `slug`, `version`, `name`, `description`, `input_schema`, `output_schema`. Note: `id` is auto-derived from `slug` + `version` and must NOT be provided manually.

## CLI: register + probe (v0.28+)

```bash
ctk probe --manifest manifest.json [--engine-url URL]
# manifest.json can be a canonical manifest or the full served/exported shape
CANVASTEKK_NODE_REGISTRATION_KEY=<ctk_ key> ctk register \
  --manifest manifest.json --engine-url https://cwe.example.com \
  [--invoke-url URL] [--name-suffix -lambda]
```

Same vocabulary mapping, credential handling, and exit codes as the python
CLI — both bins (`ctk` / `canvastekk-workflow-sdk`) are identical. Registry
credentials are `ctk_` API keys (47 chars: `ctk_` + 43): treat yours like a
password; the SDK validates its shape locally and fails fast with a rotation
hint. `GET /manifest` also serves `code_digest` (sha256
of the module calling `createWorkflowNodeApp`, computed at startup, never author-settable).

**Pre-flight registry diff (v0.63+, `probe --engine-url`):** with the engine URL
and `CANVASTEKK_NODE_REGISTRATION_KEY` set, `probe` also fetches the published
definition by name and applies the engine's registration gate locally (#233):
same-version data drift (the deploy-time 409 `node_version_immutable`) and
version downgrades fail in seconds instead of at minute 20 of a deploy. Without
the flag, the credential, or with the engine unreachable, the diff is skipped
with a warning and the offline probes stay authoritative. The bump level
(major/minor/patch) is never judged — that stays the author's declaration.
Register-style full-endpoint URLs are tolerated and normalized.

**Versioning:** The `version` field is a semantic version string (e.g. `"1.0.0"`) validated against the X.Y.Z pattern. The engine enforces immutability: re-registering with the same version and changed data is rejected. Bump the version for any schema or metadata changes.

```typescript
import { WorkflowNodeManifest } from "canvastekk-workflow-sdk";

const definition: WorkflowNodeManifest = {
  slug: "my-node",
  version: "1.0.0",
  name: "My Node",
  description: "Does something useful",
  input_schema: {
    type: "object",
    properties: { input: { type: "string" } },
  },
  output_schema: {
    type: "object",
    properties: { output: { type: "string" } },
  },
  token_cost: 0.5,
  default_retry: { max_attempts: 3, initial_delay_ms: 1000 },
  category: "ai",
  timeout_seconds: 60,
  styles: { icon: "Brain", color: "emerald" },
};
```

Optional fields with defaults:

| Field | Default | Description |
|-------|---------|-------------|
| `token_cost` | `0` | Cost per execution |
| `default_retry` | `{ max_attempts: 1 }` | Retry policy |
| `category` | `"utility"` | Engine-accepted category: `control`, `utility`, `io`, `conversion`, `measurement`, `geometry`, `inspection`, `ai`, `custom`. |
| `timeout_seconds` | `30` | Max execution time |
| `styles` | `undefined` | Icon/color for UI |
| `deprecation` | `undefined` | Optional `WorkflowNodeDeprecationInfo` — advisory migration signal (RFC 9745/8594). Omitted from the registry payload when unset. Distinct from the registry's `node_status`; a deprecated node stays `active` until retired. |
| `profile` | `undefined` | What kind of building block the node is (#371): `check`, `analysis`, `merge`, `advisory`, `transform` or `transfer`. Its must and must-not rules are validated when the manifest is parsed. Unset leaves no `profile` key in any serialized form. Rules: [Node profile](../docs/EXTERNAL-AUTHOR-GUIDE.md#node-profile-profile). |

### WorkflowNodeDeprecationInfo

Mark a node deprecated so workflow-definition authors get a migration signal.
`deprecation` is **additive metadata** — setting it does not change the node's
behavior and does not require a `major` version bump.

```typescript
import { WorkflowNodeManifestSchema, type WorkflowNodeDeprecationInfo } from "canvastekk-workflow-sdk";

const definition = WorkflowNodeManifestSchema.parse({
  slug: "floor-flatness-assessment",
  version: "1.4.2",
  // ...required fields...
  deprecation: {
    deprecated_at: "2026-08-01",                               // RFC 9745
    sunset_date: "2027-01-01",                                 // RFC 8594
    replacement_slug: "floor-flatness-per-check-assessment",
    migration_url: "https://docs.example.com/ff-migration",
    notice: "Use floor-flatness-per-check-assessment for per-check-type outputs.",
  } satisfies WorkflowNodeDeprecationInfo,
});
```

| Field | Default | Description |
|-------|---------|-------------|
| `deprecated_at` | `null` | Date deprecation took effect, ISO 8601 (RFC 9745) |
| `sunset_date` | `null` | Planned removal date, ISO 8601 (RFC 8594); `null` = no firm date |
| `replacement_slug` | `null` | Slug of the replacement node |
| `migration_url` | `null` | URL to migration docs (RFC 9745 §3 / RFC 8594 §6) |
| `notice` | *(required)* | Human-readable notice shown to workflow-def authors |

### NodeExecutionContext

Provided to `execute()` method:

```typescript
override async execute(
  inputs: Record<string, unknown>,
  context: NodeExecutionContext,
): Promise<Record<string, unknown>> {
  // Identifiers
  context.runId;    // "workflow-run-abc123"
  context.nodeId;   // "node-instance-456"

  // File outputs
  context.outputDir;                        // "/tmp/run-abc123/node-456"
  const outputFile = context.outputPath("result.json");

  // Logging
  context.logger.info("Processing started");

  // Progress reporting (0.0 - 1.0)
  context.reportProgress(0.5, "Halfway done");

  // Token usage (for LLM nodes)
  context.recordTokenUsage({ prompt_tokens: 100, completion_tokens: 50, total_tokens: 150 });
  context.tokenUsage; // { prompt_tokens: 100, completion_tokens: 50, total_tokens: 150 }

  return {};
}
```

### Data Contracts

Standard data formats for passing structured data between nodes:

#### InstanceSet — Detected Objects

```typescript
import { InstanceSet, BoundingBox3D, getInstancesByClass } from "canvastekk-workflow-sdk";

const instanceSet: InstanceSetData = {
  contract_version: "1.0.0",
  instances: [
    {
      instance_id: 1,
      class_id: 4,
      class_name: "vent",
      confidence: 0.95,
      point_indices: [0, 1, 2, 3],
      centroid: { x: 100.0, y: 200.0, z: 50.0 },
      bounding_box: {
        min_point: { x: 80.0, y: 180.0, z: 30.0 },
        max_point: { x: 120.0, y: 220.0, z: 70.0 },
      },
    },
  ],
  class_names: ["floor", "ceiling", "wall", "door", "vent"],
  point_count: 10000,
  source_node: "segment",
};

const vents = getInstancesByClass(instanceSet, "vent");
```

#### MeasurementSet — Measurements

```typescript
import type { MeasurementSetData } from "canvastekk-workflow-sdk";

const measurements: MeasurementSetData = {
  contract_version: "1.0.0",
  measurements: [
    {
      name: "ceiling_height",
      value: 2800.0,
      unit: "mm",
      method: "plane_to_plane",
      confidence: 0.98,
      points: [{ x: 0, y: 0, z: 0 }, { x: 0, y: 0, z: 2800 }],
    },
  ],
  source_node: "measure",
};

const height = getValue(measurements, "ceiling_height"); // 2800.0
```

#### PlaneSet — Detected Planes

```typescript
import type { PlaneSetData } from "canvastekk-workflow-sdk";
import { getPlaneByLabel } from "canvastekk-workflow-sdk";

const planes: PlaneSetData = {
  contract_version: "1.0.0",
  planes: [
    { point: { x: 0, y: 0, z: 0 }, normal: { x: 0, y: 0, z: 1 }, label: "floor" },
    { point: { x: 0, y: 0, z: 2800 }, normal: { x: 0, y: 0, z: -1 }, label: "ceiling" },
  ],
  source_node: "plane_detect",
};

const floor = getPlaneByLabel(planes, "floor");
```

#### Serialization

```typescript
import { saveJson, loadJson } from "canvastekk-workflow-sdk";

// Save to JSON
saveJson(instanceSet, "output.json");

// Load from JSON
const loaded = loadJson("output.json");
```

---

## Deploying a Node

### Node.js (Production)

```bash
# Development
npx tsx handler.ts

# Production (compiled)
PORT=8001 node dist/handler.js
```

### Docker

```dockerfile
FROM node:24-slim

WORKDIR /app

COPY package.json package-lock.json ./
RUN npm ci --omit=dev

COPY dist/ ./dist/

EXPOSE 8001

CMD ["node", "dist/handler.js"]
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
      - CANVASTEKK_LOG_LEVEL=info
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

```typescript
import { describe, it, expect } from "vitest";
import { UppercaseNode } from "./handler.js";
import type { NodeExecutionRequest } from "canvastekk-workflow-sdk";

describe("UppercaseNode", () => {
  it("converts text to uppercase", async () => {
    const node = new UppercaseNode();
    const response = await node.run({
      run_id: "test-run",
      node_id: "test-node",
      inputs: { text: "hello" },
    });

    expect(response.status).toBe("pass");
    expect(response.outputs).toEqual({ result: "HELLO" });
    expect(response.duration_ms).toBeGreaterThanOrEqual(0);
  });

  it("fails on missing required input", async () => {
    const node = new UppercaseNode();
    const response = await node.run({
      run_id: "test-run",
      node_id: "test-node",
      inputs: {},
    });

    expect(response.status).toBe("fail");
    expect(response.error_type).toBe("NodeValidationError");
    expect(response.error_code).toBe("VALIDATION_ERROR");
  });
});
```

### Integration Testing with Supertest

Test the full HTTP stack:

```typescript
import { describe, it, expect } from "vitest";
import request from "supertest";
import { app } from "./handler.js";

describe("UppercaseNode API", () => {
  it("executes via POST /execute", async () => {
    const res = await request(app)
      .post("/execute")
      .send({ run_id: "test", node_id: "n1", inputs: { text: "hello" } });

    expect(res.status).toBe(200);
    expect(res.body.status).toBe("pass");
    expect(res.body.outputs.result).toBe("HELLO");
  });

  it("returns health status", async () => {
    const res = await request(app).get("/health");
    expect(res.status).toBe(200);
    expect(res.body.status).toBe("healthy");
  });

  it("returns manifest", async () => {
    const res = await request(app).get("/manifest");
    expect(res.status).toBe(200);
    expect(res.body.name).toBe("uppercase");
  });
});
```

### Running Tests

```bash
# From typescript/ directory
npm test

# Watch mode
npm run test:watch

# Specific test file
npx vitest run tests/my-node.test.ts
```

---

## Registry & Registration

The SDK provides utilities for registering nodes with the CanvasTEKK Workflow Engine registry.

### `registerWorkflowNode()`

Register a node with the workflow engine registry:

```typescript
import { registerWorkflowNode } from "canvastekk-workflow-sdk";

const node = new MyNode();
const result = await registerWorkflowNode(node, {
  registryUrl: "https://engine.example.com/api/workflows/nodes/",
  invokeUrl: "https://my-node.example.com",
  serviceToken: "svs_your-token-here",
  tags: ["category:utility", "team:platform"],
});

console.log(result.action);      // "created"
console.log(result.revision_id); // "rev-abc123"
```

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `node` | `WorkflowNodeBase` | Yes | The node instance to register |
| `registryUrl` | `string` | Yes | Engine registry endpoint |
| `invokeUrl` | `string` | No | URL where the node is reachable |
| `invokeType` | `InvokeType` | No | `"http"`, `"lambda"`, `"sagemaker"`, or `"in-process"` (default: `"http"`) |
| `serviceToken` | `string` | Yes | Registry credential — a `ctk_` API key (`Authorization: Bearer`, validated locally; #239) |
| `tags` | `string[]` | No | Searchable tags for the registry |

A redirect answer is refused, never followed: `registerWorkflowNode` rejects with a
`WorkflowNodeRegistrationError` that carries the redirect's status and names the `Location`,
so the credential cannot reach another scheme or host (#424).

### `exportWorkflowNodeManifest()`

Export a `WorkflowNodeManifest` as a registry-compatible JSON file:

```typescript
import { exportWorkflowNodeManifest } from "canvastekk-workflow-sdk";

const path = exportWorkflowNodeManifest(node.definition, "node-manifest.json", {
  invokeUrl: "https://my-node.example.com",
  tags: ["ci-cd"],
});
```

---

## Workflow Builder & Local Runner

Build, validate, and test-run workflow DAGs locally — without the engine, Temporal, S3, or distributed orchestration.

### Quick Start

```typescript
import {
  WorkflowBuilder,
  WorkflowRunner,
  InProcessNodeExecutor,
} from "canvastekk-workflow-sdk";

// Build a workflow
const spec = await new WorkflowBuilder()
  .addStart("start", { outputs: ["point_cloud"] })
  .addNode("segment", { slug: "segmentation-v1.0.0", inputs: { method: "dbscan" } })
  .addNode("measure", { slug: "measurement-v1.0.0" })
  .addEnd("end")
  .connect("start", "segment", { fromOutput: "point_cloud", toInput: "input_file" })
  .connect("segment", "measure", { fromOutput: "instances", toInput: "instance_set" })
  .connect("measure", "end", { fromOutput: "measurements", toInput: "result" })
  .build(); // validates the DAG

// Test run locally
const executor = new InProcessNodeExecutor();
executor.register("segmentation-v1.0.0", {
  execute: async (inputs, ctx) => ({ instances: "processed" }),
});
executor.register("measurement-v1.0.0", {
  execute: async (inputs, ctx) => ({ measurements: "measured" }),
});

const runner = new WorkflowRunner(executor);
const result = await runner.run(spec, { point_cloud: "/data/scan.las" });

console.log(result.status);          // "completed" or "failed"
console.log(result.final_outputs);    // { result: ... }
console.log(result.duration_ms);      // total execution time
```

### WorkflowBuilder

Fluent API for constructing workflow definitions. All methods return `this` for chaining (except `build()`).

#### `addStart(nodeId, opts?)`

Add a START node (workflow entry point). Exactly one allowed.

```typescript
builder.addStart("start", { outputs: ["point_cloud", "metadata"] });
```

If `outputs` is provided (array of field names), sets `config_schema` with string properties for each field.

#### `addEnd(nodeId)`

Add an END node (workflow terminal). Multiple allowed.

#### `addNode(nodeId, opts)`

Add a user node with a registry slug reference. Slug `"__start__"` and `"__end__"` are reserved.

```typescript
builder.addNode("segment", { slug: "segmentation-v1.0.0", inputs: { method: "dbscan" } });
```

#### `connect(fromNode, toNode, opts?)`

Add an edge connecting two nodes. Validates that both node IDs exist and rejects self-loops (`fromNode === toNode`).

```typescript
builder.connect("start", "segment", {
  fromOutput: "point_cloud",
  toInput: "input_file",
});
```

#### `build(opts?)`

Construct the `WorkflowSpec`. If `validate` is not `false`, validates the graph and throws `WorkflowDefinitionValidationError` on failure.

### WorkflowRunNodeExecutor Strategy

#### `InProcessNodeExecutor` — Direct Execution

```typescript
import { InProcessNodeExecutor } from "canvastekk-workflow-sdk";

const executor = new InProcessNodeExecutor();
executor.register("segmentation-v1.0.0", {
  execute: async (inputs, ctx) => ({ result: "done" }),
});
```

#### `HttpNodeExecutor` — HTTP Calls

```typescript
import { HttpNodeExecutor } from "canvastekk-workflow-sdk";

const executor = new HttpNodeExecutor();
executor.registerUrl("segmentation-v1.0.0", "http://localhost:8001");
executor.registerUrl("measurement-v1.0.0", "http://localhost:8002");
```

### WorkflowRunner

```typescript
import { WorkflowRunner } from "canvastekk-workflow-sdk";

const runner = new WorkflowRunner(executor, { errorPolicy: "fail_fast" });
const result = await runner.run(spec, { point_cloud: "/data/scan.las" });
```

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `executor` | `WorkflowRunNodeExecutor` | required | Execution strategy |
| `errorPolicy` | `"fail_fast" \| "continue"` | `"fail_fast"` | `fail_fast` stops on first error; `continue` runs all levels |

### WorkflowRunResult

| Field | Type | Description |
|-------|------|-------------|
| `status` | `"completed" \| "failed"` | Overall workflow status |
| `final_outputs` | `Record<string, unknown>` | Outputs collected from END nodes |
| `node_results` | `WorkflowRunNodeResult[]` | Per-node execution results |
| `duration_ms` | `number` | Total execution time |
| `output_dir` | `string \| null` | Output directory path |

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

| Type | When it fires |
|------|--------------|
| `DEFAULT` | Always fires on successful execution |
| `SUCCESS` | Fires only on success result |
| `FAILURE` | Fires only on failure result |
| `CONDITIONAL` | Fires based on condition expression |

### Resolution Strategies

How `fromOutput` is resolved against source node outputs:

| Strategy | Behavior |
|----------|----------|
| `AUTO` | Default strategy — flat key lookup first (for ALL keys including dotted ones); dot-path traversal as fallback; throws `ResolverError` if not found |

`ResolverError` is a typed error with a discriminating `code` field (`NODE_NOT_FOUND`, `KEY_NOT_FOUND`, `INVALID_PATH`, `TRAVERSAL_ERROR`) and optional `nodeId` for programmatic error handling.

### Naming Convention Table

| Artifact | Name | Parent Concept |
|----------|------|----------------|
| Node registration manifest | `WorkflowNodeManifest` | `WorkflowNodeRegistry` (engine) |
| Workflow DAG | `WorkflowDefinition` | — |
| Node in DAG | `WorkflowDefinitionNode` | `WorkflowDefinition` |
| Edge in DAG | `WorkflowEdgeDefinition` | `WorkflowDefinition` |
| Full spec | `WorkflowDefinitionSpec` | `WorkflowDefinition` |

### Wire-Format Convention (snake_case)

The TypeScript SDK uses a **dual-layer naming convention**:

- **Builder API** (`connect()`, `addNode()`, etc.) uses **camelCase** parameters — idiomatic TypeScript
- **Wire-format types** (`WorkflowEdgeDefinition`, `Instance`, `BoundingBox3D`, etc.) use **snake_case** fields — matching the Python SDK and the CanvasTEKK Workflow Engine's `SaveWorkflowRequest.spec` schema

The builder translates camelCase API parameters to snake_case wire-format objects automatically. This ensures workflow definitions built with the TS SDK are accepted by the engine and interoperate with Python nodes.

### Migration Guide: Field Renames (0.13.0 → 0.16.0)

Exported TypeScript interfaces renamed their fields from camelCase to snake_case for engine wire-format compatibility. If you access these fields directly, update your code:

#### `WorkflowEdgeDefinition`

| Old Field | New Field |
|----------|-----------|
| `fromNode` | `from_node` |
| `toNode` | `to_node` |
| `fromOutput` | `from_output` |
| `toInput` | `to_input` |
| `edgeType` | `edge_type` |

#### `Instance`

| Old Field | New Field |
|----------|-----------|
| `instanceId` | `instance_id` |
| `classId` | `class_id` |
| `className` | `class_name` |
| `pointIndices` | `point_indices` |

#### `InstanceSetData`

| Old Field | New Field |
|----------|-----------|
| `classNames` | `class_names` |
| `pointCount` | `point_count` |
| `semanticLabels` | `semantic_labels` |
| `instanceLabels` | `instance_labels` |

#### `BoundingBox3D`

| Old Field | New Field |
|----------|-----------|
| `minPoint` | `min_point` |
| `maxPoint` | `max_point` |

> **Note:** The `WorkflowBuilder.connect()` method API is unchanged — it still accepts camelCase parameters (`fromOutput`, `toInput`, `edgeType`). Only the resulting wire-format objects use snake_case.


### New Fields on `WorkflowDefinitionNode`

| Field | Type | Description |
|-------|------|-------------|
| `workflow_node_id` | `string` (optional) | Optional custom node identifier |
| `config_schema` | `Record<string, unknown>` (optional) | Additional configuration schema for the node |

### `role` Field

Nodes have a `role` field from the `WorkflowNodeRole` type that determines their position in the workflow:

```typescript
type WorkflowNodeRole = "start" | "end" | "error_gate" | "operation";
```

Defaults to `"operation"`. Set via the builder (`addStart`/`addEnd`) or manually.

---

## Structured Logging

The SDK provides production-ready structured logging out of the box. Configured automatically at app startup.

### Environment Variables

| Variable | Default | Values | Description |
|----------|---------|--------|-------------|
| `CANVASTEKK_LOG_FORMAT` | `console` | `console`, `text`, `json` | `console` is human-readable; `text` is its legacy alias. `json` opts into one JSON object per line (CloudWatch/Datadog/ELK). |
| `CANVASTEKK_LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARN`, `ERROR` | SDK-wide log level. |

### Using the Logger in `execute()`

```typescript
override async execute(
  inputs: Record<string, unknown>,
  context: NodeExecutionContext,
): Promise<Record<string, unknown>> {
  context.logger.info("Processing started");

  // With extra structured fields
  context.logger.info({ file_size_bytes: 1200000, file_name: "scan.ply" }, "File downloaded");

  return { result: "done" };
}
```

---

## Authentication

### Central node tokens

Use `TekkNodeAuth.central()` for engine-dispatched nodes. It reads
`CWE_API_BASE_URL` to validate the token in `X-API-Key`. The deprecated
`legacyKeyEnvVar` option is ignored. In an offline image check, use a
[loopback verifier](../docs/NODE-TOKEN-CONTRACT.md#offline-authenticated-probes).

### Keycloak

Uses RS256 JWT validation with JWKS key fetching. When a token's `kid` header doesn't match any cached key, the SDK force-refreshes the JWKS cache once before rejecting — this handles Keycloak key rotation gracefully without a service outage window.

> **Note:** Only JWK keys containing an `x5c` (X.509 certificate chain) field are supported. If your Keycloak realm issues non-x5c keys, consider migrating to the `jose` library.

```typescript
const app = node.createApp({
  auth: TekkNodeAuth.keycloak({ serverUrl: "https://keycloak.example.com", realm: "my-realm" }),
});
```

---

## Multi-Node App

Host multiple nodes behind a single Express server:

```typescript
import { createMultiWorkflowNodeApp } from "canvastekk-workflow-sdk";

const app = createMultiWorkflowNodeApp([new NodeA(), new NodeB(), new NodeC()]);
export default app;
```

Each node is mounted at `/node/{node-name}`.

---

## Advanced: Middleware and Health Checks

### Custom Middleware

```typescript
import type { NodeMiddleware, NodeExecutionContext } from "canvastekk-workflow-sdk";

const auditMiddleware: NodeMiddleware = {
  onBeforeExecute(inputs, context) {
    context.logger.info(`Audit: execution started for ${context.nodeId}`);
    return inputs;
  },
  onAfterExecute(inputs, outputs, context, durationMs) {
    context.logger.info(`Audit: completed in ${durationMs}ms`);
  },
  onError(inputs, error, context, durationMs) {
    context.logger.error(`Audit: failed: ${error}`);
  },
};

node.addMiddleware(auditMiddleware);
```

### Custom Health Checks

Override `healthCheck()` to report on external dependencies:

```typescript
class ModelInferenceNode extends WorkflowNodeBase {
  // ...
  override healthCheck(): Record<string, boolean> {
    return {
      model_loaded: this.model !== null,
      gpu_available: this.checkGpu(),
    };
  }
}
```

### Deployed App Version in Health

`GET /health` reports the node's own `version` (from the manifest). When the deployer sets `CANVASTEKK_APP_VERSION`, the same response also carries that value as `app_version`, so a running node can be checked for the exact application version it was deployed from. With a server built on the app factory:

```typescript
// server.ts
import { createWorkflowNodeApp } from "@betekk/canvastekk-workflow-sdk/express";

const app = createWorkflowNodeApp(new UppercaseNode());
app.listen(Number(process.env.PORT ?? 8000));
```

```bash
CANVASTEKK_APP_VERSION=1.19.0 node dist/server.js
curl http://localhost:8000/health
# {"status":"healthy","node_id":"uppercase-v1.0.0","version":"1.0.0","app_version":"1.19.0","checks":{}}
```

The variable is read on each request and trimmed; it is never validated, so a `v`-prefixed tag or a date-stamped build number works as well as bare semver. A blank value counts as not supplied: without it the response has exactly `status`, `node_id`, `version` and `checks`, as before. `/live`, `/ready` and `/manifest` do not carry it.

---

## Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `PORT` | `8000` | Server port |
| `CANVASTEKK_APP_VERSION` | *(unset)* | Deployed application version, served as `app_version` on `/health` when set |
| `CANVASTEKK_OUTPUT_DIR` | `/tmp` | Base for per-run directories. The deployer must clear retained outputs. |
| `CANVASTEKK_DEV_MODE` | `false` | Enable development mode |
| `CANVASTEKK_LOG_LEVEL` | `INFO` | Log level |
| `CANVASTEKK_LOG_FORMAT` | `console` | Human-readable output. `text` is a legacy alias; `json` opts into one JSON object per line. |

Express cleans each attempt's downloads after execution and uploads; on a
timeout it cleans after the node promise settles. Deployers clear retained
outputs, including successful unuploaded pass-through files, on either base.
Explicit `outputDir` stays caller-owned.
Server download folders are unique per attempt, so use `context.downloadsDir`
rather than `join(context.outputDir, "downloads")`.

---

## Philosophy

The SDK is a convenience layer, not a hard dependency. Nodes can "eject" by copying SDK code if true independence is needed.

---

## Releasing

Releases are cut from this repository's `dev` branch, never from this package alone. The root README's ["Cutting a release"](../README.md#cutting-a-release) has the steps.

The version in `typescript/package.json` is not the release version: the Release workflow stamps it from the `vX.Y.Z` tag when it builds. The package is published to GitHub Packages as `@betekk/canvastekk-workflow-sdk`.
