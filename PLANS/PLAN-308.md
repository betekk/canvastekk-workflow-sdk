# PLAN: fail oversized node outputs inside the SDK before returning them (SDK#308)

**Branch**: feat/308
**Issue**: https://github.com/betekk/canvastekk-workflow-sdk/issues/308
**Base**: dev

## Acceptance Criteria
- [ ] A test node returning 1.1 MB fails inside the SDK, with `error_type` `NodeOutputTooLarge` and field sizes in the error.
- [ ] A 0.9 MB output passes unchanged.
- [ ] A limit supplied in the request overrides the fallback.
- [ ] The docs say this check is best effort and the engine stays the authority. The SDK measures before the engine swaps file paths for `s3://` URIs, so the two counts can differ by a few bytes per file field.
- [ ] A release is published that nodes can pin.

## Dependency & Consumer Map

| Node (file/module) | Depends on (must precede) | Consumers (who depends on this) | Change risk |
|--------------------|---------------------------|---------------------------------|-------------|
| `python/canvastekk_workflow_sdk/node_execution_request.py` (`NodeExecutionRequest`, new `NodeExecutionLimits`, `DEFAULT_NODE_OUTPUT_MAX_BYTES`) | — | Every Python SDK node parses this model. `workflow_node_base.py` reads the limit in `run()`. CI's schema-stability check (`python/scripts/check_schema_stability.py`) diffs its schema | medium — a public request model gains an optional key (additive) |
| `python/canvastekk_workflow_sdk/exceptions.py` (`NodeOutputTooLargeError`) | — | `workflow_node_base.py`; every node that imports SDK exceptions; `get_http_status_for_error` (`workflow_node_app.py:650`) | low — a new class only |
| `python/canvastekk_workflow_sdk/workflow_node_base.py` (`run()` pass path, `_WIRE_ERROR_NAMES`) | 1.1, 1.2 | Every Python SDK node's `run()`; the `/execute` host (`workflow_node_app.py`, unchanged); the 23 CISA nodes on SDK 1.8.0 once CISA moves its pin | medium — a pass can now fail, and only for outputs over the limit |
| `python/canvastekk_workflow_sdk/__init__.py` (exports) | 1.1, 1.2 | `__all__` consistency tests; repos that import only explicit SDK names (CISA turns the SDK's deprecation warnings into errors) | low |
| `typescript/src/node-execution-request.ts` (`NodeExecutionRequestSchema`) | — | Every TypeScript SDK node parses requests with it (56 registered nodes on dev sit on 0.59.2) | low — an optional field |
| `python/README.md` (`NodeExecutionRequest` section) | 1.1, 2.1 | SDK readers | low |
| `python/tests/test_output_size.py`, TypeScript request schema test | the code above | CI | low |

Stated scope: the TypeScript `WorkflowNodeBase.run()` mirrors the Python one
(`validateOutputs` at `typescript/src/workflow-node-base.ts:702`) but does not
enforce the limit here. The ticket asks for the request model mirror only.
The PR body names TypeScript enforcement as an open follow-up.

## Implementation Phases

### Phase 1: The request carries the limit
- [ ] **1.1** Add `NodeExecutionLimits` (one optional integer, `node_output_max_bytes`; unknown keys ignored) and an optional `limits` field to `NodeExecutionRequest`; add the property `node_output_max_bytes` that returns the engine's value or `DEFAULT_NODE_OUTPUT_MAX_BYTES` (1,000,000); export the new names from the package.
    — **Why:** the engine's limit is a per-environment setting (CWE#1629 sends it) and older engines send none, so the request needs one place that resolves the number.
    — **Done when:** `NodeExecutionRequest(run_id="r", node_id="n").node_output_max_bytes == 1_000_000`; the same request with `limits={"node_output_max_bytes": 123456}` gives 123456; an unknown key inside `limits` does not raise; the new names import from `canvastekk_workflow_sdk`.
    — **Consumers affected:** every Python SDK node; CI's schema-stability check (additive).
- [ ] **1.2** Add `NodeOutputTooLargeError` (`error_code="OUTPUT_TOO_LARGE"`; details carry the total bytes, the limit and the largest fields) and map its wire name to `NodeOutputTooLarge` in `_WIRE_ERROR_NAMES`.
    — **Why:** the existing typed-error path in `run()` turns it into a failure response, and the wire name matches the engine's own `error_type`, so a run reader sees one vocabulary.
    — **Done when:** `_wire_error_type(NodeOutputTooLargeError("x")) == "NodeOutputTooLarge"` and the class imports from the package.
    — **Consumers affected:** `workflow_node_base.py`; exception importers.

### Phase 2: Fail an oversized output in `run()`
- [ ] **2.1** In `run()`, directly after `_validate_outputs(outputs)`, measure the outputs the way the engine does (UTF-8 length of `json.dumps(outputs, default=str)`) and raise `NodeOutputTooLargeError` when the total exceeds `request.node_output_max_bytes`. The message states the total, the limit and the three largest fields with their sizes, in the engine's wording.
    — **Why:** `run()` is the one path every caller of a Python node routes through, and checking before the upload step means a doomed output is never uploaded. Dry runs return before this point.
    — **Done when:** see 2.2.
    — **Consumers affected:** every Python SDK node's pass path; `workflow_node_app.py` needs no change.
- [ ] **2.2** Add `python/tests/test_output_size.py`: a node returning 1.1 MB fails with `error_type == "NodeOutputTooLarge"`, `error_code == "OUTPUT_TOO_LARGE"`, empty outputs, and an error naming the field and its byte size; a 0.9 MB output passes unchanged; a request limit of 5,000,000 lets the 1.1 MB output pass and one of 200 fails a 300-byte output; a dry run of the 1.1 MB node is never measured.
    — **Why:** the ticket's three behavioural criteria, each pinned by a test.
    — **Done when:** the fail tests fail before 2.1 (the oversized output passes) and pass after; the whole file is green.
    — **Consumers affected:** CI.

### Phase 3: TypeScript parity and docs
- [ ] **3.1** Add an optional `limits` object (optional integer `node_output_max_bytes`) to `NodeExecutionRequestSchema` in `typescript/src/node-execution-request.ts`, with a schema test that a payload carrying `limits` parses to the limit and a payload without it still parses.
    — **Why:** the ticket's parity criterion, so a TypeScript node can read the limit the engine sends.
    — **Done when:** the new test passes; `tsc --noEmit`, lint, vitest and the build pass; any schema snapshot the repo keeps is updated deliberately in the same commit.
    — **Consumers affected:** TypeScript SDK nodes (additive).
- [ ] **3.2** Document the key and the check in `python/README.md`: a `limits` row in the `NodeExecutionRequest` table and a short "Output size check" paragraph saying the check is best effort, that the engine stays the authority, that the SDK measures before the engine swaps file paths for `s3://` URIs so the counts can differ by a few bytes per file field, and that the TypeScript request model mirrors the key without enforcing it.
    — **Why:** the ticket's docs criterion; node authors need to know a large inline output now fails earlier.
    — **Done when:** the table has the row and the paragraph states all four facts.
    — **Consumers affected:** SDK readers.

### Phase 4: Publish the release
- [ ] **4.1** After the feature PR merges, open the release PR against `dev` with an empty commit titled `chore(release): v1.10.0`, labelled `release` and `minor`, and confirm the tag is minted and the wheel publishes.
    — **Why:** nodes can only pin a published version, and releases in this repo are not automatic on merge.
    — **Done when:** the release PR is merged, the `v1.10.0` tag exists, and the Release workflow's publish job is green.
    — **Consumers affected:** node repos that pin the SDK (CISA's lock is on 1.8.0).

## Technical Notes
- Engine measurement (`canvastekk-workflow-engine` `fastapi_app/core/validation.py:15`): `len(json.dumps(obj, default=str).encode("utf-8"))`. The SDK repeats that one line; it cannot import the engine's function.
- Engine wording on breach (`fastapi_app/temporal/activities.py`): `Node outputs (N bytes) exceed engine per-node limit (L bytes); route large payloads through file output fields (output_upload_url)`.
- `run()` converts any `NodeExecutionError` into `NodeExecutionResponse.failure(error=e.message, error_type=_wire_error_type(e), error_code=e.error_code)`, so the field sizes go in the message.
- `run()` answers a dry run before `execute()`, so the check never sees one.
- The schema-stability check treats a new optional field as additive; only breaking changes need the `major` label.
- Local gate, matching CI. Python from `python/`: `.venv/bin/ruff check canvastekk_workflow_sdk/ tests/ scripts/`, then `.venv/bin/python -m pytest`. TypeScript from `typescript/`: `npx tsc --noEmit`, `npm run lint`, `npx vitest run`, `npm run build`, `bash scripts/pack-test.sh`. CI's schema-stability comparison needs a base checkout and runs in CI. Python 3.12.3 locally (CI runs 3.12 and 3.13); Node 24.

## Dependencies
- Pairs with betekk/canvastekk-workflow-engine#1629. Neither blocks the other: without the key the request falls back to 1,000,000.
- The release (last criterion) is a second PR after this one merges: `chore(release): v1.10.0`, an empty commit, labelled `release` and `minor`. The release workflow runs on a push to `dev` and mints the tag from that title.

## Risks & Mitigation
- **A node whose inline outputs already exceed 1 MB** fails in the SDK instead of at the engine. The outcome is the same as today, earlier and with the field sizes named.
- **The two measurements differ.** The SDK sees local file paths where the engine sees `s3://` URIs, so an output that passes the SDK can still fail at the engine. The engine's check is unchanged and remains the authority; the README says so.
- **Repos that import only explicit SDK names.** The two new public names are exported through the package's explicit import and `__all__` lists, the same way `NodeOutputValidationError` is.

## Trace
