# tsup dts fails on `node:async_hooks` while `node:fs` works

**Category:** solution
**Confidence:** high (reproduced + fixed green)
**Scope:** `typescript/` leg, any future `node:` builtin import
**Date:** 2026-09-29 (DA-3232)

## Symptom

`npm run build` (tsup with `dts: { resolve: true }`) fails in the DTS pass:

```
RollupError: "AsyncLocalStorage" is not exported by "node:async_hooks", imported by "src/context.ts".
```

Runtime ESM/CJS builds succeed; only the declaration build reds. The same
file already imports `mkdirSync` from `node:fs` with no complaint.

## Cause

rollup-plugin-dts's builtin-external table resolves `node:fs` but misses
`node:async_hooks` (both are `export * from "<unprefixed>"` re-exports in
@types/node, so the declarations themselves are fine — the externals
recognition is the gap).

## Fix

Use the bare builtin name — identical module at runtime, identical types:

```ts
import { AsyncLocalStorage } from "async_hooks";
```

with a one-line comment naming the reason so nobody "fixes" it back to the
`node:` form. General rule: when a `node:` prefixed import reds the tsup dts
pass but tsc is happy, try the unprefixed form before touching build config.

## Update 2026-12-05 (#372): a type-only import fails even from `node:fs`

"while `node:fs` works" holds for value imports only. The dts pass also
refuses a type imported from a `node:` builtin, in either form, as soon as
the type reaches an exported signature:

| Form | dts pass |
|---|---|
| `import type { PathLike } from "node:fs";` | `RollupError: "PathLike" is not exported by "node:fs"` |
| `import { writeFileSync, type PathLike } from "node:fs";` | the same error |
| `import type { PathLike } from "fs";` (the bare name) | OK |
| the type spelled out (`string \| Buffer \| URL`) | OK, and the emitted `.d.ts` needs no import |

Two traps while checking this, both met on #372:

- An import the file no longer uses is dropped before the dts pass, so a
  probe must use the type in an exported signature. A probe that only adds
  the import line passes and proves nothing.
- The dts pass does not type-check. A type name that resolves nowhere is
  emitted verbatim into the `.d.ts` with exit 0 (`PathLike` is declared only
  inside `declare module "fs"`, not globally). `tsc --noEmit` is what catches
  it, so a dts "OK" for an unimported type is not evidence that the type is
  global.

The runtime ESM and CJS builds pass in every case; only the declaration
build and `tsc` see any of this.
