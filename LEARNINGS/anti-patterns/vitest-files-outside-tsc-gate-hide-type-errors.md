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

Seen again 2026-12-05 (#371): a new test file passed 19 of 19 while holding
two TS2558 (`it.each([...])<Row>(...)`; the generic belongs on `each<Row>`),
and the same blind spot hid a required-key regression in a `src/` schema that
only a typed literal shows (`zod-transform-on-optional-field-makes-key-required`).
A fixture listed in `tsconfig.tests.json` is the durable pin for the public
type; the one-off `tsc` found the test slips during code review, not the gate.
