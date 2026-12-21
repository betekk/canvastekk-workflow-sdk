# PLAN: Send the real suffix for multi-format scalar outputs

**Branch**: feat/409

**Issue**: https://github.com/betekk/canvastekk-workflow-sdk/issues/409

**Base**: dev

## Acceptance Criteria

- [ ] Python and TypeScript SDKs send the real suffix for multi-format scalar outputs and upload to the key the engine returns; a test with a node writing `.laz` for a `[".las", ".laz"]` output fails on the current SDK.
- [ ] Single-format scalar and array uploads are unchanged (existing tests pass untouched).
- [ ] Against an engine without the contract, the SDK still uploads as today (no error).
- [ ] A minor release is published with both SDKs at parity.

## Dependency & Consumer Map

| Node (file/module) | Depends on (must precede) | Consumers (who depends on this) | Change risk |
|---|---|---|---|
| `python/canvastekk_workflow_sdk/node_output_uploads.py` (descriptor field, suffix choice) | The engine contract merged in canvastekk-workflow-engine#2251 | `node_execution_request.py` parses `output_upload_url` into this model; `__init__.py` exports it; `tests/test_multipart_uploads.py`, `tests/test_uploads.py`, `tests/test_rename_map.py` | medium |
| `python/canvastekk_workflow_sdk/cds_multipart_upload.py` (initiate, control calls, returned key) | The descriptor field | `node_output_uploads.py`, `tests/test_multipart_uploads.py` | medium |
| `typescript/src/node-output-uploads.ts` (schema field, suffix choice) | The engine contract merged in canvastekk-workflow-engine#2251 | `node-execution-request.ts` parses `output_upload_url` with the schema; `index.ts` exports the type; `tests/multipart.test.ts`, `tests/uploads.test.ts`, `tests/request.test.ts`; the type is public, so a fixture listed in `tsconfig.tests.json` pins it | medium |
| `typescript/src/cds-multipart-upload.ts` | The schema field | `node-output-uploads.ts`, `tests/multipart.test.ts` | medium |
| `python/README.md`, `typescript/README.md`, the bundled `canvastekk-node-patterns` skill and its `.agents/skills/` mirror (rule R2) | The behaviour above | Node authors; the `skill-mirror-guard` CI job holds the two skill copies equal | low |
| `docs/decisions.md` | The behaviour above | Later SDK work on upload contracts | low |
| The release pull request (`release/vX.Y.Z`, labelled `release` and `minor`) | Everything above merged to `dev` | PyPI and npm consumers; canvastekk-point-cloud-app#685 | high |

## Implementation Phases

### Phase 1: Send, document and release the suffix

- [x] **1.1** Add the suffix to the Python descriptor and multipart client.
    — **Why:** A node's file for a multi-format output is uploaded before the engine sees the result, so the suffix has to travel with the upload. Python is one of the two runtimes the release must keep at parity.
    — **Done when:** A node that writes `.laz` for an output whose descriptor advertises `[".las", ".laz"]` sends `suffix: ".laz"` on initiate on both contracts, repeats it on complete, abort and status only for a capability, and the upload helper returns the engine's `s3_uri`; a descriptor without the field, or a local extension the descriptor does not advertise, sends no `suffix` anywhere; the existing array and single-file tests pass unchanged; each new case, the uploader-level ones in `python/tests/test_uploads.py` and the per-contract ones in `python/tests/test_multipart_uploads.py`, fails on `36545d0`.
    — **Consumers affected:** `node_execution_request.py` parsing, every Python node that uploads a multi-format scalar output, `tests/test_multipart_uploads.py`.
    — **Done:** Descriptor field, suffix choice and multipart-client threading in Python; the uploader keeps its earlier call shape unless a suffix is declared, and the client returns the completion's s3_uri; files: python/canvastekk_workflow_sdk/node_output_uploads.py, python/canvastekk_workflow_sdk/cds_multipart_upload.py, python/tests/test_uploads.py, python/tests/test_multipart_uploads.py; fixes: the uploader first passed suffix=None on every call, which the existing exact-call pin refused, so the keyword now rides only a declared suffix.
