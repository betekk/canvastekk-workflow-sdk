# PLAN: fail oversized node outputs inside the SDK before returning them (SDK#308)

**Branch**: feat/308
**Issue**: https://github.com/betekk/canvastekk-workflow-sdk/issues/308
**Base**: dev

## Acceptance Criteria
- [x] A test node returning 1.1 MB fails inside the SDK, with `error_type` `NodeOutputTooLarge` and field sizes in the error.
- [x] A 0.9 MB output passes unchanged.
- [x] A limit supplied in the request is the one enforced. With none supplied, no size check runs (user decision, 2026-11-29).
- [x] The docs say this check is best effort and the engine stays the authority. The SDK measures before the engine swaps file paths for `s3://` URIs, so the two counts can differ by a few bytes per file field.
- [ ] A release is published that nodes can pin.

## Dependency & Consumer Map

| Node (file/module) | Depends on (must precede) | Consumers (who depends on this) | Change risk |
|--------------------|---------------------------|---------------------------------|-------------|
| `python/canvastekk_workflow_sdk/node_execution_request.py` (`NodeExecutionRequest`, new `NodeExecutionLimits`) | — | Every Python SDK node parses this model. `workflow_node_base.py` reads the limit in `run()`. CI's schema-stability check (`python/scripts/check_schema_stability.py`) diffs its schema | medium — a public request model gains an optional key (additive) |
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
- [x] **1.1** Add `NodeExecutionLimits` (one optional integer, `node_output_max_bytes`; unknown keys ignored) and an optional `limits` field to `NodeExecutionRequest`; add the property `node_output_max_bytes` that returns the engine's value or `DEFAULT_NODE_OUTPUT_MAX_BYTES` (1,000,000); export the new names from the package.
    — **Why:** the engine's limit is a per-environment setting, so only the engine can state it. The property is the one place `run()` reads it, and `None` means no engine stated one.
    — **Done when:** `NodeExecutionRequest(run_id="r", node_id="n").node_output_max_bytes is None`; the same request with `limits={"node_output_max_bytes": 123456}` gives 123456; an unknown key inside `limits` does not raise; the new names import from `canvastekk_workflow_sdk`.
    — **Consumers affected:** every Python SDK node; CI's schema-stability check (additive).
    — **Done:** NodeExecutionLimits (unknown keys ignored) and an optional limits field on NodeExecutionRequest; the node_output_max_bytes property returns the stated value or None; both names exported from the package; files: python/canvastekk_workflow_sdk/node_execution_request.py, python/canvastekk_workflow_sdk/__init__.py; fixes: none
- [x] **1.2** Add `NodeOutputTooLargeError` (`error_code="OUTPUT_TOO_LARGE"`; details carry the total bytes, the limit and the largest fields) and map its wire name to `NodeOutputTooLarge` in `_WIRE_ERROR_NAMES`.
    — **Why:** the existing typed-error path in `run()` turns it into a failure response, and the wire name matches the engine's own `error_type`, so a run reader sees one vocabulary.
    — **Done when:** `_wire_error_type(NodeOutputTooLargeError("x")) == "NodeOutputTooLarge"` and the class imports from the package.
    — **Consumers affected:** `workflow_node_base.py`; exception importers.
    — **Done:** NodeOutputTooLargeError with error_code OUTPUT_TOO_LARGE and details for total, limit and largest fields; wire name NodeOutputTooLarge; files: python/canvastekk_workflow_sdk/exceptions.py, python/canvastekk_workflow_sdk/workflow_node_base.py, python/canvastekk_workflow_sdk/__init__.py; fixes: none

### Phase 2: Fail an oversized output in `run()`
- [x] **2.1** In `run()`, directly after `_validate_outputs(outputs)`, measure the outputs the way the engine does (UTF-8 length of `json.dumps(outputs, default=str)`) and raise `NodeOutputTooLargeError` when `request.node_output_max_bytes` is not `None` and the total exceeds it. With no stated limit the outputs pass as before. The message states the total, the limit and the three largest fields with their sizes, in the engine's wording.
    — **Why:** `run()` is the one path every caller of a Python node routes through, and checking before the upload step means a doomed output is never uploaded. Dry runs return before this point.
    — **Done when:** see 2.2.
    — **Consumers affected:** every Python SDK node's pass path; `workflow_node_app.py` needs no change.
    — **Done:** _check_output_size called in run() directly after _validate_outputs; measures as the engine does, raises with the engine's wording and names the three largest fields, returns at once when no limit is stated; files: python/canvastekk_workflow_sdk/workflow_node_base.py; fixes: none
