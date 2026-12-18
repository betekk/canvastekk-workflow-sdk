/**
 * `point_cloud_check.check` result body schemas 2.0.0, 2.1.0 and 3.0.0.
 *
 * TypeScript mirror of the Python `point_cloud_check` module: the label, its
 * published body versions, the schemas, the shared histogram edges and the
 * validators. The schema constants equal the canonical files under
 * `schemas/result-body/point_cloud_check.check/` (a test pins that), the way
 * `model-check-suggestion.ts` embeds its body schemas.
 *
 * A Point Cloud Checker result file carries one body of this kind. At 2.0.0
 * and 2.1.0 a deviation-report (`check.kind` `deviation-report`) holds one
 * `measurements[]` row per IFC element or user surface with signed deviation
 * statistics on the shared histogram bins, and takes no verdict and no
 * tolerance. The Absolute Deviation old-input path is written in the same
 * shape with `check.kind` `deviation-scalar`, keeping its verdict and its
 * 1.0.0 counts until that path is phased out. Never per-point data: every
 * point lives in the one result layer the body's `files[]` describes (LAS, or
 * LAZ/COPC in 2.1.0).
 *
 * 3.0.0 is a new major: the minimal structure any point-cloud check can use.
 * `check` and one `files[]` entry are required; a `measurements[]` row carries
 * `points` and `max_abs_mm` on the row; every object accepts extra keys; no
 * statistic is defined. `actual` equals `max_abs_mm` when present, and the
 * validator checks that. 3.0.0 is not additive with 2.x: a producer opts in
 * per call with `"3.0.0"` and the default stays 2.0.0.
 */

import AjvModule from "ajv";
import type { ErrorObject, ValidateFunction } from "ajv";
import { splitIntoTriangles, SurfaceSplitError, type SurfacePoint } from "./surface-triangles.js";

const Ajv = AjvModule.default ?? AjvModule;

/** Result-file label of the Point Cloud Checker body. */
export const POINT_CLOUD_CHECK_SCHEMA = "point_cloud_check.check";

/** First published body version: deviation-report and the old-input path in one shape. */
export const POINT_CLOUD_CHECK_SCHEMA_VERSION_2_0_0 = "2.0.0";

/** Body version that also accepts LAZ and COPC result layers. */
export const POINT_CLOUD_CHECK_SCHEMA_VERSION_2_1_0 = "2.1.0";

/** Body version 3.0.0: the minimal structure any point-cloud check can use, with no statistic defined. */
export const POINT_CLOUD_CHECK_SCHEMA_VERSION_3_0_0 = "3.0.0";

/** Every body version this SDK ships. */
export const POINT_CLOUD_CHECK_SCHEMA_VERSIONS: readonly string[] = [
  POINT_CLOUD_CHECK_SCHEMA_VERSION_2_0_0,
  POINT_CLOUD_CHECK_SCHEMA_VERSION_2_1_0,
  POINT_CLOUD_CHECK_SCHEMA_VERSION_3_0_0,
];

/** The version a validator runs when none is named. New versions are opt-in. */
export const POINT_CLOUD_CHECK_SCHEMA_VERSION = POINT_CLOUD_CHECK_SCHEMA_VERSION_2_0_0;

/** `check.kind` of a deviation report: statistics only. */
export const DEVIATION_REPORT_KIND = "deviation-report";

/** `check.kind` of the Absolute Deviation old-input path: judged against its tolerance. */
export const DEVIATION_SCALAR_KIND = "deviation-scalar";

/** Regular bins between the 501 shared edges. */
export const DEVIATION_HISTOGRAM_BIN_COUNT = 500;

/** Bin that holds values below the lowest shared edge. */
export const DEVIATION_HISTOGRAM_OVERFLOW_BELOW_INDEX = 500;

/** Bin that holds values at or above the highest shared edge. */
export const DEVIATION_HISTOGRAM_OVERFLOW_ABOVE_INDEX = 501;

function histogramBins(): number[] {
  // 0.5 mm wide bins from -10 to +10, 1 mm wide to +-50, 5 mm wide to +-1000: 501 edges.
  const edges: number[] = [];
  for (const [start, stop, step] of [
    [-1000, -50, 5],
    [-49, -10, 1],
    [-9.5, 10, 0.5],
    [11, 50, 1],
    [55, 1000, 5],
  ] as const) {
    for (let value = start; value <= stop; value += step) edges.push(value);
  }
  return edges;
}

/** The shared signed bin edges (millimetres) every 2.0.0 histogram counts into. */
export const DEVIATION_HISTOGRAM_BINS_MM: readonly number[] = histogramBins();

/** The body, the summary or the version is not valid; `path` names the first problem ("" is the root). */
export class PointCloudCheckError extends Error {
  readonly path: string | null;

  constructor(message: string, path: string | null = null) {
    super(message);
    this.name = "PointCloudCheckError";
    this.path = path;
  }
}

const COUNT = { type: "integer", minimum: 0 };
const NULLABLE_NUMBER = { oneOf: [{ type: "number" }, { type: "null" }] };
const NON_NEGATIVE = { oneOf: [{ type: "number", minimum: 0 }, { type: "null" }] };
const SHARE = { oneOf: [{ type: "number", minimum: 0, maximum: 1 }, { type: "null" }] };
const IFC_GUID = { type: "string", pattern: "^[0-3][0-9A-Za-z_$]{21}$" };
const SOURCE_FILE_ID = {
  description: "Stored file ID the producer verified: a positive integer or a non-empty string.",
  oneOf: [{ type: "integer", minimum: 1 }, { type: "string", minLength: 1 }],
};
const FILE_IDS = { type: "array", minItems: 1, uniqueItems: true, items: { type: "integer", minimum: 1 } };
const HISTOGRAM = {
  description:
    "Sparse counts as [bin_index, count] pairs into histogram_bins_mm, at most one pair per bin, in rising bin_index order.",
  type: "array",
  maxItems: 502,
  items: {
    type: "array",
    minItems: 2,
    maxItems: 2,
    additionalItems: false,
    items: [
      { type: "integer", minimum: 0, maximum: 501 },
      { type: "integer", minimum: 0 },
    ],
  },
};
const VERDICT = { description: "The Point Cloud Checker verdict set (1.0.0). A deviation-report omits it.", enum: ["PASS", "FAIL", "NOT_EVALUABLE"] };

