---
title: Ajv strict refuses additionalItems beside object items, and its if-errors hide the key a Python validator names
type: solution
---

# Ajv strict refuses `additionalItems` beside object-form `items`, and its `if` errors hide the key a Python validator names

**Category:** solution · **Confidence:** high · **Scope:** canvastekk-workflow-sdk (any schema validated by both jsonschema and Ajv)
**Date:** 2026-12-03 · **Ticket:** betekk/canvastekk-workflow-sdk#353

Three Ajv behaviours (`new Ajv()`, strict mode) bit while publishing
`schemas/result-body/point_cloud_check.check/2.0.0.json` as a TypeScript embed:

1. `additionalItems: false` next to an object-form `items` (`"items": {"type": "integer"}`)
   throws at compile ("additionalItems is ignored when items is not an array of schemas").
   Use it only beside tuple-form `items`, for example `[bin_schema, count_schema]`.
2. Union `type` arrays (`["number", "null"]`) and `if`/`then` subschemas without `type: "object"`
   log strict warnings. Write nullable numbers as `oneOf` and give every `if`/`then` subschema a `type`.
3. A failing `then` branch makes Ajv report an `if` error at the PARENT path ("must match then
   schema") beside the branch's own `additionalProperties` error. Sorting by path then picks the
   parent first, while jsonschema reports only the inner error. Filter `keyword === "if"` before
   choosing the first error, and normalise `additionalProperties` / `required` by appending the
   named key (`params.additionalProperty`, `params.missingProperty`; on the Python side the
   unexpected key, or `validator_value` minus the instance keys) so both runtimes name the same
   path. Shared vectors then pin the path, not only accept or refuse.

A `oneOf` over several closed object shapes blurs this further (jsonschema reports the `oneOf`,
Ajv every branch): pin a row's detail shape with `if/then` on the row's discriminator (`check`)
instead.
