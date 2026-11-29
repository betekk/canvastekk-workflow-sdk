---
title: Replacing a generated block with a regenerated one drops any hand-written tail
type: anti-pattern
---

# Replacing a generated block with a regenerated one drops any hand-written tail

Where tool-generated content and hand-written additions share one body (a
GitHub Release page: git-cliff notes, then a migration note written by hand),
"fix the generated part" by overwriting the whole body deletes the additions.
On 2026-11-29 (#309), correcting stale release notes replaced whole bodies.
The hand-written "Migration note (0.67.x → 1.0.0)" on v1.0.0 and the
"Model Checker result body 2.2.0" section on v1.7.0 were gone for 10 to 20
minutes. A by-eye comparison had passed both; an exact audit (old body minus
the regenerated section) found them.

- **Rule:** rebuild as `new generated block + old tail after the generated
  footer`. Never paste a bare generated block over a mixed body, and stop
  before editing if a tail is found.
- **Rule:** save every old body before the first edit, then diff each one line
  by line against what replaced it. Verifying "new body equals generated"
  proves the edit applied; it does not prove nothing was lost.
- **Date:** 2026-11-29 · **Ticket:** canvastekk-workflow-sdk#309
