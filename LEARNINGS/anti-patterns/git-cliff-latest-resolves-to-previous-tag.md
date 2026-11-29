---
title: "git-cliff --latest resolves to the previous tag when the checkout predates the tag push"
type: anti-pattern
---

# `git-cliff --latest` resolves to the previous tag when the checkout predates the tag push

Every GitHub Release page in canvastekk-workflow-sdk showed the notes of the
version before it: v1.6.0 to v1.9.0 were titled `[1.5.0]` to `[1.8.0]`
(found 2026-11-29, #309). In `.github/workflows/reusable-release.yml` the
`Checkout` step (line 99) runs before `Bump version and push tag` (line 153),
and the tag is pushed through the API, so the workspace never sees it.
`Generate changelog` then ran `--latest`, which picks the newest tag the
workspace has.

- **Rule:** name the release explicitly instead of asking for "latest":
  `args: <previous_tag>..HEAD --tag "<new_tag>" --strip header`
  (`steps.tag_version.outputs.previous_tag` and `.new_tag`).
- **Traps, measured with git-cliff 2.14.2 on the real release commit:**
  `--tag T` alone prints the whole changelog (164 headings) when the tag is
  absent; `--tag T --unreleased` prints an empty section when the tag is
  present. Only the explicit range is right in both states. Printing a run's
  first three lines hides this; count `^## \[` headings.
- **Verify a changelog change before it ships:** replay the release commit
  with the action's own `run.sh` and the pinned binary (the action's default
  `version` input names it), in a clone whose newest tag is the previous
  release.
- **Date:** 2026-11-29 · **Ticket:** canvastekk-workflow-sdk#309
