# PLAN: Browser-safe surface-triangles subpath

**Branch**: feat/360  
**Issue**: https://github.com/betekk/canvastekk-workflow-sdk/issues/360  
**Base**: dev

## Acceptance Criteria

- [ ] `splitIntoTriangles` and `SURFACE_TRIANGLE_TEST_VECTORS` import from `@betekk/canvastekk-workflow-sdk/surface-triangles` in a browser bundle without Node built-ins.
- [ ] The browser `vm` test runs all shared split vectors, including expected errors.
- [ ] The main entry's exports are unchanged.
- [ ] Release the subpath so the frontend can bump its dependency (separate v1.16.0 release PR after feature merge).

## Dependency & Consumer Map

| Node | Depends on | Consumers | Change risk |
| --- | --- | --- | --- |
| `typescript/tsup.surface-triangles.config.ts` | `src/surface-triangles.ts` and its JSON vectors | `npm run build`, CI, release tarball | Low |
| `typescript/package.json` | Browser build outputs | TypeScript, ESM and CommonJS consumers; frontend preview | Low |
| `typescript/tests/workflow-inputs-browser.test.ts` | Both browser entries, package wiring, shared vectors | TypeScript CI | Low |
| `typescript/scripts/pack-test.sh` | Installed tarball and its export map | TypeScript CI | Low |

## Implementation Phases

### Phase 1: Publish and verify the browser entry

- [ ] **1.1** Publish the existing module with its own sequential browser build and export map entry.  
  — **Why:** Browser callers need the splitter without loading the root entry's Node modules.  
  — **Done when:** The build emits ESM, CommonJS, and declarations after the main build; the root entry remains intact.  
  — **Consumers affected:** Frontend surface previews and SDK package consumers.
- [ ] **1.2** Extend the browser `vm` suite to run all shared split vectors through the new bundle.  
  — **Why:** A successful bundle alone cannot prove the splitter behaves as the backend does.  
  — **Done when:** In a bare `vm`, the public vector export matches the fixture and every expected result or error code matches.  
  — **Consumers affected:** Browser preview and cross-language parity checks.
- [ ] **1.3** Extend the installed-package smoke test to exercise the new subpath.  
  — **Why:** Source tests cannot prove that the tarball actually ships a usable export.  
  — **Done when:** Installed ESM and CommonJS imports both split a vector and the declarations are present.  
  — **Consumers affected:** SDK package consumers and TypeScript CI.

## Technical Notes

Follow #357's separate tsup configuration: `platform: "browser"`, `target: "es2022"`, `clean: false`. The existing Python module and TypeScript implementation already share the split vectors and pass the Python parity guard. This change exposes the TypeScript module through an additional package path, with no geometry or wire contract changes. Release Verify covers the unchanged HTTP contract; the TypeScript pack smoke covers installed subpaths.

## Dependencies

#357 is on `dev`. Frontend adoption is tracked by betekk/canvastekk-frontend-nextjs#4249. The v1.16.0 release follows the feature merge separately.

## Risks & Mitigation

Run tsup configs sequentially to preserve existing artifacts and keep Node shims out of the new entry. Retain the existing browser and root export tests alongside the new vector and tarball coverage.

## Trace
