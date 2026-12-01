---
title: Vitest test files are outside every tsc gate, so type errors in them ship silently
type: anti-pattern
---

# Vitest test files are outside every tsc gate, so type errors in them ship silently

`typescript/tsconfig.json` excludes `tests/`, and `tsconfig.tests.json`
includes `src` plus one fixture only, so neither `npm run typecheck` nor
`npm run typecheck:tests` (nor CI) typechecks a `tests/*.test.ts` file; vitest
transpiles without checking. Seen 2026-12-01 (#330): a new test passed 27 of 27
while holding two real type errors (`delete` on a required key, a field missing
from a typed fixture).

Rule: after writing or editing a test file, run a one-off
`npx tsc --noEmit --strict --module nodenext --moduleResolution nodenext
--target esnext --skipLibCheck --types node tests/<file>.test.ts` before the
gate is called green. ESLint's recommended config still lints tests and
forbids explicit `any`, which caught 19 other slips in the same file.
