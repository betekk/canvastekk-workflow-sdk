# PLAN: Verify SDK v1.22.0 and record its input contract

**Branch**: `feat/388`
**Issue**: https://github.com/betekk/canvastekk-workflow-sdk/issues/388
**Base**: `dev` (`e87ac88`)

## Acceptance Criteria

- [ ] The `v1.22.0` release has a wheel and `canvastekk-workflow-sdk-1.22.0.tgz` containing the two definition input APIs.
- [ ] The `v1.22.0` section of `CHANGELOG.md` lists #386, #387, and workflow input contract `1.2.0`.
- [ ] Release Verify passed against `v1.21.0` in `Release`, and the same published candidate artifacts pass an explicit comparison with `v1.19.1`.

## Dependency & Consumer Map

| Node | Depends on | Consumers | Risk |
|---|---|---|---|
| Published `v1.22.0` wheel, tarball, and report | Merged #386, #387, and release-labelled PR #393 | Python and TypeScript SDK consumers; `release-verify/runner.py` | Low: read-only verification |
| `CHANGELOG.md` | Published version and contract evidence | SDK readers and the release workflow's changelog recorder in `.github/workflows/reusable-release.yml` | Low: one bullet in the existing section |
| Docs commit subject | `cliff.toml` conventional-commit parser | git-cliff generated notes | Low: keep the version in the subject |

## Implementation Phases

### Phase 1: Published evidence and changelog correction

- [ ] **1.1** Verify the already-published `v1.22.0` packages and their release report.
    — **Why:** The release ran before #388 resumed, and the code on `dev` alone cannot prove what consumers download.
    — **Done when:** Both asset hashes match the attached report, both packages export the two APIs, and the report names `v1.21.0` with `verdict=pass`.
    — **Consumers affected:** Python and TypeScript SDK adopters.
- [ ] **1.2** Explicitly compare the published wheel and tarball with `v1.19.1`.
    — **Why:** This older baseline is a separate requirement from publication's previous-release check.
    — **Done when:** `release-verify/runner.py --baseline-tag v1.19.1 --candidate-wheel … --candidate-tarball … --self-check-incompatibility` exits 0 and reports `PASS`.
    — **Consumers affected:** SDK adopters upgrading from `v1.19.1`.
- [ ] **1.3** Add contract `1.2.0` to the existing `v1.22.0` changelog section with a git-cliff-visible `docs(changelog)` subject.
    — **Why:** The section lists both features but omits the contract version readers need to identify the new input warnings.
    — **Done when:** The section retains both feature bullets and names `1.2.0`, and a git-cliff preview includes the correction's subject.
    — **Consumers affected:** Changelog readers and the release notes generator.

## PR Boundary

`v1.22.0` is already published at `04b4d5b` by PR #393. The latest published tag at preflight was `v1.23.0`. Adding `release` and `minor` to a new PR would request a release other than `v1.22.0`. Step 10a is held pending approval to submit the changelog correction as a docs-only PR. The existing release assets, tag, and Release page are outside this change.

## Trace

- Re-read #388 after the approved retarget to `v1.22.0`. Fetched `origin/dev`, fast-forwarded `feat/388` from `215a7b7` to `e87ac88`, and verified the target tag and the later published `v1.23.0`.
- The repository stamps runtime package versions in the `Release` workflow. This correction changes no package version or lockfile.
