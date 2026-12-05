# Dry-run shared fixtures through both validators before writing the validators

**Category:** pattern
**Confidence:** high
**Scope:** any ticket that ships schemas plus accept and refuse fixtures for two runtimes
**Date:** 2026-12-05 (#372)

## Trigger

Authoring schema files and fixture cases whose outcomes and paths both language runners must reproduce.

## Action

Before the validator modules exist, run every case through plain `jsonschema` and plain Ajv, with
the path helper the validators will use, and require equal outcomes and paths from both. Keep the
script and re-run it after every schema edit. One that cannot see a rule (a plain `jsonschema` run
does not see the newline cases of `jsonschema-dollar-sign-matches-trailing-newline-ajv-does-not.md`)
shows that as "left to the validator", which is also how the count of runs the validator rules must
cover is known before they are written.

## Detail

On #372 the dry run, on the generated schemas and before any module code, found:

- a `false` schema under `properties`, whose error in `jsonschema` names the parent object and not
  the forbidden member (closing `additionalProperties` over the allowed members names the member);
- a scope rule that left `step` and `scope` out of its allowed members, which refused every valid
  unit;
- four expectations written against the wrong convention (this repository names an unexpected or
  missing key as the last step of the path).

## Evidence

`schemas/federation/vectors/header.json`: 58 cases, 146 runs. Plain `jsonschema`: 106 refused at
the expected path, 40 left to the validators (33 rules and 7 newline runs). Plain Ajv: 113 refused,
33 left. The same 146 runs pass through both finished validators with no mismatch:
`python/tests/test_federation.py`, `typescript/tests/federation.test.ts`.