const kindIs = (kind: string) => ({
  type: "object",
  required: ["check"],
  properties: { check: { type: "object", required: ["kind"], properties: { kind: { const: kind } } } },
});

const bodySchema = {
  $schema: "http://json-schema.org/draft-07/schema#",
  $id: "urn:canvastekk:result-body:point_cloud_check.check:2.0.0",
  title: "point_cloud_check.check body 2.0.0",
  description:
    "Body of a Point Cloud Checker result file. A deviation-report (check.kind deviation-report) holds one measurements[] row per IFC element or user surface with signed deviation statistics on the shared histogram_bins_mm edges; it carries no verdict and no tolerance, and records parameters.scan_file_ids as a list. The Absolute Deviation old-input path is written in the same shape with check.kind deviation-scalar, keeping its verdict, overall_pass, 1.0.0 counts and tolerance parameter until that path is phased out. Never per-point data: every point lives in the one result-layer LAS described by files[]. The header summary carries the flat counts (definitions.summary).",
  type: "object",
  required: ["check", "measurements", "files"],
  additionalProperties: false,
  properties: {
    check: { $ref: "#/definitions/check" },
    verdict: { $ref: "#/definitions/verdict" },
    overall_pass: { description: "True only for verdict PASS. Absent on a deviation-report.", type: "boolean" },
    parameters: { $ref: "#/definitions/parameters" },
    histogram_bins_mm: { $ref: "#/definitions/histogram_bins_mm" },
    measurements: {
      description: "One row per element, user surface, skipped element or dropped duplicate; never per point.",
      type: "array",
      items: { $ref: "#/definitions/measurement" },
    },
    scan_identity: { $ref: "#/definitions/scan_identity" },
    files: {
      description: "Exactly one entry: the result layer (deviation.las), a full copy of the scan with the added columns.",
      type: "array",
      minItems: 1,
      maxItems: 1,
      items: { $ref: "#/definitions/file" },
    },
  },
  allOf: [
    {
      description:
        "A deviation-report says what it measured: the shared bin edges and its scans as a list. A report takes no tolerance parameter; the validator checks that.",
      if: kindIs(DEVIATION_REPORT_KIND),
      then: { type: "object", required: ["histogram_bins_mm", "parameters"], properties: { parameters: { type: "object", required: ["scan_file_ids"] } } },
    },
    {
      description: "The old-input path is a judged check: it states its verdict.",
      if: kindIs(DEVIATION_SCALAR_KIND),
      then: { type: "object", required: ["verdict", "overall_pass"] },
    },
  ],
  definitions: {
    verdict: VERDICT,
    reason: {
      type: "object",
      required: ["code"],
      additionalProperties: false,
      properties: { code: { type: "string", pattern: "^[A-Z][A-Z0-9_]*$" }, message: { type: "string" } },
    },
    ifc_guid: IFC_GUID,
    source_file_id: SOURCE_FILE_ID,
    check: {
      type: "object",
      required: ["id", "label", "short_label", "kind", "scalar_field", "unit"],
      additionalProperties: false,
      properties: {
        id: { type: "string", minLength: 1, maxLength: 64 },
        label: { type: "string", minLength: 1 },
        short_label: { type: "string", minLength: 1 },
        kind: {
          description:
            "deviation-report: statistics only, no verdict. deviation-scalar: the Absolute Deviation old-input path, judged against its tolerance.",
          enum: ["deviation-report", "deviation-scalar"],
        },
        scalar_field: { const: "deviation_mm" },
        unit: { const: "mm" },
        sign: {
          description:
            "Which side of the reference reads positive. outward-positive: away from the IFC element. normal-positive: the side the anticlockwise user surface normal points to. The old-input path keeps its 1.0.0 text.",
          enum: ["outward-positive", "normal-positive", "+ above reference, - below"],
        },
        reference: { enum: ["ifc-face", "user-surface", "design level"] },
        color: {
          description: "Display colour as RGB in 0..1 (1.0.0).",
          type: "array",
          minItems: 3,
          maxItems: 3,
          items: { type: "number", minimum: 0, maximum: 1 },
        },
      },
    },
    parameters: {
      description:
        "The inputs the result was produced with. scan_file_ids, ifc_file_ids and max_search_distance_mm belong to a deviation-report; the remaining keys are the old-input path's inputs (its tolerance is deprecated there and ignored on the surface path).",
      type: "object",
      additionalProperties: false,
      properties: {
        scan_file_ids: { description: "Stored file IDs of the scans measured, a list even for one scan.", ...FILE_IDS },
        ifc_file_ids: { description: "Stored file IDs of the IFC files (IFC reference only).", ...FILE_IDS },
        max_search_distance_mm: {
          description: "The search distance the node used, recorded for traceability.",
          type: "number",
          exclusiveMinimum: 0,
        },
        ruler_length_m: { type: "number", exclusiveMinimum: 0 },
        local_tolerance_mm: { type: "number", exclusiveMinimum: 0 },
        absolute_tolerance_mm: { type: "number", exclusiveMinimum: 0 },
        target_z_m: { type: "number" },
        assessment_mode: { enum: ["planar", "surface"] },
        zone_boundary: {
          description: "Plan corners {x, y} in metres, as drawn (old-input path).",
          type: "array",
          minItems: 3,
          maxItems: 1000,
          items: {
            type: "object",
            required: ["x", "y"],
            additionalProperties: false,
            properties: { x: { type: "number" }, y: { type: "number" } },
          },
        },
      },
    },
    histogram_bins_mm: {
      description:
        "The shared signed bin edges in millimetres, fixed by the SDK: 0.5 mm wide bins from -10 to +10, 1 mm wide to +-50, 5 mm wide to +-1000. Bin i covers [edges[i], edges[i+1]) for i in 0..499; index 500 holds values below -1000 and index 501 values at or above +1000. Every histogram in the body counts into these bins.",
      const: DEVIATION_HISTOGRAM_BINS_MM,
    },
    histogram: HISTOGRAM,
    point3d: {
      type: "object",
      required: ["x", "y", "z"],
      additionalProperties: false,
      properties: { x: { type: "number" }, y: { type: "number" }, z: { type: "number" } },
    },
    index_triple: { type: "array", minItems: 3, maxItems: 3, items: { type: "integer", minimum: 0 } },
    surface_stats: {
      description: "Statistics of one surface of an IFC element (4.x surface grouping), so opposite faces do not cancel out.",
      type: "object",
      required: ["surface_index", "area_m2", "points", "mean_mm", "p95_abs_mm", "histogram"],
      additionalProperties: false,
      properties: {
        surface_index: { type: "integer", minimum: 1 },
        normal: {
          description: "Unit normal of a planar surface, pointing to its positive side. Absent for a curved surface.",
          type: "array",
          minItems: 3,
          maxItems: 3,
          items: { type: "number" },
        },
        area_m2: { type: "number", minimum: 0 },
        points: COUNT,
        coverage_share: SHARE,
        mean_mm: NULLABLE_NUMBER,
        p95_abs_mm: NON_NEGATIVE,
        histogram: { $ref: "#/definitions/histogram" },
      },
    },
    deviation_extra: {
      description: "Signed deviation statistics of one element or user surface. Values are null when the row has no points.",
      type: "object",
      required: ["points", "mean_mm", "std_mm", "rms_mm", "p50_mm", "p95_abs_mm", "max_abs_mm", "histogram"],
      additionalProperties: false,
      properties: {
        ifc_type: { description: "IFC class name, for example IfcWall (IFC elements only).", type: "string", minLength: 1 },
        source_file_name: { description: "File the element came from (IFC elements only).", type: "string", minLength: 1 },
        geometry: { description: "Whether the element's mesh is a closed solid (IFC elements only).", enum: ["closed", "open"] },
        points: { description: "Points measured against this element or surface.", ...COUNT },
        face_points: COUNT,
        edge_points: COUNT,
        vertex_points: COUNT,
        mean_mm: NULLABLE_NUMBER,
        std_mm: NULLABLE_NUMBER,
        rms_mm: NULLABLE_NUMBER,
        p50_mm: NULLABLE_NUMBER,
        p95_abs_mm: NON_NEGATIVE,
        max_abs_mm: NON_NEGATIVE,
        histogram: { $ref: "#/definitions/histogram" },
        surfaces: {
          description: "Per-surface rows of an IFC element.",
          type: "array",
          minItems: 1,
          items: { $ref: "#/definitions/surface_stats" },
        },
        vertices: {
          description: "The user surface's points as given, in the given order (user surfaces only).",
          type: "array",
          minItems: 3,
          maxItems: 1000,
          items: { $ref: "#/definitions/point3d" },
        },
        triangles: {
          description:
            "The triangles used, as vertex indices into vertices, each in the surface's order so every normal points to its positive side (user surfaces only).",
          type: "array",
          minItems: 1,
          maxItems: 998,
          items: { $ref: "#/definitions/index_triple" },
        },
      },
    },
    legacy_value_extra: {
      description: "The old-input path's single value row (1.0.0 shape).",
      type: "object",
      required: ["points_checked", "points_failed", "pass_rate"],
      additionalProperties: false,
      properties: { points_checked: COUNT, points_failed: COUNT, pass_rate: { type: "number", minimum: 0, maximum: 1 } },
    },
    floor_level_extra: {
      description: "Where the old-input path's reference level came from (1.0.0 shape).",
      type: "object",
      required: ["source"],
      additionalProperties: false,
      properties: { source: { enum: ["provided", "detected"] } },
    },
    duplicate_copy: {
      type: "object",
      required: ["element_id"],
      additionalProperties: false,
      properties: {
        element_id: { $ref: "#/definitions/ifc_guid" },
        element_id_type: { const: "ifc_guid" },
        element_id_source_file: { $ref: "#/definitions/source_file_id" },
        source_file_name: { type: "string", minLength: 1 },
      },
    },
    duplicate_extra: {
      description: "One exact duplicate that was dropped from the IFC set (duplicate_policy drop_identical).",
      type: "object",
      required: ["kept", "dropped", "max_difference_mm"],
      additionalProperties: false,
      properties: {
        kept: { $ref: "#/definitions/duplicate_copy" },
        dropped: { $ref: "#/definitions/duplicate_copy" },
        max_difference_mm: { type: "number", minimum: 0 },
      },
    },
    measurement: {
      description:
        "One row in the model-check vocabulary. check names the row kind: element_deviation (an IFC element), surface_deviation (a user surface), duplicate_dropped, or the old-input path's absolute_deviation and floor_level.",
      type: "object",
      required: ["check", "subject_id", "kind"],
      additionalProperties: false,
      dependencies: {
        element_id: ["element_id_type"],
        element_id_type: ["element_id"],
        element_id_source_file: ["element_id", "element_id_type"],
      },
      properties: {
        check: { enum: ["element_deviation", "surface_deviation", "duplicate_dropped", "absolute_deviation", "floor_level"] },
        subject_id: {
          description: "element_index as text for an IFC element; the surface name or index for a user surface.",
          type: "string",
          minLength: 1,
          maxLength: 256,
        },
        kind: {
          description:
            "observation: a measured row that is shown, never judged. not_evaluable: an element that could not be measured, with reason. value: the old-input path's judged row.",
          enum: ["observation", "not_evaluable", "value"],
        },
        actual: { description: "P95 of the absolute deviation in the row's unit; null without points.", ...NULLABLE_NUMBER },
        unit: { type: "string", minLength: 1, maxLength: 16 },
        verdict: { $ref: "#/definitions/verdict" },
        reason: { $ref: "#/definitions/reason" },
        element_name: { type: "string" },
        element_id: { $ref: "#/definitions/ifc_guid" },
        element_id_type: { const: "ifc_guid" },
        element_id_source_file: { $ref: "#/definitions/source_file_id" },
        extra: {
          description:
            "The row's detail. Its shape follows check: deviation statistics for element_deviation and surface_deviation, the dropped copy for duplicate_dropped, the 1.0.0 value for absolute_deviation, the level source for floor_level.",
          type: "object",
        },
      },
      allOf: [
        {
          description: "check decides the shape of extra.",
          if: { type: "object", required: ["check"], properties: { check: { enum: ["element_deviation", "surface_deviation"] } } },
          then: { type: "object", properties: { extra: { $ref: "#/definitions/deviation_extra" } } },
        },
        {
          if: { type: "object", required: ["check"], properties: { check: { const: "duplicate_dropped" } } },
          then: { type: "object", properties: { extra: { $ref: "#/definitions/duplicate_extra" } } },
        },
        {
          if: { type: "object", required: ["check"], properties: { check: { const: "absolute_deviation" } } },
          then: { type: "object", properties: { extra: { $ref: "#/definitions/legacy_value_extra" } } },
        },
        {
          if: { type: "object", required: ["check"], properties: { check: { const: "floor_level" } } },
          then: { type: "object", properties: { extra: { $ref: "#/definitions/floor_level_extra" } } },
        },
        {
          if: { type: "object", required: ["kind"], properties: { kind: { const: "observation" } } },
          then: { type: "object", required: ["extra"] },
        },
        {
          if: { type: "object", required: ["kind"], properties: { kind: { const: "not_evaluable" } } },
          then: { type: "object", required: ["reason"], not: { type: "object", required: ["extra"] } },
        },
        {
          if: { type: "object", required: ["kind"], properties: { kind: { const: "value" } } },
          then: { type: "object", required: ["actual", "unit", "extra"], properties: { actual: { type: "number" } } },
        },
      ],
    },
    scan_identity: {
      description: "Scanner identity recorded by the old-input path (1.0.0 shape).",
      type: "object",
      required: ["hardware"],
      additionalProperties: false,
      properties: { hardware: { oneOf: [{ type: "string" }, { type: "null" }] } },
    },
    column: {
      description:
        "One column of the result layer. nan_meaning (no_data in 1.0.0) says what NaN reads as, for example not measured.",
      type: "object",
      required: ["name", "source"],
      additionalProperties: false,
      properties: {
        name: { type: "string", minLength: 1 },
        source: { description: "scan: copied from the scan. check: added by this check.", enum: ["scan", "check"] },
        type: { description: "Data type as stored in the LAS (1.0.0 shape).", type: "string", minLength: 1 },
        extra_bytes: { description: "Stored as an extra-bytes dimension (1.0.0 shape).", type: "boolean" },
        unit: { type: "string", minLength: 1 },
        description: { type: "string" },
        nan_meaning: { type: "string", minLength: 1 },
        no_data: { type: "string", minLength: 1 },
        replaced_source: {
          description: "True when the scan already had a column of this name and the check's values replaced it.",
          type: "boolean",
        },
      },
    },
    vlr: {
      type: "object",
      required: ["user_id", "record_id", "description"],
      additionalProperties: false,
      properties: { user_id: { type: "string" }, record_id: { type: "integer" }, description: { type: "string" } },
    },
    file: {
      description: "The result layer. file_id is filled in by the publisher from the stored file.",
      type: "object",
      required: ["role", "check_id", "file_name", "format", "las_version", "point_format", "point_count", "columns"],
      additionalProperties: false,
      properties: {
        role: { enum: ["result-layer"] },
        check_id: { type: "string", minLength: 1, maxLength: 64 },
        file_id: { type: "integer", minimum: 1 },
        file_name: { type: "string", minLength: 1, maxLength: 255 },
        format: { const: "las" },
        las_version: { type: "string", pattern: "^[0-9]+\\.[0-9]+$" },
        point_format: { type: "integer", minimum: 0, maximum: 15 },
        point_count: COUNT,
        columns: { type: "array", minItems: 1, items: { $ref: "#/definitions/column" } },
        vlrs: {
          description: "Header variable-length records copied from the scan (1.0.0 shape).",
          type: "array",
          items: { $ref: "#/definitions/vlr" },
        },
      },
    },
    summary: {
      description:
        "The header summary of a 2.0.0 result file (flat scalars, read without a download). A deviation-report carries check_id, the scalar_field, labels and the new counts; the old-input path carries check_id, labels, verdict, the 1.0.0 counts and max_deviation_mm instead.",
      type: "object",
      required: ["check_id", "scalar_field", "label", "short_label"],
      additionalProperties: false,
      properties: {
        check_id: { type: "string", minLength: 1, maxLength: 64 },
        scalar_field: { const: "deviation_mm" },
        label: { type: "string", minLength: 1 },
        short_label: { type: "string", minLength: 1 },
        points_total: { description: "Points in the scan.", ...COUNT },
        points_measured: { description: "Points matched to a surface.", ...COUNT },
        surfaces_measured: COUNT,
        elements_measured: COUNT,
        elements_without_points: COUNT,
        elements_skipped: COUNT,
        duplicates_dropped: COUNT,
        coverage_share: { description: "points_measured / points_total; null without points.", ...SHARE },
        p95_abs_deviation_mm: NON_NEGATIVE,
        max_abs_deviation_mm: NON_NEGATIVE,
        verdict: { $ref: "#/definitions/verdict" },
        points_checked: COUNT,
        points_failed: COUNT,
        pass_rate: { type: "number", minimum: 0, maximum: 1 },
        max_deviation_mm: { type: "number", minimum: 0 },
        floor_level_m: { type: "number" },
        floor_level_source: { enum: ["provided", "detected"] },
      },
    },
  },
};

