# PLAN: The upload docs name `cds_multipart_upload.py`, the module that exists

**Branch**: feat/434
**Issue**: https://github.com/betekk/canvastekk-workflow-sdk/issues/434
**Base**: dev

## Acceptance Criteria

From ticket #434 and the wave 3 brief:

- [x] AC1: Both docstrings in `node_output_uploads.py` name `cds_multipart_upload.py` / `cds_multipart_upload.upload_via_cds_multipart_session`.
- [x] AC2: No other doc, docstring or comment in `python/` or `typescript/` names a nonexistent multipart module (checked with a search whose pattern finds the two lines on the unmodified tree).
- [x] AC3: No code behaviour change; Python suite and lint pass.
- AC4 (wave 3 brief; not a checkbox, because it can only become true once the PR exists — met at Step 10a): the PR carries the `patch` label and never `release`.

## Dependency & Consumer Map

| Node (file/module) | Depends on (must precede) | Consumers (who depends on this) | Change risk |
|---------------------|---------------------------|---------------------------------|-------------|
| `python/canvastekk_workflow_sdk/node_output_uploads.py` (docstring of `NodeOutputUploadSession`, `:25-39`; docstring of `NodeOutputS3PresignedUploader`, `:125-133`) | — | `cds_multipart_upload.py:38` imports the session model; `workflow_node_app.py:176` calls the default uploader; readers of the docstrings | low — text inside two docstrings |
| `typescript/src/cds-multipart-upload.ts` (header comment, from `:8`) | — | `typescript/src/index.ts:110` and `typescript/src/node-output-uploads.ts:4` import the function; readers of the source | low — one comment line |
| `python/canvastekk_workflow_sdk/data/skills/canvastekk-node-patterns/SKILL.md` (`:1103`, last sentence of "Upload target: `NodeOutputUploadSession`", from `:1085`) | — | the wheel (`python/pyproject.toml:25-27` packages `data/**/*`); `python/tests/test_bundled_skill_routing.py:20-21` and `python/tests/test_cli_init.py:21` read this directory; the `skill-mirror-guard` job in `ci-python.yml` | low — one sentence; it ships with the next wheel |
| `.agents/skills/canvastekk-node-patterns/SKILL.md` (`:1103`) | the bundled copy, edited in the same commit | agents working in this repository; the npx installer (`installer/init.mjs:4`); the `skill-mirror-guard` job (`diff -r`) | low — the same sentence |

Cross-module consumers: **no**. Every consumer reads code or another section. The change is text inside two docstrings, one header comment and one sentence, and no executable line changes (1.3).

Classified, deliberately unchanged:

