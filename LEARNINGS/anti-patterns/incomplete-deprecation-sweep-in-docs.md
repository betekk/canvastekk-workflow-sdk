# Deprecation Documentation Must Sweep Every Mention of the Deprecated Term

**Category**: anti-pattern
**Confidence**: 0.9
**Scope**: project
**Date**: 2026-09-25
**Source**: DA-3005 review (builder SKILL.md:218 stale presigned-only comment)

## Anti-pattern

A diff documenting the replacement lane fixed the target section but left a
stale presigned-only mention of the same mapping elsewhere in the same file
(builder SKILL.md:218 vs `request.py:70`'s `dict[str, UploadTarget] | None`).

## Recurring evidence

- 2026-12-05 (#373 review): #151 (merged 2026-10-17) removed
  `canvastekk-node-builder` by deleting its directory. For seven weeks the
  sibling skills kept routing
  to it (`data/skills/canvastekk-workflow-sdk-assistant/SKILL.md:17,22,86,174`,
  `data/skills/canvastekk-node-patterns/SKILL.md:29,31`, same lines in the
  `.agents/skills` mirror), `data/templates/AGENTS.md:9` sent "Create a
  workflow node" to it, and `README.md` § AI Agent Setup listed it as bundled.
  #373 corrected the README only; the skills and the template are a follow-up.

## Rule

When documenting a deprecation, grep the deprecated term file-wide and sweep
every teaching mention, not just the section being rewritten.

When the removed thing is named from other shipped files (sibling skills,
templates, README), the sweep is repo-wide:
`git grep -n <name> -- . ':!PLANS' ':!LEARNINGS' ':!CHANGELOG.md'` must come
back empty before the removal merges.