/** Published `point_cloud_check.check` 2.0.0 contract. */
export const POINT_CLOUD_CHECK_BODY_SCHEMA_2_0_0: Readonly<Record<string, unknown>> = bodySchema;

const bodySchema2_1_0 = {
  ...bodySchema,
  $id: "urn:canvastekk:result-body:point_cloud_check.check:2.1.0",
  title: "point_cloud_check.check body 2.1.0",
  description:
    "Body of a Point Cloud Checker result file. A deviation-report (check.kind deviation-report) holds one measurements[] row per IFC element or user surface with signed deviation statistics on the shared histogram_bins_mm edges; it carries no verdict and no tolerance, and records parameters.scan_file_ids as a list. The Absolute Deviation old-input path is written in the same shape with check.kind deviation-scalar, keeping its verdict, overall_pass, 1.0.0 counts and tolerance parameter until that path is phased out. Never per-point data: every point lives in the single result layer described by files[], in LAS, LAZ or COPC as recorded in format. The header summary carries the flat counts (definitions.summary).",
  properties: {
    ...bodySchema.properties,
    files: {
      ...bodySchema.properties.files,
      description:
        "Exactly one entry: the result layer, a full copy of the scan with the added columns, in LAS, LAZ or COPC as recorded in format.",
    },
  },
  definitions: {
    ...bodySchema.definitions,
    file: {
      ...bodySchema.definitions.file,
      properties: {
        ...bodySchema.definitions.file.properties,
        format: { enum: ["las", "laz", "copc"], description: "COPC is LAZ 1.4 with a COPC index." },
      },
    },
  },
};