- `python/tests/test_rename_aliases.py:34` and `typescript/tests/rename-aliases.test.ts:28`: the removed-alias guards (ADR 0001, #271 and #272) quote the removed module paths on purpose and fail if one resolves. They are test code, not doc (AGENTS.md R1: never "fixed").
- `python/canvastekk_workflow_sdk/cds_multipart_upload.py:3`: names the file this module was ported from in `canvastekk-workflow-nodes` (it exists there today, at `apps/python/_shared/cds_multipart.py`). A provenance note about another repository, not a pointer to an SDK module; the AC2 search does not list it.
- Outside AC2's paths: `README.md:639` carries the same stale pointer and is reported to the orchestrator, because the READMEs are #433's lane; `docs/adr/0001-explicit-node-naming.md:99` is the rename table itself; `docs/temp-lane-node-contract.md:15` and 36 lines under `PLANS/` are records of work at the time.
- Stale pointers to other renamed modules, found beside the fixed lines. They are not multipart modules, so they are outside this ticket and are reported, not edited: `node_output_uploads.py:130` and `:145` name the router module by its former name (`workflow_node_app.py` today, where `UPLOAD_FAILED` is set at `:476`); `typescript/src/node-output-uploads.ts:19` names the session model and its module by their former names.
- `auth/`, both READMEs, `docs/EXTERNAL-AUTHOR-GUIDE.md` and the `canvastekk-workflow-sdk-assistant` skill: #433's files. No file is shared with this PLAN.

## Implementation Phases

### Phase 1: The upload docs name the module that exists

- [x] **1.1** In `python/canvastekk_workflow_sdk/node_output_uploads.py`, make the `NodeOutputUploadSession` docstring (`:33`) send readers to `cds_multipart_upload.py` and the `NodeOutputS3PresignedUploader` docstring (`:128`) name `cds_multipart_upload.upload_via_cds_multipart_session`
    — **Why:** AC1 — both docstrings name the module by its ADR 0001 former name, which no file carries; `:159` of the same file imports the function from the real module, so the docstring and the code disagree
    — **Done when:** the AC2 search (Technical Notes) on `origin/dev` lists `:33` and `:128` of this file, and on the staged tree lists neither; the staged hunks of this file change docstring lines only (1.3's comparison)
    — **Consumers affected:** readers of the SDK docstrings; nothing executable (`workflow_node_app.py:176`, `cds_multipart_upload.py:38`)
    — **Done:** both docstrings name the real module (`:33` the file, `:128` the dotted function; the second sentence re-wrapped to the file's docstring width); the AC2 search on `origin/dev` lists `:33` and `:128`, and on the staged tree lists neither; files: python/canvastekk_workflow_sdk/node_output_uploads.py; fixes: none

- [x] **1.2** Fix the two other docs the AC2 search lists on `origin/dev`: the header comment of `typescript/src/cds-multipart-upload.ts` (`:11`) and the last sentence of the "Upload target" section in `python/canvastekk_workflow_sdk/data/skills/canvastekk-node-patterns/SKILL.md` (`:1103`), each naming the module by its real name; the skill's `.agents/skills/` mirror gets the same edit
    — **Why:** AC2 — "no other doc, docstring or comment in `python/` or `typescript/` names a nonexistent multipart module". The search that finds the two ticket lines also finds these two, so the criterion cannot pass while they stand. The mirror changes in the same edit because the `skill-mirror-guard` job (`diff -r`) fails when the two copies differ. The skill sentence names two modules by their former names; both are corrected, because the sentence would otherwise point at one real file and one missing file
    — **Done when:** the AC2 search on the staged tree over `python/` and `typescript/` lists exactly two lines, `python/tests/test_rename_aliases.py:34` and `typescript/tests/rename-aliases.test.ts:28`, and `diff -r .agents/skills python/canvastekk_workflow_sdk/data/skills` prints nothing
    — **Consumers affected:** readers of the TypeScript source; whoever installs the bundled skill (the wheel's `data/skills/`, the npx installer's `.agents/skills/`); the `skill-mirror-guard` job
    — **Done:** the header comment and the skill sentence name the real module, and the skill's two copies are byte-identical; the AC2 search on the staged tree lists only `test_rename_aliases.py:34` and `rename-aliases.test.ts:28`, and nothing once tests are excluded (46 lines repository-wide on `origin/dev`, 41 on the staged tree: the five removed are the five fixed); `diff -r` prints nothing; files: typescript/src/cds-multipart-upload.ts, python/canvastekk_workflow_sdk/data/skills/canvastekk-node-patterns/SKILL.md, .agents/skills/canvastekk-node-patterns/SKILL.md; fixes: none

- [x] **1.3** Show the change is text-only: compare each edited source file with `origin/dev` with docstrings and comments removed
    — **Why:** AC3 — "no code behaviour change". A diff read by eye is not a check. A docstring-stripped abstract-syntax-tree comparison (Python) and a comment-stripped transpile (TypeScript) each answer it mechanically
    — **Done when:** the AST dump of `node_output_uploads.py` with docstrings removed and the transpiler output of `cds-multipart-upload.ts` with comments removed are each identical between `origin/dev` and the staged tree, and the negative control (one identifier renamed in a scratch copy of each file) reports a difference for both
    — **Consumers affected:** none (verification only; the comparison scripts stay in scratch and are not committed)
    — **Done:** `origin/dev` and the staged tree are identical for both files with docstrings and comments removed, and each comparator reports DIFFERENT on its negative control; files: none (the comparison scripts stay in `.venv-scratch/cmp/`, ignored); fixes: the first Python control was not a control — its `sed` named a token the file does not contain (`os.getsize` for `os.path.getsize`), so the copy differed by zero lines and its IDENTICAL result proved nothing; the control was corrected and the six checks re-run before the result was read

## Technical Notes

- The old names are ADR 0001 rename rows (`docs/adr/0001-explicit-node-naming.md:92`, `:98`, `:99`): the router, uploads and multipart modules were renamed in #271 and the old paths removed in #272. These docs kept the former names.
- **AC2 search.** It finds the bare token `multipart` used as a module: followed by a dot and a name (a file extension or an attribute), or preceded by a dot as the last segment of a dotted path. ERE for `git grep -nE`, over tracked files only (AGENTS.md R1), scoped `-- python typescript`:

  ```
  (^|[^A-Za-z0-9_])multipart\.[A-Za-z_]|[.]multipart([^A-Za-z0-9_]|$)
  ```

- **Unmodified tree** (`origin/dev` = `ef8a77b`). Ticket scope: 6 lines in 5 files — the bundled skill `:1103`; `node_output_uploads.py:33` and `:128`, the two the ticket names; `test_rename_aliases.py:34`; `cds-multipart-upload.ts:11`; `rename-aliases.test.ts:28`. Whole repository: 46 lines; the 40 outside the ticket's scope are the mirror `:1103`, `README.md:639`, ADR 0001 `:99`, `docs/temp-lane-node-contract.md:15` and 36 lines under `PLANS/`.
- **The pattern is not too narrow.** A census of every tracked token in `python/` and `typescript/` that contains the word (`git grep -i -hoE '[A-Za-z0-9_./-]*multipart[A-Za-z0-9_./-]*' -- python typescript | sort -u`) lists 23. Besides real imports and function names, test names, a temporary-directory prefix, the PyPI package `python-multipart` and the wire literals `multipart-upload-session`, `multipart-upload-capability`, `multipart-upload-unknown` and `multipart-session`, the only names of a module called `multipart` are the four the search lists: the file name, the dotted function, and the two removed paths the guards quote.
- **No guard is added, on purpose.** The ticket asks for a doc fix under the `patch` label. A test that resolves every module named in a docstring against the tree is a general guard and belongs to its own ticket.
- **Gate commands** are the CI ones, run through `poetry run` in Python. Python (`ci-python.yml`, cwd `python/`): `poetry install --no-interaction -E fastapi`; `ruff check canvastekk_workflow_sdk/ tests/ scripts/`; `pytest --cov=canvastekk_workflow_sdk --cov-report=term-missing --cov-report=xml`; `pytest ../examples/echo_node/tests` (the PR-only `echo-node-tests` job, which fires on `python/**`); plus `poetry build` and, from the repository root, the `skill-mirror-guard` job's `diff -r .agents/skills python/canvastekk_workflow_sdk/data/skills`. TypeScript (`ci-typescript.yml`, cwd `typescript/`): `npm ci --legacy-peer-deps`; `npx tsc --noEmit`; `npm run lint`; `npm run build`; `bash scripts/pack-test.sh`; `npx vitest run --coverage`; and the package script `npm run typecheck:tests` (AGENTS.md R4; #417 ran it too). `ruff format --check` is not a gate here (`docs/runbooks.md`, 2026-12-06). E2E: no Playwright in this repository.

## Trace

LOG Step 5 (re-validation, worktree at `ef8a77b` = `origin/dev`): the ticket's two lines are on the base as described (`node_output_uploads.py:33`, `:128`; the real import at `:159`); the target is a change target and is undelivered. Delta from the ticket text: the AC2 search lists two more docs inside the ticket's scope (step 1.2).
LOG CodeGraph init soft-skipped: the CLI refuses a directory that is a parent of the throwaway `HOME` the brief requires (`git grep` fallback; AGENTS.md R1 names `git grep` for sweeps).
LOG AC2 search, unmodified tree (`origin/dev` `ef8a77b`): 6 lines in `python/` + `typescript/` (the two ticket lines, two more docs, two removed-alias fixtures); 46 lines repository-wide.
LOG Step 7 triage: zero reviewers selected. Architecture review not run — no executable line changes, and every consumer in the map imports code rather than the edited text. UI/UX review not run — no frontend signal.
LOG requirements detection gate: interrogation route (zero-reviewer rule), round 1 of 2, answered in-session from the ticket text and AGENTS.md R1; none needed the owner. (1) The AC2 search lists two docs beyond the ticket's two lines: fixed (step 1.2), because AC2's end state is "no other doc, docstring or comment in `python/` or `typescript/`". (2) The two removed-alias fixtures and the provenance note: not docs naming an SDK module; a guard fixture is listed and never "fixed" (R1). (3) The stale pointers to other renamed modules and `README.md:639`: outside the ticket, reported to the orchestrator, not edited.
LOG Phase 1: full gate — the ticket exit gate, which runs full unconditionally whatever the phase touched.
LOG gate attempt 1 (pre-commit tree `ee8028f` + Phase 1; one-minute load 140 on 24 cores): lint, typecheck and build green (Ruff "All checks passed!", ESLint, both `tsc` runs and the skill-mirror `diff -r` silent; Poetry sdist and wheel; three tsup builds; pack-test). Python: 2,767 passed in 514.79 s, and the echo-node example 7 passed. TypeScript: 1,742 passed and `typescript/tests/output-size.test.ts:89` timed out at 5,000 ms (it ran 9.5 s). That is the case `docs/runbooks.md` records on 2026-12-06 — the same test, the same line, host oversubscription.
LOG fix-on-fail 1 of 3, no tree change. Box, not tree: the four staged files hash the same as before the gate; the branch changes one comment line under `typescript/`; the test file alone passes (15 passed, 1.7 s) at a load of 100. The runbook's wait (one-minute load below 50, polled every 20 s) closed at 240 s with no dip, and the unchanged command on the unchanged tree then gave the same result (1,742 passed; the same test at 14.7 s; load 109). Stopped there: the load is self-hosted CI runners and other sessions, and a third run adds load without changing the result. Every test passed on this tree: 1,742 inside the full suite, and that file's 15 alone.
LOG TypeScript unit axis, recorded as it happened: taken as green under the wave 3 brief (a timeout failure is host load; re-run only that test before concluding anything), with the full run's one timeout stated in the memo line. PR CI is the unconditional re-run. Raised to the orchestrator first in the run report.
GATE pre-commit-tree(ee8028f+phase1) tier=full lint=t(py ruff, CI paths; ts eslint; skill mirrors, `diff -r`) typecheck=t(ts tsc --noEmit, source and tests; this repository has no Python typecheck gate) build=t(poetry sdist + wheel; ts npm run build, three tsup passes; pack-test) unit=t(py 2767 passed + echo-node 7 passed; ts vitest 1742 passed, 1 host-load timeout at tests/output-size.test.ts:89 in each of two full runs, that file alone 15 passed — see the LOG lines above) e2e=n.a

## Dependencies

None. `blocked-by:` none. No file is shared with #433.

## Risks & Mitigation

- Risk: the host is overloaded (one-minute load 157 on 24 cores at authoring time) and times out a TypeScript test. Mitigation (`docs/runbooks.md`, 2026-12-06; wave 3 brief): run each suite once on the final tree, confirm the box rather than the tree (the test passes alone), re-run only that test, never raise a timeout.
- Risk: a reader on an older installed copy sees a module name it does not have. The name has been the module's since the ADR 0001 rename, so only copies older than that are affected, and those do not have the bundled sentence in its current form either.
- Risk: a `patch`-labelled merge does not publish by itself (README, "Cutting a release"); publishing is the owner's call.
