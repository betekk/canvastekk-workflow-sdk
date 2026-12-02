# PLAN: Share the SDK release tagger

**Branch:** `feat/252`
**Issue:** https://github.com/betekk/canvastekk-workflow-sdk/issues/252
**Base:** `dev`

## Acceptance Criteria

- [ ] Replace the local reusable workflow with the released `betekk-gha` equivalent; verify no live caller still uses the local file.
- [ ] Keep `dev` as the only SDK release lane. Only release-labelled merges mint final tags; a failed label lookup skips tagging and publication.
- [ ] Keep package build and HTTP verification bound to the tag. At the next authorized release, verify the wheel, tarball, and report without dispatching a consumer deploy or mutating nodes.
- [x] Remove legacy dispatch and its redirect, and update the shared dispatch documentation (SDK #348, engine #1777, skills #84).

## Dependency & Consumer Map

| Node | Depends on | Consumers | Risk |
| --- | --- | --- | --- |
| Shared release workflow | Existing default multi-lane behavior; opt-in release-intent rules | Existing GHA callers and SDK | Accidental tags |
| SDK release caller | Released shared workflow exposing `is_release`, `new_tag`, `new_version` | Wheel, tarball, report | Wrong tag or skipped publisher |
| Live release proof | Approved release-labelled merge and green artifact verification | Package users | Publishing unapproved packages |

## Implementation Phases

### Phase 1: Shared release mode
- [x] **1.1** Add an opt-in single-lane mode to the shared workflow.
    — **Why:** The current shared workflow tags ordinary `dev` pushes as prereleases.
    — **Done when:** Shared CI proves opt-in and default behavior and the merged workflow has a verified release tag.
    — **Consumers affected:** Shared workflow callers and the SDK publisher.
    — **Done:** [betekk-gha #288](https://github.com/betekk/betekk-gha/pull/288) merged and [v1.32.5 was tagged](https://github.com/betekk/betekk-gha/actions/runs/46868897345). The opt-in lookup has 10 passing cases; the flag defaults to false for existing callers.

### Phase 2: SDK adoption
- [ ] **2.1** Pin the released shared mode and delete the local reusable.
    — **Why:** The SDK should use one tagger while preserving its publication gate.
    — **Done when:** The final caller passes CI and an ordinary merged `dev` push creates neither a tag nor packages.
    — **Consumers affected:** SDK publishers and users.

### Phase 3: Release proof
- [ ] **3.1** Record evidence on the next authorized SDK release.
    — **Why:** Only a real release proves access to the publication channels.
    — **Done when:** The wheel, tarball and compatibility report attach successfully and no consumer deployment or node mutation is dispatched.
    — **Consumers affected:** Python and TypeScript package users.

## Trace

- GATE pre-commit-tree tier=full lint=t typecheck=t build=t unit=t e2e=t
  — Workflow lint and full SHA pins passed; verified the released caller contract and unchanged publisher. Python: 1,539 passed, 2 skipped. TypeScript: 665 passed. Fresh wheel and tarball against `v1.13.0`: 112/112 HTTP checks passed and an injected incompatibility failed as expected.

- SDK [PR #349](https://github.com/betekk/canvastekk-workflow-sdk/pull/349) passed PR CI, but the [post-merge run](https://github.com/betekk/canvastekk-workflow-sdk/actions/runs/46869926843) failed before starting any jobs. GitHub only lets public repositories call public or same-repository reusable workflows. The SDK is public and `betekk-gha` is private. Restore the previously proven local workflow byte-for-byte. Steps 2.1 and 3.1 stay open pending an approved public-compatible implementation and authorized release.
