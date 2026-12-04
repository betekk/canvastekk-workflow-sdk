# PLAN: Run all CI and release jobs on GitHub-hosted runners (public repo)

**Branch**: feat/369
**Issue**: https://github.com/betekk/canvastekk-workflow-sdk/issues/369
**Base**: dev

## Acceptance Criteria
- [ ] No `pick-runner` job anywhere; no job or step reads `needs.pick-runner`
- [ ] No `self-hosted` or `local` runner label anywhere in `.github/workflows`
- [ ] Every job runs on `ubuntu-24.04` (release job via `runs-on: ${{ inputs.runner_pool }}`, default `ubuntu-24.04`)
- [ ] Job `name:` values, required check names, and reusable-release outputs (`new_tag`, `new_version`, `is_release`) unchanged
- [ ] `scripts/check_action_pins.py` passes (no new `uses:` added)
- [ ] `git grep -n -E 'self-hosted|"local"|pick-runner|runner_pool: auto|ubuntu-latest' -- .github` returns nothing

## Dependency & Consumer Map
| Node (file/module) | Depends on (must precede) | Consumers (who depends on this) | Change risk |
|---|---|---|---|
| .github/workflows/ci-python.yml | none | Python CI checks (PR + dev push) | Low |
| .github/workflows/ci-typescript.yml | none | TypeScript CI checks (PR + dev push) | Low |
| .github/workflows/reusable-release.yml | none | release.yml (only caller, in-repo) | Medium |
| .github/workflows/release.yml | reusable-release.yml edit | release pipeline (dev push + dispatch) | Low |

## Implementation Phases
### Phase 1: CI workflows on GitHub-hosted runners
- [x] **1.1** ci-python.yml: delete the `pick-runner` job (its job-scoped `defaults.run.working-directory` override dies with it — that override only existed to root the pre-checkout picker, LEARNINGS/solutions/pick-gate-working-directory-override.md); drop `needs: [pick-runner]` from `lint-and-test`, `schema-stability`, `skill-mirror-guard`; each gets `runs-on: ubuntu-24.04`
    — **Why:** public repo — GitHub-hosted runners are free; the org-pool picker only adds a probe hop
    — **Done when:** no `pick-runner` job or `needs.pick-runner` read remains in the file; all three jobs say `runs-on: ubuntu-24.04`
    — **Consumers affected:** Python CI required checks (job names unchanged)
- [x] **1.2** ci-typescript.yml: same deletion for `pick-runner`; `typecheck-test-build` loses `needs` and gains `runs-on: ubuntu-24.04`
    — **Why:** same public-repo standard
    — **Done when:** grep finds no `pick-runner`/`self-hosted`/`local` in the file
    — **Consumers affected:** TypeScript CI required checks (job names unchanged)
- [x] **1.3** Commit items 1–2 as `ci(ci): run Python and TypeScript CI on GitHub-hosted runners`
    — **Why:** atomic per layer (CI vs release), as tasked
    — **Done when:** commit exists with PLAN steps 1.1–1.2 ticked
    — **Consumers affected:** none

### Phase 2: Release pipeline on GitHub-hosted runners
- [x] **2.1** reusable-release.yml: delete the `pick-runner` job (app-token/probe steps and probe comments go with it); `release` job: drop `needs`, drop the picker-tolerance `if:`, `runs-on: ${{ inputs.runner_pool }}`; `runner_pool` default `ubuntu-24.04` with the new description; `notify-failure` needs `release` only; the three workflow outputs stay byte-identical
    — **Why:** the only caller passes a literal label now; the `if` existed solely to tolerate a skipped picker
    — **Done when:** no picker remains; outputs block untouched in the diff
    — **Consumers affected:** release.yml (only caller, no external callers)
- [x] **2.2** release.yml: `runner_pool: ubuntu-24.04`; publish-job comment becomes `# Public repo: GitHub-hosted only (betekk/canvastekk-workflow-sdk#369).`
    — **Why:** no more `auto` probing; the old comment described a Tier H exception that no longer applies
    — **Done when:** gate grep finds no `runner_pool: auto` / `pick-runner` in the file
    — **Consumers affected:** release pipeline
- [x] **2.3** Commit items 3–4 as `ci(release): run releases on GitHub-hosted runners`
    — **Why:** second atomic commit
    — **Done when:** commit exists with PLAN steps 2.1–2.2 ticked
    — **Consumers affected:** none

### Phase 3: Gates
- [ ] **3.1** actionlint + YAML parse on all workflow files
    — **Why:** structural validity of every changed workflow
    — **Done when:** actionlint exit 0; `yaml.safe_load` passes on all
    — **Consumers affected:** none
- [ ] **3.2** Final greps (item 6 + gate 3) return nothing; `python3 scripts/check_action_pins.py` passes
    — **Why:** acceptance criteria
    — **Done when:** greps empty; pin check exits 0
    — **Consumers affected:** none
- [ ] **3.3** Trace commit `docs(plan): record gate for #369`
    — **Why:** record gate evidence
    — **Done when:** `## Trace` carries the GATE line
    — **Consumers affected:** none

## Technical Notes
- The job-scoped `defaults.run.working-directory: ${{ github.workspace }}` overrides inside the `pick-runner` jobs die with those jobs (LEARNINGS/solutions/pick-gate-working-directory-override.md). The identical-looking overrides in `schema-stability` / `skill-mirror-guard` STAY: they root pre-checkout run steps (paths-filter follow-up echo, heal step) against the workflow-level `working-directory: python` default — they protect those jobs, not the picker.
- Heal-workspace steps stay untouched (step contents out of scope; harmless no-op on a fresh hosted runner — "no workspace yet — nothing to do").
- `name:` values untouched: branch protection and required checks match job names.
- No `.github/actionlint.yaml` created — no custom runner label remains (task exception for this public repo).

## Risks & Mitigation
- Silent needs-graph breakage (a job still naming `pick-runner`, e.g. notify-failure) → final item-6 grep catches any survivor.
- Output drift in the reusable workflow → the `outputs:` block is left byte-identical and checked in the diff.
- actionlint unknown-label failures → no custom labels remain, so none are expected.

## Trace

GATE 7509515 tier=full actionlint=pass yaml=pass tests=pass

