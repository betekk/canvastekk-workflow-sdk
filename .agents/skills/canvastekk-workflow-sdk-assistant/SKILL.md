---
name: canvastekk-workflow-sdk-assistant
description: Answer any question about the CanvasTEKK Workflow SDK, enforce the node contract when creating nodes, and audit existing nodes — SDK version, dependencies, manifest change classification, and minimum-requirement conformance. Use for "create a node using FastAPI", "review/audit my node", or any SDK how-do-I question.
license: Apache-2.0
---

# canvastekk-workflow-sdk-assistant

Entry point for the CanvasTEKK Workflow SDK. I answer SDK questions, gate node
creation on the contract, and audit existing nodes. I do not carry code
examples — those live in the sibling skill (below) and the SDK repository's docs.

## Mode dispatch

| Request sounds like | Mode | Do this |
|---------------------|------|---------|
| "create/build a node …" (any framework — FastAPI, Flask, …) | **CREATE** | §The contract + §CREATE, then load `canvastekk-node-patterns` for the code and test patterns; finish at the offline gate |
| "review my node", "audit my dependencies", "what changed", "am I on the latest SDK" | **AUDIT** | §AUDIT checklist, report PASS/FAIL |
| any other SDK how-do-I question | **ANSWER** | §Quick reference; point into the sibling skill and the SDK repository's docs for depth |

Sibling skill (load on demand — not needed for a contract or audit question):
`canvastekk-node-patterns` (the workflow input contract, 10 domain code examples and
testing patterns). The SDK bundles just these two skills; `python -m
canvastekk_workflow_sdk init` copies them into `.agents/skills/` (`--only <skill>`
selects some of them). A project may hold other CanvasTEKK skills, installed
separately. If a file refers to one that is missing, this contract plus the
patterns skill are enough to create the node.

## The contract (non-negotiable minimums)

Every node must satisfy ALL of these before it is done. State each check when
gating a creation; each row is a hard failure, not a style note.

**Manifest (`WorkflowNodeManifest`) — required fields**

| Field | Rule |
|---|---|
| `slug` | lowercase hyphens (`point-cloud-segment`) |
| `version` | semver (`1.0.0`); same version + any change = rejected by the registry — bump for every change |
| `name` | human-readable title |
| `description` | what the node does, one or two sentences |
| `input_schema` / `output_schema` | JSON Schema Draft 7, `type: "object"` |
| inputs a user fills | declared with a `WorkflowInputBuilder` helper (`x-input-type`, `x-allowed`, standard keywords); `description` required; the default valid |
| `category` | Engine-accepted category: `control`, `utility`, `io`, `conversion`, `measurement`, `geometry`, `inspection`, `ai`, `custom`. |

**Schema rules (file I/O is URL-based, not binary)**