- [x] **1.2** Mirror the suffix in the TypeScript descriptor and multipart client.
    — **Why:** The release promises parity, and a TypeScript node takes the same decision from the same descriptor field.
    — **Done when:** The same cases pass in `typescript/tests/multipart.test.ts` and `typescript/tests/uploads.test.ts`; a type fixture listed in `tsconfig.tests.json` pins `scalar_suffixes` on the public descriptor type; `tsc --noEmit`, the fixtures typecheck and `npm run build` pass; the new cases fail on `36545d0`.
    — **Consumers affected:** `node-execution-request.ts` parsing, every TypeScript node that uploads a multi-format scalar output, `typescript/tests/multipart.test.ts`.
    — **Done:** The schema field, the suffix choice and the client threading in TypeScript, a type fixture listed in tsconfig.tests.json, and the client tests; files: typescript/src/node-output-uploads.ts, typescript/src/cds-multipart-upload.ts, typescript/tests/multipart.test.ts, typescript/tests/uploads.test.ts, typescript/tests/node-output-upload-session-fixture.ts, typescript/tsconfig.tests.json; fixes: the client aborts on two sites, and the first still sent no suffix, which the capability abort test caught.
- [x] **1.3** Move the documentation with the behaviour.
    — **Why:** Rule R2 of this repository: an SDK behaviour change sweeps the READMEs and the bundled skills in the same change.
    — **Done when:** The upload sections of `python/README.md` and `typescript/README.md` and both copies of the node-patterns skill say when the SDK sends a suffix and that node code needs no change; `diff -r .agents/skills python/canvastekk_workflow_sdk/data/skills` prints nothing; a dated decision sits at the top of `docs/decisions.md`.
    — **Consumers affected:** Node authors who read the READMEs or load the skill; the `skill-mirror-guard` CI job.
    — **Done:** The upload sections of both READMEs, both copies of the node-patterns skill and a decision entry at the top of docs/decisions.md; files: python/README.md, typescript/README.md, python/canvastekk_workflow_sdk/data/skills/canvastekk-node-patterns/SKILL.md, .agents/skills/canvastekk-node-patterns/SKILL.md, docs/decisions.md; fixes: one existing sentence no longer held against the merged engine contract (a repeated legacy initiate resumes instead of always answering 409), so it was corrected.
- [ ] **1.4** Cut the minor release.
    — **Why:** Node hosts take the SDK by version, so the change reaches them only through a published release; canvastekk-point-cloud-app#685 waits for its tag.
    — **Done when:** The feature pull request is squash-merged to `dev`; a release pull request labelled `release` and `minor` is merged; the `Release` run on that merge is `completed success`; the tag `vX.Y.Z` sits on that merge commit with a GitHub Release that carries the wheel and the npm tarball.
    — **Consumers affected:** PyPI and npm consumers; canvastekk-point-cloud-app#685.

## Technical Notes

- The contract, read from the engine's merged source (`fastapi_app/api/node_upload_sessions.py`, `core/upload_capability.py`, `core/upload_sessions.py` on its `dev`): a multi-format scalar descriptor advertises `scalar_suffixes`, a list of lowercase dot-prefixed extensions; `initiate` accepts an optional `suffix`; a capability repeats it in the `complete` and `abort` bodies and as the `suffix` query parameter of `status`; the engine lowercases it and answers 400 for anything outside the advertised list; `complete` answers with `s3_uri`.
- The SDK sends a suffix only when the descriptor carries `scalar_suffixes` and the local file's lowercased extension is one of them. Any other file uploads as today, to the key the engine minted before the run. The derivation reuses the array element's helper, which already applies the engine's suffix rule.
- The descriptor models ignore unknown fields (pydantic's default on `NodeOutputUploadSession`, zod's object stripping), so an SDK released before this change keeps working against the newer engine.
- The multipart helper returns the `s3_uri` of the completion response. That is the key the engine reports for the suffix; node results still carry the local path, as the engine's decision records.
- No interface member widens: `NodeOutputUploader.uploadFile` keeps its parameters, and the suffix is chosen inside from the target and the path.
- A release is cut only by merging a release pull request labelled `release` plus a bump size (README, "Cutting a release"); a merge to `dev` without that label never releases. The release notes are the pull request titles.
- CI runs, for Python, `ruff check canvastekk_workflow_sdk/ tests/ scripts/` and `pytest --cov`; for TypeScript, `tsc --noEmit`, `eslint src/ tests/`, `vitest run --coverage`, `npm run build` and `scripts/pack-test.sh`. A test file under `typescript/tests/` is typechecked by no gate (rule R4), so an edited one is checked explicitly.

