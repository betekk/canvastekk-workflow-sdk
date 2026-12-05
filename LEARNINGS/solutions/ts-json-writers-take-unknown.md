# A public JSON writer or validator takes `unknown`, not a recursive type alias

**Category:** solution
**Confidence:** high (both failures seen in tsc, fixed and checked)
**Scope:** `typescript/src/` functions that accept JSON data
**Date:** 2026-12-05 (#372)

## Symptom

Two failures, one visible in the gate and one not:

1. `tsc --noEmit` fails with TS2456, "Type alias circularly references itself", for
   `type CanonicalValue = ... | readonly CanonicalValue[] | Readonly<Record<string, CanonicalValue>>`.
   A type alias cannot reference itself through `Readonly<Record>`; a plain index signature compiles.
2. The compiling form still rejects ordinary callers. An array whose inferred element type is a
   union of two object shapes gets no implicit index signature, so
   `canonicalJson({ units: [{ unit_id, a_mm }, { unit_id }] })` is a type error and callers need
   casts. The repository's two `tsc` gates exclude `tests/*.test.ts`, so this appears only in a
   one-off strict `tsc` on the test file.

## Trigger

Typing the parameter of a function that takes arbitrary JSON data.

## Action

Take `unknown` and check the shape at run time, naming the path of the first bad value. Export the
accepted shape only as a documented type, and run the one-off strict check named in
`vitest-files-outside-tsc-gate-hide-type-errors.md` on every new test file.

## Evidence

`typescript/src/canonical-json.ts`: `canonicalJson(document: unknown)`, `writeCanonicalJson(path, document: unknown)`,
the exported `CanonicalValue` type. The second failure was reported by
`npx tsc --noEmit --strict --module nodenext --moduleResolution nodenext --target esnext --skipLibCheck --types node tests/canonical-json.test.ts`
and by no gate.