- File fields: `"type": "string", "format": "file"` — NEVER `format: "binary"`, NEVER `type: "object"`/`"array"` (the SDK's validator rejects both).
- Every file input carries `"x-accept": [".ext", …]` and `"x-maxSizeBytes": <int>` — the SDK auto-validates downloads against them.
- `"description"` on every property; required inputs listed in `"required"`.
- Every input a user fills is declared with a `WorkflowInputBuilder` helper from `canvastekk_workflow_sdk.workflow_inputs`, which writes `x-input-type`, `x-allowed` and the standard keywords together: `WorkflowInputBuilder.number(description="…", allowed={"GT": 0, "LTE": 1}, default=0.6)`. One helper per input type (`number`, `integer`, `boolean`, `choice`, `text`, `text_list`, `file`, `file_list`); `x-allowed` uses the `x-verdict` operators `GT`, `GTE`, `LT`, `LTE`, `EQ`, `NE`, `IN`, `NOT_IN`. A node's own file (`"format": "file"`) is still declared by hand and has no input type.
- `output_schema` `"required"` must NEVER list `error` / `error_type` / `error_code` — those are response-envelope fields, never outputs; the SDK rejects the manifest at definition time (#257). Optional nullable `error` properties are fine (check-node contract).

**Structure rules**

- The manifest is a module-level variable AND the class attribute the base class requires: in Python `manifest = manifest` on the `WorkflowNodeBase` subclass (`WorkflowNodeBase.__init_subclass__` rejects a subclass without `manifest`; the old `definition` alias was removed in SDK 1.0.0); in TypeScript `static override definition: WorkflowNodeManifest`. The module-level variable enables CLI validation (`validate handler:manifest`).
- `app = MyNode().create_app()` at module level (uvicorn target `handler:app`).
- `execute(self, inputs: dict, context: NodeExecutionContext) -> dict` implemented; returns a dict matching `output_schema`.

**Offline gate (must exit 0 before "done")**

```bash
python -m canvastekk_workflow_sdk validate handler:manifest
```

The exit code only reflects errors. A node is done when the report also prints no
`INPUT:` lines (the report's `input_warnings` key, separate from `warnings`;
`manifest.input_warnings`: a missing or mismatching
`x-input-type`, `x-allowed` that disagrees with the keywords, a missing description or
an invalid default).

## CREATE — dependency decision (single source of truth)

Default install is the **base package** — it covers defining, validating,
locally test-running, and registering nodes. Add extras only per the table;
never install an extra "just in case".

| You are doing | Install | Why |
|---|---|---|
| Defining / validating / testing a node, building workflows locally, registering via `register_workflow_node` | `canvastekk-workflow-sdk` | Base install is complete for everything except serving HTTP |
| Serving the HTTP contract through the SDK (`create_workflow_node_app` / `create_app()`) | `canvastekk-workflow-sdk[fastapi,serve]` | Since SDK 0.43 the base install ships without fastapi; `[serve]` adds uvicorn |
| Hosting the routes yourself (any web framework you already use) | base + your framework | The SDK validates/verifies/registers; it never serves |
| `NodeAuth.keycloak()` | `[keycloak]` | Adds PyJWT + cryptography |

Rung selection: **SDK-served** (recommended — the SDK mounts the contract for
you), **self-hosted** (you serve the routes; the SDK still
validates/verifies/registers), or **no HTTP** (in-process; engine-admin-gated,
not a public surface). After picking the rung and the dependency line, generate
the code from the examples in `canvastekk-node-patterns` and the SDK repository's
`examples/echo_node/` (a complete node: handler, Dockerfile, `pyproject.toml`,
tests); finish at the offline gate above. A node is done only when the contract
section passes in full.

## AUDIT — checklist

Run each check; report a PASS/FAIL table with the fix for every FAIL.

1. **SDK version currency** — `pip show canvastekk-workflow-sdk` (or the
   `X-SDK-Version` response header / `sdk_version` in `GET /manifest` on a
   deployed node) vs the latest release on GitHub Releases. Old major →
   plan an upgrade; the SDK warns at import when past its support horizon.
2. **Dependency audit** — read `pyproject.toml`/requirements; cross-check
   extras against what the handler actually imports (uses `create_app`/
   `create_workflow_node_app` → `[fastapi]` needed; runs uvicorn → `[serve]`;
   `NodeAuth.keycloak` → `[keycloak]`). `[jwt]` is needed only by a handler
   still on the deprecated shared-secret JWT login, which cannot receive an
   engine dispatch; plan its move to central auth. Flag missing extras
   (import crashes) and unused extras (cost).
3. **Change review** — classify what changed between versions:
   ```bash
   python -c "from canvastekk_workflow_sdk import export_workflow_node_manifest; from handler import definition; export_workflow_node_manifest(definition, 'new.json')"
   python -m canvastekk_workflow_sdk diff old.json new.json
   ```
   Exit 0 clean · 1 breaking/errors · 2 load failure. Breaking (removed
   output, newly required input) needs a MAJOR bump; same version + any
   change is an error; node name changed → publish a new node instead.
4. **Conformance** — `validate` (exit 0), the node's test suite, and on a
   deployed node `python -m canvastekk_workflow_sdk verify <invoke_url>
   [--api-key …] [--dry-run]` probing the served contract.
5. **Input contract** — `manifest.input_warnings` is empty: every user-filled input
   carries `x-input-type`, an `x-allowed` that agrees with its keywords, a description and
   a valid default. Fix by redeclaring the input with its `WorkflowInputBuilder` helper.

## Quick reference (ANSWER mode)

**Install (public repo — no auth needed for the wheel from GitHub Releases;
GitHub Packages needs a PAT with `read:packages`):**
`pip install canvastekk-workflow-sdk` — see the repo README for both paths.

**Auto-served endpoints** (`create_app()` mounts all of these):

| Route | Purpose |
|---|---|
| `POST /execute` | run business logic (inputs validated against `input_schema`) |
| `GET /health` | calls your `health_check()` |
| `GET /manifest` | self-description; `sdk_version`/`mode` are injected — never set them |
| `POST /hook` | webhook; 501, and left out of the served contract, unless you override `hook()` |
| `GET /metrics` | execution statistics |
| `GET /live` · `GET /ready` | Kubernetes liveness/readiness |

**`NodeExecutionContext` in `execute()`**: `run_id`, `node_id`,
`output_path(name)` for files, `logger`, `report_progress(0..1, msg)`,
`record_token_usage(…)`, `metadata` (download facts per file field).

**File inputs/outputs**: inputs arrive as local paths (the SDK downloads the
presigned URLs and validates against `x-*` first); outputs are written with
`context.output_path(...)` and returned as `str(path)` — the SDK uploads them
via the engine-minted session. Never slice/inspect upload targets.
The server cleans each attempt's downloads after execution and uploads.
Use `context.downloads_dir` or `context.downloadsDir` for the attempt-unique
server path; never construct it from the output directory.
Deployers clear retained outputs on custom bases, including successful
unuploaded pass-through files.

**Registration** (CI/CD): `register_workflow_node(node, registry_url=…,
invoke_url=…, invoke_type="http", service_token=…, verify=True)` — `verify`
probes the served contract first; failures raise before anything registers.
Provide a `ctk_` key as `service_token` for registry auth. When probing
the node, `api_key` is the credential sent in `X-API-Key`; for central
auth, pass a run token accepted by the node's verifier.

**Env vars**: `CANVASTEKK_NODE_ENV` (`dev`/`uat`/`production` → manifest
`mode`), `CANVASTEKK_LOG_LEVEL`, `CANVASTEKK_LOG_FORMAT` (defaults to
`console`; `text` is a legacy alias; `json` opts into one JSON object per
line), `CWE_API_BASE_URL` / `CANVASTEKK_KEYCLOAK_*` (only when the matching
auth is configured), `CANVASTEKK_DEV_MODE` (auth bypass — never in
production).

**Versioning**: node `version` is semver and immutable per version — the
registry rejects a changed manifest under the same version; breaking changes
require MAJOR. Upgrading the SDK alone needs no bump; adopting `x-input-type`
or `x-allowed`, or adding descriptions, changes manifest data and needs one (the
manifest diff treats both keys as annotations, not breaking).

**Workflow inputs** (SDK 1.15+): `WorkflowInputBuilder` helpers, `workflow_input_type_of`,
`workflow_input_warnings` in `canvastekk_workflow_sdk.workflow_inputs`; in TypeScript the
browser-safe subpath `@betekk/canvastekk-workflow-sdk/workflow-inputs`. Rules and the
operator table: `canvastekk-node-patterns`, "Declaring inputs".

**Wired START inputs:** use `workflow_input_contract_differences` /
`workflowInputContractDifferences` for shared limits and resolved types. Descriptions
can differ; equivalent operator and keyword limits match. Merge only declared node
keys from `workflow_input_contract_to_copy` / `workflowInputContractToCopy`, including
any description, and merge the nested `items` patch separately. Survey a registry
directory with `python -m canvastekk_workflow_sdk survey <dir> [--json]`.

**Definition input warnings** (contract 1.2.0): `workflow_definition_input_warnings(spec, node_input_schemas)` /
`workflowDefinitionInputWarnings(spec, nodeInputSchemas)` returns a workflow definition's START warnings
(cross-input requirements included) and one `wired_input_mismatch` per START-to-node edge whose declarations
differ. It is the one home of the engine's edge skip rules: use it where warnings are listed or block a
deploy, never a local copy. Details: `canvastekk-node-patterns`, "Definition input warnings".

Domain examples (point clouds, measurement, inference, auth, middleware,
webhooks) and test patterns: `canvastekk-node-patterns`. Deep mechanics (API
reference, file templates, Dockerfile, engine registration): the SDK repository,
https://github.com/betekk/canvastekk-workflow-sdk — `docs/EXTERNAL-AUTHOR-GUIDE.md`
(create, containerize, deploy, register), `python/README.md` and
`examples/echo_node/`.
