# PLAN: Verify SDK v1.22.0 and record its input contract

**Branch**: `feat/388`
**Issue**: https://github.com/betekk/canvastekk-workflow-sdk/issues/388
**Base**: `dev` (`e87ac88`)

## Acceptance Criteria

- [x] The `v1.22.0` release has a wheel and `canvastekk-workflow-sdk-1.22.0.tgz` containing the two definition input APIs.
- [x] The `v1.22.0` section of `CHANGELOG.md` lists #386, #387, and workflow input contract `1.2.0`.
- [x] Release Verify passed against `v1.21.0` in `Release`, and the same published candidate artifacts pass an explicit comparison with `v1.19.1`.

## Dependency & Consumer Map

| Node | Depends on | Consumers | Risk |
|---|---|---|---|
| Published `v1.22.0` wheel, tarball, and report | Merged #386, #387, and release-labelled PR #393 | Python and TypeScript SDK consumers; `release-verify/runner.py` | Low: read-only verification |
| `CHANGELOG.md` | Published version and contract evidence | SDK readers and the release workflow's changelog recorder in `.github/workflows/reusable-release.yml` | Low: one bullet in the existing section |
| Docs commit subject | `cliff.toml` conventional-commit parser | git-cliff generated notes | Low: keep the version in the subject |

## Implementation Phases

### Phase 1: Published evidence and changelog correction

- [x] **1.1** Verify the already-published `v1.22.0` packages and their release report.
    — **Why:** The release ran before #388 resumed, and the code on `dev` alone cannot prove what consumers download.
    — **Done when:** Both asset hashes match the attached report, both packages export the two APIs, and the report names `v1.21.0` with `verdict=pass`.
    — **Consumers affected:** Python and TypeScript SDK adopters.
    — **Done:** Both [published assets](https://github.com/betekk/canvastekk-workflow-sdk/releases/tag/v1.22.0) matched the attached report hashes and exported both APIs; the wheel ships contract `1.2.0`. The attached report passed against `v1.21.0`.
- [x] **1.2** Explicitly compare the published wheel and tarball with `v1.19.1`.
    — **Why:** This older baseline is a separate requirement from publication's previous-release check.
    — **Done when:** `release-verify/runner.py --baseline-tag v1.19.1 --candidate-wheel … --candidate-tarball … --self-check-incompatibility` exits 0 and reports `PASS`.
    — **Consumers affected:** SDK adopters upgrading from `v1.19.1`.
    — **Done:** The exact published candidates passed: `116/116 executed, 114 passed pins`; `PASS (fail=0 warn=0 info=4)`; the incompatibility self-check passed.
- [x] **1.3** Add contract `1.2.0` to the existing `v1.22.0` changelog section with a git-cliff-visible `docs(changelog)` subject.
    — **Why:** The section lists both features but omits the contract version readers need to identify the new input warnings.
    — **Done when:** The section retains both feature bullets and names `1.2.0`, and a git-cliff preview includes the correction's subject.
    — **Consumers affected:** Changelog readers and the release notes generator.
    — **Done:** `CHANGELOG.md` retains both feature bullets and adds the contract bullet. git-cliff 2.14.2 rendered `Note workflow input contract 1.2.0 in v1.22.0` from the correction commit in a preview of the next release.

## PR Boundary

`v1.22.0` is already published at `04b4d5b` by PR #393. The latest published tag at preflight was `v1.23.0`. Adding `release` and `minor` to a new PR would request a release other than `v1.22.0`. Step 10a is held pending approval to submit the changelog correction as a docs-only PR. The existing release assets, tag, and Release page are outside this change.

## Trace

- Re-read #388 after the approved retarget to `v1.22.0`. Fetched `origin/dev`, fast-forwarded `feat/388` from `215a7b7` to `e87ac88`, and verified the target tag and the later published `v1.23.0`.
- The repository stamps runtime package versions in the `Release` workflow. This correction changes no package version or lockfile.
- Plan review: checked the published assets, release notes template and changelog recorder. The three acceptance checks are concrete. The version was already published; the release-trigger labels are the only unresolved PR decision.
- LOG: Full ticket gate on the correction: Ruff `All checks passed!`; ESLint and both TypeScript typechecks exited 0; Python and TypeScript builds passed; pytest `2683 passed, 54 warnings`; Vitest `1671 passed (1671)` in 46 files; installed tarball smoke passed.
- LOG: Inline review checked the two-file diff, the existing changelog section and its release workflow consumer. No code findings and no capture candidates.
- `GATE 48cf39f tier=full lint=t typecheck=t build=t unit=t e2e=n.a`
