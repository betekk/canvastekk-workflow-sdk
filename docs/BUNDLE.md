# File bundle 1.0.0

One input that carries several files and their metadata between workflow nodes. Before this, each producer invented its own zip and manifest.

## Layout

A plain ZIP, **stored** (not compressed):

- `manifest.json`: validated against [`schemas/bundle/1.0.0.json`](../schemas/bundle/1.0.0.json)
- one member per entry, named `m-N.ext` by the writer (`N` counts entries in sorted-key order, `ext` is the lower-cased suffix of `file_name`)

```json
{
  "bundle_version": "1.0.0",
  "scope": { "project_id": 7, "report_id": 42 },
  "entries": {
    "workflow_run:<workflow_run_id>": {
      "file": "m-2.json", "role": "result_file", "file_name": "result.json",
      "sha256": "…", "size_bytes": 12, "content_type": "application/json"
    },
    "workflow_definition_file:<workflow_definition_id>/<file_slug>": { "file": "m-1.png", "…": "…" }
  },
  "metadata": { "optional": "any JSON object" }
}
```

`file_name` is display metadata only and is never used as a path inside the archive. Entries may carry extra scalar or string-list fields (for example `label`, `page`, `anchor_refs`).

## Rules the reader enforces

| Rule | Value |
|---|---|
| Members | only `manifest.json` and `m-N.ext`; no duplicates, none unreferenced, none missing |
| Compression | stored members only |
| Manifest size | at most 4 MiB |
| Entry count | at most 10,000 |
| Per entry | declared `size_bytes` on open, `sha256` on read |
| Total size | **no limit**; memory and storage are the real limits |

## Use

Python:

```python
from canvastekk_workflow_sdk import BundleInput, read_bundle, workflow_run_key, write_bundle

write_bundle("evidence.zip", [BundleInput(workflow_run_key(run_id), "result.json", "result_file", "application/json", data)],
             scope={"project_id": 7, "report_id": 42}, metadata={"workflow_runs": [...]})
with read_bundle("evidence.zip") as bundle:
    data = bundle.read_bytes(workflow_run_key(run_id))      # verified
    path = bundle.extract(workflow_run_key(run_id), "out")  # streamed and verified
```

TypeScript: `writeBundle` / `buildBundle` / `readBundle`, with `workflowRunKey` and `workflowDefinitionFileKey`.

## Same bytes in both languages

Writers are deterministic (fixed timestamps, sorted keys, canonical manifest JSON), so the same input gives identical bytes in Python and TypeScript. The shared golden file in `schemas/bundle/golden/` is asserted by both test suites.

Differences: Python streams file sources and supports ZIP64; the TypeScript runtime holds the whole bundle in memory and does not support ZIP64 (a member or archive of 4 GiB or more is rejected).