/** Published `point_cloud_check.check` 2.1.0 contract. */
export const POINT_CLOUD_CHECK_BODY_SCHEMA_2_1_0: Readonly<Record<string, unknown>> = bodySchema2_1_0;

const bodySchema3_0_0 = {
  "$schema": "http://json-schema.org/draft-07/schema#",
  "$id": "urn:canvastekk:result-body:point_cloud_check.check:3.0.0",
  title: "point_cloud_check.check body 3.0.0",
  description:
    "Body of a Point Cloud Checker result file, 3.0.0: the minimal structure any point-cloud check can use. Required: check (id, label, short_label, scalar_field, unit) and files (one result layer: role, check_id, file_name, format las, laz or copc). A measurements[] row, when the check has rows, carries check, subject_id, kind, points and max_abs_mm on the row itself; actual, when present, equals max_abs_mm (the validator checks that; a schema cannot). Every object accepts extra keys, so a check adds its own; a key this schema does not define is accepted and not checked. No statistic is defined: no mean, std, rms, p50, p95 or histogram anywhere, and no file-level max, max_abs, p95, points_*, pass rate, coverage or count. Not additive with 2.x: a 2.x body (statistics under extra, closed objects) does not validate here, and a 3.0.0 body does not validate at 2.0.0 or 2.1.0. Never per-point data stays the convention, but 3.0.0 cannot refuse a per-point array an extra key carries. The header summary is definitions.summary.",
  type: "object",
  required: ["check", "files"],
  additionalProperties: true,
  properties: {
    check: { "$ref": "#/definitions/check" },
    verdict: { "$ref": "#/definitions/verdict" },
    overall_pass: { description: "True only for verdict PASS.", type: "boolean" },
    parameters: { "$ref": "#/definitions/parameters" },
    measurements: {
      description: "One row per element or surface; optional. Never per point, by convention.",
      type: "array",
      items: { "$ref": "#/definitions/measurement" },
    },
    files: {
      description:
        "Exactly one entry: the result layer that holds the check's per-point value in its scalar_field column.",
      type: "array",
      minItems: 1,
      maxItems: 1,
      items: { "$ref": "#/definitions/file" },
    },
  },
  definitions: {
    verdict: {
      description: "The Point Cloud Checker verdict set (1.0.0). Optional: a check that judges states it.",
      enum: ["PASS", "FAIL", "NOT_EVALUABLE"],
    },
    reason: {
      type: "object",
      required: ["code"],
      additionalProperties: true,
      properties: { code: { type: "string", pattern: "^[A-Z][A-Z0-9_]*$" }, message: { type: "string" } },
    },
    ifc_guid: IFC_GUID,
    source_file_id: SOURCE_FILE_ID,
    check: {
      description:
        "The check this result comes from. The five required keys identify it; the rest is optional and typed when present.",
      type: "object",
      required: ["id", "label", "short_label", "scalar_field", "unit"],
      additionalProperties: true,
      properties: {
        id: { type: "string", minLength: 1, maxLength: 64 },
        label: { type: "string", minLength: 1 },
        short_label: { type: "string", minLength: 1 },
        kind: {
          description:
            "deviation-report: a report that measures and takes no verdict. deviation-scalar: the Absolute Deviation old-input path, judged against its tolerance. 2.x required this key; 3.0.0 does not.",
          enum: ["deviation-report", "deviation-scalar"],
        },
        scalar_field: {
          description:
            "Name of the result layer's column that holds this check's per-point value. 2.x fixed it to deviation_mm; today's checks still write that.",
          type: "string",
          minLength: 1,
          maxLength: 64,
        },
        unit: {
          description: "Unit of scalar_field, for example mm. 2.x fixed it to mm.",
          type: "string",
          minLength: 1,
          maxLength: 16,
        },
        sign: {
          description:
            "Which side of the reference reads positive. outward-positive: away from the IFC element. normal-positive: the side the anticlockwise user surface normal points to. The old-input path keeps its 1.0.0 text.",
          enum: ["outward-positive", "normal-positive", "+ above reference, - below"],
        },
        reference: { enum: ["ifc-face", "user-surface", "design level"] },
        color: {
          description: "Display colour as RGB in 0..1 (1.0.0).",
          type: "array",
          minItems: 3,
          maxItems: 3,
          items: { type: "number", minimum: 0, maximum: 1 },
        },
      },
    },
    parameters: {
      description:
        "The inputs the result was produced with, as the check names them. The keys below keep their types; any other key is accepted and not checked.",
      type: "object",
      additionalProperties: true,
      properties: {
        scan_file_ids: {
          description: "Stored file IDs of the scans measured, a list even for one scan.",
          type: "array",
          minItems: 1,
          uniqueItems: true,
          items: { type: "integer", minimum: 1 },
        },
        ifc_file_ids: {
          description: "Stored file IDs of the IFC files (IFC reference only).",
          type: "array",
          minItems: 1,
          uniqueItems: true,
          items: { type: "integer", minimum: 1 },
        },
        max_search_distance_mm: {
          description: "The search distance the node used, recorded for traceability.",
          type: "number",
          exclusiveMinimum: 0,
        },
        ruler_length_m: { type: "number", exclusiveMinimum: 0 },
        local_tolerance_mm: { type: "number", exclusiveMinimum: 0 },
        absolute_tolerance_mm: { type: "number", exclusiveMinimum: 0 },
        target_z_m: { type: "number" },
        assessment_mode: { enum: ["planar", "surface"] },
        zone_boundary: {
          description: "Plan corners {x, y} in metres, as drawn (old-input path).",
          type: "array",
          minItems: 3,
          maxItems: 1000,
          items: {
            type: "object",
            required: ["x", "y"],
            additionalProperties: true,
            properties: { x: { type: "number" }, y: { type: "number" } },
          },
        },
      },
    },
    measurement: {
      description:
        "One row per element or surface, in the model-check vocabulary. points and max_abs_mm sit on the row; a row that could not be measured carries points 0 and max_abs_mm null. actual, when present, equals max_abs_mm: the validator refuses a differing value at measurements/<i>/actual.",
      type: "object",
      required: ["check", "subject_id", "kind", "points", "max_abs_mm"],
      additionalProperties: true,
      properties: {
        check: {
          description:
            "What the row measures: element_deviation (an IFC element) or surface_deviation (a user surface); 2.x also wrote duplicate_dropped, absolute_deviation and floor_level rows.",
          enum: ["element_deviation", "surface_deviation", "duplicate_dropped", "absolute_deviation", "floor_level"],
        },
        subject_id: {
          description: "element_index as text for an IFC element; the surface name or index for a user surface.",
          type: "string",
          minLength: 1,
          maxLength: 256,
        },
        kind: {
          description:
            "observation: a measured row that is shown, never judged. not_evaluable: a row that could not be measured, with reason. value: a judged row.",
          enum: ["observation", "not_evaluable", "value"],
        },
        points: {
          description: "Points measured for this row; 0 for a row that could not be measured.",
          ...COUNT,
        },
        max_abs_mm: {
          description: "Largest absolute deviation in millimetres; null when there are no points.",
          ...NON_NEGATIVE,
        },
        actual: {
          description:
            "Equals max_abs_mm when present; the validator refuses a differing value. 2.x used the P95 of the absolute deviation here.",
          ...NON_NEGATIVE,
        },
        unit: { type: "string", minLength: 1, maxLength: 16 },
        verdict: { "$ref": "#/definitions/verdict" },
        reason: { "$ref": "#/definitions/reason" },
        element_name: { type: "string" },
        element_id: { "$ref": "#/definitions/ifc_guid" },
        element_id_type: { const: "ifc_guid" },
        element_id_source_file: { "$ref": "#/definitions/source_file_id" },
        area_m2: { description: "Area of the measured surface in square metres.", type: "number", minimum: 0 },
        surface_index: {
          description: "Index of the surface inside its element (4.x surface grouping).",
          type: "integer",
          minimum: 1,
        },
      },
    },
    column: {
      description:
        "One column of the result layer. nan_meaning (no_data in 1.0.0) says what NaN reads as, for example not measured.",
      type: "object",
      required: ["name", "source"],
      additionalProperties: true,
      properties: {
        name: { type: "string", minLength: 1 },
        source: { description: "scan: copied from the scan. check: added by this check.", enum: ["scan", "check"] },
        type: { description: "Data type as stored in the LAS (1.0.0 shape).", type: "string", minLength: 1 },
        extra_bytes: { description: "Stored as an extra-bytes dimension (1.0.0 shape).", type: "boolean" },
        unit: { type: "string", minLength: 1 },
        description: { type: "string" },
        nan_meaning: { type: "string", minLength: 1 },
        no_data: { type: "string", minLength: 1 },
        replaced_source: {
          description: "True when the scan already had a column of this name and the check's values replaced it.",
          type: "boolean",
        },
      },
    },
    vlr: {
      type: "object",
      required: ["user_id", "record_id", "description"],
      additionalProperties: true,
      properties: { user_id: { type: "string" }, record_id: { type: "integer" }, description: { type: "string" } },
    },
    file: {
      description:
        "The result layer. The four required keys describe it; file_id is filled in by the publisher once the layer is stored.",
      type: "object",
      required: ["role", "check_id", "file_name", "format"],
      additionalProperties: true,
      properties: {
        role: { enum: ["result-layer"] },
        check_id: { type: "string", minLength: 1, maxLength: 64 },
        file_id: {
          description: "Stored file ID, filled in by the publisher once the layer is stored.",
          type: "integer",
          minimum: 1,
        },
        file_name: { type: "string", minLength: 1, maxLength: 255 },
        format: { description: "COPC is LAZ 1.4 with a COPC index.", enum: ["las", "laz", "copc"] },
        las_version: { type: "string", pattern: "^[0-9]+\\.[0-9]+$" },
        point_format: { type: "integer", minimum: 0, maximum: 15 },
        point_count: COUNT,
        columns: { type: "array", minItems: 1, items: { "$ref": "#/definitions/column" } },
        vlrs: {
          description: "Header variable-length records copied from the scan (1.0.0 shape).",
          type: "array",
          items: { "$ref": "#/definitions/vlr" },
        },
      },
    },
    summary: {
      description:
        "The header summary of a 3.0.0 result file (flat scalars, read without a download): the check's identity and an optional verdict. No statistic is defined at file level: no max, max_abs, p95, points_*, pass rate, coverage or count. A check may add its own keys; they are accepted and not checked.",
      type: "object",
      required: ["check_id", "label", "short_label", "scalar_field"],
      additionalProperties: true,
      properties: {
        check_id: { type: "string", minLength: 1, maxLength: 64 },
        scalar_field: { description: "The check's scalar_field.", type: "string", minLength: 1, maxLength: 64 },
        label: { type: "string", minLength: 1 },
        short_label: { type: "string", minLength: 1 },
        verdict: { "$ref": "#/definitions/verdict" },
      },
    },
  },
};

