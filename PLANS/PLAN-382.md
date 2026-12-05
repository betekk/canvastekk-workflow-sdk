# PLAN: Shipped skills and AGENTS template route to the skills `init` copies

**Branch**: feat/382
**Issue**: https://github.com/betekk/canvastekk-workflow-sdk/issues/382
**Base**: dev (origin/dev 5fb4053, SDK v1.19.0)
**Epic**: betekk/canvastekk-tracker#4429

## Acceptance Criteria
- [ ] AC1 `git grep canvastekk-node-builder` finds no routing to it in the shipped skills, the template or the mirror (history notes may stay).
- [ ] AC2 The assistant's CREATE route names the current authoring path; the mirror `diff -r` stays empty.
- [ ] AC3 Released, so betekk/canvastekk-ifc-service-app#844 installs the corrected assistant.
  The release is the main session's Step 10 (PR label `patch,release`, v1.19.1). This branch proves the wheel content in step 3.3 and leaves this box open.

## Re-validation deltas (ticket vs origin/dev, 2026-12-05)

1. **All seven references are where the ticket says.** Assistant `SKILL.md` lines 17, 22, 86, 174; patterns `SKILL.md` lines 29, 31; template line 9; the same lines in the `.agents/skills` mirror. Reproduced with the worktree's SDK: `init --only canvastekk-workflow-sdk-assistant --agents-md` leaves 5, the full `init` 7. Recorded on the ticket (issuecomment-7435507701).
2. **Nothing in the SDK replaced the skill.** #151 (`dce454a`, 2026-10-17) deleted both copies because betekk-skills v1.7.0 had made its catalog copy canonical. The skill still exists in `betekk/betekk-skills` (`skills/canvastekk-node-builder/`, tag v1.18.0), a private repository. The SDK repository is public.
3. **What the SDK ships for authoring a node:** the assistant (contract, structure rules, dependency decision, offline gate) and `canvastekk-node-patterns` (workflow input contract, 10 code examples, test patterns). File templates, Dockerfile and registration live in the repository: `docs/EXTERNAL-AUTHOR-GUIDE.md` (steps 1 to 5), `python/README.md`, `examples/echo_node/` (handler, Dockerfile, `pyproject.toml`, tests).
4. **One stale pointer outside the ticket's list, inside the brief's scope:** `README.md:319` sends readers to "the node-builder skill's *Engine Registration* section for credential paths". The SDK's own text is `docs/EXTERNAL-AUTHOR-GUIDE.md`, Step 5 "Register with the Engine".
5. **No PLAN draft, BRD or SRS to adopt.** This repository has no `AGENTS.md` of its own; the brief's repo rules apply.
6. **Observed, not in scope:** `init --only canvastekk-workflow-sdk-assistant --agents-md` writes a template whose four other rows route to `canvastekk-node-patterns`, which `--only` did not copy. That is #373's documented choice (the template is not filtered by `--only`), and it names a skill `init` does ship.

## Dependency & Consumer Map

