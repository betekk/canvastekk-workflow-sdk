# PLAN: Run trusted Python and TypeScript CI on the local pool (fork and Dependabot stay hosted)

**Branch**: feat/445
**Issue**: https://github.com/betekk/canvastekk-workflow-sdk/issues/445
**Base**: dev (`52cba54`, fetched 2026-12-22)

## Acceptance Criteria

- [ ] Trusted runs use the local pool; Dependabot and fork PRs stay hosted
- [ ] Required contexts unchanged
- [ ] Hosted minutes for this repo drop (measured)

### Binding constraints (orchestrator brief, 2026-12-22)

- Only `.github/workflows/ci-python.yml` and `.github/workflows/ci-typescript.yml` change.
  Triggers, check names, job topology, `permissions`, `if:`, artifacts and the needs graph
  stay as they are. Workflow CI, Release Verify, Release and the reusable release stay hosted
  and untouched. No new job, no picker, no broadened trigger, no new test collection.
- Trust fails closed: an absent or malformed identity and any unexpected event route to
  GitHub-hosted. A pull request is trusted only on same-repository ids, and equality of absent
  keys must never grant. Dependabot is denied as the run actor and as the pull request's
  author, re-runs included.
- The route is proved offline against the exact committed text before any live run. Live
  evidence comes from natural events only: no fork, re-run, dispatch or overlap is made for
  the purpose. No manual operation on the pool or its hosts. #445 stays open until the natural
  route observations and the measurement are in.

## Re-validation (worktree at `origin/dev` 52cba54, 2026-12-22)

| Ticket premise | What the worktree and the live API show |
| --- | --- |
| Five hosted placements at `ci-python.yml:36, 89, 183, 211` and `ci-typescript.yml:26` | The lines drifted. Today: `ci-python.yml:40` (`lint-and-test`), `:93` (`schema-stability`), `:187` (`skill-mirror-guard`), `:273` (`echo-node-tests`), `ci-typescript.yml:26` (`typecheck-test-build`). All five are the literal `ubuntu-24.04`. Nothing is delivered yet, and no other workflow carries `self-hosted`. |
| About 225 runs a month | 226 runs in the 30 days to 2026-12-22T21:30Z. Python CI 126 (56 push, 59 member PR, 10 Dependabot PR, 1 fork PR awaiting approval); TypeScript CI 100 (41, 43, 15, 1). |
| 1 to 2 minute jobs | Hosted medians in the latest 45 runs per workflow: `lint-and-test (3.12)` 99 s, `(3.13)` 96 s, `typecheck-test-build (24)` 44 s, `Echo node example tests` 18 s, `Skill mirrors match bundled canonical` 5 s, `Manifest schema stability` 6 s. |
| Required contexts | No ruleset or branch protection applies to `dev` (`gh api repos/betekk/canvastekk-workflow-sdk/rules/branches/dev` returns `[]`, the branch reports `protected: false`). No context is GitHub-required today, and nothing in the repository reads these jobs' `runs-on` or names. The criterion is therefore "job and check names unchanged". |
| Duplicates and overlap | #369 (closed 2026-12-04) took the opposite decision, all hosted. #445 is the only open issue on the subject. The open Dependabot PRs edit `uses:` lines, not `runs-on`. |
| Pool history in this repository | The pool served these jobs until #370: 2026-11-22 to 2026-12-04, 232 jobs on the org `default` runner group with labels `self-hosted, local`, while the repository was already public (runs 47066881896, 47064612493). Dependabot runs of that time stayed hosted (run 40288821004). |
| A human actor on a Dependabot PR | PR #194 is authored by Dependabot; a maintainer pushed `cdc2c1dd` to its branch, and the resulting run 40295263234 reports `actor` = the maintainer. An actor-only check would have routed that run to the pool. |

## Dependency & Consumer Map