/** Published `point_cloud_check.check` 3.0.0 contract. */
export const POINT_CLOUD_CHECK_BODY_SCHEMA_3_0_0: Readonly<Record<string, unknown>> = bodySchema3_0_0;

const bodySchemas = new Map<string, { definitions: Record<string, unknown> }>([
  [POINT_CLOUD_CHECK_SCHEMA_VERSION_2_0_0, bodySchema],
  [POINT_CLOUD_CHECK_SCHEMA_VERSION_2_1_0, bodySchema2_1_0],
  [POINT_CLOUD_CHECK_SCHEMA_VERSION_3_0_0, bodySchema3_0_0],
]);
const validators = new Map<string, ValidateFunction>();
const summaryValidators = new Map<string, ValidateFunction>();

function compiled(version: string): ValidateFunction {
  let validate = validators.get(version);
  if (!validate) {
    validate = new Ajv({ allErrors: true, strict: false }).compile(withoutId(bodySchemaFor(version)));
    validators.set(version, validate);
  }
  return validate;
}

function bodySchemaFor(version: string): { definitions: Record<string, unknown> } {
  const schema = bodySchemas.get(version);
  if (!schema) {
    throw new PointCloudCheckError(`Unsupported point_cloud_check.check body version '${version}'`);
  }
  return schema;
}

