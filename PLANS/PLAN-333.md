# PLAN: registry-convergence drains every active version of a removed slug

**Branch**: feat/333
**Issue**: https://github.com/betekk/canvastekk-workflow-sdk/issues/333
**Base**: dev

## Acceptance Criteria
- [x] One run retires every active version of a removed slug; the log lists each version.
- [x] The loop stops at the bound and reports what remains instead of looping forever.
- [x] A slug with no candidates behaves as today (no extra registry calls beyond the re-check).

## Dependency & Consumer Map

| Node (file/module) | Depends on (must precede) | Consumers (who depends on this) | Change risk |
|--------------------|---------------------------|---------------------------------|-------------|
| `python/canvastekk_workflow_sdk/workflow_node_registry_convergence.py` (`converge()` loop around fetch → compute → drain; `drained:` line carries the version; `DRAIN_ROUNDS` bound) | nothing | the `registry-convergence` CLI, called from consumers' `register-command` (point-cloud-app `register.sh`; the DA-3070/3071/3084 lineage) | Low: with no candidate the run makes the same single list call and prints the same summary line; `assert_staged` keeps its filtered input |
| `python/tests/test_convergence.py` (`TestConverge` over a stateful fake registry) | the module | CI | None |
| `python/README.md` or `docs/` where the command is described (loop semantics, the bound) | the module | readers | None |

No schema, manifest or TypeScript change; the SDK's minor bump follows from the `feat` commit.

## Implementation Phases

### Phase 1: Loop the drain until the registry has no candidate left
- [x] **1.1** Add `converge()` and route `main()` through it: fetch actives, compute candidates, print the summary line, drain, repeat until no candidate; stop with `::error::` naming what is still active after `DRAIN_ROUNDS` rounds; a dry run makes exactly one pass. `drain()` prints `drained: <name> <version>` when the record carries a version
    — **Why:** the list endpoint returns only each node's latest revision (`all_versions` is never set) and the engine's by-name retire soft-deletes that one version and promotes the next, so one run retired one version and a four-version slug needed four deploy runs (#521).
    — **Done when:** `converge()` on a fake registry holding three active versions of a removed slug issues three by-name deletes, prints three `drained: <name> <version>` lines and ends on `drain candidates: 0`; with no candidate it makes one list call; a registry whose retire never takes effect stops at the bound with a non-zero exit and the name in the error line (all in `TestConverge`).
    — **Consumers affected:** every consumer's `register-command` that calls `registry-convergence`; the bound is 25 rounds (the combined floor node lists 8 active versions on dev today).
    — **Done:** `converge()` added and `main()` routed through it (the one-shot fetch removed, so the no-candidate case still makes exactly one list call); `drained: <name> <version>` when the record carries a version. TestConverge (4) and TestMain (1) over a stateful fake registry: three versions take three by-name deletes and end on `drain candidates: 0`; no candidate is one list call; a dry run is one pass; a retire that never takes effect stops after 25 deletes with exit 1 and names the slug. files: python/canvastekk_workflow_sdk/workflow_node_registry_convergence.py, python/tests/test_convergence.py; fixes: the fake keyed versions by slug where the delete path uses the registry name; a leftover one-shot `fetch_actives` in `main()`; the bound assertion hardcoded 25
- [x] **1.2** Describe the loop and the bound where the command is documented
    — **Why:** the docstring and the reader-facing doc still say one drain pass.
    — **Done when:** the module docstring and the command's doc state the round-per-version behaviour and the bound.
    — **Consumers affected:** readers.
    — **Done:** module docstring (also the CLI help text, argparse `description=__doc__`) states the round-per-version behaviour, the bound and the dry-run pass; there is no separate reader-facing page for the command (only a one-line usage in `__main__.py`); files: the module; fixes: none

## Dependencies
- Release: the `Release` workflow tags `dev` pushes from conventional commits and publishes the wheel from the tag; this PR's `feat` commit with the `minor` label yields v1.13.0.
- Adoption: point-cloud-app pins the wheel in `apps/python/pyproject.toml` and in `.github/scripts/deploy/register.sh`; moving to v1.13.0 (from 1.11.0) is a consumer PR, filed as a follow-up under the same epic.

## Risks & Mitigations
| Risk | Mitigation |
|---|---|
| A retire that never takes effect loops forever | `DRAIN_ROUNDS` bounds the loop; the run then exits non-zero and names what remains |
| Consumers grep the single `drain candidates:` line | The line keeps its text and is printed once per round; the last one is the post-drain truth |
| The bound is reached on a slug with more versions than rounds | The error names the slug; re-running the deploy continues the drain |

## Trace
LOG 2026-12-02 Step 7: architecture review selected by the cross-module map (module -> CLI consumers) but `architecture-review-skill` is not installed here; skipped with this note.
LOG 2026-12-02 Step 9 review (inline, origin/dev...feat/333): 0 Critical, 0 Major, 1 Minor fixed before commit (a hardcoded bound in a test). Direct-caller coverage complete: `converge` is called by `main()` only; `main` by `__main__.py` unchanged; `drain` by `converge` and the tests. PLAN atomicity not checked here.
GATE f032caa tier=full lint=t typecheck=- build=- unit=t e2e=n.a
LOG 2026-12-02 Exit gate on f032caa (the ci-python.yml job, run locally): ruff check on canvastekk_workflow_sdk/, tests/ and scripts/ clean; pytest 1509 passed (1504 on dev + 5). typecheck and build: the Python CI job has none. e2e: n.a. TypeScript untouched.
