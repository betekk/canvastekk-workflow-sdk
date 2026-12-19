# Workflow run result files

A **result file** is one plain JSON document holding a workflow run's result.
The node that produces the result writes it through the SDK writer. The
engine (CWE) checks its header at run end and serves it through
`GET /api/workflows/runs/{run_id}/result-file/download`.

Issue #278 · epic [betekk/canvastekk-tracker#4309](https://github.com/betekk/canvastekk-tracker/issues/4309).

## Who owns what

| Part | Owner | Validated by |
|---|---|---|
| Layout: `result_file_version`, `workflow_run_id`, `generated_at`, key order, `summary` rules | Platform (this SDK) | SDK writer before saving; CWE at run end |
| `result_schema` / `result_schema_version` labels | The app | Shape only (`app.kind`, semver); CWE compares them with the workflow definition |
| `summary` keys and their meaning | The app | Shape only (flat, scalar, `snake_case`, ≤2 KB) |
| `body` | The app | Never validated by the platform |

## Layout 1.0.0

Header keys first, in this order, then `body`:

```json
{
  "result_file_version": "1.0.0",
  "result_schema": "model_check.check",
  "result_schema_version": "0.1.0",
  "workflow_run_id": "3f2a…",
  "generated_at": "2026-11-20T10:00:00.123Z",
  "summary": { "verdict": "FAIL", "fail_count": 14 },
  "body": { }
}
```