function withoutId(schema: Record<string, unknown>): Record<string, unknown> {
  const copy = structuredClone(schema) as Record<string, unknown>;
  delete copy.$id;
  return copy;
}

function compiledSummary(version: string): ValidateFunction {
  let validate = summaryValidators.get(version);
  if (!validate) {
    validate = new Ajv({ allErrors: true, strict: false }).compile({
      allOf: [{ $ref: "#/definitions/summary" }],
      definitions: bodySchemaFor(version).definitions,
    });
    summaryValidators.set(version, validate);
  }
  return validate;
}

/** The location a schema error is about, with an unexpected or missing key named as its own last step. */
function errorPath(error: ErrorObject): string {
  const steps = error.instancePath.split("/").filter((step) => step !== "");
  if (error.keyword === "additionalProperties") steps.push(String(error.params.additionalProperty));
  if (error.keyword === "required") steps.push(String(error.params.missingProperty));
  return steps.join("/");
}

function firstError(validate: ValidateFunction, what: string): PointCloudCheckError {
  // An "if" error only repeats that its "then" branch failed; the branch's own errors name the problem.
  const errors = (validate.errors ?? []).filter((error) => error.keyword !== "if");
  const first = errors.sort((a, b) => comparePaths(errorPath(a), errorPath(b)))[0];
  if (!first) return new PointCloudCheckError(`point_cloud_check.check ${what} is invalid`);
  const path = errorPath(first);
  return new PointCloudCheckError(`point_cloud_check.check ${what} is invalid at ${path || "(root)"}: ${first.message}`, path);
}

