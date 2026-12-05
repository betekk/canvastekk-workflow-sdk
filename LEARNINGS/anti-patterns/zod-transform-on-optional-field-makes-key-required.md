---
title: A transform on an optional zod object field makes the key required in the inferred type
type: anti-pattern
---

# A transform on an optional zod object field makes the key required in the inferred type

**Category**: anti-patterns · **Confidence:** 0.9 · **Scope:** canvastekk-workflow-sdk typescript (generalizes to zod 4 codebases)
**Date**: 2026-12-05 · **Ticket**: betekk/canvastekk-workflow-sdk#371

**Trigger:** an optional object field whose parse normalises the value with
`.transform()`, in a schema whose `z.infer` type is a public contract.

**Action:** keep `.optional()` as the outermost wrapper —
`schema.nullish().transform(normalise).optional()` — and pin it with a type
fixture listed in `tsconfig.tests.json` that assigns a complete literal without
the key.

`z.object({ profile: P.nullish().transform((v) => v ?? undefined) })` parses an
absent key as absent, but `z.infer` says `profile: P | undefined` is a required
property. Every typed `WorkflowNodeManifest` literal without `profile` then
fails with TS2741, in consumer repos after the SDK bump.

At runtime nothing looked wrong: 19 vitest cases passed, the served manifest had
no key, and the byte comparison with `origin/dev` was identical. The error only
appears when a complete literal is annotated `: WorkflowNodeManifest`, which
`src/` never does and vitest never type-checks. A one-off `tsc` on a scratch
literal showed it in code review; the trailing `.optional()` gives
`profile?: P | undefined` with the same runtime output.

**Rationale:** zod decides a key's optionality from the field schema's wrapper,
not from `undefined` in the transformed output type.

**Evidence:** `typescript/tests/workflow-node-profile-fixture.ts` compiles
without `profile` after the fix and failed with TS2741 before it (zod 4.6.7).

**Files:** typescript/src/workflow-node-manifest.ts,
typescript/tests/workflow-node-profile-fixture.ts, typescript/tsconfig.tests.json

Related: `vitest-files-outside-tsc-gate-hide-type-errors` (why no gate caught
it), `ts-method-syntax-bivariance-additive-widening` (the type-fixture pin).
