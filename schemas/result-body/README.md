# Result body schemas

Published JSON Schemas (draft-07) for the `body` of result files whose shape
the SDK itself writes. The platform never validates `body`
([`docs/RESULT-FILE.md`](../../docs/RESULT-FILE.md)); these exist because the
SDK's verdict step (`CheckNodeBase`, [`docs/CHECK-VERDICT.md`](../../docs/CHECK-VERDICT.md))
produces the body and validates it before writing.

| File | Describes |
|---|---|
| `model_check.check/1.0.0.json` | Model-check body: `checks[]` (verdict, per-subject counts, limits and filters used) and `measurements[]` (one judged row per reading) |
| `model_check.check/2.0.0.json` | Each check owns its `measurements[]`; the finding can carry a verified IFC target and its drawings independently. |
| `ifc.consolidation/1.0.0.json` | Which member IFC file each element of a consolidated model came from (`member_files`, `element_sources`, `duplicate_global_ids`). An intermediate node artifact: never the run's result, never the reserved `result_file` output or `__end__` key. Loader: `canvastekk_workflow_sdk.ifc_consolidation` (#300). |
| `model_check.suggestion/0.2.0.json` | Body of a `model_check.suggestion` 0.2.0 result file as the suggestion validator ships it: `source` (the advised check run), `workflow_definition_version`, `ai{provider, prompt_overridden}` and `checks[{check, suggestions[{text, implication}]}]` (1 to 6 per check, 400 characters per field). No verdict. 0.2.0 does not define what `checks[].check` refers to; shipped files carry a legacy requirement id. Loader: `canvastekk_workflow_sdk.model_check_suggestion` (#330). |
| `model_check.suggestion/0.3.0.json` | The same body with the meaning of `checks[].check` fixed (a `body.checks[].check` key whose verdict is FAIL in the advised run; a contract the schema cannot check) and the optional `checks[].requirement` added for the legacy requirement id. Additive: every 0.2.0 body is a valid 0.3.0 body. |
| `point_cloud_check.check/2.0.0.json` | Point Cloud Checker body. A deviation-report (`check.kind` `deviation-report`): one `measurements[]` row per IFC element, user surface, skipped element or dropped duplicate, in the model-check vocabulary, with signed deviation statistics as sparse counts on the shared `histogram_bins_mm` edges; no verdict, no tolerance, `parameters.scan_file_ids` is a list, one `result-layer` file. The Absolute Deviation old-input path is written in the same shape (`check.kind` `deviation-scalar`) with its verdict and 1.0.0 counts. Never per-point data: the points live in the LAS. Loader: `canvastekk_workflow_sdk.point_cloud_check` (#353); guide [`docs/RESULT-FILE.md`](../../docs/RESULT-FILE.md#point_cloud_checkcheck-body-200-353). |
| `point_cloud_check.check/2.1.0.json` | Adds `laz` and `copc` (LAZ 1.4 with a COPC index) alongside `las` in the result-layer `format` enum. Every 2.0.0 body remains valid. See [how to opt in](../../docs/RESULT-FILE.md#body-210-laz-and-copc-result-layers). |
| `point_cloud_check.check/3.0.0.json` | A new major, not additive with 2.x: the minimal structure any point-cloud check can use. Required: `check` (`id`, `label`, `short_label`, `scalar_field`, `unit`) and one `files[]` entry (`role`, `check_id`, `file_name`, `format` `las`, `laz` or `copc`); a `measurements[]` row carries `check`, `subject_id`, `kind`, `points` and `max_abs_mm` on the row. Every object accepts extra keys; a defined field keeps its type and enum. No statistic is defined anywhere, and the only cross-field rule is `actual` = `max_abs_mm` (the validator). Loader: `canvastekk_workflow_sdk.point_cloud_check`; guide [`docs/RESULT-FILE.md`](../../docs/RESULT-FILE.md#body-300-the-minimal-structure-with-no-statistics-419) (#419). |
| `point_cloud.contours/1.0.0.json` | Contour body: one run's lines at one interval. `source` (the scan by `file_id`, `format` including `e57`, `point_count`), `parameters` (with `noise_removal`, off by default), `spatial` (frames, bounds and the `wgs84` / `local` / `needs_review` placement), `dem` grid statistics, `counts`, a semver `algorithm_version` and exactly one `files[]` entry naming the stored GeoJSON by positive CDS `file_id`. No verdict and no verdict inputs; never geometry in the body. Loader: `canvastekk_workflow_sdk.point_cloud_contours` (#400); guide [`docs/RESULT-FILE.md`](../../docs/RESULT-FILE.md#point_cloudcontours-body-100-400). |

Copies: the Python wheel ships them under
`python/canvastekk_workflow_sdk/data/schemas/result-body/`; the TypeScript
package embeds them in `typescript/src/check-verdict.ts`
(`model_check.check`), `typescript/src/model-check-suggestion.ts`
(`model_check.suggestion`), `typescript/src/point-cloud-check.ts`
(`point_cloud_check.check`) and `typescript/src/point-cloud-contours.ts`
(`point_cloud.contours`). Tests fail when a copy drifts. Never edit a
released schema in place; add a new version file.

`model_check.suggestion` 0.2.0 is today's file, read by the frontend
result-file parser and the ifc report assembler; the SDK publishes it so a
reader can validate a file against what the validator writes. Report 431's
fifteen shipped files validate against it. 0.3.0 exists for the next
producer: it names the key `check` must carry and moves the legacy
requirement id to `requirement`, so a reader can tell a check key from a
requirement id. The real files are never copied into this folder; the
examples are synthetic.

`model_check.check` 1.0.0 also carries two optional parts the schema already
allows (SDK 1.3.0, #285): a top-level `extra` object holding the check's
viewer evidence (`CheckNodeBase.body_extra`), and `checks[].cross_reference`
naming the check that measures a cross-referenced one, which then counts
nowhere in the run verdict or counts.

`point_cloud_check.check` ships with synthetic examples. At 2.x: a
Scan-to-IFC report, an Absolute Deviation report on user surfaces, the
old-input path, and a [2.1.0 Ruler Gap report](point_cloud_check.check/examples/ruler-gap-2.1.0.json)
with a LAZ result layer. At 3.0.0: a [Scan-to-IFC report](point_cloud_check.check/examples/scan-to-ifc-3.0.0.json),
an [Absolute Deviation report on surfaces](point_cloud_check.check/examples/absolute-deviation-surfaces-3.0.0.json)
and a [Ruler Gap report](point_cloud_check.check/examples/ruler-gap-3.0.0.json)
that is the required core plus `file_id`. The Python and TypeScript
validators both run the [2.0.0 vectors](point_cloud_check.check/vectors/bodies.json),
the [2.1.0 vectors](point_cloud_check.check/vectors/bodies-2.1.0.json) and
the [3.0.0 vectors](point_cloud_check.check/vectors/bodies-3.0.0.json).
The header `summary` keys are published as the schema's `summary` definition.
The two files a surface deviation run passes between nodes are published
beside this folder: the surface bundle metadata
([`schemas/surface-bundle/`](../surface-bundle/README.md)) and the
split-into-triangles vectors ([`schemas/surface-triangles/`](../surface-triangles/README.md)).

`point_cloud.contours` 1.0.0 ships with two synthetic result files
(`examples/`: a verified WGS84 placement, and a local scan without a CRS
whose source is an E57 file) and shared accept/refuse vectors
(`vectors/results.json`) that the Python and TypeScript validators both run.
The header `summary` keys are published as the schema's `summary` definition.

Use layout `1.1.0` for body `2.0.0`. Identify a finding by `(workflow_run_id,
check, original measurement index)`: the index is flat in `1.0.0`, local to
the check in `2.0.0`. `CheckResultReader.iter_findings()` keeps the raw
measurement and recorded limits; the compact suggestion calls keep their
prior output shape. Keep writing `1.0.0` until the targeted producer and its
consumers are ready. If a producer later omits `limits_used`, reconstruct
the exact rules from the pinned definition and inputs or leave the rule
unverified; never fill it from current defaults.
