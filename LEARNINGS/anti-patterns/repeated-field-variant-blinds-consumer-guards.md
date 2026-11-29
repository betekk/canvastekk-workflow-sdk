---
title: A repeated variant of a guarded field blinds guards keyed on the original
type: anti-pattern
---

# A repeated variant of a guarded field blinds guards keyed on the original

Adding a nested or repeated form of a field that consumers already validate
lets values in the new form skip every guard written against the original.
In canvastekk-workflow-sdk #303 (2026-11-29), `model_check.check` 2.3.0 adds
`elements[]` whose entries each carry `element_id_source_file`. The IFC
service's model-scope guard reads only the top-level key
(`canvastekk-ifc-service-app/apps/python/libs/model_check_report/summary.py:102-112`
at dev@dc0c256c), so a per-entry file outside the model scope would pass it.

- **Rule:** when a schema adds a nested or repeated variant of a field, grep
  consumer repos for the original field's name and classify each hit: a guard
  or validation keyed on it needs the new form too. Record the obligation in
  the contract docs; the SDK cannot enforce it without the consumer's scope.
- **Why it matters:** the guard still passes its own tests while a whole class
  of values bypasses it, and nothing in the SDK diff touches the consumer.
- **Date:** 2026-11-29 · **Ticket:** canvastekk-workflow-sdk#303 (architecture review F1)
