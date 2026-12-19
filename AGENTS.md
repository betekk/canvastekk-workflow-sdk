# Repository rules: canvastekk-workflow-sdk

What must apply to every change in this repository. The node-author contract
is not here: it ships in the two bundled skills under `.agents/skills/` (the
mirror of `python/canvastekk_workflow_sdk/data/skills/`) and in
`docs/EXTERNAL-AUTHOR-GUIDE.md`.

## Memory

Decisions and their reasons live in [`docs/decisions.md`](docs/decisions.md),
and environment incidents and their fixes live in
[`docs/runbooks.md`](docs/runbooks.md). Both are newest first, and every entry
carries `Created: YYYY-MM-DD` (`civiltekk-memory-skill`). Read the entries that
bear on a task before reopening a design choice or debugging a tool failure.
No per-note memory files are written: a lesson that must always apply becomes
a rule here or in the gate skill that owns the area, an incident becomes a
runbook entry, and a choice with a reason becomes a decision entry.

## Rules

Each rule below was corrected more than once in this repository before it was
written here. The references name where.

### R1. A removal or rename sweep covers every surface that can name the thing

Sweep `python/` and `typescript/` (source and tests), `scripts/`,
`.github/workflows/`, `docs/`, the root and both package READMEs,
`python/canvastekk_workflow_sdk/data/templates/`, and the bundled skills with
their `.agents/skills/` mirror.
Grep the old name with `git grep`, which sees tracked files only; a walk over
the filesystem must exclude `.venv`, `node_modules`, `.tox`, `dist`,
`__pycache__` and `.git` when it collects files, not in the replacement
patterns. Then grep the old name again as a quoted string (`getattr(x, "old"`,
`x["old"]`, `hasattr(x, "old"`): what survives is either deliberate alias
machinery or a bug, and internal code never routes through an alias it has
just created. The exit condition is zero *unclassified* hits: a negative-test
or guard fixture that quotes the old name on purpose is listed in the evidence
and never "fixed". In docs, check each renamed symbol against its own
definition; renames are symbol-scoped, not vocabulary-scoped. For an
environment variable, credential or flag that an installed tool reads, sweep
the tool's own source as well: zero references in the consuming repositories
proves the callers, not the pinned tool (DA-3003, DA-3005, #271, #272, #373,
tracker#3788).

### R2. Docs move with behaviour

An SDK behaviour change (feature, removal, rename) sweeps the root
`README.md`, `python/README.md`, `typescript/README.md`, `docs/` and the
bundled skills in the same change; `git grep -n <changed-symbol> --
README.md python/README.md typescript/README.md docs` is an exit-gate leg.
Every CLI snippet in shipped text names a real subcommand or script: grep the
dispatch surface (`python/canvastekk_workflow_sdk/__main__.py` subcommands,
`typescript/package.json` scripts) before shipping it. A stated equivalence
such as "passes locally if and only if it passes registration" changes in the
same commit as the code that makes it false, and a new probe joins the
report's `probes` list (#144, #3499, #3515).

### R3. Manifest and wire changes have coupled sites

A new or widened manifest or wire field has more sites than the one being
edited. List them in the PLAN's Dependency & Consumer Map and move them
together. Sites that reviews have caught missing:

- `build_workflow_node_registry_payload` (omit a field the engine's
  `extra="forbid"` request rejects, and pin the omission with a negative
  `TestBuildRegistryPayload` test), the `/manifest` dump, and the full-shape
  export, which re-adds the host-side fields;
- the inbound parse schema in both runtimes, and a producer that actually
  threads the field to that seam (an environment variable beside the JSON
  payload is the tell that it does not);
- a validator loop that enumerates fields by name (the dot-segment check and
  its TypeScript `slugField` refinement);
- the output-side twin of an input-side schema rule;
- a sibling module that reimplements a shared helper's wire literal instead of
  calling it;
- a consumer guard keyed on a field that gains a nested or repeated form.

A field the engine's request does not accept yet crosses inside
`constraints[...]`, never at the payload top level (DA-3314, #110, #161, #239,
#303, #3498, #3499, #371).

### R4. Tests

`typescript/tsconfig.json` excludes `tests/`, and `tsconfig.tests.json`
includes `src` plus named fixtures, so no gate typechecks a `tests/*.test.ts`
file. After writing or editing one, run `npx tsc --noEmit --strict --module
nodenext --moduleResolution nodenext --target esnext --skipLibCheck --types
node tests/<file>.test.ts` before calling the gate green (#330, #371, #372). A
change to a public TypeScript type ships a type fixture listed in
`tsconfig.tests.json`, and an interface member stays method syntax when its
parameter widens additively (DA-3314, #371). A test never pins a version
literal a release will reach: assert the stamped version against the imported
`VERSION` constant (a string injected as a constructor argument is exempt),
and give an "unknown version" fixture a literal no roadmap reaches
(#303, #3498).

### R5. tsup's `dts` pass and `node:` imports

`npm run build`'s tsup `dts` pass refuses some `node:`-prefixed imports that
`tsc` accepts: a value import such as `node:async_hooks`, and any type import,
in either form, once the type reaches an exported signature. Import that
builtin by its bare name (`async_hooks`, `fs`) with a one-line comment, or
spell the type out. The pass does not type-check (an unimported type name is
emitted verbatim with exit 0), so `tsc --noEmit` remains the type gate
(DA-3232, #372).

### R6. CI working directory

`ci-python.yml` and `ci-typescript.yml` set a workflow-level
`defaults.run.working-directory` (`python/`, `typescript/`), which every job's
and step's `run` inherits. A job that works from the repository root overrides
it (`defaults: run: working-directory: ${{ github.workspace }}`); a step that
runs before `actions/checkout` sets `working-directory` at step level, because
on a fresh runner `python/` and `typescript/` do not exist yet and `bash`
cannot start. Grep the workflow for a top-level `defaults:` before adding a
job or an early step, and test a new job's commands from that job's working
directory (DA-3026, DA-3160, #198, #200).

### R7. A request that carries a credential never follows a redirect

Every call that sends a credential goes through the redirect-refusing helper of
its runtime: `urlopen_refusing_redirects` (`_redirects.py`) for `urllib`,
`fetchRefusingRedirects` (`url-policy.ts`) for `fetch`; an `httpx` call states
`follow_redirects=False`. Engine collections are called on their canonical
slashed path (`/api/workflows/nodes/`, `/api/workflows/definitions/`), so no
redirect is needed. A redirect answer is an error that names the `Location`,
never a request to somewhere else (#424, engine#2190;
`docs/decisions.md`, 2026-12-19).

### R8. An adapter never recognises a node method by identity with an imported class

tsup bundles each entry on its own for CommonJS: `dist/index.cjs` and
`dist/express.cjs` hold two copies of every SDK module, so a node extends one
copy of `WorkflowNodeBase` while the express adapter runs another. There
`node.hook === WorkflowNodeBase.prototype.hook` is false for every node
(measured 2026-12-19; the ESM build shares one chunk and hides it). Recognise
a base method by a brand on the function (`DEFAULT_HOOK_BRAND`, read by
`stampedContract` in `workflow-node-manifest.ts`) or by asking the instance.
`vitest` runs from `src/` with a single copy and cannot see the split: pin the
property with a second module copy (`vi.resetModules()`, then a dynamic
import), and run `bash scripts/pack-test.sh` from `typescript/`, which boots
the installed artifact in both formats (#427).