## Dependencies

canvastekk-workflow-engine#2100 is merged (pull request #2251, squash `356a72713`) and its Deploy to dev succeeded (`Deploy` run 50708429982, engine v18.3.0). canvastekk-point-cloud-app#685 starts after this ticket's release tag is published.

## Risks & Mitigation

- A suffix the engine does not advertise is a 400 at initiate, which fails the node's upload. The SDK sends one only for an advertised extension and otherwise stays on today's path.
- Two runtimes can drift. The same cases run in both test suites and read the same descriptor field.
- An unlabelled merge releases nothing and a mislabelled one releases the wrong size. The release pull request carries both labels before it is merged, and the tag is read back from the merge commit.

## Trace

- LOG Architecture review (inline, on the PLAN before implementation): the map and all four steps are well formed and ordered. Consumer traversal with CodeGraph found one consumer the map had asserted rather than listed, `typescript/tests/uploads.test.ts`, which exercises the uploader on the wire; the map now names it, and the ticket's own criterion test lives beside the array tests in both uploader suites. No new import edge: each runtime derives the suffix with the helper it already uses for array elements. One wire field moves in two runtimes by design, because the release promises parity.
- LOG Baseline on `36545d0` before any change: every CI command green in the worktree's own environments (2769 pytest, 1744 vitest, build, pack smoke).
- LOG Red on `36545d0`, with the copy under test proven: Python 8 failed and 1 passed (the package resolved from the detached base tree and its descriptor lacks the field); TypeScript 6 failed and 2 passed (the base sources, zero occurrences of the field). Every pass is a control for unchanged behaviour.
- LOG Code review (inline): direct callers of every changed symbol inspected in both languages, including the request parsers, the import-freeze oracle and the request-parse test. Two fixes before commit: the Python uploader passed `suffix=None` on every call, which an existing exact-call pin refused, so the keyword now rides only a declared suffix; the TypeScript client aborts at two sites and the first still sent no suffix, which the capability abort test caught. The strict typecheck of the edited test files adds no finding (2 and 10 pre-existing, unchanged). Observed, not changed: that double abort on the incomplete path predates this ticket.
- LOG Full gate, anchors: a wire contract in two runtimes, a public TypeScript type, and the ticket exit gate.
- GATE 11474b17e tier=full lint=t typecheck=t build=t unit=t e2e=n.a (ruff and eslint clean, tsc and the fixtures typecheck clean, pytest 2778 passed at 91% coverage, vitest 1753 passed at 91.68% statements, `npm run build` with three `dts` passes, `scripts/pack-test.sh` in both module formats).
- LOG The first exit-gate attempt timed out one TypeScript test, `tests/output-size.test.ts:89`, at 5 s with the one-minute load at 45; the runbook names that test under host load. No diff lies under it, and alone on the same tree it passes (15 passed in 1.3 s). After a 140 s wait the load read 48.9 and the unchanged TypeScript gate ran green on the unchanged tree.
- LOG Step 1.4 completes through the repository's release pull request, which is merged after this branch; its boxes are ticked nowhere in this file because the release is cut by that very merge and `dev` takes changes only through pull requests. The release evidence belongs to the run report.
