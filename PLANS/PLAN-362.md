# PLAN: Share the workflow input wiring rule

**Branch**: feat/362

**Issue**: https://github.com/betekk/canvastekk-workflow-sdk/issues/362

**Base**: dev (`ca7806c`)

## Acceptance Criteria

- [x] Both SDKs compare shared declarations and resolved types; equivalent limit forms match.
- [x] Copy helpers return only declared contract keys, including descriptions and item limits.
- [x] The browser subpath exports the verdict role value and type and the verdict marker.
- [x] The installed Python survey command matches the old script on CWE `origin/dev`.
- [x] Docs and bundled skills describe wiring and survey; reports and manifest schemas remain compatible.
- [x] All Python, TypeScript, packaging, and compatibility gates pass.
- Release is owned by the orchestrator. The upstream v1.16.0 release ([#363](https://github.com/betekk/canvastekk-workflow-sdk/pull/363)) landed before this ticket merged.

## Dependency & Consumer Map

| Node | Depends on | Consumers | Risk |
| --- | --- | --- | --- |
| Python `workflow_inputs.py` and TypeScript `workflow-inputs.ts` | Existing type resolver, JSON equality and operator mapping | Future CWE save warnings and frontend START editor; no existing validation callers change | Medium |
| SDK entry points and TypeScript browser subpath | Shared implementation and existing browser-safe `check-verdict.ts` | Installed SDK consumers; the separate `surface-triangles` build keeps its existing entry | Low |
| Shared vectors and parity/browser/pack tests | SDK entry points and bundled test data | CI and authors adopting the wiring rule | Low |
| Python survey implementation, `__main__.py`, and original script | Existing input warnings | Registry maintainers calling the installed CLI or original script | Low |
| READMEs and skill mirrors | Public names, copy semantics and survey CLI | SDK and registry maintainers | Low |

## Implementation Phases

### Phase 1: Wiring contract

- [x] **1.1** Implement and export the comparison and copy helpers in both SDKs.
    — **Why:** CWE and the editor need one rule that tolerates partial contracts without losing start input metadata.
    — **Done when:** Both runtimes pass the same byte-checked vectors for comparison and copy.
    — **Consumers affected:** CWE definition service and frontend START editor in follow-up tickets.
    — **Done:** Python and TypeScript share 13 wiring vectors with byte-identical output; files: SDK input modules, entry points and parity tests; fixes: an invalid JSON Schema type list now resolves to no type in the Python comparison.
- [x] **1.2** Re-export verdict vocabulary from the TypeScript browser subpath.
    — **Why:** The frontend should use the SDK's verdict vocabulary directly.
    — **Done when:** Browser, declaration, and package checks exercise the new exports and the separate triangles subpath still works.
    — **Consumers affected:** Browser consumers of `@betekk/canvastekk-workflow-sdk/workflow-inputs`.
    — **Done:** Browser VM, TypeScript test typecheck and installed npm tarball tests verify the exports; files: TypeScript subpath, browser test and pack smoke; fixes: none.

### Phase 2: Survey and docs

- [x] **2.1** Route the installed Python survey command to the existing reporting logic.
    — **Why:** Registry maintainers need the same report outside the SDK repository.
    — **Done when:** Module and original script output match byte-for-byte in human and JSON modes over an archive of CWE `origin/dev`.
    — **Consumers affected:** Registry maintainers and existing script callers.
    — **Done:** Base script, wrapper, and module CLI match in both modes on CWE `72773f23`; files: Python CLI, packaged survey, compatibility script, CLI test; fixes: sorted wrapper imports.
- [x] **2.2** Document the public helpers, copy merge semantics and survey command.
    — **Why:** Adopters need to know which metadata to preserve.
    — **Done when:** Root and language README usage is current and the bundled skills mirror matches.
    — **Consumers affected:** SDK authors and adopters in CWE and the frontend.
    — **Done:** READMEs and the two skills document wiring and the survey; files: root and language READMEs, source skills and bundled mirrors; fixes: none.
- [x] **2.3** Run the full ticket exit gate and inline review.
    — **Why:** Existing validation gates and packaged browser imports must survive the upgrade.
    — **Done when:** CI-equivalent Python and TS checks, pack smoke, skill mirror, and schema stability are green.
    — **Consumers affected:** Existing validation, report and browser package consumers.
    — **Done:** Full gate passed after fixing the malformed-type case found in review; Python `validate` and `probe` reports and all nine schema dumps match the base, and the browser and wheel smokes pass.

## Technical Notes

- Compare values on shared paths with the existing JSON equality helper. Resolved types can participate even without explicit declarations; descriptions only participate in copying.
- Match alternate limit forms using the existing operator-to-keyword mapping; never infer keys for copying. Item limits are a partial nested `items` patch.
- Keep the existing script as a wrapper and leave `validate` and `probe` report paths unchanged.

## Trace

- Revalidated ticket against `origin/dev` `ca7806c` and inspected the future CWE and frontend call sites.
- Inline plan review: accepted the dependency order. Existing report and validator callers use their original code paths; the browser re-exports reuse the existing `check-verdict.ts` dependency.
- Phase 1: targeted Ruff and pytest (272), ESLint, both TypeScript typechecks, targeted Vitest, all three tsup builds, and pack smoke passed.
- `GATE 37dabf6 tier=light lint=t typecheck=t build=t unit=t e2e=n.a`
- LOG Full gate: Python CLI and Python/TypeScript package entry points changed.
- LOG The existing 16 MB output-size test exceeded the default 5 s during coverage. All 1,009 tests passed with `--maxWorkers=4 --testTimeout=20000`; the unchanged test also passed by itself without coverage at the default timeout.
- Inline code review: verified the two future callers, original survey wrapper, Python CLI, both TypeScript subpaths, and root exports. Fixed the malformed-type case in `20b63d7`; no findings remain.
- `GATE 20b63d7 tier=full lint=t typecheck=t build=t unit=t e2e=n.a`
