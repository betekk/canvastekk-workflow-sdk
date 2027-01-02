---
name: betekk-promotion-skill
description: >-
  Protected maintenance and promotion PRs for betekk repositories.
  Triggers: promote, dev to uat, uat to beta, beta to prod, promotion PR,
  hotfix, release branch, merge forward. Not for: batch multi-repo sweeps or release scope decisions
  (betekk-deploy-sequencing).
license: Apache-2.0
compatibility: opencode
category: workflow
---

## What I do

Use the repo's actual branch protection and release class. For CanvasTekk
runtime work, `betekk-deploy-sequencing` owns live-version lookup, affected
lines, candidate selection and admission. Missing evidence or route support
means **BLOCKED**. A promotion pin alone gives no deployment permission.
Libraries, tooling, research and corporate repos keep their own contracts.

## Branch model (per repo)

- Cut integration work from fresh `origin/dev` or the repo's actual default.
- `release/vX.Y` is a protected maintenance line. `dev` integrates fixes.
- Dev, UAT and Beta may serve independent exact versions. An environment
  branch is neither the patch base nor evidence of what is running.
- Production deployment is outside this rollout.

## Recipes

### 1. Feature → dev

Requires bash (git-bash/WSL on Windows).

```bash
git fetch origin dev
git checkout -b feature/491-loader-fix origin/dev
# ... work, commits carry: Refs: betekk/<repo>#N
git push -u origin feature/491-loader-fix
gh pr create --base dev --title "feat: loader fix" \
  --body "Refs: betekk/<repo>#N"          # see close rules below
gh pr merge --squash                      # or merge via UI
```

For a simple repo without environment lanes, use the actual default branch
as both base and PR target. Keep its own publication and approval rules.

### Protected maintenance and merge forward

1. Take the verified serving tag and full SHA from sequencing. Verify the
   repo's approved publisher, protection, required checks and PR rules.
   Start a missing `release/vX.Y` at that verified commit through the
   approved process. For an existing line prove ancestry and review every
   intervening change. Stop on drift, missing protection or a conflicting fix.
2. Branch from the verified line, submit only the fix and tests by PR into
   `release/vX.Y`, and wait for required checks. Let CI issue the next free
   patch. Never reset a line, hand-tag, force-push or patch an environment.
3. Merge forward by reviewed PR through applicable newer lines and into
   `dev`. Preserve ancestry with merge commits; verify the original patch
   SHA is reachable and the regression test passes at each destination.
   An equivalent diff alone is insufficient. Track conflicts or missing
   forward merges on the issue. Return each candidate to sequencing.

### 2. dev → uat (legacy only)

Recipes 2 and 3 apply only to an explicitly authorized legacy promotion
whose entire source is approved. Re-fetch and check the approved SHAs
before merging. Managed apps and DevOps lanes use their owning workflows.

```bash
git fetch origin dev uat
git checkout -b promotion/dev-to-uat origin/uat
git merge --ff-only origin/dev 2>/dev/null \
  || git merge origin/dev                 # ff when linear, merge-commit otherwise
git push origin promotion/dev-to-uat
gh pr create --base uat --head promotion/dev-to-uat \
  --title "chore(promotion): dev → uat" \
  --body "Part of betekk/<repo>#N"
```

### 3. uat → beta (legacy only)

```bash
git fetch origin uat beta
git checkout -b promotion/uat-to-beta origin/beta
git merge --ff-only origin/uat 2>/dev/null || git merge origin/uat
git push origin promotion/uat-to-beta
gh pr create --base beta --head promotion/uat-to-beta \
  --title "chore(promotion): uat → beta" \
  --body "Part of betekk/<repo>#N"
```

## Close keywords per stage

Use `Part of` or `Refs:` for maintenance, promotion and any PR with unfinished
release acceptance. Use `Closes #N` on the default branch only when the
issue's scope ends there. If integration closes a code issue, first link an
open release follow-up with the remaining targets and owner. Resume from
`betekk-ticketing-skill` after merge. A merge proves no live deployment.

## Identity-chain pre-flights (system-plane changes)

When a wave touches the **identity/credential plane** (SSM system params,
Keycloak realm users, CDS `is_system`/seed, engine auth — epic
[canvastekk-tracker#3767](https://github.com/betekk/canvastekk-tracker/issues/3767),
children canvastekk-devops#594 · betekk-keycloak#120/#121 ·
canvastekk-defect-service#484 · canvastekk-workflow-engine#728), the general
wave order becomes a **hard constraint, not guidance**:

```text
canvastekk-devops  →  canvastekk-keycloak  →  canvastekk-defect-service  →  canvastekk-workflow-engine
```

Run these **fail-fast pre-flights before the dependent repo's promotion or
apply** — a failing pre-flight stops the wave BEFORE the violating repo ships:

```bash
# 1. Before any canvastekk-keycloak apply (the realm tofu reads this param):
aws ssm get-parameter --name "/canvastekk/system/<env>/owner-email" \
  --query 'Parameter.Value' --output text --region ap-southeast-1
#    → must print system@betekk.com; ParameterNotFound = promote canvastekk-devops first

# 2. Before the keycloak apply itself (identity stability — never replace realm users):
#    the tofu plan must show ZERO destroy/create on keycloak_user.system_betekk
#    (subs 044f60ba dev / d127f0fc uat must not change — 18 ctk_ keys + CDS
#     account rows hang off them)

# 3. Before any canvastekk-workflow-engine deploy (the claim must be live —
#    CDS's validate endpoint, keyed by the SHA-256 of the raw ctk_ key):
K=$(aws ssm get-parameter --name "/canvastekk/<env>/registry-ctk-key/canvastekk-workflow-engine" \
  --with-decryption --query 'Parameter.Value' --output text --region ap-southeast-1)
H=$(printf '%s' "$K" | sha256sum | cut -d' ' -f1)
curl -sf -X POST \
  -H "Content-Type: application/json" \
  -d "{\"keyHash\": \"$H\"}" \
  "https://cds-<env>.canvastekk.com/canvastekk-defect-service/api/api-keys/validate" \
  | jq -e '.isSystem == true'
#    → engine consumes the isSystem claim (#728); a CDS without it fails closed
```

**Post-cutover smoke** (after the engine leg): re-register one node repo in the
env and confirm the stamps survived the authority swap — `source=ci-cd`,
`verified=true`, owner `CanvasTekk System`.

Design record: declaration (`/canvastekk/system/{env}/owner-email`, tofu-owned)
→ derivation (realm user, SSM-declared email) → claim (`is_system`, V0089) →
consumption (engine #728). Config holds decisions; facts live at their authority.


## Boundaries

- Batch sweeps across many repos (ff/back-merge/uat-only classification,
  per-ticket result comments) → `betekk-deploy-sequencing` (dispatch;
  per-repo legs ride the recipes in this skill)
- Release handoffs and route selection → `betekk-deploy-sequencing`.
  Historical cherry-pick recognition in lane audit is for reconciliation only.
- Ticket creation and routing → `betekk-ticketing-skill`

- Execution is identical solo or under sequencer dispatch — the recipes in
  this skill are the single source; batch-wave mechanics (per-repo
  classification, deploy-class gates, post-push decision tree, protected-uat
  fallback) live in `references/batch-classification.md`.

## Side files (load rules)

| Read | When | Use |
|------|------|-----|
| `references/batch-classification.md` | executing one repo's leg of a batch dev → uat wave dispatched by `betekk-deploy-sequencing` | per-repo classification, deploy-class gates, the post-push decision tree and red-run handling |
