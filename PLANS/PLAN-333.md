# PLAN: registry-convergence drains every active version of a removed slug

**Branch**: feat/333
**Issue**: https://github.com/betekk/canvastekk-workflow-sdk/issues/333
**Base**: dev

## Acceptance Criteria
- [ ] One run retires every active version of a removed slug; the log lists each version.
- [ ] The loop stops at the bound and reports what remains instead of looping forever.
- [ ] A slug with no candidates behaves as today (no extra registry calls beyond the re-check).

## Dependency & Consumer Map

| Node (file/module) | Depends on (must precede) | Consumers (who depends on this) | Change risk |
|--------------------|---------------------------|---------------------------------|-------------|
| `python/canvastekk_workflow_sdk/workflow_node_registry_convergence.py` (`converge()` loop around fetch → compute → drain; `drained:` line carries the version; `DRAIN_ROUNDS` bound) | nothing | the `registry-convergence` CLI, called from consumers' `register-command` (point-cloud-app `register.sh`; the DA-3070/3071/3084 lineage) | Low: with no candidate the run makes the same single list call and prints the same summary line; `assert_staged` keeps its filtered input |
| `python/tests/test_convergence.py` (`TestConverge` over a stateful fake registry) | the module | CI | None |
| `python/README.md` or `docs/` where the command is described (loop semantics, the bound) | the module | readers | None |

No schema, manifest or TypeScript change; the SDK's minor bump follows from the `feat` commit.

## Implementation Phases

### Phase 1: Loop the drain until the registry has no candidate left
- [ ] **1.1** Add `converge()` and route `main()` through it: fetch actives, compute candidates, print the summary line, drain, repeat until no candidate; stop with `::error::` naming what is still active after `DRAIN_ROUNDS` rounds; a dry run makes exactly one pass. `drain()` prints `drained: <name> <version>` when the record carries a version
    — **Why:** the list endpoint returns only each node's latest revision (`all_versions` is never set) and the engine's by-name retire soft-deletes that one version and promotes the next, so one run retired one version and a four-version slug needed four deploy runs (#521).
    — **Done when:** `converge()` on a fake registry holding three active versions of a removed slug issues three by-name deletes, prints three `drained: <name> <version>` lines and ends on `drain candidates: 0`; with no candidate it makes one list call; a registry whose retire never takes effect stops at the bound with a non-zero exit and the name in the error line (all in `TestConverge`).
    — **Consumers affected:** every consumer's `register-command` that calls `registry-convergence`; the bound is 25 rounds (the combined floor node lists 8 active versions on dev today).
- [ ] **1.2** Describe the loop and the bound where the command is documented
    — **Why:** the docstring and the reader-facing doc still say one drain pass.
    — **Done when:** the module docstring and the command's doc state the round-per-version behaviour and the bound.
    — **Consumers affected:** readers.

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