| Node (file/module) | Depends on (must precede) | Consumers (who depends on this) | Change risk |
| --- | --- | --- | --- |
| `ci-typescript.yml:26` (`typecheck-test-build`) | Phase 3 proof harness (scratch) | Check `typecheck-test-build (24)` on pull requests and dev pushes; the org pool | Medium: route text |
| `ci-python.yml:40, 93, 187, 273` (four jobs) | Phase 3 proof harness (scratch) | Checks `lint-and-test (3.12)`, `lint-and-test (3.13)`, `Manifest schema stability`, `Skill mirrors match bundled canonical`, `Echo node example tests`; the org pool | Medium: route text |
| `ci-python.yml:271-323` (`echo-node-tests` steps) | Phase 1 route | Pool workspace hygiene: the fleet convention is a heal step before every root checkout on a pool label | Low: one step copied from `ci-python.yml:192-208` |
| betekk/betekk-gha `scripts/runner-report.py` (public-repository mode), run weekly by `scripts/fleet-audit.sh --report runners --strict` over `scripts/fleet.txt`, which lists this repository | A betekk-gha change, out of this ticket's scope | The fleet runner audit. In public mode any `self-hosted` in a `runs-on` is a finding no ledger row can suppress | High: cross-repo, never suppressible |
| The org pool (23 runners labelled `self-hosted, Linux, X64, local`, group `default`: 11 slots on the main host, 8 and 4 on two others, per `canvastekk-devops` `docs/ci/pool-inventory.json` at dev) | Runner capacity is separate work | Every private repository's lanes; this repository adds about 20 slot-minutes a day | Low volume, bursty |
| `ci-workflows.yml` (Workflow CI, hosted) | Nothing | Lints the new expression with actionlint on the pull request | None: unchanged |
| `dependabot.yml` (weekly, Monday 03:00 SGT) and fork PR #441 (awaiting approval) | Nothing | The natural observations for the Dependabot and fork routes | None |

## The trusted route

One expression, five byte-identical copies (fleet style: inline, no selection job). The comment
block sits on the first site of each file; the other sites carry a one-line pointer.

```yaml
    # Trusted route (#445). A push to dev, or a pull request whose head lives in this
    # repository, runs on the org pool. Everything else stays GitHub-hosted so untrusted
    # code never reaches a persistent runner: a fork pull request, Dependabot as the run
    # actor or as the pull request author (re-runs included), github-actions[bot], an
    # absent or malformed identity, and any other event. An allowlist on purpose: hosted
    # is the default and the pool label is earned. One expression, five copies (four in
    # this file, one in ci-typescript.yml); keep them identical.
    runs-on: >-
      ${{ fromJSON(((github.event_name == 'push' && github.ref == 'refs/heads/dev' && github.event.repository.id != '')
      || (github.event_name == 'pull_request' && github.event.pull_request.head.repo.id != '' && github.event.repository.id != ''
      && github.event.pull_request.head.repo.id == github.event.repository.id
      && github.event.pull_request.user.login != '' && github.event.pull_request.user.login != 'dependabot[bot]'
      && github.event.pull_request.user.login != 'github-actions[bot]'
      && github.actor != '' && github.actor != 'dependabot[bot]' && github.actor != 'github-actions[bot]'))
      && '["self-hosted","local"]' || '["ubuntu-24.04"]') }}
```

| Clause | Grants | Denies |
| --- | --- | --- |
| `github.event_name == 'push' && github.ref == 'refs/heads/dev' && github.event.repository.id != ''` | The merge push to dev | Tag and other-branch pushes; a push with no repository id |
| `github.event.pull_request.head.repo.id != '' && github.event.repository.id != ''` | | An absent identity. `null != ''` is false: both coerce to `0`, so the equality below is never reached |
| `github.event.pull_request.head.repo.id == github.event.repository.id` | A branch in this repository | Forks; a deleted head |
| `github.event.pull_request.user.login != ''` and two bot comparisons | A human author | Dependabot as the author, whatever the actor is: a maintainer's push to a Dependabot branch (PR #194), a re-run |
| `github.actor != ''` and two bot comparisons | A human actor | Dependabot or github-actions as the actor |
| Default `["ubuntu-24.04"]` | | Everything else: `workflow_dispatch`, `pull_request_target`, `schedule`, `merge_group`, malformed payloads |

