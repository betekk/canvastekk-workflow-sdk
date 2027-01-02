# Batch classification, gates, and failure handling (wave mechanics)

> **Load rule:** read when executing a batch dev → uat wave dispatched by
> `betekk-deploy-sequencing` — per-repo classification, deploy-class gates,
> and red-run handling. Ported from the retired `dev-uat-promotion-skill`
> in betekk/betekk-skills#129; this file is the single home now.

Apply only to authorized legacy legs after sequencing approves the exact
source. Exclude managed and maintenance releases. Every push below is
subject to branch rules; use required PRs and stop if a move would change
the approved candidate or lose a patch.

## Classification (per distinct remote, fresh fetch first)

Fetch `dev` and `uat` immediately before deciding; never classify on stale
refs (a sibling promotion minutes ago can already have changed the remote).

| State | Test (`merge-base`) | Action |
|-------|--------------------|--------|
| `equal` | dev SHA == uat SHA | Nothing; report already-equal |
| `ff-able` | uat is ancestor of dev | Pre-Flight Gate, then push dev → uat (fast-forward) |
| `uat-only` | dev is ancestor of uat | Push uat → dev (the back-merge IS the ff), then equal |
| `divergent` | both have unique commits | Back-merge uat into dev (§Back-Merge Procedure), push dev, then Pre-Flight Gate, then push dev → uat |

## Deploy-Class Table (per-repo verification targets)

"Deployed successfully" is only checkable per class. Consult this table
(verified 2026-10-15 against live lanes; refresh on lane migrations):

| Repo | Class | Dev-green check |
|------|-------|-----------------|
| canvastekk-llm-service (CLS) | EC2 | workflow `Deploy` (deploy.yml, v1.3.40 chores) |
| canvastekk-defect-service (CDS) | EC2 | workflow `deploy` (v1.3.42 strip) |
| canvastekk-workflow-engine (CWE) | EC2 | workflow deploy.yml (v1.3.42 strip) |
| canvastekk-ifc-service-app (CISA) | Lambda | deploy-lambda.yml |
| canvastekk-audio-service-app (CASA) | Lambda ×2 | deploy-lambda.yml (shared digest) |
| canvastekk-point-cloud-app (CPCA) | Lambda | deploy-lambda.yml |
| canvastekk-workflow-nodes (CWN) | Lambda | deploy-lambda.yml |
| canvastekk-ml-service (ML) | Lambda | deploy-lambda.yml |
| canvastekk-report-service-v2 (CRS) | Lambda | deploy-lambda.yml |
| canvastekk-frontend-nextjs (FE) | Amplify | Amplify build for the branch |
| canvastekk-workflow-sdk, tracker, devops, betekk-gha, betekk-skills | none | no deploy gate (infra applies aside) |

## Pre-Flight Gate (dev-green before ANY uat push)

The git-refs check proves branch shape, not deploy health. Pushing uat while
dev's build is still running rebuilds the same sha (last-writer-wins), and
promoting a sha whose dev deploy FAILED ships an image dev never validated.

1. Look up the repo's class (§Deploy-Class Table). Class `none` → no gate.
2. For deploy classes: the workflow run for the EXACT target sha on `dev`
   must exist and be concluded `success` — query runs filtered by head-sha
   and branch, newest first. Still running → WAIT (or skip-with-reason if the
   batch must not block). Failed or absent → **quarantine the repo** with
   the skip reason "dev deploy not green for <sha>"; never push uat.
3. Record the run id in the ticket comment (the evidence the gate ran).

## Verification Gate (per remote)

- Direct-push repos: `git ls-remote` shows dev == uat.
- Squash-merged protected repos: content-diff empty.
- Re-verify via ls-remote (remote truth), not local refs.
- **Deploy classes — post-push verification**: the uat workflow run for the
  pushed sha must conclude `success` (same lookup as the pre-flight, branch
  `uat`). Promotion reuse is expected: the resolve-or-build step logs reuse
  — a REBUILD on uat for a sha dev already built is a gate MISS (report it;
  root causes: lifecycle expiry or a race the pre-flight should have caught).
