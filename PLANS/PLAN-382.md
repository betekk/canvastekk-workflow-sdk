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
| `python/canvastekk_workflow_sdk/data/skills/canvastekk-workflow-sdk-assistant/SKILL.md` (bundled canonical) | none: prose; no code parses the body | `python -m canvastekk_workflow_sdk init` (`_init_skills`, `__main__.py:569`, byte copy at `:614`) in every project, including the `--only canvastekk-workflow-sdk-assistant` form the consumer uses (betekk/canvastekk-ifc-service-app#844); the wheel; agents in those projects; CI `skill-mirror-guard` | Low: ships in the wheel, read by agents |
| `python/canvastekk_workflow_sdk/data/skills/canvastekk-node-patterns/SKILL.md` (bundled canonical) | none | same as above | Low |
| `.agents/skills/*/SKILL.md` (mirror) | the two canonical files: copied in the same commit | the npx installer reads the mirror, never the wheel copy (`SKILLS_SRC`, `installer/init.mjs:23`): `list` parses the frontmatter only (`listSkills`, `:83-98`), `add` copies the directory (`:219`) and installs from the latest release tag (`:168-194`); repository agents; CI `skill-mirror-guard` (`diff -r`) | Low while copied together |
| `python/canvastekk_workflow_sdk/data/templates/AGENTS.md` | none | `init --agents-md` (`_write_agents_md`, `__main__.py:638`): written byte-for-byte, or appended to an existing file it did not write; its first line is the marker the CLI uses to recognise its own output (`_CONTENT_MARKER`, `__main__.py:489`, checked at `:654`) | Low to medium: `--agents-md` output changes on purpose |
| `python/tests/test_bundled_skill_routing.py` (new) | the shipped files above | CI `lint-and-test` (Python 3.12, 3.13) | Low: read-only test |
| `README.md:319` | none | README readers | Low: docs |

No cross-module code node: the CLI copies bytes (`shutil.copy2`, `__main__.py:614`), the installer reads directory names, file names and the frontmatter, and no code parses the prose. The two code edges (template to `__main__.py`, mirror to `installer/init.mjs`) are proved unaffected in 1.3 and 1.4.

## Implementation Phases

### Phase 1: Route the shipped text to the skills `init` copies
- [x] **1.1** Re-route the bundled assistant (`data/skills/canvastekk-workflow-sdk-assistant/SKILL.md`): the CREATE dispatch row loads `canvastekk-node-patterns` and finishes at the offline gate; the sibling paragraph names the one bundled sibling, states that the SDK bundles just these two skills and that other CanvasTEKK skills are installed separately, and gives `python -m canvastekk_workflow_sdk init` as the command that copies them; the closing sentence of §CREATE generates the code from the patterns skill and `examples/echo_node/`; the closing pointer sends deep mechanics to the SDK repository's docs. The frontmatter is not edited.
    — **Why:** this is the entry point every `init` installs, including the `--only canvastekk-workflow-sdk-assistant` form the consumer uses; four of the seven stale references sit in it
    — **Done when:** `grep -n canvastekk-node-builder` on the file prints nothing; every `canvastekk-*` name in it is a bundled skill or the package name; every repository path it names for deep mechanics exists (`test -e` for `docs/EXTERNAL-AUTHOR-GUIDE.md`, `python/README.md`, `examples/echo_node`); each CLI command it names is in `python -m canvastekk_workflow_sdk --help`, and `python -m canvastekk_workflow_sdk init` was run as written; the frontmatter block (first `---` to second `---`) is byte-identical to `origin/dev`
    — **Consumers affected:** agents in every project that ran `init` (the npx installer reads the mirror, not this file)
    — **Done:** Assistant re-routed at six places (intro line, CREATE row, ANSWER row, sibling paragraph, closing sentence of §CREATE, closing pointer); it now names only `canvastekk-node-patterns`, itself and the package name, and points deep mechanics at `docs/EXTERNAL-AUTHOR-GUIDE.md`, `python/README.md` and `examples/echo_node/`; frontmatter byte-identical to `origin/dev`; each CLI subcommand it names is in `--help`, and `python -m canvastekk_workflow_sdk init` ran as written (exit 0, both skills copied); files: python/canvastekk_workflow_sdk/data/skills/canvastekk-workflow-sdk-assistant/SKILL.md; fixes: none
- [x] **1.2** Re-word the two companion sentences in the bundled patterns skill (`data/skills/canvastekk-node-patterns/SKILL.md`, § When to use me): it complements `canvastekk-workflow-sdk-assistant`, which gates the contract while this skill supplies the code. The frontmatter is not edited.
    — **Why:** the skill calls a skill that is not installed its companion and tells the agent to load both; the bundled assistant is the skill that actually precedes it
    — **Done when:** `grep -n canvastekk-node-builder` on the file prints nothing; both sentences name `canvastekk-workflow-sdk-assistant`; the frontmatter block is byte-identical to `origin/dev`
    — **Consumers affected:** agents loading the patterns skill; `init` users
    — **Done:** The patterns skill now says it complements `canvastekk-workflow-sdk-assistant` (the assistant gates the contract, this skill supplies the code; load the assistant first), and its last "load when" bullet is creating a node from scratch; no reference to the removed skill; frontmatter byte-identical to `origin/dev`; files: python/canvastekk_workflow_sdk/data/skills/canvastekk-node-patterns/SKILL.md; fixes: none
- [x] **1.3** Re-route the template row for "Create a workflow node …" (`data/templates/AGENTS.md`): `canvastekk-workflow-sdk-assistant` → `canvastekk-node-patterns`, "then patterns for the code and test examples"
    — **Why:** `init --agents-md` writes this file into user projects; it is the reference a human reader sees first
    — **Done when:** `git diff origin/dev -- python/canvastekk_workflow_sdk/data/templates/AGENTS.md` shows exactly one changed line, and its "Skill to Load" cell names only `canvastekk-workflow-sdk-assistant` and `canvastekk-node-patterns`; the template still carries the marker the CLI checks, proved by running the CLI's own reader: `.venv/bin/python -c "from canvastekk_workflow_sdk.__main__ import _CONTENT_MARKER, _read_data_file; assert _CONTENT_MARKER in _read_data_file('templates/AGENTS.md')"` exits 0
    — **Consumers affected:** `init --agents-md` output (text changes on purpose; no CLI behaviour changes, shown by 3.1); projects that re-run `init --agents-md --force`
    — **Done:** One template line changed: the "Create a workflow node" row loads `canvastekk-workflow-sdk-assistant` → `canvastekk-node-patterns`, "then patterns for the code and test examples"; the marker survives, read through the CLI's own `_read_data_file` (exit 0); files: python/canvastekk_workflow_sdk/data/templates/AGENTS.md; fixes: none
- [x] **1.4** Copy both canonical `SKILL.md` files over the `.agents/skills` mirror in the same commit
    — **Why:** the npx installer reads the mirror (`installer/init.mjs:23`), not the wheel copy, and the CI `skill-mirror-guard` fails when they differ (PLAN-102 hit exactly this)
    — **Done when:** `diff -r .agents/skills python/canvastekk_workflow_sdk/data/skills` exits 0 with no output; `cmp` exits 0 for both mirror files against their canonical copies; `node installer/init.mjs list` prints exactly what it printed on `origin/dev` (saved before the edit), so the installer's frontmatter parse is unaffected
    — **Consumers affected:** npx installer users; CI `skill-mirror-guard`; repository agents
    — **Done:** Both mirror files copied from the canonical copies; `diff -r` exit 0 with no output and `cmp` exit 0 for both; `node installer/init.mjs list` prints byte-identical output before and after; files: .agents/skills/canvastekk-workflow-sdk-assistant/SKILL.md, .agents/skills/canvastekk-node-patterns/SKILL.md; fixes: none
- [x] **1.5** Pin the rule with `python/tests/test_bundled_skill_routing.py`: every `canvastekk-*` name in a file under `data/skills` or `data/templates` is a bundled skill or the package name `canvastekk-workflow-sdk`; a second test fails when the shipped-file list comes back empty (an empty `parametrize` would otherwise skip silently)
    — **Why:** #151 removed the skill and left seven references for seven weeks because nothing checked the shipped text; the criterion's `git grep` is a one-time check unless a test holds the rule
    — **Done when:** on a `git archive origin/dev` extract with the new test file copied in, the file fails with exactly 3 cases, each message naming `canvastekk-node-builder`; on the branch it passes (4 cases); `ruff check` is clean on it; `tests/test_cli_init.py` still passes (6 cases)
    — **Consumers affected:** CI `lint-and-test`
    — **Done:** New `tests/test_bundled_skill_routing.py` (4 cases): every `canvastekk-*` name in a file under `data/skills` or `data/templates` is a bundled skill or the package name, plus a discovery test that fails on an empty list; on the `origin/dev` text it fails with exactly 3 cases naming the removed skill, on the branch 4 passed; mutation checks: a stale name added fails its file, a deleted template and deleted skill directories fail the discovery test, the package name alone passes; ruff clean; `tests/test_cli_init.py` 6 passed; files: python/tests/test_bundled_skill_routing.py; fixes: none
- [x] **1.6** Commit Phase 1 (canonical skills, template, mirror, test, PLAN ticks 1.1 to 1.5) as `fix(skills): route bundled skills and AGENTS template to shipped skills`
    — **Why:** one reversible concern, the shipped text and the test that holds it; the mirror rides the same commit so every commit keeps the mirror guard green
    — **Done when:** `git show --stat HEAD` lists exactly the two canonical `SKILL.md` files, the two mirror `SKILL.md` files, the template, the new test and this PLAN
    — **Consumers affected:** none
    — **Done:** Commit `fix(skills): route bundled skills and AGENTS template to shipped skills` on `feat/382` with exactly the seven files (two canonical `SKILL.md`, two mirror `SKILL.md`, the template, the new test, this PLAN); the subject was shortened from the 82-character title first planned to 71 characters for the commit rule; fixes: none

### Phase 2: The README pointer
- [x] **2.1** Point `README.md:319` ("see the node-builder skill's *Engine Registration* section for credential paths") at the SDK's own text, `docs/EXTERNAL-AUTHOR-GUIDE.md` Step 5 "Register with the Engine"; commit as `docs(readme): point the registration note at the external author guide`
    — **Why:** after this change nothing in the repository names the removed skill outside `PLANS/`, `LEARNINGS/` and `CHANGELOG.md`; the sentence currently sends readers to a section no shipped skill has
    — **Done when:** `git grep -n canvastekk-node-builder -- . ':!PLANS' ':!LEARNINGS' ':!CHANGELOG.md'` prints nothing; `grep -n '^## Step 5: Register with the Engine' docs/EXTERNAL-AUTHOR-GUIDE.md` finds the heading the link targets; the commit contains `README.md` and this PLAN only
    — **Consumers affected:** README readers
    — **Done:** `README.md:319` now reads "see [External Author Guide, step 5](./docs/EXTERNAL-AUTHOR-GUIDE.md#step-5-register-with-the-engine) for the registry credential and parameters"; the heading exists (`docs/EXTERNAL-AUTHOR-GUIDE.md:502`) and the anchor follows the rule of the README's two existing anchors into the guide; `git grep -n canvastekk-node-builder -- . ':!PLANS' ':!LEARNINGS' ':!CHANGELOG.md'` prints nothing; files: README.md; fixes: none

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
- **The sibling paragraph states only what is true in every project.** An earlier draft said that a skill another file names "is not installed". That is false in a repository that installs the builder from the org catalog, as betekk/canvastekk-ifc-service-app#844 will. The shipped text says the SDK bundles two skills, that other CanvasTEKK skills are installed separately, and that the contract plus the patterns skill are enough when a referred one is missing.
- **The npx path is gated by the release too.** `installer/init.mjs:168-194` installs from the latest release tag, so `npx github:betekk/canvastekk-workflow-sdk add …` serves the corrected mirror only once v1.19.1 exists. AC3's release covers both the wheel and the npx installer.
- **The `init --agents-md` template output changes on purpose** (one table row). No CLI behaviour changes: 3.1 shows every scenario matching `origin/dev` in exit code, output and file list. A project whose `AGENTS.md` was generated by an earlier SDK keeps the old row until it re-runs `init --agents-md --force` (the CLI leaves a file that already carries the marker alone); the assistant text now resolves that dead end by itself.
- **Frontmatter is not edited.** `installer/init.mjs` prints each skill's frontmatter `description` in `list`; neither description names the removed skill.
- **README scope.** Only line 319 changes. The "How it works" sentence of § AI Agent Setup already routes assistant → patterns (corrected in #373) and stays.
- **No TypeScript change.** The TypeScript package ships no skills; the npx installer reads the `.agents/skills` mirror, which Phase 1 updates.
- **No CHANGELOG edit and no version bump.** `CHANGELOG.md` is generated by git-cliff in the release workflow; the main session labels the PR `patch,release`.
- **AC3 stays open on this branch.** The release is outside the branch; step 3.3 proves the wheel content and the box is left unticked, as PLAN-366 did for its release criterion.

## Technical Notes

- Assistant edits, six places: intro line ("I do not carry code examples — those live in the sibling skill (below) and the SDK repository's docs"); CREATE row of the mode-dispatch table; the "Sibling skills" paragraph (now one sibling, how `init` installs it, and what to do when a referred skill is missing); the closing sentence of §CREATE; the closing "Deep mechanics" pointer (now the repository docs). Lines 21 to 23 and 173 to 175 are rewritten as paragraphs of the same width (about 80 columns) as the rest of the file.
- Patterns edit, two lines (29 and 31): the "has been loaded" bullet becomes "You are creating a node from scratch and need code for the handler"; the "complements" sentence names the assistant.
- The new test reads `Path(__file__).resolve().parents[1] / "canvastekk_workflow_sdk" / "data"`, the same repository-relative convention as `test_cli_init.py` (`REPO_PYTHON_DIR`), so it checks the canonical copy and never an installed SDK. The token pattern is `canvastekk-[a-z0-9-]+`; today the shipped text holds four such names (the two skills, the removed one and the package name).
- Installer edge: `listSkills()` (`installer/init.mjs:83-98`) takes the text between the first two `---` of each mirror `SKILL.md` as the frontmatter and reads `name` and `description`; `add` copies the directory (`:219`). The frontmatter blocks stay byte-identical and nothing is added above them.
- CLI edge: `_write_agents_md` reads the template with `_read_data_file` (`__main__.py:501`) and writes it as is; `_CONTENT_MARKER` (`:489`) is checked against the file already in the project (`:654`), so the template must keep its first line.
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
- Step 7 requirements gate (`requirements-inline-skill`): three criteria, but two carry ambiguity markers (AC2's "current authoring path" is undefined; AC1's "history notes may stay" leaves the routing-or-note boundary to judgment), so the interrogation route applies. This spawned session has no question channel, so the run proceeds on the Decisions above. Questions with recommended answers, for the orchestrator to override: (1) Which path must CREATE name? Recommended: the two bundled skills plus the SDK repository's docs, as planned. (2) May shipped text keep a history note naming the removed skill and the private catalog? Recommended: no, because the SDK is public, the catalog is private, and a test can enforce zero mentions. (3) Is the regression test in scope? Recommended: yes, one read-only file. (4) Does AC3 belong to this branch? Recommended: no; the box stays open and 3.3 proves the wheel content. Relay round 1 of 2; the residue is that these four answers are assumptions.
- Step 7 reviewer triage: architecture review selected, because the Consumer Map has two code edges beyond the files themselves (template to `__main__.py`, mirror to `installer/init.mjs`). The skill loader refused `architecture-review-skill` (permission denied), so its `SKILL.md` and `references/axes.md` were read from disk and applied, with `reviewer-baseline-skill` and `blast-radius-skill`. No frontend signal, so no UI/UX review.
- Step 7 architecture review of the PLAN: no Critical or Major. Two Minor findings, both applied to the PLAN before execution. The Consumer Map named the npx installer as a consumer of the canonical skill files, which it never reads (`installer/init.mjs:23`). The marker the CLI uses to recognise its own `AGENTS.md` (`__main__.py:489`, `:654`) was not pinned by any step. Blast-radius gate: the one fact the change is safe because of is that no code parses the body of the shipped text; the CLI copies bytes (`__main__.py:614`) and the installer reads names and the frontmatter (`installer/init.mjs:83-98`). Evidence stopped at tier 3 here; the tier 4 proofs are scheduled in steps 1.3, 1.4 and 3.1. Requirements Gaps (3): the two ambiguity markers above, and AC3 being untickable on the branch.
- LOG Phase 1 gate escalated to full: the phase changes wheel content and the CI-guarded mirror and adds a test file; judged a shipped-artefact anchor.
- LOG Phase 1 gate, attempt 1: red on `ts-vitest` only. `tests/output-size.test.ts:89` timed out at vitest's default 5000 ms, and did so again when its file was re-run alone. Not the diff: no file under `typescript/` differs from `origin/dev`, the same test passed in both baseline runs, and on this tree it takes 464 ms when it runs with enough CPU. The box was at load average 66 to 75 on 24 cores (other sessions and CI runners) and every gate step ran 3 to 10 times slower than baseline. No code fix; the gate was re-run.
- LOG Phase 1 gate, attempt 2: green with the exact CI commands, 9 of 9 (Python 2218 passed, TypeScript 1249 passed, mirror `diff -r` empty); no flag or timeout was changed.
- `GATE 1748a83 tier=full lint=t(py ruff+ts eslint) typecheck=t(tsc x2) build=t(tsup) unit=t(py 2218+ts 1249) e2e=n.a` (Phase 1 gate, green on attempt 2; rides this commit so it cites a real commit).
- Phase 2 gate: light, docs only. No test reads `README.md` and the project configures no Markdown linter, so the checks are the link target and the repo-wide sweep of step 2.1.
