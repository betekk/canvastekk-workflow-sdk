# PLAN: Publish the standard contour result schema

**Branch:** feat/400
**Issue:** https://github.com/betekk/canvastekk-workflow-sdk/issues/400
**Base:** `origin/dev` (`83ca1b08`)

## Acceptance Criteria

- [ ] Python and TypeScript can validate the same versioned contour results, with equivalent accepted and rejected payloads.
- [ ] Body covers the source, algorithm, settings, spatial frame, grid metrics, line counts and one durable geometry reference. The summary stays small and carries no verdict.
- [ ] The package ships the schema and documentation, and the full SDK gate passes.

## Dependency & Consumer Map

| Node | Depends on | Consumers | Risk |
|---|---|---|---|
| `schemas/result-body/point_cloud.contours/` | Result-file layout 1.1.0 | Point Cloud App and frontend | High: first released body contract |
| Python package resource and validator | Canonical schema | Node publishing contract | Medium: assets must ship in wheel |
| TypeScript schema export | Canonical schema | Frontend result reader | Medium: assets and types must ship in bundle |
| Shared contract fixtures | Canonical schema | Both SDK gates | Low |

## Implementation Phases

### Phase 1: Result contract

- [x] **1.1** Author the versioned body and summary contract with local-frame and WGS84 examples.
    — **Why:** Report runs must point to real, accessible geometry with explicit units and processing provenance.
    — **Done when:** One required CDS GeoJSON reference and the agreed metadata are validated, and geometry and verdict fields are refused.
    — **Consumers affected:** Point Cloud App publisher, workflow seed, and both frontend overlays.
- [x] **1.2** Expose the versioned schema in both SDK runtimes and prove parity with shared cases.
    — **Why:** The writer and reader need the same rules on the installed packages.
    — **Done when:** Both validators accept the same two canonical examples, refuse malformed data, and detect drift across resource copies.
    — **Consumers affected:** SDK packaging, Node publisher, and frontend reader.
- [ ] **1.3** Document the result profile and run the applicable SDK exit gates.
    — **Why:** The node and frontend need to pin the same released contract.
    — **Done when:** The result guide explains the layout/provenance fields, both language gates and builds pass, and the PR is ready for a minor release.
    — **Consumers affected:** Backend and frontend maintainers.

## Trace
