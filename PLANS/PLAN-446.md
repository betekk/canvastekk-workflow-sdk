# PLAN: Install project-local workflow skills (#446)

**Branch**: feat/446
**Issue**: https://github.com/betekk/canvastekk-workflow-sdk/issues/446
**Epic**: betekk/canvastekk-tracker#4506 (CivilTekk skill rollout)
**Base**: dev (origin/dev at c1285e06baedf19bd97d46fa8e169aabdbef1c67)

## Acceptance Criteria

- [x] AC1 — Dry-run evidence shows the exact skill IDs, dependencies, project paths, and source refs or pins; scoped changes are approved and installed through the owning catalog.
- [x] AC2 — A fresh checkout can discover the named project-local skills and resolve the workflow dependencies even without same-name user-scope copies. Existing project skill permissions, repo-owned skills and other catalogs' files remain usable.
- [ ] AC3 — The PR commits the project skill files and their provenance, plus any explicitly approved project skill allow rules and applicable Betekk pin. Required repo checks pass and the PR merges into `dev`, closing this issue. *(PR creation, merge and CI adjudication are parent-owned per run scope; this run delivers the green-verifier tree and honest gate evidence, and flags the one structurally red CI lane under Risks.)*

Approved scope (from the ticket, verified against the rollout draft): 18 CivilTekk skills at
`v22.3.0`, all project-local, **no** Betekk assistant, **no** Betekk pin (`.agents/betekk-skills.json`
does not exist on the base and must not be created). IDs:

architecture-review-skill, civiltekk-documentation-inline-skill, civiltekk-git-commits-skill,
civiltekk-pr-workflow-skill, civiltekk-skills-assistant, code-review-inline-skill, grilling-skill,
language-review-checklists-skill, linting-inline-skill, plan-execution-skill,
requirements-inline-skill, responsive-audit-inline-skill, reviewer-baseline-skill,
solution-docs-skill, testing-inline-skill, ticketing-skill, verification-loop-skill,
worktree-pipeline-skill.

## Dependency & Consumer Map