function comparePaths(a: string, b: string): number {
  return a < b ? -1 : a > b ? 1 : 0;
}

function refuse(path: string, message: string): PointCloudCheckError {
  return new PointCloudCheckError(`point_cloud_check.check body is invalid at ${path}: ${message}`, path);
}

/**
 * The shared histogram bin a signed deviation in millimetres counts into.
 *
 * Bin `i` covers `[edges[i], edges[i+1])` for `i` in `0..499`;
 * {@link DEVIATION_HISTOGRAM_OVERFLOW_BELOW_INDEX} holds values below the lowest edge and
 * {@link DEVIATION_HISTOGRAM_OVERFLOW_ABOVE_INDEX} values at or above the highest. Returns `null`
 * for a value that is not finite (not measured).
 */
export function deviationHistogramBinIndex(valueMm: number): number | null {
  if (!Number.isFinite(valueMm)) return null;
  const edges = DEVIATION_HISTOGRAM_BINS_MM;
  if (valueMm < edges[0]!) return DEVIATION_HISTOGRAM_OVERFLOW_BELOW_INDEX;
  if (valueMm >= edges[edges.length - 1]!) return DEVIATION_HISTOGRAM_OVERFLOW_ABOVE_INDEX;
  // bisect_right: the count of edges at or below the value, minus one.
  let low = 0;
  let high = edges.length;
  while (low < high) {
    const middle = (low + high) >>> 1;
    if (edges[middle]! <= valueMm) low = middle + 1;
    else high = middle;
  }
  return low - 1;
}

