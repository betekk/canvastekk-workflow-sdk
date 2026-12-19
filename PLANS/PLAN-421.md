# PLAN: Align SDK logging and category documentation with the code

**Branch**: feat/421
**Issue**: https://github.com/betekk/canvastekk-workflow-sdk/issues/421
**Base**: dev

## Acceptance Criteria

- [x] Both SDKs document and demonstrate the configured logging default, legacy alias and JSON opt-in.
- [x] The manifest descriptions, READMEs and bundled guidance match the category enum in both CLIs.
- [x] Full Python and TypeScript gates pass, the skill directories match byte for byte, and schema generation changes only category documentation.

## Dependency & Consumer Map

| File or module | Depends on | Consumers | Change risk |
| --- | --- | --- | --- |
| `README.md`, `python/README.md`, `typescript/README.md`, `examples/deployment/README.md`, `examples/deployment/kubernetes-node.yaml` | The logging defaults and CLI validators | SDK users and node authors copying examples | Low |
| `python/canvastekk_workflow_sdk/logging.py`, `typescript/src/logging.ts` | Existing formatter selection | App startup and public logging API readers | Low |
| `python/canvastekk_workflow_sdk/workflow_node_manifest.py`, `typescript/src/workflow-node-manifest.ts` | The category lists in `__main__.py` and `cli.ts` | Manifest readers, schema tooling, and registration validation | Low; description metadata only |
| `python/canvastekk_workflow_sdk/data/skills/`, `.agents/skills/` | Logging and category contracts | Wheel, installer, and CI skill mirror guard | Low; update both copies together |

## Implementation Phases

### Phase 1: Correct the published references

- [x] **1.1** Correct the logging format guidance across both SDKs and shared examples.
    — **Why:** Operators need to know what startup emits and how to opt into structured logs.
    — **Done when:** Review every staged environment-variable reference and run both configured formatters with an unset value and each documented value.
    — **Consumers affected:** SDK users, node authors, packaged skill readers.
    — **Done:** Staged references checked; both configured formatters emitted console for unset, `console` and `text`, and JSON for `json`; files: READMEs, logging source documentation, deployment example comment, assistant skill mirrors; fixes: none.
- [x] **1.2** Document the validator's exact category list and correct invalid documentation examples.
    — **Why:** An author who copies a documented category should be able to register the node.
    — **Done when:** Compare both CLI enums with the staged category references and classify generated schema changes.
    — **Consumers affected:** Node authors, schema readers, and packaged skill readers.
    — **Done:** Both CLI probes accepted all nine categories and rejected the three old examples; only the description changed in generated schema comparisons; files: manifest schemas, package READMEs and skill mirrors; fixes: none.
- [x] **1.3** Verify both SDKs and the mirrored skills on the final tree.
    — **Why:** The docs publish in two places and the schema metadata feeds generated artifacts.
    — **Done when:** The recursive skill diff is empty and full package gates are green.
    — **Consumers affected:** Wheel and npm package users, installer users, and CI.
    — **Done:** Both full suites passed, the recursive skill diff was empty, and the built wheel matched the mirrors; files: this PLAN; fixes: isolated npm pack install prefix and extended pytest command timeout.

## Technical Notes

Keep the category field type and defaults intact. Use the repo's schema dump and comparison script to distinguish documentation metadata from validation changes. Keep historical plans and deliberate test fixtures intact.

## Dependencies

No blocking tickets. Verification uses the package lockfiles and worktree-local tooling.

## Risks & Mitigation

Compare both CLI lists, test logging through normal configuration, and verify that packaged and repository skill copies are identical.

## Trace

LOG Full exit gate: both SDKs' manifest schema descriptions and bundled skill copies changed.
LOG The npm smoke install passed with its prefix confined to the scratch directory. The pytest process exceeded the initial 120-second shell limit; the full retry passed on the same SDK tree.

GATE 662720d tier=full lint=t typecheck=t build=t unit=t e2e=n.a

- Python 3.12: Ruff, Poetry sdist and wheel build, and pytest with coverage (2,719 passed).
- Node 24: ESLint, source and test typechecks, build and package install smoke, and Vitest with coverage (1,700 passed).
- Both skill directories and packaged skills matched. The manifest schema comparisons showed description metadata only. There is no Python typecheck or browser E2E gate in this repository.
- The verification record is the only change after the gated SDK commit.
