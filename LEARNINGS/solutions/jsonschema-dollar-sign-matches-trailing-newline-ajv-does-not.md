# jsonschema lets `$` match before a final newline and Ajv does not, so the two validators disagree on `pattern`

**Category:** solution
**Confidence:** high (reproduced on both sides, fixed and pinned by fixtures)
**Scope:** every JSON Schema this SDK validates in both languages (`python/canvastekk_workflow_sdk/*.py` and `typescript/src/*.ts`)
**Date:** 2026-12-05 (#372)

## Symptom

A string that ends in a newline passes a `pattern` in Python and fails it in TypeScript:

```python
re.search(r"^[0-9a-f]{64}$", "a" * 64 + "\n")   # a match: jsonschema accepts this sha256
```

```js
/^[0-9a-f]{64}$/.test("a".repeat(64) + "\n"); // false: Ajv refuses it
```

Python's `$` matches at the end and just before a final newline. ECMA-262 `$` without the `m`
flag, which is what JSON Schema specifies, matches only at the end.

## Trigger

A schema with a `pattern` is checked by `jsonschema` in Python and by Ajv in TypeScript, and the
two must refuse the same files at the same paths.

## Action

Make the Python side read `$` as ECMA-262 does. Extend the validator and replace the `pattern`
keyword with a check that re-tests a string ending in a newline against the pattern with `\Z` in
place of its final `$`. Leave a pattern that ends in an escaped `\$` alone. Then pin it with a
fixture whose value ends in a newline.

```python
def _ecma_pattern(validator, pattern, instance, schema):
    if not validator.is_type(instance, "string"):
        return
    found = re.search(pattern, instance) is not None
    if found and instance.endswith("\n") and pattern.endswith("$") and not pattern.endswith(r"\$"):
        found = re.search(pattern[:-1] + r"\Z", instance) is not None
    if not found:
        yield ValidationError(f"{instance!r} is not a {pattern!r}", validator="pattern")


_Validator = extend(Draft7Validator, {"pattern": _ecma_pattern})
```

## Rationale

A shared fixture can only hold cases both runtimes judge alike. Without the fix a malformed
hand-off is refused in one language and accepted in the other, and no fixture can express it. A
dry run through plain `jsonschema` cannot see the gap either: the seven newline runs of the #372
fixtures showed up there as "left to the validator" and only Ajv refused them.

## Evidence

`python/canvastekk_workflow_sdk/federation.py` (`_ecma_pattern`, `_Validator`). Fixtures in
`schemas/federation/vectors/header.json`: `sha256_with_a_trailing_newline`,
`unit_id_with_a_trailing_newline`, `global_id_with_a_trailing_newline`.
`python/tests/test_federation.py::test_a_pattern_does_not_match_a_trailing_newline` also asserts
that plain `Draft7Validator` accepts the value, which is the reason the extension exists.

The sibling validators keep plain `Draft7Validator` and carry the same gap for their patterns:
`surface_bundle.py`, `point_cloud_check.py`, `model_check_suggestion.py`, `ifc_consolidation.py`.
None of their fixtures ends a string in a newline. Related: `ajv-strict-tuples-and-if-errors-skew-paths.md`.