/**
 * Check a result file's header `summary` against the selected version's definition.
 *
 * @throws {PointCloudCheckError} Naming the first problem found, by path
 */
export function validatePointCloudCheckSummary(
  summary: unknown,
  version: string = POINT_CLOUD_CHECK_SCHEMA_VERSION,
): void {
  const validate = compiledSummary(version);
  if (!validate(summary)) throw firstError(validate, "summary");
}

/**
 * Check a body against its schema, then the rules a schema cannot state.
 *
 * At 3.0.0 the one extra rule is that `actual` equals `max_abs_mm` when present. At 2.x the extra
 * rules are: a report takes no tolerance parameter; histogram pairs rise by bin index; an element
 * or duplicate row names its element; a user-surface row carries no element identity and records
 * the vertices and triangles the SDK split gives for them; face, edge and vertex point counts
 * add up to the row's points.
 *
 * @throws {PointCloudCheckError} Naming the first problem found, by path
 */
export function validatePointCloudCheckBody(body: unknown, version: string = POINT_CLOUD_CHECK_SCHEMA_VERSION): void {
  const validate = compiled(version);
  if (!validate(body)) throw firstError(validate, "body");
  if (version === POINT_CLOUD_CHECK_SCHEMA_VERSION_3_0_0) {
    checkMinimalRows(body as PointCloudCheckBody3_0_0);
    return;
  }
  const typed = body as PointCloudCheckBody;
  if (typed.check.kind === DEVIATION_REPORT_KIND) {
    for (const key of Object.keys(typed.parameters ?? {})) {
      if (key.includes("tolerance")) {
        throw refuse(
          `parameters/${key}`,
          "a deviation-report takes no tolerance parameter; tolerance is the user's choice on the results page",
        );
      }
    }
  }
  typed.measurements.forEach((row, index) => checkRow(row, `measurements/${index}`));
}

interface DeviationExtra {
  points: number;
  face_points?: number;
  edge_points?: number;
  vertex_points?: number;
  histogram: number[][];
  surfaces?: { points: number; histogram: number[][] }[];
  vertices?: SurfacePoint[];
  triangles?: number[][];
}

interface Row {
  check: string;
  kind: string;
  element_id?: string;
  element_id_type?: string;
  extra?: DeviationExtra;
}

interface PointCloudCheckBody {
  check: { kind: string };
  parameters?: Record<string, unknown>;
  measurements: Row[];
}

interface MinimalRow {
  actual?: number | null;
  max_abs_mm: number | null;
}

interface PointCloudCheckBody3_0_0 {
  measurements?: MinimalRow[];
}

/** 3.0.0's one rule a schema cannot state: `actual` equals `max_abs_mm` when present. */
function checkMinimalRows(body: PointCloudCheckBody3_0_0): void {
  (body.measurements ?? []).forEach((row, index) => {
    if (row.actual !== undefined && row.actual !== row.max_abs_mm) {
      throw refuse(`measurements/${index}/actual`, "actual must equal max_abs_mm");
    }
  });
}

function checkHistogram(pairs: number[][], where: string): void {
  let previous = -1;
  for (const pair of pairs) {
    if (pair[0]! <= previous) throw refuse(where, "histogram pairs must rise by bin_index, one pair per bin");
    previous = pair[0]!;
  }
}

function checkTriangles(extra: DeviationExtra, where: string): void {
  let expected: number[][];
  try {
    expected = splitIntoTriangles(extra.vertices ?? []).map((triangle) => [...triangle]);
  } catch (error) {
    if (error instanceof SurfaceSplitError) throw refuse(`${where}/vertices`, `the outline cannot be split: ${error.message}`);
    throw error;
  }
  if (JSON.stringify(extra.triangles) !== JSON.stringify(expected)) {
    throw refuse(`${where}/triangles`, "triangles must be the SDK split of vertices (splitIntoTriangles)");
  }
}

function checkRow(row: Row, where: string): void {
  const extra = row.extra;
  if ((row.check === "element_deviation" || row.check === "duplicate_dropped") && row.element_id === undefined) {
    throw refuse(where, `a ${row.check} row names its element with element_id and element_id_type`);
  }
  if (row.check === "surface_deviation" && row.element_id !== undefined) {
    throw refuse(where, "a surface_deviation row describes a user surface and carries no element_id");
  }
  if (row.kind !== "observation" || extra === undefined || extra.points === undefined) return;
  checkHistogram(extra.histogram, `${where}/extra/histogram`);
  const counts = [extra.face_points, extra.edge_points, extra.vertex_points];
  if (counts.every((count) => count !== undefined) && counts.reduce<number>((sum, count) => sum + (count ?? 0), 0) !== extra.points) {
    throw refuse(where, `face_points + edge_points + vertex_points must equal points (${extra.points})`);
  }
  (extra.surfaces ?? []).forEach((surface, index) => {
    const surfaceWhere = `${where}/extra/surfaces/${index}`;
    checkHistogram(surface.histogram, `${surfaceWhere}/histogram`);
    if (surface.points > extra.points!) throw refuse(surfaceWhere, "a surface cannot hold more points than its element");
  });
  const hasOutline = extra.vertices !== undefined || extra.triangles !== undefined;
  if (row.check === "surface_deviation") {
    if (extra.vertices === undefined || extra.triangles === undefined) {
      throw refuse(`${where}/extra`, "a user surface row records the vertices and the triangles used");
    }
    checkTriangles(extra, `${where}/extra`);
  } else if (hasOutline) {
    throw refuse(`${where}/extra`, "vertices and triangles belong to surface_deviation rows");
  }
}