Semantics relied on, from the GitHub expression reference: loose equality coerces `null` to `0`
and `''` to `0`; non-numeric strings coerce to `NaN`, which equals nothing; string comparison
ignores case; `&&` and `||` return an operand; a missing property or a property of `null` is
`null`. `github.actor` is the user who triggered the initial run and differs from
`github.triggering_actor` on a re-run, so both readings of a re-run are fixtures.

Relationship to the fleet expression. The fleet's denylist family (the betekk-gha library's own
CI, and the `ci.yml` of several repositories) sends every non-pull-request event to the pool
and excludes `dependabot[bot]` as actor or author but `github-actions[bot]` as actor only.
The orchestrator repository's PR checks use an anchored allowlist on the PR head plus actor.
This route keeps
the fleet's labels, its `fromJSON(cond && pool || hosted)` idiom and its bot names, and takes
the allowlist polarity because the brief requires it. In the scratch differential on this
repository's 28 fixtures the denylist family mis-routes 12 (the seven unexpected-event
fixtures, an absent actor or author, a push and a pull request without a repository id, and a
github-actions-authored pull request with a human actor) and the anchored family mis-routes 3
(it has no push leg, and a Dependabot pull request with a human actor, the PR #194 case, goes
to the pool).

## What the pool really offers (revalidated)

- Labels and access. `[self-hosted, local]` matches the 23 pool runners; the inventory's label
  set is `self-hosted, Linux, X64, local`. This repository's jobs ran on group `default` through
  2026-12-03. Whether that access still holds cannot be read with the current token (the
  organization runner endpoints answer 403, and the repository endpoint lists no org runners for
  any repository), so the first trusted run is the probe (Phase 4 decision tree).
- Checkout and hygiene. `actions/checkout` at the pinned v7.0.1, the inline "Heal runner
  workspace" step, `setup-python` 3.12 and 3.13, `setup-node` 24, Poetry from pip, the
  coverage upload and `python3` after `setup-python` all ran green on pool runners in this
  repository (232 jobs, 2026-11-22 to 2026-12-04; step timings in runs 47066881896 and
  47064612493: heal under 1 s, cached checkout 1 s, fresh clone 12 s, cached `setup-python` 1 s,
  an uncached one 16 s, Poetry install 3 s on a cached environment, tests 96 s, upload 4 s).