- **ECR lanes — tag-pointer verify** (success path only): the `:uat` tag on
  the repo's primary ECR repository must resolve to the same image digest as
  the pushed sha's `sha-<sha>` tag (describe both, compare digests). A miss
  means the promote chore warn-only self-healed past a failure — report,
  do not fix silently.

## Post-Push Decision Tree (failure handling — never blind-retry)

On a red (or timed-out) uat run for a pushed sha:

1. **Read the run's failure-path job outcomes BEFORE anything else.**
   v1.3.40+ lanes: `Delete failed image tags from ECR` (ecr-cleanup) and the
   rollback anchor inside the deploy job. Older pins: in-job rollback only.
2. Classify the state:
   - **rolled-back + cleaned** (rollback restored the previous ref, cleanup
     deleted the poisoned sha tags) → the lane is safe; report state; the
     FIX is a new dev commit (never a re-push of the same sha — the tag is
     gone by design).
   - **rolled-back, cleanup failed/absent** → report that the failed sha tag
     may still exist; surface for manual ECR deletion; do not re-push.
   - **no rollback evidence** (failed pre-traffic, first deploy, or
     pre-v1.3.40 lane) → report raw; check whether the previous stack is
     still serving (health) before any action.
   - **infra/runner failure** (e.g. a sick self-hosted runner) → re-run the
     failed run once; a second identical failure → manual verdict.
3. Every branch reports the failing job names + the rollback/cleanup
   outcomes in the ticket comment. No branch pushes to `dev` or `uat` as a
   "fix" — code fixes flow through the normal lane, then a NEW sha is
   promoted through this skill from the top.

## Execution Invariants

- **Back-merge-first**: uat-specific commits land in dev BEFORE any uat push.
  dev → uat must always be a fast-forward. (Recipe 2's merge-commit PR path
  applies to PROTECTED-uat repos only — see §Protected Branches; for
  direct-push repos the back-merge-first rule governs.)
- **No force-push anywhere.** A rejected push is a signal (remote moved, or
  branch protected) — re-fetch and re-classify, never retry blindly.
- **Main untouched.** Pushes target `refs/heads/dev` and `refs/heads/uat`
  only.
- **Fresh verification before every push**: ancestor checks against
  just-fetched refs; pushes use explicit SHAs so a concurrent remote update
  causes rejection, not corruption.
- **Never touch the user's working checkouts** beyond `git -C <repo> fetch` —
  merges happen in throwaway worktrees.
- **Worktrees**: `git worktree add --detach /tmp/opencode/prom-<KEY>
  <origin/dev SHA>`. On failure, QUARANTINE — keep the worktree for
  inspection, continue the batch, report. Before re-using a quarantined path,
  `git worktree prune` (a stale registration makes `worktree add` fail with
  exit 128).
- Back-merge commit message: `chore: back-merge uat into dev before dev-to-uat
  promotion (<KEY>)`.

## Conflict Resolution Policy

On merge conflict inside the worktree:

1. **Characterize first**: `git diff --name-only --diff-filter=U`.
2. **Mechanical** (both-append index/list files): union-merge; then PROVE
   losslessness — zero lines present in the losing side but absent from the
   result (`comm -13`). Non-zero → treat as decision-grade.
3. **Modify/delete**: decide by lifecycle. A PLAN (or other artifact) for a
   **Done** ticket where dev deleted it as cleanup → **deletion wins**;
   preserve any unique knowledge from the surviving-but-deleted side as a
   comment on that artifact's tracker ticket. Anything else → decision-grade.
4. **Decision-grade**: quarantine the repo (keep worktree, no pushes), comment
   the ticket with the exact conflict, continue the batch, surface to the user.

## Protected Branches (push policy classification)

Never open a `uat` or `beta` PR for `canvastekk-devops`: its lanes move only by
`lane-move.yml` (`betekk-deploy-sequencing`). Some other `uat` branches reject
direct pushes; the first rejected push is the probe:

1. On a GH006 protected-branch rejection: back-merge into dev as usual (dev
   accepted the merge), then open `gh pr create --base uat --head dev`.
2. Watch required checks to green.
3. Merge with a **merge commit**. If the ruleset forbids merge commits, stop
   and report BLOCKED; a squash or rebase would diverge the lane.