| Node (file/module) | Depends on (must precede) | Consumers (who depends on this) | Change risk |
|---------------------|---------------------------|---------------------------------|-------------|
| `.agents/skills/<18 approved ids>/**` + `.skill-source.json` sidecars | Pinned source `/tmp/opencode/canvastekk-rollout-sources/civil-v22.3.0/skills/<id>`; Phase 1 preview match | OpenCode project-scope discovery (fresh checkouts, CI verifier's isolated discovery); pipeline skill dependency resolution (plan-execution → verification-loop, code-review-inline, civiltekk-pr-workflow, …); adverse consumer: repo `skill-mirror-guard` CI job (expects `.agents/skills` ≡ bundled `data/skills`, see Risks R1) | med |
| `.agents/skills/canvastekk-node-patterns/`, `.agents/skills/canvastekk-workflow-sdk-assistant/` | — (must NOT change) | `npx` installer (`installer/init.mjs` reads the mirror), wheel packaging (`python/canvastekk_workflow_sdk/data/skills/` is the canonical twin), `skill-mirror-guard` | none — preserved |
| `opencode.json` (permissions array only) | Phase 2 installed IDs | OpenCode skill permission resolution for project agents (build agent rules); canonical verifier's config parity check (existing rules retained in order, new rules exact `action=skill/effect=allow` for approved IDs) | low |
| `.opencode/**` (installer-generated: agents, project config, init manifest) | Phase 2 | Local OpenCode discovery only; gitignored in this repo (checked: `git check-ignore .opencode/` exit 0), never committed | none on tree |
| `PLANS/PLAN-446.md` | — | Pipeline evidence (PR review, gate memo, verifier touched-file allowlist) | low |

## Implementation Phases

### Phase 1: Scope-validated preview (read-only)
- [x] **1.1** Run the pinned rollout wrapper in `--preview` mode against the worktree (`node /tmp/opencode/install-canvastekk-project-skills.mjs canvastekk-workflow-sdk <wt> --preview`) and require its internal scope assertions to pass (no agents/MCPs/plugins; skills ⊆ approved CivilTekk IDs; no refresh of existing managed skills; approved conflicts only).
    — **Why:** the approved scope is exactly 18 new CivilTekk v22.3.0 skills with no Betekk assistant; the write (Phase 2) is only legitimate after the installer's own plan provably matches that scope (AC1).
    — **Done when:** wrapper exits 0; its printed summary shows `newCivil` = the 18 approved IDs, `existing` = [], `civilConflictsPreserved` = [], `newBetekkPin` = [], `rootConfigToCreate` = null (root `opencode.json` already exists, so allow rules are added by hand in Phase 3); raw output recorded in the Trace.
    — **Consumers affected:** Phase 2 apply; Phase 3 allow-rule resource set.
    — **Done:** wrapper rc=0, all scope fields exact (18 newCivil, empty existing/conflicts/pins, null rootConfigToCreate); files: none (read-only); fixes: none

### Phase 2: Install the 18 pinned skills (apply)
- [x] **2.1** Run the identical wrapper command with `--apply`, then verify the tree: all 18 `.agents/skills/<id>/SKILL.md` exist; every sidecar stamps `github:darellchua2/civiltekk-skills` @ `v22.3.0` (version 22.3.0); the two repo-owned skills and every pre-existing tracked file outside `.agents/skills/` are untouched; `.opencode/` stays untracked (ignored).
    — **Why:** this is the rollout's core addition target (all 18 IDs verified absent on the base before starting); the wrapper's apply path preserves the pre-install AGENTS.md byte-exact and refuses to refresh existing managed skills.
    — **Done when:** `git status --porcelain` lists additions only under `.agents/skills/` (plus the later PLAN edit); a loop over the 18 IDs finds each SKILL.md; each `.skill-source.json` parses with the expected source/ref/version; `git check-ignore -q .opencode/` exits 0.
    — **Consumers affected:** Phase 3 (resource IDs), Phase 4 gates, canonical verifier, OpenCode discovery in fresh checkouts (AC2).
    — **Done:** apply rc=0 ("conflict (preserved): existing AGENTS.md is curated … not overwritten"); 18/18 SKILL.md present; 18/18 stamps = `github:darellchua2/civiltekk-skills.git@v22.3.0` (verifier-normalized form); tracked diff empty outside the 18 new dirs; `.opencode` ignored; files: .agents/skills/<18 ids>/; fixes: none

### Phase 3: Exact allow rules in root opencode.json
- [x] **3.1** Append 18 permission rules (one per installed ID, `action=skill`, `effect=allow`) after the two existing rules in `opencode.json`, changing nothing else in the file.
    — **Why:** a fresh checkout without user-scope copies must be able to load the installed skills (AC2); the canonical verifier requires existing rules retained byte-identically **in order**, existing non-permission config untouched, and new rules limited to exact `skill/allow` entries for approved IDs — this is the "add only exact skill allows" instruction.
    — **Done when:** `JSON.parse` succeeds; rules 0–1 are byte-identical to `origin/dev:opencode.json` rules (`civiltekk-pr-workflow-skill`, `canvastekk-workflow-sdk-assistant`); rules 2–19 are the 18 exact allows in the approved order; `git diff origin/dev -- opencode.json` shows append-only permission lines.
    — **Consumers affected:** OpenCode permission resolution; canonical verifier config parity check.
    — **Done:** 17 new exact allows appended (18th approved ID `civiltekk-pr-workflow-skill` already allowed by retained rule 0 — a duplicate allow would not be an exact-add); probe confirms: 2 rules retained in order, all 18 approved IDs covered, no duplicate rules, top-level keys unchanged; files: opencode.json; fixes: probe expectation corrected, file unchanged

### Phase 4: Repo-local gates in own env (raw exit statuses)
- [x] **4.1** Run the Python lint gate exactly as CI does (`ruff check canvastekk_workflow_sdk/ tests/ scripts/` from `python/`) inside an in-worktree poetry environment (`POETRY_VIRTUALENVS_IN_PROJECT=true`, throwaway `HOME`/`XDG_*` in scratch per the worker brief and the repo runbook entry on poetry environments).
    — **Why:** `ci-python.yml`'s `lint-and-test` job is unconditional in a workflow whose `paths` include `.agents/skills/**` (lines 10 and 20), so the PR lane runs it; it must be executed, not marked N/A.
    — **Done when:** raw exit status 0 recorded in the Trace (or a raw failure investigated — never silent).
    — **Consumers affected:** exit gate (5.3); parent's PR.
    — **Done:** poetry install rc=0 (env at `python/.venv`, SDK 0.54.0 editable, resolved path verified inside the worktree; user-scope untouched — note: the `poetry` launcher being a user-scope shim meant a throwaway `HOME` broke its import, so real `HOME` + scratch `XDG_*` was used, keeping every poetry write out of user config/cache); ruff rc=0 "All checks passed!"; fixes: none
- [x] **4.2** Run the Python unit gate exactly as CI does (`pytest -v --cov=canvastekk_workflow_sdk --cov-report=term-missing` from `python/`) in the same in-worktree environment.
    — **Why:** same unconditional job as 4.1; proves the skills-only change leaves the Python contract untouched (the bundled-skills routing test `test_bundled_skill_routing.py` guards wheel text, which this change does not touch).
    — **Done when:** raw exit status 0 recorded (or a raw failure investigated).
    — **Consumers affected:** exit gate (5.3); parent's PR.
    — **Done:** pytest rc=0, 2778 passed in 101.70s (full suite, CI-parity args minus the CI-only coverage.xml upload artifact); Python CLI `init` tests unaffected — they read the wheel's `data/skills`, not the mirror; fixes: none
- [x] **4.3** Replay the `skill-mirror-guard` job command locally (`diff -r .agents/skills python/canvastekk_workflow_sdk/data/skills`) and record the raw exit status with its full "Only in" list.
    — **Why:** the job is unconditional in the triggered workflow (`ci-python.yml` lines 181–207) — the instruction forbids marking unconditional gates N/A. The expected failure is the run's known skills-only contract conflict: the guard enforces the mirror-equality decision (`docs/decisions.md` line 143, "Repository skills mirror the bundled copy, held equal by a CI guard", Created 2026-09-25) while the rollout requires foreign catalog skills in `.agents/skills/`. Root cause proven pre-apply, read-only: a `/tmp` simulation of the end-state layout exits 1 with exactly 18 `Only in` lines, and the verifier's touched-file allowlist excludes `python/**` and `.github/**`, so no in-scope fix exists. Mitigation is parent-owned adjudication (R1).
    — **Done when:** raw exit status 1 recorded with the 18-line evidence; no out-of-scope "fix" attempted (guard workflow and `data/skills` untouched).
    — **Consumers affected:** parent's PR/merge decision; rollout contract for this repo.
    — **Done:** replay rc=1 with exactly 18 `Only in` lines (byte-for-byte the pre-apply simulation's verdict); guard workflow and `data/skills` untouched; fixes: none (none permitted in scope)
- [x] **4.4** Record the CI-applicability table for every remaining workflow lane with its trigger evidence: `ci-typescript.yml` (paths `typescript/**` + itself — untouched → not triggered), `ci-workflows.yml` (paths `.github/workflows/**` — untouched → not triggered), `release-verify.yml` (paths `python/**`, `typescript/**`, `release-verify/**` — untouched → not triggered), `ci-python.yml` `schema-stability` (job-level paths-filter on schema modules — filter false → job self-skips), `ci-python.yml` `echo-node-tests` (job-level paths-filter on `examples/echo_node/**`, `python/**` — filter false → job self-skips), `release.yml` (dev-push only; parent owns merge — noted, not runnable from this branch).
    — **Why:** the run instruction requires honest CI applicability inspection; conditional lanes are justified N/A by their own filters, unconditional lanes are never N/A (4.1–4.3 ran).
    — **Done when:** the table appears in the PLAN's Trace with per-lane citations; no unconditional lane is marked N/A.
    — **Consumers affected:** parent's PR review; exit gate (5.3).
    — **Done:** table recorded in Trace; branch diff (PLANS + opencode.json + .agents/skills/**) matches none of the filter paths, derived from `git diff --name-only origin/dev` at commit time; fixes: none

### Phase 5: Implementation commit + full exit gate
- [x] **5.1** Stage exactly the 18 skill directories, `opencode.json`, and the ticked PLAN; commit as `chore(skills): install CivilTekk v22.3.0 project-local skills` with a blank-line-separated `Refs: #446` footer.
    — **Why:** one atomic concern (install + its discovery allows + evidence); scoped staging is what keeps generated `.opencode` artifacts out (they are ignored anyway) and is the staged-tree evidence base for the gate.
    — **Done when:** `git diff --cached --name-only` before commit shows only approved paths (18 skill dirs + `opencode.json` + `PLANS/PLAN-446.md`); commit message passes the commit-message contract (no commitlint config in this repo — checked: no `commitlint.config.*`/`.commitlintrc*`/package.json key, so the strict gate is not armed; the blank-footer rule is still enforced; no closing keyword paired with the reference).
    — **Consumers affected:** canonical verifier (5.2); parent's PR citation of the gated SHA.
    — **Done:** staged check before commit: exactly 2 files outside `.agents/skills/` (opencode.json, PLAN) + 18 skill dirs (81 files, +7518/−8); commit-message gate not armed (verified absent) — footer blank-separated, no closing keyword, body wrapped ≤72; message amended once for body width before anything cited the SHA; commit `fc84a45` (full: fc84a45df89def1a38950da32e01262a5d964b47); fixes: none
- [x] **5.2** Run the canonical rollout verifier against the commit: `node /tmp/opencode/verify-canvastekk-skill-rollout.mjs canvastekk-workflow-sdk <wt> HEAD origin/dev`.
    — **Why:** it is the rollout's acceptance contract — source byte checks against the pinned v22.3.0 tree, provenance stamps, pin/scope protection, and isolated OpenCode discovery (isolated HOME, no user-scope copies) with the root-config allows in effect (AC2's mechanical proof).
    — **Done when:** exit 0 printing the 18-skill summary with 18 new exact provenance stamps and no retained-existing entries (this repo had none).
    — **Consumers affected:** exit gate (5.3); parent's PR.
    — **Done:** rc=0 at `fc84a45`: "18 approved skills tracked; 18 new exact provenance stamps; existing Betekk pins and tracked configuration protected" + "OpenCode registered all 18 requested skills at project-local paths (isolated HOME, no user-scope copies)" (21 build skill rules checked incl. the test global deny-all, all 18 effective-allow); fixes: none
- [x] **5.3** Run the full exit gate per `verification-loop-skill` (tier=full: every applicable repo gate on the committed tree — 4.1, 4.2 green; 4.3 recorded red with root cause; 5.2 green), then append the honest `GATE <implementation commit SHA> tier=full` memo line and the gate table to the PLAN's Trace in a docs-only commit (`docs(plan): record gate evidence for #446` shape).
    — **Why:** the run's last gate is the ticket exit gate and must be full tier; the memo must name the exact implementation commit SHA the parent's PR will cite, and honesty requires the red lane inside it — the branch is **not pushed** while a required repo gate is red (push-only-green), so the parent receives the tree, evidence, and the R1 adjudication together.
    — **Done when:** docs commit touches only `PLANS/PLAN-446.md`; the GATE line cites the implementation commit SHA from 5.1; verifier still exits 0 at the docs commit's HEAD (PLANS is on the verifier's allowlist).
    — **Consumers affected:** parent's PR creation and merge decision.
    — **Done:** exit gate on the `fc84a45` tree (working tree identical to HEAD at run time — tracked clean): lint=t (4.1 rc=0), unit=t full suite (4.2 rc=0, 2778 passed), build=t (`poetry build` rc=0, wheel contains no `.agents` entries, bundled `data/skills` unchanged, `dist/` ignored), typecheck=n.a (no typecheck step exists in the triggered CI lane or the repo's gate surface), e2e=n.a (E2E rule: no Playwright, no frontend); mirror-guard red recorded in the Trace table + LOG line; GATE memo appended below; docs commit contains only this file; verifier re-run at the docs HEAD recorded in the run report (deterministic green given the allowlist — only this allowlisted file changes)

## Technical Notes

- Installer wrapper contract (`/tmp/opencode/install-canvastekk-project-skills.mjs`): reads the approved draft, drives the pinned CivilTekk installer `civil-v22.3.0/installer/init.mjs` with throwaway HOME, asserts exact scope, refuses refreshes of existing managed skills, restores AGENTS.md byte-exact if touched. Root `opencode.json` already exists (lines 3–6: two allow rules), so the wrapper adds no rules — Phase 3 does, under the verifier's parity rules.
- Verifier contract (`/tmp/opencode/verify-canvastekk-skill-rollout.mjs`): per new skill, byte-compares every tracked file with the pinned source, requires `.skill-source.json` with `github:darellchua2/civiltekk-skills` @ `v22.3.0` and exact file enumeration; forbids a new `.agents/betekk-skills.json` (none exists on base, none approved); limits touched files to `.agents/skills/**`, `.agents/betekk-skills.json` (pre-existing only), `AGENTS.md`, `PLANS/PLAN-446.md`, and the `opencode.json(c)` permission arrays; then runs isolated OpenCode discovery for all 18 IDs.
- Repo-owned skills (`canvastekk-node-patterns`, `canvastekk-workflow-sdk-assistant`) are mirrors of `python/canvastekk_workflow_sdk/data/skills/` and stay untouched; the bundled-routing decision (`docs/decisions.md` line 87) keeps wheel text free of private-catalog references — this rollout adds nothing to the wheel.
- Ticket start transition: GitHub issue — no-op (no status field; `Closes #446` is parent-owned in the PR body).

## Dependencies

- Epic betekk/canvastekk-tracker#4506; sibling repos roll out independently.
- Parent owns PR creation, CI adjudication, merge, and cleanup (run scope: Steps 2–9 only).
- Blocker for push: R1 below (mirror-guard conflict) requires parent adjudication before the branch may leave the machine green.

## Risks & Mitigation

- **R1 (known, structural): `skill-mirror-guard` CI job goes red on any correct rollout.** The job runs `diff -r .agents/skills python/canvastekk_workflow_sdk/data/skills` unconditionally (`ci-python.yml` 181–207) on a workflow triggered by `.agents/skills/**` (lines 10, 20); the rollout adds 18 catalog skills only to `.agents/skills/`; simulation exits 1 with exactly 18 `Only in` lines; the verifier allowlist excludes `python/**` and `.github/**`, so no in-scope fix exists. **Mitigation:** run the gate honestly (4.3), hold the push, relay to parent with the evidence. Parent's options include a guard update that scopes the diff to the bundled skill set (coordinated workflow + verifier-allowance change) or a different treatment for this repo. The repo's own decision record owns the mirror rule, so this is an adjudicated design choice, not a local bug.
- **R2: installer refreshes or overwrites repo-owned artifacts.** Mitigated: wrapper refuses refreshes; Phase 2 verifies the two repo-owned skill dirs and AGENTS.md are byte-unchanged; verifier fails on any changed existing skill.
- **R2b (surfaced at review, same root cause as R1): the `npx` install surface lists foreign skills.** `installer/init.mjs` reads `SKILLS_SRC = .agents/skills` (`installer/init.mjs:23`) and `listSkills()` has no filter (`:83-98`), while the README teaches end users `npx github:betekk/canvastekk-workflow-sdk list` / `add <skill>` (`README.md:650-659`). After this rollout the SDK's public installer offers the 18 CivilTekk process skills to every SDK consumer (plain `init` installs all listed skills). No test covers the JS installer's list, so no local gate catches it. Parent adjudication should treat this together with R1 — both stem from one directory serving three roles (agent discovery, wheel mirror, installer source).
- **R3: provenance/content drift from the pinned source.** Mitigated: verifier byte-compares every installed file against `/tmp/opencode/canvastekk-rollout-sources/civil-v22.3.0/skills/<id>` and the stamp's file enumeration.
- **R4: generated `.opencode` artifacts committed.** Mitigated: `.opencode/` is gitignored here (checked); Phase 5 stages explicit paths only.

## Trace

(appended during execution: preview output, gate table with raw exit statuses, GATE memo)

- 1.1 preview (rc=0, wrapper scope assertions passed): `newCivil` = all 18 approved IDs; `existing` = []; `civilConflictsPreserved` = []; `newBetekkPin` = []; `rootConfigToCreate` = null.
- 2.1 apply (rc=0): 18 skills installed; installer note "existing project config/skills detected — generated rules are allow-only, no deny-all (#800)"; installer preserved curated AGENTS.md ("conflict (preserved) … not overwritten (#4470)").
- Gate table (own env, in-worktree venv, scratch XDG state; raw exit statuses):
  | Gate | Command (cwd) | Raw rc | Verdict |
  |---|---|---|---|
  | Python lint (CI parity, `ci-python.yml` lint-and-test) | `poetry run ruff check canvastekk_workflow_sdk/ tests/ scripts/` (python/) | 0 | green |
  | Python unit, full suite (same job) | `poetry run pytest -v --cov=canvastekk_workflow_sdk --cov-report=term-missing` (python/) | 0 — 2778 passed | green |
  | `skill-mirror-guard` (unconditional job, `ci-python.yml` 181–207) | `diff -r .agents/skills python/canvastekk_workflow_sdk/data/skills` (repo root) | **1** — 18 `Only in` lines | **red, structural (R1)** — root-caused pre-apply by /tmp simulation; no in-scope fix (verifier allowlist excludes `python/**`, `.github/**`); parent adjudication required; push held |
  | Canonical rollout verifier (5.2) | `node /tmp/opencode/verify-canvastekk-skill-rollout.mjs canvastekk-workflow-sdk <wt> HEAD origin/dev` | recorded at 5.2 | — |
- CI applicability (4.4; every lane inspected, unconditional lanes never N/A):
  | Lane | Trigger evidence | Disposition |
  |---|---|---|
  | `ci-python.yml` lint-and-test | workflow paths include `.agents/skills/**` (lines 10, 20); job unconditional | RAN — green (4.1, 4.2) |
  | `ci-python.yml` skill-mirror-guard | same trigger; job unconditional (181–207) | RAN — red, structural (4.3, R1) |
  | `ci-python.yml` schema-stability | job `if: pull_request` + paths-filter on 4 schema modules | N/A (conditional) — branch touches none; job self-skips |
  | `ci-python.yml` echo-node-tests | job `if: pull_request` + paths-filter `examples/echo_node/**`, `python/**`, workflow file | N/A (conditional) — branch touches none; job self-skips |
  | `ci-typescript.yml` | workflow paths `typescript/**` + itself | N/A — branch touches none; workflow not triggered |
  | `ci-workflows.yml` | workflow paths `.github/workflows/**` | N/A — branch touches none; workflow not triggered |
  | `release-verify.yml` | workflow paths `python/**`, `typescript/**`, `release-verify/**` | N/A — branch touches none; workflow not triggered |
  | `release.yml` | `push` to `dev` only | N/A for the PR lane — parent owns merge; runs post-squash on dev |
- LOG: ticket exit gate escalated to tier=full unconditionally (last gate of the run).
- LOG: `skill-mirror-guard` rc=1 — structural conflict R1: 18 `Only in` lines, byte-for-byte the pre-apply /tmp simulation's verdict; guard workflow and bundled `data/skills` untouched (no in-scope fix exists — the rollout verifier's touched-file allowlist excludes `python/**` and `.github/**`); push held under push-only-green; parent adjudication required.
- LOG: canonical rollout verifier rc=0 at `fc84a45` (18 exact provenance stamps; isolated OpenCode discovery passed).
- GATE fc84a45 tier=full lint=t typecheck=n.a build=t unit=t e2e=n.a
- Push status: **held** — required repo gate `skill-mirror-guard` red (R1, structural); branch `feat/446` local at the docs-evidence commit; parent decides after adjudication.
- SKIP AC3 (partial, parent-owned): legs 1–2 verified (files + provenance committed in `fc84a45`; allow rules in the same commit; applicable Betekk pin: none — no `.agents/betekk-skills.json` on base, none approved). Leg 3 ("required repo checks pass and the PR merges") cannot be ticked: `skill-mirror-guard` is structurally red (R1) and PR/merge are outside this run's scope. Residue deliberately left unchecked — the only unmet item, reported per the exit contract.