- Tooling added since the move to hosted, never yet run on the pool: the bare `node` calls of
  `skill-mirror-guard` (`ci-python.yml:247, 260, 265`, added 2026-12-21) and the root checkout of
  `echo-node-tests` (`:297`, added 2026-12-19). On the main pool host every runner's recorded job
  `PATH` starts with a Node 24 directory and includes `/usr/bin`, which carries `gh` 2.45.0,
  `git` and `python3` 3.12.3 (read-only inspection of the runners' `.path` files). The two
  other hosts cannot be inspected from here; the devops runbook records a pool box that lacked
  `node` on 2026-11-23. In the pool era 87% of this repository's jobs drew the main host.
- `schema-stability` calls `gh pr view` only on a breaking diff (`ci-python.yml:167-183`); its
  two checkouts go into `base/` and `pr/` and its whole pipeline passed 30 of 30 times on the
  pool without a heal step.
- Package sources. PyPI and the npm registry were enough in the pool era. Neither workflow
  uses Docker or installs the published SDK: the installer step runs `list` and `add --dry-run`
  from the checkout, and the echo tests install the SDK editable.
- Persistent state. A slot keeps its checkout, Poetry environments (up to four per slot that
  draws this repository: 3.12, 3.13, base, PR) and the pip and npm caches. `poetry install`
  (Poetry 2) adds and updates but does not prune, so a dependency removed from the lock can
  linger in one slot's cached environment; Dependabot PRs still test on fresh hosted runners.
  Slots on one host share one user, one `/tmp` and one home: nothing in these two workflows
  uses a fixed scratch path (`$RUNNER_TEMP`, `mktemp -d`).
- Isolation. Fork and Dependabot code never reaches a pool runner (hosted branch). A Dependabot
  change reaches the pool only as a dev push, after a maintainer merges it, which is the rule
  in every private repository of the fleet.

## Capacity: what this adds

Measured from the API on 2026-12-22 (scripts and raw JSON in the session scratch directory).

| | Per 30 days |
| --- | --- |
| Runs today, all hosted | 226 runs, about 536 hosted job-minutes |
| After the change, hosted (Dependabot PRs only) | about 51 job-minutes, a 90% drop. Hosted minutes are free in a public repository, so this is a measured count, not a billing change |
| After the change, pool | about 612 slot-minutes (10 runner-hours, 20 minutes a day, 0.06% of a 23-slot month, 0.5% of the fleet's 115,100 runner-minutes baseline) |
| Job starts on the pool | about 547 (18 a day) |

- Pool-era medians (2026-11-22 to 2026-12-04) against today's hosted medians: `lint-and-test
  (3.12)` 129 s vs 99 s, `(3.13)` 117 s vs 96 s, `Skill mirrors…` 14 s vs 5 s, `Manifest schema
  stability` 15 s vs 6 s, `typecheck-test-build` 61 s vs 44 s. Pool-minute estimates use the
  pool-era medians; they carry roughly ±30%.
- Fan-out and queue risk: one Python pull request starts five jobs at once (two matrix legs,
  `schema-stability`, `skill-mirror-guard`, `echo-node-tests`), a Python push three, a
  TypeScript run one. A pull request touching both packages holds 6 of 23 slots for up to about
  three minutes, a quarter of the pool, at an instant. The total is small, but it is bursty and
  coincides with working hours; with no hosted fallback a busy pool makes pull-request feedback
  wait, and the pool runs the Python legs 1.3 to 1.6 times slower than hosted. The main pool
  host was running near three times its core count with a nearly full root disk when this was
  written, so no added runner capacity is assumed anywhere in this plan.
- Disk: each slot that draws this repository keeps up to four Poetry environments, a few
  hundred megabytes each; the two other hosts have known disk pressure.

## Implementation Phases

### Phase 1: Route the five jobs (one logic commit)

- [ ] **1.1** Record the pre-change probes on the unmodified tree in the scratch log.
    — **Why:** the absence and presence checks of 1.2 to 1.4 must be shown to fail before they pass.
    — **Done when:** the log shows `git grep -n -E '^\s+runs-on: ubuntu-24\.04$' -- .github/workflows/ci-python.yml .github/workflows/ci-typescript.yml`
        with five hits (lines 40, 93, 187, 273 and 26) and the same grep for `runs-on: >-` with none.
    — **Consumers affected:** none (read-only).
- [ ] **1.2** In `ci-typescript.yml`, replace `runs-on: ubuntu-24.04` (line 26) of `typecheck-test-build` with the trusted route and its comment block
    (the comment names one copy in this file).
    — **Why:** the smallest site proves the text lints and parses before the four Python sites.
    — **Done when:** the staged diff of the file changes exactly that one `runs-on`; `actionlint -shellcheck=` (1.7.12) exits 0 on the file; the scratch
        harness extracts one `${{ fromJSON(…) }}` text equal to the block in "The trusted route".
    — **Consumers affected:** the check `typecheck-test-build (24)` (name unchanged).
- [ ] **1.3** In `ci-python.yml`, replace the four `runs-on: ubuntu-24.04` lines (40, 93, 187, 273) with the same route: the full comment block above
    `lint-and-test`, a one-line pointer above the other three.
    — **Why:** one route for every job of the two workflows, so no trusted job stays hosted and no untrusted one moves.
    — **Done when:** `git grep --cached -c -E 'runs-on: >-' -- .github/workflows/ci-python.yml .github/workflows/ci-typescript.yml` prints 4 and 1; the
        absence grep of 1.1 run with `--cached` exits 1; after YAML folding the five `runs-on` values are one distinct string (638 characters).
    — **Consumers affected:** the five Python CI checks (names unchanged).
- [ ] **1.4** Prove preservation on the staged tree.
    — **Why:** acceptance criterion 2 and the brief's constraints.
    — **Done when:** `git diff --cached --stat origin/dev -- .github` names only the two files; `git diff --cached origin/dev --
        .github/workflows/ci-python.yml .github/workflows/ci-typescript.yml` contains, besides the five removed `runs-on` lines, only added route
        lines and comments (`grep -E
        '^[+-][[:space:]]*(on:|push:|pull_request:|branches:|paths:|permissions:|if:|needs:|name:|strategy:|matrix:|uses:|with:|steps:)'` on that diff
        prints nothing); `git grep -h -E '^\s+name: ' origin/dev -- <the two files>` equals the same grep with `--cached`; lines 1 to 36 of
        `ci-python.yml` and 1 to 22 of `ci-typescript.yml` (triggers, defaults, permissions) are byte-identical to `origin/dev`.
    — **Consumers affected:** anything that matches the check names (nothing live today).
- [ ] **1.5** Commit `ci(ci): route trusted CI runs to the local pool`, with the footer `Refs: betekk/canvastekk-workflow-sdk#445` and steps 1.1 to
    1.4 ticked in the same commit. Do not push yet.
    — **Why:** one reviewer-legible concern; the push waits for the full gate (Phase 3).
    — **Done when:** `git log -1 --format=%B` shows the subject, a body of at most 150 words with lines of at most 72 characters, and the footer; `git
        status` is clean.
    — **Consumers affected:** none until pushed.

### Phase 2: Heal the `echo-node-tests` workspace before its checkout (one commit; decision for review)

- [ ] **2.1** Insert, in `echo-node-tests`, a step `Heal runner workspace` immediately before `Checkout` (`ci-python.yml:297`), a byte-identical copy
    of the block at `ci-python.yml:192-208` (it relies on the job's `defaults.run.working-directory: ${{ github.workspace }}` at `:275-277`, as its
    model does), with a two-line comment naming the convention.
    — **Why:** the job moves to the pool and does a root checkout; the fleet convention (devops `docs/ci/runner-routing.md`, the betekk-gha library's own
        CI) is a heal before every checkout on a pool label, because a pool workspace persists between jobs. This job has never run on a pool runner.
    — **Done when:** the two heal blocks are identical after stripping indentation (scratch comparison); the step is the third of the job, after the two
        filter steps; `actionlint -shellcheck=` exits 0; `schema-stability` is untouched (its checkouts are sub-directories and the root heal would
        not reach them).
    — **Consumers affected:** the check `Echo node example tests` (name unchanged).
- [ ] **2.2** Commit `ci(pool): heal the echo-node workspace before checkout` with the same footer and the tick of 2.1. Do not push yet.
    — **Why:** a separate concern from routing, so a reviewer can strike it without touching the route.
    — **Done when:** the commit touches only `ci-python.yml` and this plan.
    — **Consumers affected:** none until pushed.

### Phase 3: Offline proof, gates and push (no workflow change)

- [ ] **3.1** Run the route proof against the committed text. The harness (session scratch, not committed) loads both workflow files with PyYAML,
    extracts each `runs-on`, asserts the five texts are identical, and evaluates the expression with a model of the documented semantics for 28
    fixture contexts.
    — **Why:** the brief requires the trusted, fork, Dependabot, re-run, absent-identity and unexpected-event routes to be proved against the exact text
        before any live run.
    — **Done when:** on `origin/dev` the harness first reports zero routed sites (shown before Phase 1); on the Phase 2 tree it prints `28/28`: trusted
        push to dev and trusted member PR route to `["self-hosted","local"]`; fork PR (initial run, maintainer approval or re-run), Dependabot PR
        (initial run, maintainer commit as in PR #194, re-run under both readings of `github.actor`), a Dependabot actor with a human payload author,
        github-actions as author or as actor, absent head, both ids absent, ids `''`, absent author, absent actor, a push without repository id,
        `workflow_dispatch`, `pull_request_target`, `schedule`, `merge_group`, a tag push, another branch, an empty payload, an absent event name and
        a case-variant `Dependabot[Bot]` all route to `["ubuntu-24.04"]`. Then each of the 11 clause removals (author and actor Dependabot checks,
        both id presence guards, author and actor presence, the push ref anchor, the push repository presence, the same-repo equality, both
        github-actions checks) mis-routes at least one fixture, and the two fleet baselines are recorded for the differential.
    — **Consumers affected:** none (scratch).
- [ ] **3.2** Run the Workflow CI job's exact commands on the two files from the repository root: `actionlint -shellcheck "shellcheck -e SC2034"` with
    actionlint 1.7.12 and shellcheck 0.9.0 (the runner image's version, downloaded into the scratch directory; its sha256 recorded in the trace), then
    `python3 scripts/check_action_pins.py`.
    — **Why:** the `ci-workflows.yml` job (`:37-42`) is the repository's workflow gate, and the runbook (2026-11-30) requires the image's shellcheck
        before a workflow change ships.
    — **Done when:** actionlint exits 0 on all workflow files; the pin check prints that every action is pinned to a full commit SHA; no `uses:` was added
        or changed.
    — **Consumers affected:** none.
- [ ] **3.3** Run the full gate on the Phase 2 tree, sequentially and with the load rule. Python from `python/`: `ruff check canvastekk_workflow_sdk/
    tests/ scripts/`, then `pytest -v --cov=canvastekk_workflow_sdk --cov-report=term-missing --cov-report=xml`. TypeScript from `typescript/`: `npx
    tsc --noEmit`, `npm run lint`, `npm run build`, `npx vitest run --coverage`, `bash scripts/pack-test.sh`. Environment per the runbooks: a
    throwaway `HOME` and `XDG_*` in the scratch directory, Poetry in a scratch virtual environment with `POETRY_VIRTUALENVS_IN_PROJECT=true` and
    `PYTHON_KEYRING_BACKEND=keyring.backends.null.Keyring`, `npm ci --legacy-peer-deps`, `TMPDIR` unset for the TypeScript suite. Before each heavy
    command poll `/proc/loadavg` every 20 s until the one-minute load is below 50, for at most 30 minutes.
    — **Why:** both phases touched CI files, a critical-area anchor, and the ticket exit gate runs full unconditionally. One full run covers both commits
        because nothing is pushed before it. The load rule is the runbook's (2026-12-06): this host is shared with the pool and was far above 50 at
        plan time.
    — **Done when:** every command exits 0; a load-type timeout is retried unchanged after a new wait window and never "fixed" by raising a timeout; if
        the load never drops within the bound, the trace records `INCONCLUSIVE` and the run stops for the orchestrator instead of adding load.
    — **Consumers affected:** none.
- [ ] **3.4** Append the gate lines to `## Trace` (`GATE <sha-of-1.5> tier=light …` and `GATE <sha-of-2.2> tier=full …`), commit `docs(plan): record
    gate for #445` with the footer, then `git push -u origin feat/445`.
    — **Why:** the pushed head must carry a green `tier=full` line for the implementation sha.
    — **Done when:** `git rev-parse HEAD` equals `git ls-remote origin refs/heads/feat/445`; the trace names the gated sha; the commit-message gate passes
        (the repository has no commitlint config, so the message rules apply by inspection: footer-only reference, no closing keyword).
    — **Consumers affected:** none (pushing a branch triggers no workflow; both workflows trigger on `dev` pushes and pull requests only).

### Phase 4: Live observation and measurement (after the orchestrator opens and merges the PR; natural events only; not executable by the implementer)

- [ ] **4.1** Trusted member PR and trusted push: for the #445 pull request's own Python CI and TypeScript CI runs (they execute the pull request's
    workflow text) and for the two dev-push runs after the merge, read each job of each attempt and record route, runner group, runner name, start and
    end.
    — **Why:** acceptance criterion 1 for the trusted lanes.
    — **Done when:** every executed job of those runs reports `runner_group_name` `default` and labels containing `self-hosted` and `local`; skipped jobs
        (the two PR-only jobs on a push) have no runner and are not counted.
    — **Consumers affected:** none.
- [ ] **4.2** Dependabot route: the next Dependabot runs (weekly schedule, or a new Dependabot PR).
    — **Why:** acceptance criterion 1 for Dependabot, including a maintainer's push to a Dependabot branch.
    — **Done when:** every executed job reports `runner_group_name` `GitHub Actions` and the label `ubuntu-24.04`, with the actor `dependabot[bot]` or a
        maintainer.
    — **Consumers affected:** none.
- [ ] **4.3** Fork route and re-runs: fork PR #441 when a maintainer approves its workflows, or the next natural fork PR; any natural re-run of a
    Dependabot or fork run.
    — **Why:** acceptance criterion 1 for forks; the brief forbids manufactured events.
    — **Done when:** those jobs report `GitHub Actions`; no fork, re-run or dispatch is made to produce the observation, and if none occurs inside the
        measurement window the route stays proved offline only and is named as such in the report.
    — **Consumers affected:** none.
- [ ] **4.4** Measure attempt-bound hosted minutes: the 30 days before the merge against the 30 days after (or the cut-off), per workflow, per attempt
    (`…/runs/{id}/attempts/{n}/jobs`), summing `completed_at − started_at` of executed jobs by route and by run class (push, member PR, Dependabot PR,
    fork PR from the actor and the head repository id). Refresh the pre-change baseline with the same script on the merge day.
    — **Why:** acceptance criterion 3.
    — **Done when:** the report shows hosted job-minutes against the about 536 baseline (expected about 51), pool job-minutes (expected about 612 ± 30%),
        zero hosted jobs in the push and member-PR classes, and zero pool jobs in the Dependabot and fork classes; the orchestrator posts it on #445
        and the epic.
    — **Consumers affected:** none.
- [ ] **4.5** Apply the decision tree if a live run disagrees with the proof, and stop for the orchestrator rather than editing around it.
    — **Why:** the brief: clarify or stage, never silently move risky work.
    — **Done when:** one of: (a) trusted jobs stay queued with no runner for 15 minutes: the repository lost pool access while public, an
        organization-admin action, not a workflow change; (b) `Skill mirrors…` fails with `node: command not found` (exit 127) or `Manifest schema
        stability` fails at `gh pr view` on a host other than the main one: a pool box without the pool's tooling (devops runbook class); options are
        a rerun by the owner, an `actions/setup-node` step in that job, or keeping that one job hosted as a documented exception; (c) a checkout fails
        with the partial-clone class on a job: heal the slot per the runbook (owner) and record it.
    — **Consumers affected:** none.

## Technical Notes

- `runs-on` is evaluated when the job is queued, before any runner is involved, so an older
  runner binary cannot change the route.
- Rejected: the fleet's denylist text as-is (routes unexpected events and malformed identities
  to the pool: 12 of the 28 fixtures differ); the `case()` function (documented, but no fleet
  route uses it); a repository or organization variable (not computable); a
  selection job (forbidden, and it would add a hosted job and a `needs` edge); YAML anchors
  (unsupported in workflows); `pull_request_target` (forbidden).
- For the reviewer, an alternative bot predicate: `!endsWith(github.actor, '[bot]')` and the
  same for the author deny any bot identity, not two named ones. Not chosen by default because
  the fleet compares named bots and no other bot has run in this repository in 61 days of runs.
- Decision for the reviewer, Phase 2: adding the heal step is a new step, which the brief
  discourages; it is kept because the fleet convention is explicit and the block is already
  proven on the pool in two sibling jobs. Striking 2.1 and 2.2 leaves a valid plan.
- The scratch evaluator models the documented semantics; its self-test pins the coercion table
  (for example `null == ''`, `'abc' == 0` false, case-insensitive strings, operand-returning
  `&&` and `||`). It is a model, not GitHub's engine; the live measurements of Phase 4 are the
  confirmation.
- The repository has no commitlint configuration (no `commitlint.config.*`, no `.commitlintrc*`,
  no `package.json` block), so the commit-message gate is the skill's rule set by inspection.
- No documentation in the repository describes CI routing, so no doc moves with this change.
  The held vision (#17) is not an input.

## Dependencies

1. betekk/betekk-gha, `scripts/runner-report.py` public-repository mode and the header of
   `scripts/runner-allowlist.txt` ("Public repos are hosted-only and need no rows"). After the
   merge to dev the weekly strict audit (Mondays 03:00 UTC; next 2026-12-28) will report
   `self-hosted on public repo` for the five jobs, a finding no ledger row suppresses, on a step
   that already fails for other repositories. Recommended: a paired betekk-gha change that
   accepts an anchored trusted route in a public repository (fork and Dependabot on hosted),
   merged before or with this change. Alternative: merge first and carry five more findings
   until that change lands.
2. The fleet standard text in betekk/canvastekk-tracker#4051 ("Public repos: hosted-only") and
   the devops `docs/ci/runner-routing.md` need the same update; neither is in this repository.
3. A `docs/decisions.md` entry for the policy reversal against #369, and a routing tripwire test
   like the one in canvastekk-workflow-nodes (`test_workflow_runner_routing.py`) that pins the
   five copies and the bot set: out of scope here (no new test collection), follow-ups.
4. Pool tooling on the two non-main hosts (bare `node`, `gh`): owned by the pool, not verifiable
   from here.

## Risks & Mitigation

| Risk | Mitigation |
| --- | --- |
| The fleet audit gains five never-suppressible findings | Dependencies 1: sequence the betekk-gha change; the finding class is known before the merge |
| The repository lost pool access while public | 4.5(a): stop on a 15-minute queue with no runner; revert is one commit |
| `Skill mirrors…` or `Manifest schema stability` fail on a host without `node` or `gh` | Loud failure (exit 127), attributed by the runbook to pool health; 4.5(b) decision tree; about 13% of this repository's pool draws went to those hosts in the pool era |
| A poisoned pool workspace fails the new root checkout in `echo-node-tests` | Phase 2 heal step, the fleet convention |
| Slower pull-request feedback | Measured cost, stated in "Capacity": 1.3 to 1.6 times the hosted time plus queue; no hosted fallback by fleet standard |
| A stale cached Poetry environment hides a removed dependency on one slot | Dependabot PRs and fork PRs still run on fresh hosted runners; known fleet-wide behaviour of `poetry install` on persistent runners |
| First-time tool downloads race between slots on one host | Self-heals on the next job; the main host ran 3.12, 3.13 and Node 24 throughout the pool era |
| Disk on the pool hosts | A few hundred megabytes per slot that draws this repository; pool capacity and hygiene are separate work |
| Five copies drift apart | 3.1 asserts identity at every gate; follow-up tripwire test (Dependencies 3) |
| The offline model disagrees with GitHub's engine | The model is self-tested against the documented table and differentially against two fleet expressions in production use; 4.1 to 4.4 measure the real routes |
| A hung job holds a pool slot (no `timeout-minutes` on these jobs) | Unchanged behaviour and out of scope (no pool-management changes); the slowest pool-era job of these workflows took 176 s |

## Trace

GATE lines are appended per phase once implementation starts. Plan-only stage: the route text
above was applied to scratch copies of both files on 2026-12-22; actionlint 1.7.12 (without
shellcheck) exited 0, `scripts/check_action_pins.py` passed, PyYAML folded each `runs-on` to
one 638-character string, and the scratch harness routed 28 of 28 fixtures as required with
every one of the 11 clause removals caught.
