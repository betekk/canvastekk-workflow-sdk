---
title: Dry-run a github-script step before it ships
type: solution
---

# Dry-run a `github-script` step before it ships

A workflow step's inline script cannot run on a pull request, and a release
step runs only during a release. On 2026-11-29 (#316) the step that records a
release in `CHANGELOG.md` committed `Buffer.from(text, "base64")`, a decode,
where the contents API needs an encode. `actionlint`, a YAML parse and a TOML
parse were all clean. The bug showed only when the script ran.

- **Recipe:** read the step's `with.script` with a YAML parser, then run it
  in Node the way the action does:
  `new (Object.getPrototypeOf(async () => null).constructor)("require",
  "github", "context", "core", "exec", "glob", "io", script)(...)`. Replace
  `github.rest.*` with in-memory stubs that record their calls, and set
  `process.env` from the step's `env:` block. Assert on the recorded payloads,
  decoding base64 the way the API would, on the normal path and on every
  refusal path. Have `getContent` return its content wrapped at 60 columns,
  as GitHub does.
- **Why it matters:** the first run of this dry-run failed on the real bug.
  After the fix, the bytes the step would commit were identical to the same
  section inserted by hand.
- **Date:** 2026-11-29 · **Ticket:** canvastekk-workflow-sdk#316