| Node (file/module) | Depends on (must precede) | Consumers (who depends on this) | Change risk |
|---|---|---|---|
| `python/canvastekk_workflow_sdk/data/skills/canvastekk-workflow-sdk-assistant/SKILL.md` (bundled canonical) | none: prose; no code parses it | every project that ran `init`, including `init --only canvastekk-workflow-sdk-assistant` (the consumer's form, betekk/canvastekk-ifc-service-app#844); the npx installer's `list` (frontmatter `description` only, unchanged); CI `skill-mirror-guard` | Low: ships in the wheel, read by agents |
| `python/canvastekk_workflow_sdk/data/skills/canvastekk-node-patterns/SKILL.md` (bundled canonical) | none | same as above | Low |
| `.agents/skills/*/SKILL.md` (mirror) | the two canonical files: copied in the same commit | `installer/init.mjs:23` (reads the mirror, not the wheel copy); repository agents; CI `skill-mirror-guard` (`diff -r`) | Low while copied together |
| `python/canvastekk_workflow_sdk/data/templates/AGENTS.md` | none | `init --agents-md` (`_write_agents_md`, `__main__.py:638`): written byte-for-byte, or appended to an existing file | Low to medium: `--agents-md` output changes on purpose |
| `python/tests/test_bundled_skill_routing.py` (new) | the shipped files above | CI `lint-and-test` (Python 3.12, 3.13) | Low: read-only test |
| `README.md:319` | none | README readers | Low: docs |

No cross-module node: the CLI copies bytes (`shutil.copy2`, `__main__.py:614`), the installer reads directory names and the frontmatter `description`, and no code parses the prose.

## Implementation Phases

### Phase 1: Route the shipped text to the skills `init` copies
- [ ] **1.1** Re-route the bundled assistant (`data/skills/canvastekk-workflow-sdk-assistant/SKILL.md`): the CREATE dispatch row loads `canvastekk-node-patterns` and finishes at the offline gate; the sibling list names the one bundled sibling and says the SDK bundles just these two skills; the closing sentence of §CREATE generates the code from the patterns skill and `examples/echo_node/`; the closing pointer sends deep mechanics to the SDK repository's docs. The frontmatter is not edited.
    — **Why:** this is the entry point every `init` installs, including the `--only canvastekk-workflow-sdk-assistant` form the consumer uses; four of the seven stale references sit in it
    — **Done when:** `grep -n canvastekk-node-builder` on the file prints nothing; every `canvastekk-*` name in it is a bundled skill or the package name; every repository path it names for deep mechanics exists (`test -e` for `docs/EXTERNAL-AUTHOR-GUIDE.md`, `python/README.md`, `examples/echo_node`); the frontmatter block (first `---` to second `---`) is byte-identical to `origin/dev`
    — **Consumers affected:** agents in every project that ran `init`; the npx installer's `list` (frontmatter only, unchanged)
- [ ] **1.2** Re-word the two companion sentences in the bundled patterns skill (`data/skills/canvastekk-node-patterns/SKILL.md`, § When to use me): it complements `canvastekk-workflow-sdk-assistant`, which gates the contract while this skill supplies the code. The frontmatter is not edited.
    — **Why:** the skill calls a skill that is not installed its companion and tells the agent to load both; the bundled assistant is the skill that actually precedes it
    — **Done when:** `grep -n canvastekk-node-builder` on the file prints nothing; both sentences name `canvastekk-workflow-sdk-assistant`; the frontmatter block is byte-identical to `origin/dev`
    — **Consumers affected:** agents loading the patterns skill; `init` users
- [ ] **1.3** Re-route the template row for "Create a workflow node …" (`data/templates/AGENTS.md`): `canvastekk-workflow-sdk-assistant` → `canvastekk-node-patterns`, "then patterns for the code and test examples"
    — **Why:** `init --agents-md` writes this file into user projects; it is the reference a human reader sees first
    — **Done when:** `git diff origin/dev -- python/canvastekk_workflow_sdk/data/templates/AGENTS.md` shows exactly one changed line, and its "Skill to Load" cell names only `canvastekk-workflow-sdk-assistant` and `canvastekk-node-patterns`
    — **Consumers affected:** `init --agents-md` output (text changes on purpose; no CLI behaviour changes, shown by 3.1); projects that re-run `init --agents-md --force`
- [ ] **1.4** Copy both canonical `SKILL.md` files over the `.agents/skills` mirror in the same commit
    — **Why:** the npx installer reads the mirror (`installer/init.mjs:23`), not the wheel copy, and the CI `skill-mirror-guard` fails when they differ (PLAN-102 hit exactly this)
    — **Done when:** `diff -r .agents/skills python/canvastekk_workflow_sdk/data/skills` exits 0 with no output, and `cmp` exits 0 for both mirror files against their canonical copies
    — **Consumers affected:** npx installer users; CI `skill-mirror-guard`; repository agents
- [ ] **1.5** Pin the rule with `python/tests/test_bundled_skill_routing.py`: every `canvastekk-*` name in a file under `data/skills` or `data/templates` is a bundled skill or the package name `canvastekk-workflow-sdk`; a second test fails when the shipped-file list comes back empty (an empty `parametrize` would otherwise skip silently)
    — **Why:** #151 removed the skill and left seven references for seven weeks because nothing checked the shipped text; the criterion's `git grep` is a one-time check unless a test holds the rule
    — **Done when:** on a `git archive origin/dev` extract with the new test file copied in, the file fails with exactly 3 cases, each message naming `canvastekk-node-builder`; on the branch it passes (4 cases); `ruff check` is clean on it; `tests/test_cli_init.py` still passes (6 cases)
    — **Consumers affected:** CI `lint-and-test`
- [ ] **1.6** Commit Phase 1 (canonical skills, template, mirror, test, PLAN ticks 1.1 to 1.5) as `fix(skills): route the bundled skills and AGENTS template to the skills init ships`
    — **Why:** one reversible concern, the shipped text and the test that holds it; the mirror rides the same commit so every commit keeps the mirror guard green
    — **Done when:** `git show --stat HEAD` lists exactly the two canonical `SKILL.md` files, the two mirror `SKILL.md` files, the template, the new test and this PLAN
    — **Consumers affected:** none

### Phase 2: The README pointer
- [ ] **2.1** Point `README.md:319` ("see the node-builder skill's *Engine Registration* section for credential paths") at the SDK's own text, `docs/EXTERNAL-AUTHOR-GUIDE.md` Step 5 "Register with the Engine"; commit as `docs(readme): point the registration note at the external author guide`
    — **Why:** after this change nothing in the repository names the removed skill outside `PLANS/`, `LEARNINGS/` and `CHANGELOG.md`; the sentence currently sends readers to a section no shipped skill has
    — **Done when:** `git grep -n canvastekk-node-builder -- . ':!PLANS' ':!LEARNINGS' ':!CHANGELOG.md'` prints nothing; `grep -n '^## Step 5: Register with the Engine' docs/EXTERNAL-AUTHOR-GUIDE.md` finds the heading the link targets; the commit contains `README.md` and this PLAN only
    — **Consumers affected:** README readers

### Phase 3: Verification and handoff
- [ ] **3.1** Differential `init` snapshot: run the same scenarios against a `git archive origin/dev` extract and against the branch; compare exit code, stdout, stderr and the written files with modes, then the file hashes
    — **Why:** the template and skill text change on purpose, and nothing else may; this is the byte-level reasoning #373 used for its default path
    — **Done when:** every scenario matches in exit code, stdout, stderr and the list of files with modes; sha256 differs only for the two `SKILL.md` files and `AGENTS.md`; each differing installed file is byte-identical to the branch's canonical copy
    — **Consumers affected:** none (evidence only)
- [ ] **3.2** Run the full exit gate with the commands of `ci-python.yml` and `ci-typescript.yml` and record the memo under `## Trace`
    — **Why:** the pushed SHA must carry a green `tier=full` memo
    — **Done when:** ruff, pytest, both `tsc` runs, eslint, vitest, the tsup build and the pack smoke exit 0; the skill-mirror `diff -r` is empty; `## Trace` carries the `GATE <short-sha> tier=full` line
    — **Consumers affected:** Step 10 PR citation
- [ ] **3.3** Prove the release artefact carries the corrected text: build the wheel from the branch into a scratch directory, unpack it, and compare its `data/skills/*/SKILL.md` and `data/templates/AGENTS.md` with the canonical files
    — **Why:** AC3 says "Released, so betekk/canvastekk-ifc-service-app#844 installs the corrected assistant"; the release is the main session's step, and this is the part the branch can show
    — **Done when:** the three files in the wheel are byte-identical to the branch's canonical copies, and no text file in the wheel names a skill outside the bundle
    — **Consumers affected:** the v1.19.1 release; betekk/canvastekk-ifc-service-app#844
- [ ] **3.4** Commit the Phase 3 evidence (ticks 3.1 to 3.3, the gate memo) as `docs(plan): record exit gate for #382`
    — **Why:** Phase 3 produces evidence, not code, so its PLAN update is the phase's commit; the memo cites the commit it gated
    — **Done when:** the commit contains this PLAN only
    — **Consumers affected:** none

## Decisions

- **The CREATE route.** `canvastekk-workflow-sdk-assistant` (§The contract, §CREATE dependency decision, offline gate) → `canvastekk-node-patterns` (code and test patterns), with the SDK repository's `docs/EXTERNAL-AUTHOR-GUIDE.md`, `python/README.md` and `examples/echo_node/` for file templates, Dockerfile and registration. This is what `init` can copy and what the wheel ships; it is also what `README.md` § AI Agent Setup already describes ("the assistant skill gates the request on the node contract, then the patterns skill generates the correct SDK patterns").
- **No shipped text names `canvastekk-node-builder`, not even as a history note.** The criterion allows a history note; the implementation adds none. The SDK repository is public and the betekk-skills catalog is private, so a pointer to the catalog copy sends every reader outside the org to a skill they cannot install, which is the reported defect. A zero-mention rule is also the only form a test can enforce without judging what counts as history. Betekk repositories that want the builder pin it per repository (`.agents/betekk-skills.json`), as betekk/canvastekk-ifc-service-app#844 does.
- **The new test is stricter than the criterion's parenthetical by design.** It forbids any `canvastekk-*` name in the shipped text that is neither a bundled skill nor the package name. A later history note would need the test changed first, which is the intended friction.
- **The `init --agents-md` template output changes on purpose** (one table row). No CLI behaviour changes: 3.1 shows every scenario matching `origin/dev` in exit code, output and file list. A project whose `AGENTS.md` was generated by an earlier SDK keeps the old row until it re-runs `init --agents-md --force` (the CLI leaves a file that already carries the marker alone); the assistant text now resolves that dead end by itself.
- **Frontmatter is not edited.** `installer/init.mjs` prints each skill's frontmatter `description` in `list`; neither description names the removed skill.
- **README scope.** Only line 319 changes. The "How it works" sentence of § AI Agent Setup already routes assistant → patterns (corrected in #373) and stays.
- **No TypeScript change.** The TypeScript package ships no skills; the npx installer reads the `.agents/skills` mirror, which Phase 1 updates.
- **No CHANGELOG edit and no version bump.** `CHANGELOG.md` is generated by git-cliff in the release workflow; the main session labels the PR `patch,release`.
- **AC3 stays open on this branch.** The release is outside the branch; step 3.3 proves the wheel content and the box is left unticked, as PLAN-366 did for its release criterion.

## Technical Notes

- Assistant edits, four places: intro line ("I do not carry code examples — those live in the sibling skill (below) and the SDK repository's docs"); CREATE row of the mode-dispatch table; the "Sibling skills" paragraph (now one sibling, plus how `init` installs it and what to do when another file names a skill that is not installed); the closing sentence of §CREATE; the closing "Deep mechanics" pointer (now the repository docs). Lines 21 to 23 and 173 to 175 are rewritten as paragraphs of the same width (about 80 columns) as the rest of the file.
- Patterns edit, two lines (29 and 31): the "has been loaded" bullet becomes "You are creating a node from scratch and need code for the handler"; the "complements" sentence names the assistant.
- The new test reads `Path(__file__).resolve().parents[1] / "canvastekk_workflow_sdk" / "data"`, the same repository-relative convention as `test_cli_init.py` (`REPO_PYTHON_DIR`), so it checks the canonical copy and never an installed SDK. The token pattern is `canvastekk-[a-z0-9-]+`; today the shipped text holds four such names (the two skills, the removed one and the package name).
- `TMPDIR` stays unset for the gate: `typescript/tests/workflow-runner.test.ts:181,202` assert the `/tmp/wf-runner-` prefix. Only `scripts/pack-test.sh` runs with `TMPDIR=/tmp/opencode`.

## Risks & Mitigation
- **Mirror drifts from the canonical copy** → both edited and committed together (1.4), checked with `diff -r` in every gate and by the CI `skill-mirror-guard`.
- **A route in the new text points at something that does not exist** → each `Done when` checks paths with `test -e` and skill names against the bundle; the new test holds the name rule.
- **The shipped text changes what `init --agents-md` writes** → intended, stated in the PR body, and bounded by the 3.1 snapshot (text only).
- **The new test flags a legitimate name later** (a skill directory renamed before its siblings are) → the failure message lists the bundled names; fix the text or land the directory.
- **`origin/dev` moves under the branch** → rebase before the final push, re-run the full gate on the rebased tree, push `--force-with-lease`.

## Trace

- Step 5: re-validated on `origin/dev` `5fb4053`; deltas 1 to 6 above; ticket comment https://github.com/betekk/canvastekk-workflow-sdk/issues/382#issuecomment-7435507701.
- Step 6: no PLAN draft, BRD or SRS to adopt; PLAN written new.
- Baseline on the untouched tree `5fb4053`, full gate: green, 9 of 9 commands. Python 2214 passed; TypeScript 1249 passed (44 files); both `tsc` runs, eslint, three tsup builds and the pack smoke exit 0; mirror `diff -r` empty. Environment: the worktree's own `.venv` on Python 3.12.3 from `poetry.lock` with the CI flag `-E fastapi`; Node 24.21.0 after `npm ci --legacy-peer-deps`. A first run set `TMPDIR=/tmp/opencode` and failed 2 `workflow-runner` cases that assert the `/tmp/wf-runner-` prefix (`typescript/tests/workflow-runner.test.ts:181,202`); that was the harness, not the tree, and the gate script no longer sets it (see Technical Notes).
- Step 6 overlap gate: the open PRs on `dev` are seven dependabot PRs (lockfiles and `pyproject.toml` / `package.json`); none touches a file of the Consumer Map, so no hold. `origin/dev` still `5fb4053` at the PLAN commit.
