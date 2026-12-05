# PLAN: Federation schemas, shared header and canonical JSON writer (Python + TS)

**Branch**: feat/372
**Issue**: https://github.com/betekk/canvastekk-workflow-sdk/issues/372
**Base**: dev (origin/dev 572b1ab)
**Epic**: betekk/canvastekk-tracker#4429

## Re-validation deltas (ticket vs origin/dev, 2026-12-05)

1. **The blocker has landed.** `blocked-by: canvastekk-ifc-service-app#840` is still OPEN, but its PR
   (#857, `docs(plans): IFC federation design and phased plan`) merged on 2026-12-05 and
   `docs/ifc-federation.md` is on that repository's `origin/dev`. Work proceeds on the design as read
   from there (§0.5, §4, §5.3-5.5, §8.2, §11.2, Appendix D).
2. **Nothing exists yet.** No `ifc.*` federation schema, no canonical writer and no fixture runner is on
   `origin/dev` (`grep` for the three labels and `canonical` finds only `workflow_inputs.json_text`).
   No PLAN draft, BRD or SRS to adopt.
3. **`init --only <skill>` is not in this ticket.** Design Appendix D bundles it with the schemas; the
   filed ticket leaves it to #373, which is merged on `dev` (572b1ab). Nothing to do here.
4. **This repository has no `AGENTS.md`.** The brief's repo rules and the bundled
   `canvastekk-workflow-sdk-assistant` skill are the rules followed.
5. **O18 holds by procedure, not by arithmetic.** Rounding to the nearest 0.1 mm can change a
   comparison only when the unrounded value lies within half a step (0.05 mm) past the threshold on
   the failing side (for `LTE 1 mm`: a value in (1.0, 1.05) fails unrounded and passes once written).
   "Never flips" is therefore a property of the fixture corpus plus the rule that comparisons use the
   unrounded value. AC2 is verified as: for every threshold comparison in the fixtures, the verdict
   from the unrounded value, the verdict from the value as written and the expected verdict are all
   equal; the runner fails on any marginal value added later.
6. **The design fixes no header fields, sort order or tie rule.** This ticket defines them (Design
   decisions D2-D6). They are a contract every language binding must reproduce, so changing them later
   is breaking; #374, #375 and #376 extend the same header and writer additively.
7. **The two runtimes differ where the writer must not.** JavaScript sorts strings by UTF-16 code
   unit and prints numbers with its own exponent rules; Python sorts by code point and prints
   `5.0`, `1e-07`. The writer defines JavaScript's behaviour as canonical and Python reproduces it
   (the approach `workflow_inputs.json_text` already takes, #357).
8. **TypeScript has no rounding twin to reuse.** The Python judge's private `_apply_resolution`
   rounds the shortest decimal digits; `check-verdict.ts` has no equivalent. The writer implements
   the rule in both languages and proves them equal on a shared corpus.
9. **mypy is not a gate here** (no `[tool.mypy]`, not installed, absent from `ci-python.yml`), as in
   PLAN-357. The Python gates are ruff and pytest.

## Acceptance Criteria

- [x] AC1 The same document written by the Python (`canonical_json`) and the TypeScript
      `canonicalJson` writers gives identical bytes: both reproduce the `expected` text of every case
      in `schemas/federation/vectors/canonical.json` byte for byte (UTF-8, no trailing newline).
- [x] AC2 Rounding never changes a threshold comparison in the fixtures (O18): in both languages,
      every case in `schemas/federation/vectors/thresholds.json` gives the expected verdict from the
      unrounded value and the same verdict from the value as written; the writer never mutates its
      input, so computation keeps float64.
- [x] AC3 Both runners pass the header fixtures for the three schemas: `python/tests/test_federation.py`
      and `typescript/tests/federation.test.ts` run every case of
      `schemas/federation/vectors/header.json` against `ifc.preflight`, `ifc.identity_matches` and
      `ifc.merge_plan`, and agree on the outcome and the path named.
- [x] AC4 Python and TypeScript stay in parity for every public name (mirror pair rows in
      `python/tests/test_parity.py`); the TypeScript JSON copies are byte-identical to the Python
      package files.
- [x] AC5 Gates pass: Python ruff and pytest; TypeScript `tsc` (both configs), eslint, vitest, build
      and `pack-test.sh`; schema files are valid draft-07 in both validators.

## Dependency & Consumer Map

| Node (file/module) | Depends on (must precede) | Consumers (who depends on this) | Change risk |
|---|---|---|---|
| `schemas/federation/header/1.0.0.json` (new) | — | embedded unchanged in every artifact schema; `federation.py`, `federation.ts`, both test suites; #374, #375, #376 embed it too | medium (shared contract) |
| `schemas/federation/ifc.{preflight,identity_matches,merge_plan}/1.0.0.json` (new) | the header definitions | `federation.py`, `federation.ts`, the header vectors; CISA nodes #849, #850 | medium |
| `schemas/federation/vectors/{header,canonical,thresholds}.json` (new) | the schemas | both test suites (the per-language runners) | low |
| `python/canvastekk_workflow_sdk/data/schemas/federation/**` (new copy) | the canonical folder | `federation.py` loaders, the wheel | low |
| `typescript/src/federation-*.json` (new copies) | the canonical folder | `federation.ts` | low |
| `python/…/canonical_json.py` (new, stdlib leaf) | — | federation node bindings (CISA), tests, parity table | high (byte contract) |
| `typescript/src/canonical-json.ts` (new, no dependencies) | — | the same | high (byte contract) |
| `python/…/federation.py` (new) | the packaged schemas, `jsonschema` | CISA hand-off validation, tests, parity table | medium |
| `typescript/src/federation.ts` (new) | the JSON copies, `ajv` | the same | medium |
| `typescript/src/index.ts` | both new TS modules | every root importer | low (additive) |
| `typescript/scripts/pack-test.sh` | the built tarball | CI `typecheck-test-build` | low (one added smoke) |
| `python/tests/test_parity.py` | both module pairs exist | CI `lint-and-test` | low |
| `README.md`, `python/README.md`, `typescript/README.md`, `schemas/federation/README.md` | — | readers | low |

No existing module changes behaviour. The Python package root `__init__.py` is not touched: schema
modules are imported from their submodule (`surface_bundle`, `ifc_consolidation` precedent), which
also keeps this branch clear of the `feat/371` export-list edits.

## Design decisions (binding for every phase)

- **D1 — one canonical folder, self-contained files.** `schemas/federation/<label>/<version>.json`
  and `schemas/federation/header/<version>.json`. `$id` is `urn:canvastekk:federation:<label>:<version>`
  (the `result-body` convention). Every artifact schema embeds the header file's `definitions`
  (including `header`) **unchanged**, so each artifact file validates on its own with plain
  `jsonschema` or Ajv and needs no registry. The header file is itself a valid schema (it accepts any
  object whose `header` member is a valid header). Tests pin the embed by structural equality.
- **D2 — the envelope.** Every artifact is `{"header": {...}, "units": [...]}`. The header carries
  `schema`, `schema_version`, `files` (file ids and SHA-256 in priority order; `files[i].priority`
  equals `i`) and `frame` (the run frame: `length_unit` `m`, `origin_m`, `crs`, and one alignment per
  file in priority order: `unit_scale`, `crs`, `alignment` as a 3x3 `rotation` plus `translation_m`
  or `null`, and `alignment_reason` from design §5.3). A unit record carries `unit_id` (the §4.2
  grammar), `step` and `scope`, then the artifact's facts; which facts a scope carries follows
  `if/then` (the `surface-bundle` precedent; `oneOf` gives unusable paths). `scope`-dependent shapes
  and unit ids a schema cannot cross-check are validator rules.
- **D3 — the writer owns the canonical form.** `canonical_json(document)`: object keys sorted by
  UTF-16 code unit (JavaScript's order, as RFC 8785), every array named `units` sorted by `unit_id`
  in the same order (stable), strings as JavaScript `JSON.stringify` writes them (`ensure_ascii=False`
  plus escaped lone surrogates), no spaces, UTF-8, no trailing newline. Other arrays keep the
  producer's order. The input is never mutated.
- **D4 — rounding follows the key's unit suffix.** A number, or any number inside arrays at any
  depth, under a key whose suffix is `mm`, `m`, `m2` or `m3` is rounded to the nearest step of
  `UNIT_ROUNDING_STEPS` (`0.1`, `0.0001`, `1e-8`, `1e-12`): 0.1 mm and the matching area and volume
  precision. Objects under such a key are not entered (their members have their own names); integers
  and every other number are written unchanged. A test walks the federation schemas and fails on a
  number property that has neither a unit suffix nor a documented unitless name.
- **D5 — the rounding rule, to the digit.** Take the value's shortest round-trip decimal digits
  (Python `repr`, JavaScript `String`), round them at the step, a tie goes away from zero, parse the
  result back to float64 and print it. Rounding happens only inside the writer. Verified before the
  plan was written: Python and JavaScript prototypes give identical text for 150,036 values x 5
  outputs (edge cases and random 64-bit patterns included).
- **D6 — numbers print as JavaScript prints them.** Python reproduces ECMA-262 `Number::toString`
  (the #357 algorithm) from the same digits. A non-finite number, a non-string key, `undefined` or a
  value that is not JSON raises `CanonicalJsonError` naming the path; nothing is coerced.
- **D7 — readers are validators.** `validate_federation_header` checks the shared header and its
  cross-field rules (priority order, unique file ids, one alignment per file, an alignment exactly
  when the file is not excluded); `validate_federation_document` adds the artifact schema (the label
  and version are pinned in-schema, so a mislabelled file is refused at `header/schema`), the unit
  rules (rising `unit_id`, and `step` and file indexes consistent with `unit_id` and the header;
  the schema already ties `scope` to `unit_id`) and, for `ifc.merge_plan`, that `action` is `rename` exactly when `new_global_id` is
  present and that an excluded file has no decision. `read_federation_document` parses a file and
  validates it (Python refuses `NaN` and `Infinity`, which `json.loads` would accept). Errors carry
  the path; vectors pin the path in both languages.
- **D8 — one table, more schemas later.** `FEDERATION_SCHEMAS` maps each label to its shipped
  versions; the runners iterate it. #374, #375 and #376 add a schema file, a base document in the
  header vectors, a table entry and a JSON copy, and the runners cover them with no new test file.
- **D9 — additive only; no version bump, no release, no CHANGELOG edit** (git-cliff generates it).
- **D10 — the bodies follow the design's fact catalogues** (§5.5, §8.2) and stay modest. The CISA
  nodes prove them and extend them by minor schema versions; changing the header, the envelope or
  the canonical form would be breaking.

## Implementation Phases

### Phase 1: Canonical schemas, header fixtures and vectors (data only)

- [x] **1.1** Author `schemas/federation/header/1.0.0.json`: the header definition and the shared definitions it uses (`sha256`, `crs`, `file`, `rotation`, `alignment`, `frame`) plus the unit envelope members (`unit_id`, `step`, `scope`, `global_id`).
    — **Why:** every artifact schema and both validators start from this one file (D1).
    — **Done when:** `Draft7Validator.check_schema` and Ajv strict mode accept it with no warning; `properties.header` is `{"$ref": "#/definitions/header"}`.
    — **Consumers affected:** the three artifact schemas, `federation.py`, `federation.ts`.
    — **Done:** authored the header file as a schema for a header-only document: `header` (schema, schema_version, files, frame) and fourteen shared definitions (file, priority, sha256, frame, crs, file_alignment, alignment, rotation, unit_id, step, scope, global_id, step_id, ifc_class); both validators accept it and Ajv strict mode prints no warning; files: schemas/federation/header/1.0.0.json; fixes: `alignment` first used a `oneOf` wrapper for null, which stops the error path at `alignment`; it is now `type: ["object", "null"]`, so a problem inside is named at its member
- [x] **1.2** Author `schemas/federation/ifc.preflight/1.0.0.json`, `ifc.identity_matches/1.0.0.json` and `ifc.merge_plan/1.0.0.json`, each embedding the header file's `definitions` unchanged and pinning its own label and version through `allOf`.
    — **Why:** AC3 needs three real schemas that share one header; a self-contained file validates without a registry (D1, D2).
    — **Done when:** each file is valid draft-07 in both validators; for each definition of the header file, `schema.definitions[name]` equals it; every object closes `additionalProperties`; no Ajv strict warning.
    — **Consumers affected:** `federation.py`, `federation.ts`, the header vectors.
    — **Done:** generated the three artifact schemas from the header file with a scratch builder (not committed) so all 15 shared definitions are embedded unchanged; each pins its label and version through `allOf` and says which facts each scope carries with `if/then`; checked: both validators accept each file, every shared definition is equal, every shape object closes `additionalProperties`, no strict warning; files: schemas/federation/ifc.preflight/1.0.0.json, schemas/federation/ifc.identity_matches/1.0.0.json, schemas/federation/ifc.merge_plan/1.0.0.json; fixes: a dry run of the vectors in both validators caught two defects in the scope rules, first a `false` schema (jsonschema then names the unit, not the forbidden member) and then a missing `step` and `scope` among the allowed members (every valid unit was refused); the rules now close `additionalProperties` over the members a scope allows
- [x] **1.3** Author `schemas/federation/vectors/header.json` (one base document per schema, cases applied to every base) and `vectors/thresholds.json` (O18 comparisons around the 1 mm and a larger tolerance). `vectors/canonical.json` is authored in 2.2, where the Python writer produces its expected text.
    — **Why:** one fixture set drives both languages' runners and every acceptance criterion.
    — **Done when:** the files parse; every vector name is unique; the three bases validate as shipped; no threshold case is within half a step of its threshold on the failing side.
    — **Consumers affected:** both test suites.
    — **Done:** authored `header.json` (three valid base documents, 55 cases, 139 runs) and `thresholds.json` (14 cases); a dry run through plain jsonschema and Ajv gives 106 refusals at the expected path, 33 runs left to the validator rules and no mismatch, and every threshold case keeps its verdict before and after rounding while rounding changes the written value in 8 of them; files: schemas/federation/vectors/header.json, schemas/federation/vectors/thresholds.json; fixes: four expected paths corrected to the repository convention (an unexpected or missing key is the last step of the path)
- [x] **1.4** Copy the canonical folder to `python/canvastekk_workflow_sdk/data/schemas/federation/` and write `schemas/federation/README.md` (files, envelope, canonical form, the O18 rule, copies).
    — **Why:** the wheel ships what the loaders read; the folder documents the contract where it lives.
    — **Done when:** `diff -r` of the two trees is empty; the README names every file and the rounding and sort rules.
    — **Consumers affected:** `federation.py` loaders, the wheel.
    — **Done:** copied the six JSON files to the package data (compared equal, file by file) and wrote the README (file table, the envelope, the canonical form, the rounding and threshold rule, the copies); files: python/canvastekk_workflow_sdk/data/schemas/federation/header/1.0.0.json, python/canvastekk_workflow_sdk/data/schemas/federation/ifc.preflight/1.0.0.json, python/canvastekk_workflow_sdk/data/schemas/federation/ifc.identity_matches/1.0.0.json, python/canvastekk_workflow_sdk/data/schemas/federation/ifc.merge_plan/1.0.0.json, python/canvastekk_workflow_sdk/data/schemas/federation/vectors/header.json, python/canvastekk_workflow_sdk/data/schemas/federation/vectors/thresholds.json, schemas/federation/README.md; fixes: none

### Phase 2: Python canonical writer (AC1 Python half, AC2)

- [x] **2.1** Add `python/canvastekk_workflow_sdk/canonical_json.py` as a stdlib leaf: `UNIT_ROUNDING_STEPS`, `CanonicalJsonError`, `canonical_json`, `write_canonical_json`.
    — **Why:** the Python half of the byte contract; AC1 and AC2 have nothing to test without it.
    — **Done when:** `import canvastekk_workflow_sdk.canonical_json` succeeds; the module imports no other SDK module and no third-party package; it imports nothing from `workflow_inputs` (the sibling-safe alternative to refactoring #357's leaf; the duplicated number-text routine is pinned by 2.2).
    — **Consumers affected:** federation node bindings, tests, parity table.
    — **Done:** added `canonical_json.py` as a standard-library leaf (`UNIT_ROUNDING_STEPS`, `UNITS_KEY`, `UNIT_ID_KEY`, `CanonicalJsonError`, `canonical_json`, `write_canonical_json`): keys by UTF-16 code unit, `units` sorted by `unit_id`, rounding by unit suffix on the shortest decimal digits with a tie away from zero, JavaScript number and string text; its number text and rounding equal the cross-verified prototypes on 150,036 values; files: python/canvastekk_workflow_sdk/canonical_json.py; fixes: a root-level member or element was named with a leading slash (`/1`); the step table now accepts an integer step, which a mutation check found crashing at import
- [x] **2.2** Author `schemas/federation/vectors/canonical.json` (documents with unsorted keys and units, every unit suffix, ties, number and string edge cases, UTF-16 key order) with `expected` set to the Python writer's text, and add `python/tests/test_canonical_json.py`: every case byte for byte, the input is not mutated, `write_canonical_json` writes exactly the canonical bytes, every refusal (`NaN`, infinity, a non-string key, a non-JSON value, a `units` item without `unit_id`), and the `thresholds.json` runner (AC2).
    — **Why:** proves AC1 and AC2 in Python and pins the number text against the #357 copy so the two cannot drift.
    — **Done when:** the new tests and the full suite pass; changing the rounding step, the tie rule, the key order or `ensure_ascii` fails a test; changing the step to 1 mm fails the thresholds runner (the runner is not vacuous).
    — **Consumers affected:** CI `lint-and-test`.
    — **Done:** authored `vectors/canonical.json` (six documents; the expected text is the writer's, every value checked by hand against JavaScript's rules), copied it to the package data and named it in the README; added `test_canonical_json.py` (44 tests: the vectors byte for byte, the rules as literals, no mutation, the file writer and nothing written on refusal, 15 refusals with their path, the number-text pin against `workflow_inputs`, the leaf rule, the thresholds runner and its non-vacuity check: a 1 mm step flips six cases); a mutation check on a throwaway copy of the package kills all eleven mutations; files: schemas/federation/vectors/canonical.json, python/canvastekk_workflow_sdk/data/schemas/federation/vectors/canonical.json, schemas/federation/README.md, python/tests/test_canonical_json.py; fixes: none

### Phase 3: TypeScript canonical writer (AC1 TypeScript half)

- [x] **3.1** Add `typescript/src/canonical-json.ts` with the same public names (D3-D6), importing only `node:fs` and `node:path` for the file helper.
    — **Why:** AC1 is a two-writer claim.
    — **Done when:** `npx tsc --noEmit` passes; the module imports no other SDK module; its rounding is the D5 algorithm with `BigInt`.
    — **Consumers affected:** TypeScript federation bindings, `index.ts`.
    — **Done:** added `canonical-json.ts`, the twin of the Python writer (`UNIT_ROUNDING_STEPS`, `UNITS_KEY`, `UNIT_ID_KEY`, `CanonicalJsonError`, `canonicalJson`, `writeCanonicalJson`, the `CanonicalValue` type): the D5 rounding with `BigInt`, keys and `units` in JavaScript's own string order, `JSON.stringify` text; `tsc` passes and the module imports nothing but `node:fs`; files: typescript/src/canonical-json.ts; fixes: three found by the gates before any commit. A recursive type alias through `Readonly<Record>` does not compile (TS2456), and a typed parameter rejected inferred shapes such as an array of two object shapes, so the functions take `unknown` and check at run time. The declaration build refused a type-only import of `PathLike` from `node:fs` (the JS build passed, the `.d.ts` pass failed), so the parameter type is spelled out as `string | Buffer | URL`. The step text names `node:path`; the module never needed it.
- [x] **3.2** Add `typescript/tests/canonical-json.test.ts` (the same vectors, the same refusals, the AC2 runner) and re-export the module from `typescript/src/index.ts` in one block at the end of the file.
    — **Why:** proves AC1 and AC2 in TypeScript; the package root re-exports every module. The block sits away from the manifest exports `feat/371` edits.
    — **Done when:** vitest passes; a one-off strict `tsc` on the test file is clean; the root export is identity-equal.
    — **Consumers affected:** CI `typecheck-test-build`, root importers.
    — **Done:** added `tests/canonical-json.test.ts` (42 tests: the six vectors byte for byte with no mutation, the rules as literals, the file writer and nothing written on refusal, 15 refusals with their path, objects that are not plain records refused, read-only steps, the import list, the root export, the thresholds runner and its non-vacuity check); a one-off strict `tsc` on the test file is clean; appended one export block at the end of `index.ts`, after #371's manifest exports landed there; files: typescript/tests/canonical-json.test.ts, typescript/src/index.ts; fixes: the test used `readdirSync` without importing it, which the one-off strict `tsc` caught and the vitest gate alone would not have
- [x] **3.3** Record the cross-runtime check: run both writers over every `canonical.json` document and compare the bytes directly.
    — **Why:** AC1 says the two writers agree; the golden proves each against the text, this proves them against each other.
    — **Done when:** `cmp` reports no difference; the sha256 of the concatenated outputs is recorded in the Trace.
    — **Consumers affected:** none (evidence).
    — **Done:** 4,006 documents (the six vectors and 4,000 random ones: floats across 22 orders of magnitude, every unit suffix, non-ASCII and lone-surrogate strings, nested and shuffled units), 1,750,387 bytes: the Python writer, the TypeScript source and the built `dist/index.js` give identical bytes; sha256 `f360d4aaa2c2b269ec61e87efc072f18353e513f6edba2e086b86df7621434a8` (recorded in the Trace); files: none, scratch evidence; fixes: none

### Phase 4: Python federation module and header-fixtures runner (AC3 Python half)

- [x] **4.1** Add `python/canvastekk_workflow_sdk/federation.py`: the constants and `FEDERATION_SCHEMAS`, `FederationSchemaError`, `load_federation_header`, `load_federation_schema`, `validate_federation_header`, `validate_federation_document`, `read_federation_document`, with the D7 rules.
    — **Why:** the reader half of the contract (design §11.2: "each SDK's reader and writer"); the runner needs a validator to exercise.
    — **Done when:** the module imports only the standard library and `jsonschema`; an unknown label or version is refused; the D7 rules name their path.
    — **Consumers affected:** CISA hand-off validation, tests, parity table.
    — **Done:** added `federation.py` (the constants and the read-only `FEDERATION_SCHEMAS` table, `FederationSchemaError`, the two loaders, the two validators and the reader); it imports only the standard library and `jsonschema`; its `pattern` check reads `$` as ECMA-262 does, because Python's `re` accepts a trailing newline that Ajv refuses; the unit id grammar is read from the schema, not copied; files: python/canvastekk_workflow_sdk/federation.py; fixes: three, all found before the commit. The capture groups of the unit id grammar were off by one (a dry run of the vectors raised on every document). The header rules named paths relative to the header where the schema names them inside the document. A scope rule that could never fire after schema validation was deleted: a mutation check showed no test could see it, because each scope's `if/then` already pins the `unit_id` prefix
- [x] **4.2** Add `python/tests/test_federation.py`: shipped copies equal the canonical folder, the embedded header pin (1.2), the unit-suffix naming rule (D4), every `header.json` case on all three schemas with outcome and path, each base refused under another label at `header/schema`, a document written by `canonical_json` reads back valid and byte-identical, the reader refuses `NaN`.
    — **Why:** proves AC3 in Python and that the writer and the readers agree.
    — **Done when:** the tests pass; flipping any `header.json` expectation fails the matching case.
    — **Consumers affected:** CI `lint-and-test`.
    — **Done:** added three fixtures that end a string in a newline (a `sha256`, a `unit_id`, a GlobalId; 58 cases, 146 runs) and `test_federation.py` (169 tests: the shipped copies equal the canonical files byte for byte, the embed pin, the closure rule, the unit-suffix naming rule, an unknown label or version, every base valid and refused under another label, every fixture with its outcome and path, the reader and what it refuses, a written document read back byte-identical, the leaf rule); a mutation check on a throwaway copy of the package kills 18 of 19 mutations and the survivor is equivalent (UTF-16 and code-point order are the same for the ASCII unit ids); files: schemas/federation/vectors/header.json, python/canvastekk_workflow_sdk/data/schemas/federation/vectors/header.json, python/tests/test_federation.py; fixes: a per-case test rebuilt a set of unhashable dicts, failing 146 runs that had nothing to do with the validator

### Phase 5: TypeScript federation module and runner (AC3 TypeScript half, parity)

- [x] **5.1** Copy the four schema files byte for byte to `typescript/src/federation-header-1.0.0.json`, `federation-ifc.preflight-1.0.0.json`, `federation-ifc.identity_matches-1.0.0.json` and `federation-ifc.merge_plan-1.0.0.json`.
    — **Why:** the TS module reads only its JSON copies (the `workflow-inputs` precedent); fixtures are read from the repository at test time (the `surface-bundle` precedent).
    — **Done when:** `cmp` reports each pair identical (pinned by 5.3).
    — **Consumers affected:** `federation.ts`.
    — **Done:** copied the four schema files; each is identical to the canonical file and to the Python package's copy (`cmp`); files: typescript/src/federation-header-1.0.0.json, typescript/src/federation-ifc.preflight-1.0.0.json, typescript/src/federation-ifc.identity_matches-1.0.0.json, typescript/src/federation-ifc.merge_plan-1.0.0.json; fixes: none
- [x] **5.2** Add `typescript/src/federation.ts`: the constants, the embedded schema constants, `FederationSchemaError`, `validateFederationHeader`, `validateFederationDocument`, `readFederationDocument` and the document types; re-export it from `index.ts`.
    — **Why:** AC3 is a two-runner claim and parity (AC4) needs every public name on both sides.
    — **Done when:** `npx tsc --noEmit` passes; the D7 rules give the same paths as Python on the vectors.
    — **Consumers affected:** TypeScript federation bindings, root importers.
    — **Done:** added `federation.ts` (the constants, the four embedded schema constants, `FederationSchemaError`, `validateFederationHeader`, `validateFederationDocument`, `readFederationDocument`, the document types) with the D7 rules and their messages and paths identical to Python's; all 146 fixture runs give the same outcome and path as the Python validator; appended one export block at the end of `index.ts`; files: typescript/src/federation.ts, typescript/src/index.ts; fixes: the reader first read the file inside the block that reports "not JSON", so a missing file would have been reported as a schema error; the file is now read outside it, as Python does
- [x] **5.3** Add `typescript/tests/federation.test.ts`: byte identity of the JSON copies, the embedded header pin, every `header.json` case on all three schemas, the label mismatch, the canonical round trip, the root export; extend `typescript/scripts/pack-test.sh` so the installed tarball validates a federation document and writes canonical JSON (the only place the JSON imports are bundled).
    — **Why:** proves AC3 and AC4 in TypeScript, and that the published package carries the schemas.
    — **Done when:** vitest passes; a one-off strict `tsc` on the test file is clean; `bash scripts/pack-test.sh` passes with the new smoke.
    — **Consumers affected:** CI `typecheck-test-build`.
    — **Done:** added `tests/federation.test.ts` (174 tests: the JSON copies identical to the canonical and the Python package files, the embed pin, Ajv strict mode with no warning, the closure rule and the unit-suffix naming rule, an unknown label or version, every base valid and refused under another label, all 146 fixture runs, the newline rule, header-rule paths, the reader, the root export); a one-off strict `tsc` on the test file is clean; `scripts/pack-test.sh` now validates a merge plan, writes canonical JSON and refuses a short `sha256` at its path from the installed tarball; files: typescript/tests/federation.test.ts, typescript/scripts/pack-test.sh; fixes: three slips in the new test, each caught before the gate: two file helpers that did not exist, a whole alignment entry replaced where one field was meant to be nulled, and two strict-mode type errors (an optional path, a possibly undefined array element)
- [x] **5.4** Add the `canonical_json.py ↔ canonical-json.ts` and `federation.py ↔ federation.ts` rows to `MIRROR_PAIRS` in `python/tests/test_parity.py`, with commented asymmetries (Python loaders and `number_text`; TypeScript embedded schema constants and type-only document shapes).
    — **Why:** the repo's mirror-module parity rule (AC4); an unlisted new public name must fail.
    — **Done when:** `test_parity.py` passes and would fail on an unlisted public name in either module.
    — **Consumers affected:** both test suites.
    — **Done:** added the `canonical_json.py ↔ canonical-json.ts` row (6 names) and the `federation.py ↔ federation.ts` row (13 names) to `MIRROR_PAIRS`, the two loaders to `PY_ONLY` and the four embedded schema constants to `TS_ONLY`, each with its reason; `test_parity.py` passes (14 tests), and every public runtime name of both pairs is listed; files: python/tests/test_parity.py; fixes: none. The row names no `number_text`: the Python routine stays private, and TypeScript needs none (its runtime prints numbers natively)

### Phase 6: Docs, review, exit gate

- [x] **6.1** Document the feature in `README.md` (one section with the Python, TypeScript and published-at columns), `python/README.md` and `typescript/README.md` (short sections with an executed snippet each).
    — **Why:** repo rule: an SDK change sweeps the root README and both language READMEs in the same change.
    — **Done when:** every snippet runs; the root README matches `canonical_json`, `canonicalJson`, `validate_federation_document` and `ifc.merge_plan`, and each language README documents the feature under its own names and names the three schemas.
    — **Consumers affected:** readers, node authors.
    — **Done:** added an "IFC federation artifacts (#372)" section to the root README (piece, Python, TypeScript and published-at columns) and to the Python and TypeScript READMEs, with one snippet each; both snippets were run against the built modules: each prints `{"delta_mm":1.2,"ratio":0.3333333333333333}` and ends with the documented `FederationSchemaError`, and the TypeScript one also type-checks under strict; added two glossary rows (federation artifact, canonical JSON); the root README matches all four symbols and each language README its own names and the three schemas; files: README.md, python/README.md, typescript/README.md, docs/GLOSSARY.md; fixes: none. The bundled skills are untouched on purpose: guidance for writing a federation node belongs to the federation folding skills (design D20, D21), not to the SDK assistant
- [x] **6.2** Inline code review of `git diff origin/dev...feat/372`; fix every Major or worse (at most 2 rounds); re-run the full gate after any fix commit and append the `tier=full` memo.
    — **Why:** pipeline Step 9 is the unconditional backstop; the final pushed SHA must carry a green full gate (AC5).
    — **Done when:** review findings recorded in the Trace; the memo `GATE <sha> tier=full lint=t typecheck=t build=t unit=t e2e=n.a` names a real ancestor commit whose tree passed every AC5 gate.
    — **Consumers affected:** all.
    — **Done:** inline review of `origin/dev...feat/372` (35 files, 8,297 insertions, nothing deleted; deep on the four source modules, `index.ts` and the two scripts, standard on the tests, surface scan on schemas, copies and docs): 2 Major, 5 Minor, no Critical. Direct callers are complete because the seven pre-existing files changed additively, so no existing symbol changed. Fixed in 8528783. Major: the TypeScript validator named a document-level problem `""` where Python names it `"(root)"`. Major: the TypeScript writer stepped over the holes of a sparse array and wrote it short, even malformed. Minor: a helper defined twice and a stale comment in `federation.py`, an unguarded escaped dollar in the pattern check, a duplicated trailing-zero loop in `canonical_json.py`. Formatting only in 98f659b: the Python syntax tree and the TypeScript tokens are unchanged. Re-review, iteration 1 of 2: 11 of 11 writer mutations and 18 of 19 validator mutations are killed, the two writers give identical bytes on 4,006 documents (the same sha256 as before), and both validators agree on all 146 fixture runs; no new Major-or-worse finding. Full gate re-run on 98f659b; files: python/canvastekk_workflow_sdk/canonical_json.py, python/canvastekk_workflow_sdk/federation.py, python/tests/test_federation.py, typescript/src/canonical-json.ts, typescript/src/federation.ts, typescript/tests/canonical-json.test.ts, typescript/tests/federation.test.ts; fixes: 7, as listed
- [x] **6.3** One `chore(learnings)` commit with the run's LEARNINGS files (never `LEARNINGS/_index.md`); PLAN ticks and gate memos fold into it.
    — **Why:** memory hygiene rule for pipeline runs.
    — **Done when:** the commit is docs-only and the tree is clean.
    — **Consumers affected:** future sessions.
    — **Done:** four LEARNINGS entries written (two solutions: the `jsonschema` `$` newline gap, and `unknown` for JSON writers in TypeScript; two patterns: the mutation check and the fixtures dry run) and one corrected (the tsup dts entry, whose "`node:fs` works" held for value imports only); `LEARNINGS/_index.md` is not touched; the PLAN ticks and the gate memo for 98f659b ride this commit; files: LEARNINGS/solutions/jsonschema-dollar-sign-matches-trailing-newline-ajv-does-not.md, LEARNINGS/solutions/ts-json-writers-take-unknown.md, LEARNINGS/patterns/mutation-check-before-trusting-a-green-suite.md, LEARNINGS/patterns/dry-run-fixtures-through-both-validators-first.md, LEARNINGS/solutions/tsup-dts-node-prefix-builtin-import-fails.md, PLANS/PLAN-372.md; fixes: none

## Plan review (Step 7, 2026-12-05)

**Requirements detection gate: `partial`.** Signal: AC2 claims "never" over "the fixtures", a set
the ticket does not enumerate (this ticket creates it). Not thin (three ACs), no conflicting ACs.
The offline classifier timed out, so the call is by judgment. This session has no question channel,
so each gap below proceeds on its recommended answer and is posted on the ticket for the author to
confirm or correct.

**Architecture review (in-session; `architecture-review-skill` read from disk because it is not in
the invocable list): `success`.** No existing symbol changes. Consumers inspected: every root
importer of `typescript/src/index.ts` (additive block, no name collision with the 200-odd names in
the file), `typescript/scripts/pack-test.sh`, `python/tests/test_parity.py`, and
`workflow_inputs.json_text` callers. Future consumers (CISA #849, #850) are named by the design and
cannot be inspected here.

| # | Finding | Evidence | Disposition |
|---|---|---|---|
| 1 | `canonical_json_bytes` had no named consumer (YAGNI) | PLAN step 2.1 as first written | Removed; the file writer encodes the string |
| 2 | The installed tarball is the only place the TS JSON imports are bundled; tests import `src/` | `typescript/scripts/pack-test.sh:23-28` smoke-tests the root import only | Added to 5.3: the tarball validates a document and writes canonical JSON |
| 3 | Merge-plan cross rules lived only in Technical Notes | PLAN D7 as first written | Stated in D7 |
| 4 | The AC2 runner could pass vacuously | PLAN step 2.2 as first written | "Done when" now requires that a 1 mm step fails the runner |
| 5 | The number-text routine exists twice (`workflow_inputs.py:153-179` is private) | `workflow_inputs.py:153`; its one caller is `json_text` at `:197` | Accepted: the copy stays private and 2.2 pins both equal over the shared vectors; refactoring #357's leaf is a drive-by on shared code |
| 6 | `alignment` is a 3x3 `rotation` plus `translation_m`, where the design says a 4x4 `T(i)` | design §5.3, §8.3; consumer is the phase 4 build (#856), not inspectable here | Kept: a 4x4 mixes unitless entries with metres, so the rounding rule could not treat it by key; recorded as a Requirements Gap |

**Requirements Gaps** (each with the default applied in this PLAN):

| Source | Blocked check | Question | Recommended answer (applied) |
|---|---|---|---|
| Ticket AC2 | Which fixtures must be verdict-neutral, and what may a binding do with a marginal real value? | The SDK ships `thresholds.json` with its runner; neutrality is asserted per corpus; a verdict always comes from the unrounded value (D5, delta 5) |
| Ticket "shared header" | Must the header carry the file name, a producer, or true north? | No: file ids and SHA-256 in priority order, the run frame and the schema version, as the ticket lists; anything else is a later header version |
| Design D18 "lengths rounded" | Which members of a document are lengths? | The member's unit suffix says so (`mm`, `m`, `m2`, `m3`), matching the design's own names (`location_delta_mm`, `area_m2`, `overlap_volume_m3`); a test enforces it on the schemas (D4) |
| Design D18 | What does the writer do with `NaN` or infinity? | Refuse and name the path (D6): a measurement that is not a finite number is a fault, not a `null` |

## Technical Notes

- **Header members.** `schema` (`^ifc\.[a-z_]+$`), `schema_version` (semver), `files[]` (`priority`,
  `file_id`: positive integer or non-empty string; `sha256`: 64 lowercase hex), `frame`
  (`length_unit` `m`; `origin_m`: `[x, y, z]`; `crs`: string or null; `files[]`: `unit_scale`,
  `crs`, `alignment` (`rotation` 3x3, `translation_m`) or null, `alignment_reason` in
  `run_frame | georeferenced | shared_frame | transform_input | crs_mismatch`).
- **Unit grammar.** `file:<i>` (scope `file`, step `i`); `step:<k>/within` (scope `within`, step
  `k`); `step:<k>/across:<i>` with `i < k` (scope `across`, step `k`); an optional `/tile:<t>` on the
  last two. Indexes are decimal without leading zeros and below the number of header files.
- **Artifact bodies.** `ifc.preflight`: file units carry `file_header` (`schema`, `length_unit`,
  `authoring_application`), `storeys[]` and `guid_inventory` (`global_id_count`, `repeats[]`); across
  units carry `guid_overlap` (`shared_global_ids`, `overlap_ratio`) and `same_content`.
  `ifc.identity_matches`: `guid_groups[]` (copies with `priority`, `ifc_class`, `step_id`,
  `location_delta_mm`, `aabb_iou`) and `soft_duplicate[]` (`first`, `second`); across units add
  `systematic_offset` (`translation_m`, `rotation_rad`). `ifc.merge_plan`: `decisions[]`
  (`global_id`, `priority`, `step_id`, `action` in `keep | drop | rename | unify`, `reason`,
  `new_global_id` when renamed, `kept_priority`, `also_held_by`); file units add `merge_blockers[]`
  (`code`, `against`); an excluded file has no decision.
- **Validator messages** are identical in both languages for the D7 rules; schema messages come from
  each validator, so the vectors pin outcomes and paths only.
- **TypeScript.** Schemas are imported as JSON (`with { type: "json" }`, the `surface-triangles`
  precedent); Ajv compiles with `allErrors: true, strict: false` after `$id` is removed (the
  `surface-bundle` precedent), and a test compiles them in strict mode with no warning.
- **Python gates** run from the worktree's own `.venv` (`poetry install --no-interaction -E fastapi
  --sync`, the `ci-python.yml` flags) with activation variables unset.

## Risks & Mitigation

| Risk | Mitigation |
|---|---|
| The two writers disagree on a number or a key order | One golden file, a direct cross-runtime `cmp` (3.3), and edge values in the vectors (astral keys, lone surrogates, `1e21`, `-0`, ties) |
| Rounding flips a verdict in a later IFC fixture | The rule is stated (comparisons use the unrounded value); the `thresholds.json` runner is reusable and fails on a marginal value |
| A schema names a length without a unit suffix, so the writer skips it | The naming-rule test walks the federation schemas (4.2) |
| A later ticket edits an embedded header copy by hand | The embed pin compares every shared definition with the header file in both suites |
| `feat/371` edits the same export lists and READMEs | New blocks only, at a distance from the manifest exports; Python root untouched |
| A validator rule drifts between languages | The same `header.json` cases run in both suites with the same expected paths |
| The bodies guess too much of the CISA nodes | Bodies follow the design's catalogues and are additive by minor version; the header and the envelope are the contract this ticket owns |

## Trace

- (gate memos are appended here; `GATE <short-sha> tier=full` must name a real ancestor commit)
- LOG full gate (Phase 1): anchor — the schema files under `schemas/federation/` and their packaged copy (a critical-area anchor).
- LOG sequencing (Phase 1): `vectors/canonical.json` is authored in 2.2 instead of 1.3, because its `expected` text is the Python writer's output; nothing is skipped.
- GATE 707a412 tier=full lint=t(py ruff+ts eslint) typecheck=t(tsc x2) build=t(tsup) unit=t(py 1998+ts 1030) e2e=n.a
- LOG rebase (Phase 1): `origin/dev` moved to 484a822 (#371 merged). `feat/372` rebased with no conflict; the full gate was re-run on the rebased tree before the `--force-with-lease` push.
- GATE 199269e tier=light lint=t(py ruff) typecheck=n.a build=- unit=t(py 2042) e2e=n.a
- LOG full gate (Phase 3): anchor — `typescript/src/index.ts` (the package entry point) and the build.
- LOG cross-runtime (3.3): Python writer, TypeScript source and built `dist/index.js` agree byte for byte on 4,006 documents, 1,750,387 bytes, sha256 f360d4aaa2c2b269ec61e87efc072f18353e513f6edba2e086b86df7621434a8.
- GATE e7c85da tier=full lint=t(py ruff+ts eslint) typecheck=t(tsc x2) build=t(tsup) unit=t(py 2042+ts 1072) e2e=n.a
- LOG cross-validator hazard (Phase 4): Python's `re` lets `$` match before a final newline and ECMA-262 does not, so `jsonschema` accepted a `sha256`, a `unit_id` or a GlobalId that ends in a newline while Ajv refuses it. The SDK validator reads `pattern` as ECMA-262 does; three fixtures pin it.
- LOG mutation checks (Phases 2 and 4): on throwaway copies of the package, 11 of 11 writer mutations and 18 of 19 validator mutations are killed; the survivor is equivalent.
- GATE b3a11e1 tier=light lint=t(py ruff) typecheck=n.a build=- unit=t(py 2211) e2e=n.a
- LOG full gate (Phase 5): anchor — `typescript/src/index.ts` (the package entry point) and `typescript/scripts/pack-test.sh` (a CI script).
- GATE bb1b3cf tier=full lint=t(py ruff+ts eslint) typecheck=t(tsc x2) build=t(tsup) unit=t(py 2213+ts 1246) e2e=n.a
- LOG review (Phase 6, Step 9): iteration 0 found 2 Major and 5 Minor, no Critical. Fixes in 8528783 (logic and tests); formatting only in 98f659b. The re-review used one of its two rounds and found nothing Major or worse.
- LOG review exit gate: tier=full, unconditional, on 98f659b. Python: ruff clean, pytest 2214 passed (1998 on the rebased base, plus 216). TypeScript: `npm ci` was run at the baseline and the lockfile has not changed since; `tsc --noEmit`, `tsc -p tsconfig.tests.json`, eslint, vitest 1249 passed (1030 on the rebased base, plus 219), the three tsup runs, `pack-test.sh` with the federation smoke. Extra: skill mirror diff empty; a one-off strict `tsc` on each new test file; cross-runtime bytes identical on 4,006 documents; both validators agree on 146 fixture runs. Not run locally: Python 3.13 (only 3.12 is installed); CI runs it. PLAN atomicity was checked at Steps 6 and 7 and not again in the code review.
- GATE 98f659b tier=full lint=t(py ruff+ts eslint) typecheck=t(tsc x2) build=t(tsup) unit=t(py 2214+ts 1249) e2e=n.a
