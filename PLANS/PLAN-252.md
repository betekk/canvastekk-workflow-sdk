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
- [ ] **1.1** Add an opt-in single-lane mode to the shared workflow.
    — **Why:** The current shared workflow tags ordinary `dev` pushes as prereleases.
    — **Done when:** Shared CI proves opt-in and default behavior and the merged workflow has a verified release tag.
    — **Consumers affected:** Shared workflow callers and the SDK publisher.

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