- [x] **2.2** Add `python/tests/test_output_size.py`: a node returning 1.1 MB fails with `error_type == "NodeOutputTooLarge"`, `error_code == "OUTPUT_TOO_LARGE"`, empty outputs, and an error naming the field and its byte size; a 0.9 MB output passes unchanged; a request limit of 5,000,000 lets the 1.1 MB output pass and one of 200 fails a 300-byte output; the 1.1 MB output passes when the request states no limit; a dry run of the 1.1 MB node is never measured.
    — **Why:** the ticket's three behavioural criteria, each pinned by a test.
    — **Done when:** the fail tests fail before 2.1 (the oversized output passes) and pass after; the whole file is green.
    — **Consumers affected:** CI.
    — **Done:** python/tests/test_output_size.py with 9 tests: 1.1 MB fails with error_type NodeOutputTooLarge, error_code and the field size; 0.9 MB passes unchanged; the stated limit is the one enforced (5,000,000 passes, 200 fails); no stated limit runs no check; a dry run is never measured; the error's wire name and details; red before the code (ImportError), green after; files: python/tests/test_output_size.py; fixes: the test manifest moved to the slug=/name= construction to clear an SDK deprecation warning

### Phase 3: TypeScript parity and docs
- [x] **3.1** Add an optional `limits` object (optional integer `node_output_max_bytes`) to `NodeExecutionRequestSchema` in `typescript/src/node-execution-request.ts`, with a schema test that a payload carrying `limits` parses to the limit and a payload without it still parses.
    — **Why:** the ticket's parity criterion, so a TypeScript node can read the limit the engine sends.
    — **Done when:** the new test passes; `tsc --noEmit`, lint, vitest and the build pass; any schema snapshot the repo keeps is updated deliberately in the same commit.
    — **Consumers affected:** TypeScript SDK nodes (additive).
    — **Done:** NodeExecutionLimitsSchema and an optional limits field on NodeExecutionRequestSchema, exported with its type; two tests; files: typescript/src/node-execution-request.ts, typescript/src/index.ts, typescript/tests/request.test.ts; fixes: none
- [x] **3.2** Document the key and the check in `python/README.md`: a `limits` row in the `NodeExecutionRequest` table and a short "Output size check" paragraph saying the check runs only when the engine states a limit, that it is best effort and the engine stays the authority, that the SDK measures before the engine swaps file paths for `s3://` URIs so the counts can differ by a few bytes per file field, and that the TypeScript request model mirrors the key without enforcing it.
    — **Why:** the ticket's docs criterion; node authors need to know a large inline output now fails earlier.
    — **Done when:** the table has the row and the paragraph states all five facts.
    — **Consumers affected:** SDK readers.
    — **Done:** a limits row in both README request tables, the key in the Python example, and an Output size check section stating the five facts; files: python/README.md, typescript/README.md; fixes: none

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
- Pairs with betekk/canvastekk-workflow-engine#1629 (merged 2026-11-29). Neither blocks the other: without the key the SDK runs no check. There is deliberately no fallback (user decision, 2026-11-29): `run()` is shared by the engine's direct proxy endpoint, the finding-statements service, local runs and the testing harness, none of which sends `limits`, and a default would make them fail on outputs over 1 MB where nothing checks size today.
- The release (last criterion) is a second PR after this one merges: `chore(release): v1.10.0`, an empty commit, labelled `release` and `minor`. The release workflow runs on a push to `dev` and mints the tag from that title.

## Risks & Mitigation
- **A node whose inline outputs already exceed 1 MB** fails in the SDK instead of at the engine, once the engine states the limit. The outcome is the same as today, earlier and with the field sizes named.
- **The two measurements differ.** The SDK sees local file paths where the engine sees `s3://` URIs, so an output that passes the SDK can still fail at the engine. The engine's check is unchanged and remains the authority; the README says so.
- **Repos that import only explicit SDK names.** The two new public names are exported through the package's explicit import and `__all__` lists, the same way `NodeOutputValidationError` is.

## Trace
LOG gate plan: Phases 1 to 3 were implemented before the first commit. The light per-phase evidence is the scoped runs (python tests/test_output_size.py with ruff, typescript tsc with tests/request.test.ts); one full gate on the final tree is the exit gate
LOG requirements gap (Mode R, round 1): the ticket's 1,000,000 fallback would enforce the limit on every run() call, including the direct proxy, local runs and the testing harness. User decision: the SDK checks only when the engine states a limit; ticket and PLAN reworded
GATE 9c29c7e tier=full lint=t typecheck=t build=t unit=t e2e=n.a — exit gate on 9c29c7e's tree (gated implementation SHA; later commits are docs-only); python ruff check + pytest (1394 passed, 54 warnings in 104.95s (0:01:44)); typescript lint, tsc, vitest (581 tests), build and pack test