| Key | Rule |
|---|---|
| `result_file_version` | `"1.0.0"` (written by the SDK) |
| `result_schema` | `app.kind`, lowercase `snake_case` parts, at least one dot, ≤128 chars |
| `result_schema_version` | `X.Y.Z` (no pre-release), ≤64 chars |
| `workflow_run_id` | The workflow run id. The writer prefers `run_context.workflow_run_id` when the engine sent a run context (#281) and falls back to the node request's `run_id` — which is the same workflow run id once CWE#1440 is live (before that deploy, pre-existing runs may still carry the engine's legacy `run-<uuid>` form) |
| `generated_at` | UTC, ISO 8601, milliseconds, `Z` (written by the SDK) |
| `summary` | Optional. Flat object; keys `^[a-z][a-z0-9_]*$` (≤64 chars); values string, number, boolean or null; ≤2048 bytes as compact UTF-8 JSON |
| `body` | Any JSON value |

Schemas: [`schemas/result-file/1.0.0.json`](../schemas/result-file/1.0.0.json)
and the `__end__.result_file` value
[`schemas/result-file/end-value-1.0.0.json`](../schemas/result-file/end-value-1.0.0.json).
Files are plain JSON (`application/json`), not compressed.

## Layout 1.1.0 (#283)

Layout 1.1.0 is 1.0.0 plus three optional header keys, in this order:

```text
result_file_version, result_schema, result_schema_version, workflow_run_id,
workflow_definition, inputs, generated_at, verdict, summary, body
```

| Key | Rule |
|---|---|
| `workflow_definition` | `{ id, slug, version }` of the executing definition. The writer fills it from the run context (#281) when all three are known, otherwise leaves it out |
| `inputs` | The verdict inputs only (inputs marked `x-verdict`), as the node received them; ≤16384 bytes as compact UTF-8 JSON. Never every run input: those stay on the run |
| `verdict` | `PASS`, `WARNING`, `FAIL` or `NOT_EVALUABLE` |

The writer still defaults to 1.0.0, so existing nodes write the same bytes.
Pass `result_file_version="1.1.0"` / `resultFileVersion: "1.1.0"` to write
1.1.0; `CheckNodeBase` does so for every check node
([`CHECK-VERDICT.md`](CHECK-VERDICT.md)). The header reader accepts both
layouts and checks key order per layout. Schema:
[`schemas/result-file/1.1.0.json`](../schemas/result-file/1.1.0.json); golden:
`schemas/result-file/golden/input-1.1.0.json` → `expected-1.1.0.json`
(both runtimes reproduce it byte for byte).

## Writing a result file

Always use the writer. It validates the header and `summary` **before**
writing, writes to a temporary file and renames it into place, so an invalid
input never leaves a file behind (`ResultFileFormatError`, error code
`OUTPUT_VALIDATION_ERROR`).

### Example node (Python)

```python
from canvastekk_workflow_sdk import (
    NodeExecutionContext,
    WorkflowNodeBase,
    WorkflowNodeManifest,
    result_file_output_schema,
    write_result_file,
)


class DoorGapCheck(WorkflowNodeBase):
    manifest = WorkflowNodeManifest(
        slug="door-gap-check",
        version="1.0.0",
        name="Door gap check",
        description="Checks door gaps and writes the run's result file.",
        input_schema={"type": "object", "properties": {"model": {"type": "string", "format": "file"}}},
        output_schema={
            "type": "object",
            "properties": {
                "verdict": {"type": "string"},
                "result_file": result_file_output_schema("The check result (model_check.check 0.1.0)."),
            },
        },
    )

    def execute(self, inputs: dict, context: NodeExecutionContext) -> dict:
        result = run_check(inputs["model"])  # app logic
        outputs = {"verdict": result["verdict"]}
        outputs.update(
            write_result_file(
                context,
                result_schema="model_check.check",
                result_schema_version="0.1.0",
                summary={"verdict": result["verdict"], "fail_count": result["fail_count"]},
                body=result,
            )
        )
        return outputs
```

`write_result_file` returns `{"result_file": "<local path>"}`; the SDK
uploads it after `execute`, like any other file output.

### Example (TypeScript)

```ts
import { resultFileOutputSchema, writeResultFile } from "@betekk/canvastekk-workflow-sdk";

// output_schema.properties.result_file = resultFileOutputSchema("The check result.");
return {
  verdict: result.verdict,
  ...writeResultFile(context, {
    resultSchema: "model_check.check",
    resultSchemaVersion: "0.1.0",
    summary: { verdict: result.verdict, fail_count: result.failCount },
    body: result,
  }),
};
```

Both runtimes write byte-identical headers for the same input
(`schemas/result-file/golden/`). Keep that true in your own data by using
integers or strings in `summary` (`1.0` prints as `1.0` in Python and `1` in
JavaScript) and avoiding integer-like object keys in `body` (JavaScript
reorders them).

## Manifest convention

A node that produces a result file declares exactly one output named
`result_file` with `result_file_output_schema()` / `resultFileOutputSchema()`:

```json
{ "type": "string", "format": "file", "contentMediaType": "application/json", "x-result-file": true }
```

The manifest rejects any other shape for `result_file`, the `x-result-file`
marker on any other output, and the marker on inputs. CWE uses the marker to
confirm the producer when a workflow definition declares `result_file`.

## Wiring in a workflow definition

The producing node's `result_file` output is wired into the reserved
`__end__.result_file` key. The engine stamps the uploaded file as an `s3://`
pointer (`end-value-1.0.0.json`). The key is deliberately not named `*_path`,
so the engine never inlines the file into run responses.

## Reading the header

`read_result_file_header(stream)` (Python) reads the top-level object one
member at a time and stops at `body`, so a large file is checked without
reading its content (header limit 64 KiB). It rejects files that are not
JSON objects, have no `body`, repeat or misorder header keys, or fail
header validation. CWE uses it for the run-end check.

```python
with open(path, "rb") as handle:
    header = read_result_file_header(handle)
assert header["result_schema"] == "model_check.check"
```

## Reading a model-check body without loading it

`open_check_result(path)` (Python, optional extra `reader`:
`pip install canvastekk-workflow-sdk[reader]`, which installs `ijson`) reads a
staged `model_check.check` file with a streaming parser. Memory stays flat in
the file size: only the facts asked for are kept. Three calls, each with
bounded output:

| Call | Answers |
|---|---|
| `overview()` | header facts, run verdict, one entry per check (verdict, counts, limits used, failing count); for 0.x files also the clause text, coverage, not-evaluable summary and config |
| `failures(check, offset, limit)` | the failing readings of one check, a page at a time (max 100): element name, GlobalIds (capped at 8), file id, actual value, each failed limit with threshold and `margin = actual - threshold`, reason |
| `element(global_id)` | every row that concerns one element (max 50) |

It reads `model_check.check` and the older label `model_check.rule` at any
`0.x`, `model_check.check` at `1.x`, and every grouped `2.x` version whose
schema ships in the SDK (currently 2.0.0 through 2.3.0). An unsupported
label or version fails with a named `CheckResultReadError` (`code` is one of
`UNSUPPORTED_RESULT_SCHEMA`, `UNSUPPORTED_RESULT_SCHEMA_VERSION`,
`INVALID_RESULT_FILE`, `READER_UNAVAILABLE`). `0.x` and `1.x` answer with the
same item shape; for `0.x` a check is one entry of `result.requirements`.

```python
reader = open_check_result("/tmp/staged/result_file.json")
overview = reader.overview()
page = reader.failures("door_width", offset=0, limit=20)
```

### Optional drawings in `model_check.check` body 2.1.0

The [2.1.0 body schema](../schemas/result-body/model_check.check/2.1.0.json)
adds `report_visual_refs` to each measurement and `report_visuals` to the
body. Both are optional. A reference names a drawing within the same result
file; it is never a storage pointer. Plan bands record the crop, actual Z
bounds, and polygon layers in model-space millimetres. The measurement
overlay stays in the original `viewer_representation`.

Read original grouped facts with `iter_findings()` and look up only the
drawings a report needs with `report_visuals(ids)`. Missing or invalid drawings
are omitted from the lookup. Layout `1.1.0` and the result header stay the
same. See the [Basin Base Height example](../schemas/result-body/model_check.check/examples/nested-2.1.0.json).

### Layout plans and spatial observations in `model_check.check` body 2.2.0

The [2.2.0 body schema](../schemas/result-body/model_check.check/2.2.0.json)
is additive: every 2.1.0 body, including its plan bands, remains valid. The
[complete 2.2.0 example](../schemas/result-body/model_check.check/examples/nested-2.2.0.json)
contains both drawing kinds and both spatial objects.

- `report_visuals` entries may be a `plan_band` or a `layout_plan`, selected by
  `kind`. A layout plan carries `floor_elevation_mm`, `cut_z_mm`, `crop_xy_mm`
  and polygon `layers`; these geometry members are required when the drawing is
  present. Optional `fixtures`, `regions` and `portals` add sourced plan detail.
  `storey_ref` and `true_north_deg` are optional. Measurements continue to use
  `report_visual_refs`; there is no second reference key.
- Body `spatial_reference` is optional. Its `source` and `storeys` identify
  sourced storey observations. Each storey has a `ref`, `global_id`, `name`,
  `source_file_id`, placement-resolved `elevation_mm` in the finding primitive
  frame, and the unplaced IFC attribute `elevation_raw_mm`. A storey ref is a
  label/reference, never stored floor-level authority.
- Measurement `spatial_context` is optional and absent means not observed. It
  can carry `anchor_z_mm` (the lowest primitive Z), `storey_below` and
  `storey_above` refs with offsets, a sourced `floor_surface`, and a sourced
  `region`. These are observations, not confirmed derived keys: the contract
  does not add `level_id`, `level_source` or `primitive_level_ids`.
- The additive body and measurement members are optional. Inside a present
  drawing or sourced observation, the identity, geometry and source fields
  marked required by the schema remain mandatory so malformed optional data
  can be rejected rather than mistaken for a valid empty observation.

`CheckResultReader.report_visuals(ids)` validates each requested drawing by its
kind and omits malformed or unknown drawings. `spatial_reference()` returns a
valid body reference or `{}` when it is absent or malformed. A malformed
measurement `spatial_context` is dropped while the required finding is yielded.
A later 2.x tag whose schema is not shipped still fails; it is never read using
the 2.2.0 schema.

#### Render-time floor grouping

Grouping is derived at render time for report/viewer presentation. It does not
change measurement semantics or persist a floor-level key. The rule is:

1. With usable, non-degenerate storeys, the floor group is
   `spatial_context.storey_below.ref`. Without that observation, a usable
   `anchor_z_mm` or the lowest viewer-representation Z selects the highest
   storey elevation at or below the anchor.
2. The displayed floor level is `floor_surface.elevation_mm` when present,
   otherwise the selected storey elevation.
3. When storeys are missing or degenerate (fewer than two distinct
   elevations), cluster `floor_surface.elevation_mm` in ascending order. Start
   a new `floor:<elevation>` group only when the gap from the previous surface
   **exceeds 1,500 mm**; exactly 1,500 mm stays in the same group. Items without
   a floor-surface observation are unplaced in this mode.
4. With no spatial context and no usable Z, the item is **unplaced**. List it;
   never guess a floor.
5. Clip a cross-floor path at storey elevations. Its home floor is the floor of
   `anchor_z_mm`; other floor clips carry a `Continues from <home storey>`
   label.

The [shared JSON vectors](../schemas/result-body/model_check.check/vectors/floor-groups.json)
pin mixed-height single-floor items, two floors failing one check, the
degenerate-storey fallback and 1,500 mm boundary, an unplaced row plus Z
fallback, and a clipped cross-floor path. Python and TypeScript SDK tests run
reference implementations against every case. Python consumers can read the
same resource with `importlib.resources`; TypeScript consumers can import
`MODEL_CHECK_FLOOR_GROUP_TEST_VECTORS` from the package root.

### Multi-element findings in `model_check.check` body 2.3.0

The [2.3.0 body schema](../schemas/result-body/model_check.check/2.3.0.json)
is additive: every 2.2.0 body remains valid. A finding about several IFC
elements (a pair of basins, a run of fixtures, a zone sequence) names them
with `elements` instead of the single `element_id`. The
[complete 2.3.0 example](../schemas/result-body/model_check.check/examples/nested-2.3.0.json)
shows one single-element row beside two multi-element rows.

- A measurement carries `element_id` or `elements`, never both. A body that
  carries both is refused.
- `elements` holds at least two entries. Each entry has `element_id` (an IFC
  GlobalId) and `element_id_type` (`ifc_guid`); `element_id_source_file` and a
  free-text `role` (up to 64 characters) are optional. An entry names no other
  member. The same element may appear more than once, because a zone sequence
  can pass through it twice.
- `element_id_source_file` means what it means on the single-element form:
  the stored file ID the producer verified, an integer or a non-empty string,
  never inferred. Each entry carries its own, so one finding can point into
  several source files.
- A check that validates file scope must cover every entry's
  `element_id_source_file`, not only the measurement-level field.

`CheckResultReader` yields `elements` unchanged from `iter_findings()` and
never strips it: a malformed list is refused, not dropped. `element(global_id)`
returns a multi-element row for each of its members. The compact `failures()`
and `element()` items list each distinct member in `global_ids`, in file order
(capped at 8), and report `file_id` as `None` for a multi-element row; read
per-entry files from the lossless `elements` list.

The [shared JSON vectors](../schemas/result-body/model_check.check/vectors/elements.json)
pin every accept and refuse rule above. Python and TypeScript SDK tests run
each case through the shipped schema.

## `point_cloud_check.check` body 2.0.0 (#353)

One result file per Point Cloud Checker run, written by the check's
publisher. The SDK publishes the body
([2.0.0 schema](../schemas/result-body/point_cloud_check.check/2.0.0.json)),
the header `summary` definition and the shared histogram edges so the
publisher, the frontend reader and the backend nodes share one contract.
Epic [betekk/canvastekk-tracker#4404](https://github.com/betekk/canvastekk-tracker/issues/4404).

**Never per-point data.** Every point lives in the one `result-layer` LAS
the body's `files[]` describes (a full copy of the scan with the added
columns). The body holds one `measurements[]` row per element, surface,
skipped element or dropped duplicate. Every object closes
`additionalProperties`, and each row's `extra` is a closed shape chosen by
the row's `check`, so a per-point array has no key it can hide under.

### Two shapes, keyed on `check.kind`

| | `deviation-report` | `deviation-scalar` |
|---|---|---|
| Used by | Scan-to-IFC v4; Absolute Deviation on user surfaces | Absolute Deviation's old-input path, until it is phased out |
| `verdict`, `overall_pass` | omitted (optional in the schema) | required |
| `parameters.scan_file_ids` | required, a list even for one scan | optional |
| `parameters.ifc_file_ids`, `max_search_distance_mm` | recorded | not used |
| `parameters` tolerance keys | refused: a report takes no tolerance | the 1.0.0 inputs are kept (`absolute_tolerance_mm`, `target_z_m`, `assessment_mode`, `zone_boundary`, ...) |
| `histogram_bins_mm` | required: the shared edges, equal to the schema constant | optional |
| `check.sign` / `check.reference` | `outward-positive` / `ifc-face` for IFC; `normal-positive` / `user-surface` for user surfaces | the 1.0.0 text (`+ above reference, - below`, `design level`) |

`check` also carries `id`, `label`, `short_label`, `scalar_field`
(`deviation_mm`), `unit` (`mm`) and the optional 1.0.0 `color`. The
old-input path may also carry `scan_identity` and `vlrs` as in 1.0.0.

### Rows (`measurements[]`, model-check vocabulary)

Every row has `check`, `subject_id` and `kind` (`observation`,
`not_evaluable` or `value`); `element_id`, `element_id_type`
(`ifc_guid`), `element_id_source_file`, `element_name`, `reason{code, message}`
and `verdict` follow the model-check definitions.

| `check` | Row | `kind` | `extra` |
|---|---|---|---|
| `element_deviation` | one IFC element; `subject_id` is `element_index` as text; `element_id` + `element_id_type` required | `observation`, or `not_evaluable` with `reason` (for example `GEOMETRY_UNREADABLE`) | deviation statistics plus `ifc_type`, `source_file_name`, `geometry` (`closed` / `open`) and `surfaces[]` |
| `surface_deviation` | one user surface; `subject_id` is its name or index; no element identity | `observation` | deviation statistics plus `vertices` (the points as given) and `triangles` (index triples, equal to the SDK split of `vertices`) |
| `duplicate_dropped` | one exact duplicate dropped from the IFC set (`duplicate_policy: drop_identical`) | `observation` | `kept{...}`, `dropped{...}` (each an `element_id` and its source file), `max_difference_mm` |
| `absolute_deviation`, `floor_level` | the old-input path's 1.0.0 rows | `value`, `observation` | `{points_checked, points_failed, pass_rate}`; `{source}` |

Deviation statistics: `points`, `face_points`, `edge_points`,
`vertex_points` (the three add up to `points`), `mean_mm`, `std_mm`,
`rms_mm`, `p50_mm`, `p95_abs_mm`, `max_abs_mm` (null without points) and
`histogram`. `actual` on the row is the P95 absolute deviation. A
`surfaces[]` entry has `surface_index`, `area_m2`, `points`, `mean_mm`,
`p95_abs_mm`, `histogram` and, for a planar surface only, its unit `normal`,
so opposite faces of a shifted wall read +10 and -10 instead of cancelling to
0 on the element.

### Histograms

`histogram_bins_mm` is the SDK's fixed list of 501 signed edges: 0.5 mm wide
bins from -10 to +10, 1 mm wide to +-50, 5 mm wide to +-1000. Bin `i`
covers `[edges[i], edges[i+1])` for `i` in 0..499; index `500` holds values
below -1000 and `501` values at or above +1000. Every histogram in a body
counts into these bins as sparse `[bin_index, count]` pairs, one pair per
bin, in rising bin order, whatever the node's search-distance default. A
reader can therefore compute "% within" any symmetric or asymmetric
tolerance from the counts without the LAS.

```python
from canvastekk_workflow_sdk.point_cloud_check import (
    DEVIATION_HISTOGRAM_BINS_MM, deviation_histogram_bin_index,
    validate_point_cloud_check_body, validate_point_cloud_check_summary,
)

validate_point_cloud_check_body(body)
validate_point_cloud_check_summary(summary)   # the header summary
index = deviation_histogram_bin_index(deviation_mm)   # None when not measured
```

```ts
import { DEVIATION_HISTOGRAM_BINS_MM, deviationHistogramBinIndex,
         validatePointCloudCheckBody, validatePointCloudCheckSummary } from "@betekk/canvastekk-workflow-sdk";
```

The validators state the schema plus the rules a schema cannot: a report
takes no tolerance parameter; histogram pairs rise by bin; element and
duplicate rows name their element; a user-surface row records the SDK's
triangles; the point counts add up. The first problem is named by path
(`PointCloudCheckError.path`).

### Summary

The header `summary` (flat scalars, read without a download) follows the
schema's `summary` definition. Always present: `check_id`, `scalar_field`,
`label`, `short_label`. A deviation-report adds `points_total`,
`points_measured`, `coverage_share`, `p95_abs_deviation_mm`,
`max_abs_deviation_mm`, `surfaces_measured`, `elements_measured`,
`elements_without_points`, `elements_skipped`, `duplicates_dropped`. The
old-input path instead carries `verdict`, `points_checked`, `points_failed`,
`pass_rate`, `max_deviation_mm` (and the 1.0.0 `floor_level_m`,
`floor_level_source`).

### Files

`files[]` holds exactly one entry: the `result-layer` (`deviation.las`) with
`las_version`, `point_format`, `point_count` and `columns[]`. A column is
`{name, source: scan | check}` plus `unit`, `nan_meaning` (what NaN reads
as, for example `not measured`; `no_data` in 1.0.0) and `replaced_source`
(true when the scan already had a column of that name). `file_id` is filled
in by the publisher.

### Body 2.1.0: LAZ and COPC result layers

[Body 2.1.0](../schemas/result-body/point_cloud_check.check/2.1.0.json) is
additive: every 2.0.0 body remains valid. The result layer's `files[0].format`
accepts `las`, `laz` and `copc`. `copc` means LAZ 1.4 with a COPC index. The
rest of the body and the header summary follow the 2.0.0 contract.

Producers opt in by setting `result_schema_version` to `"2.1.0"` in the
result file header. Pass that version to the body and summary validators.
Both SDKs still default to 2.0.0, which accepts only `las`.

### Body 3.0.0: the minimal structure, with no statistics (#419)

[Body 3.0.0](../schemas/result-body/point_cloud_check.check/3.0.0.json) is a
new major and the shape every new check should publish: the minimal
structure any point-cloud check can use. It is **not additive** with 2.x. A
2.x body does not validate at 3.0.0 (its rows keep the statistics under
`extra` and have no row-level `points`), and a 3.0.0 body does not validate
at 2.0.0 or 2.1.0. The released 2.0.0 and 2.1.0 files are untouched, so
stored results stay valid.

**Required core. Nothing else is required.**

| Where | Required |
|---|---|
| Body | `check`, `files` |
| `check` | `id`, `label`, `short_label`, `scalar_field`, `unit` |
| `files[]` (one `result-layer` entry) | `role`, `check_id`, `file_name`, `format` (`las`, `laz` or `copc`) |
| `measurements[]` row, when the check has rows | `check`, `subject_id`, `kind`, `points`, `max_abs_mm` |
| Header `summary` | `check_id`, `label`, `short_label`, `scalar_field` |

**Extra keys are allowed at every level.** Every object in 3.0.0 is open, so
a check adds its own keys on the body, `check`, a row, a file or the
summary. A key the schema does not define is accepted and not checked.

**A defined field keeps its type and enum when present.** `format` is `las`,
`laz` or `copc`; `verdict` is `PASS`, `FAIL` or `NOT_EVALUABLE`; a row's
`kind` is `observation`, `not_evaluable` or `value`; `role` is
`result-layer`; a column has a `name` and a `source`. The optional fields
2.x already had stay typed: `actual`, `unit`, `verdict`, `reason`, the
element name and ids, `area_m2` and `surface_index` on a row; `file_id`
(once the layer is stored), `las_version`, `point_format`, `point_count`,
`columns` and `vlrs` on a file; `kind`, `sign`, `reference` and `color` on
`check` (`kind` is optional in 3.0.0); `verdict` and `overall_pass` on the
body; `parameters` as an open object whose 2.x keys keep their types.

**No statistic is defined.** No mean, std, rms, p50, p95 or histogram
anywhere, and no file-level max, max_abs, p95, `points_*`, pass rate,
coverage or element and surface count. A producer that still writes one is
not refused: the key is an extra key, and nothing checks it.

**`points` and `max_abs_mm` sit on the row.** A row that could not be
measured (`kind` `not_evaluable`) carries `points` `0` and `max_abs_mm`
`null`. `actual` equals `max_abs_mm` when present: a schema cannot compare
two values, so the validator refuses a differing `actual` at
`measurements/<i>/actual`. 2.x used the P95 of the absolute deviation there.

Two more things 3.0.0 keeps from 2.x: the result layer is exactly one
`result-layer` file, and never per-point data stays the convention. 3.0.0
can no longer enforce the second, because an extra key may carry anything.
Two things it drops: `scalar_field` and `unit` are the check's own
(`deviation_mm` and `mm` for today's checks; 2.x fixed them), and no 2.x
cross-field rule is carried over, so a report may state a tolerance and no
row rule ties `element_id` to a row kind.

Producers opt in by setting `result_schema_version` to `"3.0.0"` in the
result file header. Pass that version to the body and summary validators.
Both SDKs still default to 2.0.0.

```python
from canvastekk_workflow_sdk.point_cloud_check import (
    POINT_CLOUD_CHECK_SCHEMA_VERSION_3_0_0,
    validate_point_cloud_check_body,
    validate_point_cloud_check_summary,
)

validate_point_cloud_check_body(body, POINT_CLOUD_CHECK_SCHEMA_VERSION_3_0_0)
validate_point_cloud_check_summary(summary, "3.0.0")   # the header summary
```

```ts
import { POINT_CLOUD_CHECK_SCHEMA_VERSION_3_0_0, validatePointCloudCheckBody,
         validatePointCloudCheckSummary } from "@betekk/canvastekk-workflow-sdk";

validatePointCloudCheckBody(body, POINT_CLOUD_CHECK_SCHEMA_VERSION_3_0_0);
validatePointCloudCheckSummary(summary, "3.0.0");
```

### Examples and vectors

The synthetic bodies under
[`schemas/result-body/point_cloud_check.check/examples/`](../schemas/result-body/point_cloud_check.check/examples/)
include, at 2.x, a Scan-to-IFC report, an Absolute Deviation report on user
surfaces, the old-input path, and a [2.1.0 Ruler Gap report with a LAZ result layer](../schemas/result-body/point_cloud_check.check/examples/ruler-gap-2.1.0.json).
At 3.0.0 they are a [Scan-to-IFC report](../schemas/result-body/point_cloud_check.check/examples/scan-to-ifc-3.0.0.json),
an [Absolute Deviation report on surfaces](../schemas/result-body/point_cloud_check.check/examples/absolute-deviation-surfaces-3.0.0.json)
and a [Ruler Gap report](../schemas/result-body/point_cloud_check.check/examples/ruler-gap-3.0.0.json)
that is the required core plus `file_id`.
Both SDKs run the shared accept and refuse cases:

- [2.0.0 vectors](../schemas/result-body/point_cloud_check.check/vectors/bodies.json):
  body and summary rules, including per-point arrays, histogram order,
  report tolerance, and the old path without a verdict.
- [2.1.0 vectors](../schemas/result-body/point_cloud_check.check/vectors/bodies-2.1.0.json):
  legacy LAS examples, Ruler Gap with LAZ or COPC, and an unknown format
  refused at `files/0/format`.
- [3.0.0 vectors](../schemas/result-body/point_cloud_check.check/vectors/bodies-3.0.0.json):
  the required core alone, extra keys at every level, and the refusals at a
  named path: a body without `files`, a row without `points` or
  `max_abs_mm`, `format: "ply"`, an `actual` that differs from `max_abs_mm`,
  and a second file. No case has a statistics field as its subject, because
  3.0.0 defines none.

A deviation run passes two other published files between its nodes: the
[surface bundle metadata](#surface-bundle-metadata-100-353) (the triangles a
node measures against) and the user-surface outline split by
[split into triangles](#split-into-triangles-353).

## `point_cloud.contours` body 1.0.0 (#400)

One result file per contour run, written by the publisher after the lines are
stored. The SDK publishes the body
([1.0.0 schema](../schemas/result-body/point_cloud.contours/1.0.0.json)) and
the header `summary` definition so the node, the frontend reader and the
engine share one contract. Epic
[betekk/canvastekk-tracker#4450](https://github.com/betekk/canvastekk-tracker/issues/4450).

**Never geometry in the body.** The contour lines live in one GeoJSON file
the run stores in CDS first; the body's `files[]` names it by `file_id`
(exactly one `contours` entry). The body holds the scan (`source`), the
settings (`parameters`), the coordinate frames and the placement (`spatial`),
the grid (`dem`), the line counts (`counts`) and the algorithm version. A
contour run does not pass or fail, so the file carries no `verdict` and no
verdict `inputs`. Layout `1.1.0` carries the definition and inputs in the
header.

### Placement

`spatial.placement` says where the stored lines can be drawn:

| `placement` | When | Stored file |
|---|---|---|
| `wgs84` | The scan declares a projected CRS (`georef_source: embedded`, `epsg_src`) and its geographic placement verified | `crs_space: wgs84`, [lng, lat] in degrees; `bbox_wgs84` and `centroid_wgs84` present |
| `local` | The scan declares no usable CRS (`georef_source: none`) | `crs_space: local`, [x, y] in metres in the scan's own frame |
| `needs_review` | A CRS is declared but the placement could not be verified | the local file, still displayable |

The stored file is WGS84 exactly when the placement is verified; any other
placement keeps local metres, so a scan whose placement needs review stays
drawable. There is no Singapore-only guard on this path.

### Parameters and provenance

`parameters` records one interval per run: `interval_m`, `cell_size_m`,
`index_every` (the index interval is `interval_m` times `index_every`), the
`dem_method` name and `noise_removal`. Noise removal is off by default
(`method: none`, no settings, equal point counts when the counts are
present); a method that ran records its numeric settings and
`points_before` / `points_after`. `source` names the user's stored scan by
`file_id`, its `format` (`las`, `laz`, `copc`, `ply` or `e57`) and its
`point_count`; an E57 scan goes through the COPC converter first and is still
recorded as the E57 file. Every length is metres (`spatial.length_unit`).

### Summary

The header `summary` (flat scalars, read without a download) follows the
schema's `summary` definition: `interval_m`, `index_interval_m`,
`feature_count`, `z_min_m`, `z_max_m`, `placement` and `noise_removed`.

```python
from canvastekk_workflow_sdk.point_cloud_contours import (
    validate_point_cloud_contours_body, validate_point_cloud_contours_summary,
)

validate_point_cloud_contours_body(body)
validate_point_cloud_contours_summary(summary)   # the header summary
```

```ts
import { validatePointCloudContoursBody, validatePointCloudContoursSummary } from "@betekk/canvastekk-workflow-sdk";
```

The validators state the schema plus the rules a schema cannot: index lines
are a subset of the lines, filled cells and the elevation range sit inside
the grid, the stored file's frame follows the placement, noise-removal
counts and settings match its method, and local bounds are ordered
`[xmin, ymin, xmax, ymax]`. The first problem is named by path
(`PointCloudContoursError.path`).

### Examples and vectors

Two synthetic result files under
[`schemas/result-body/point_cloud.contours/examples/`](../schemas/result-body/point_cloud.contours/examples/):
a verified WGS84 placement and a local scan without a CRS (an E57 source).
[`vectors/results.json`](../schemas/result-body/point_cloud.contours/vectors/results.json)
holds the accept and refuse cases (geometry or a verdict in the body, a
second file, a file frame that disagrees with the placement, WGS84 bounds on
a local placement, noise-removal mismatches, reversed ranges) that the
Python and TypeScript validators both run.

## Versioning

- `result_file_version` changes only with this layout. Released schema files
  are never edited; a new version adds a new file.
- `result_schema_version` is the app's own version. While it is `0.x` there
  is no compatibility promise. From `1.0.0`: adding a field is a minor
  version, renaming or removing one is a major version.
- A major is not additive, and a reader takes the schema the file's
  `result_schema_version` names. `point_cloud_check.check` 3.0.0 is the first
  published major of a body: it moves fields onto the row and defines none of
  the 2.x statistics, so a 2.x body does not validate there and a 3.0.0 body
  does not validate at 2.x.

## `ifc.consolidation` body 1.0.0 (#300)

The IFC consolidate node publishes which member file each element came from
as a result file with `result_schema` `ifc.consolidation`. It is an
**intermediate node artifact**: never the run's result, never the reserved
`result_file` output, never the `__end__` key. Publish it under its own
output name (for example `element_sources_file`). The body schema is
[`schemas/result-body/ifc.consolidation/1.0.0.json`](../schemas/result-body/ifc.consolidation/1.0.0.json);
load and validate it with `canvastekk_workflow_sdk.ifc_consolidation`
(`load_ifc_consolidation_schema`, `validate_ifc_consolidation_body`).

## Surface bundle metadata 1.0.0 (#353)

The triangles a deviation run measures against travel between nodes as a
**surface bundle**: one metadata document (published here:
[`schemas/surface-bundle/1.0.0.json`](../schemas/surface-bundle/1.0.0.json))
plus the node-owned array files it describes. The producer is the IFC
surfaces node (IFC geometry grouped into surfaces) or the node that splits
user surfaces with `split_into_triangles`; the reader is the shared
measurement node. The SDK validates the metadata and never touches the
arrays, so it needs no numpy.

A bundle has one `source`:

| | `ifc` | `user` |
|---|---|---|
| Triangles | IFC element faces, grouped into the element's real surfaces | the SDK split of each drawn outline |
| Beyond the edges | measured to the nearest edge or corner | not measured |
| `elements[]` | the `element_index` table: `element_id` (GlobalId), `element_name`, `ifc_type`, `element_id_source_file`, `source_file_name`, `geometry` (`closed` / `open`) | absent |
| `surfaces[]` | `surface_index`, `element_index`, `triangle_count`, `area_m2`, unit `normal` (planar only) | `surface_index`, `name`, `triangle_count`, `area_m2`, `normal` |
| `skipped[]`, `duplicates_dropped[]` | elements without triangles and why; exact duplicates dropped | absent |
| `ifc` | `sha256` of the consolidated IFC and its `member_files` | absent |

`arrays` names the three files that hold the geometry, each with its `file`
(name inside the bundle), `dtype` and `shape`: `vertices` (`[n, 3]`, float),
`triangles` (three vertex indices per triangle, anticlockwise seen from the
positive side) and `triangle_surface_index` (the owning `surface_index` of
each triangle). The surface `triangle_count` values add up to the triangle
array's length. `coordinate_unit` is the unit of the vertex coordinates;
`area_m2` is square metres.

```python
from canvastekk_workflow_sdk.surface_bundle import validate_surface_bundle_metadata

validate_surface_bundle_metadata(metadata)   # SurfaceBundleError names the path
```

```ts
import { validateSurfaceBundleMetadata } from "@betekk/canvastekk-workflow-sdk";
```

The validator states the schema plus the rules a schema cannot: indices rise
from row to row with no repeated element, the arrays describe the same
triangle count, an IFC surface names a known element and every element has a
surface, every integer source file is a member file, a dropped copy has the
kept copy's GlobalId, and a user bundle carries nothing of the IFC side. Two
synthetic examples and the shared accept/refuse vectors live beside the
schema ([`schemas/surface-bundle/`](../schemas/surface-bundle/README.md)).

## Split into triangles (#353)

A user surface is an ordered outline of points, anticlockwise seen from the
side that reads positive. `split_into_triangles` (Python) and
`splitIntoTriangles` (TypeScript) cut it into triangles using only its own
points, in the given order, so the frontend preview and the backend
calculation give the same triangles. Ear clipping starts at the first point:
a convex outline is the fan from it (A, B, C, D gives (A, B, C) and (A, C, D),
folded along A-C; B, C, D, A folds along B-D), and an outline of n points
gives n - 2 triangles, each in the outline's order so every normal points to
its positive side. The result body records them as the `vertices` and
`triangles` of a `surface_deviation` row, and the validator checks that the
triangles are the SDK's split.

```python
from canvastekk_workflow_sdk.surface_triangles import split_into_triangles

triangles = split_into_triangles([{"x": 0, "y": 0, "z": 0}, {"x": 4, "y": 0, "z": 0}, ...])
# [(0, 1, 2), (0, 2, 3)]  — index triples into the points
```

```ts
import { splitIntoTriangles } from "@betekk/canvastekk-workflow-sdk";
```

Rejected with a `SurfaceSplitError` whose `code` names the rule: too few or
too many points (1000 at most), a point without three finite numbers, a
repeated point (including a closed ring), points on one line, a crossing
outline. The rule, the error codes and the shared vectors are documented in
[`schemas/surface-triangles/README.md`](../schemas/surface-triangles/README.md).
Array read/write stays in the nodes.
