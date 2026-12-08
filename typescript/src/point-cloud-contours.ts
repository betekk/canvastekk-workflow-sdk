/**
 * `point_cloud.contours` result body schema 1.0.0 (#400, epic betekk/canvastekk-tracker#4450).
 *
 * TypeScript mirror of the Python `point_cloud_contours` module: the label, its
 * published body version, the schema itself and the validators. The schema constant
 * is a byte-identical copy of the canonical file under
 * `schemas/result-body/point_cloud.contours/` (a test pins that), the way
 * `federation.ts` embeds its artifact schemas.
 *
 * A contour run stores its GeoJSON in CDS first and then writes one result file
 * whose body names that file by ID: `files` holds exactly one `contours` GeoJSON
 * and geometry never travels in the body. The body records the scan (`source`),
 * the settings (`parameters`), the coordinate frames and the placement
 * (`spatial`), the grid (`dem`), the line counts (`counts`) and the algorithm
 * version. It is a report: no verdict, no verdict inputs, one interval per run,
 * result-file layout 1.1.0. The header `summary` repeats what a run row shows
 * without a download.
 *
 * A scan may legitimately declare no CRS: its lines are stored in the scan's own
 * frame and the placement is `local`. When a CRS is declared but its geographic
 * placement cannot be verified, the lines are still stored locally and the
 * placement is `needs_review`; only a verified placement stores WGS84.
 */

import AjvModule from "ajv";
import type { ErrorObject, ValidateFunction } from "ajv";
import bodySchema from "./point-cloud-contours-1.0.0.json" with { type: "json" };

const Ajv = AjvModule.default ?? AjvModule;

/** Result-file label of the contour body. */
export const POINT_CLOUD_CONTOURS_SCHEMA = "point_cloud.contours";

/** First published body version. */
export const POINT_CLOUD_CONTOURS_SCHEMA_VERSION_1_0_0 = "1.0.0";

/** Every body version this SDK ships. */
export const POINT_CLOUD_CONTOURS_SCHEMA_VERSIONS: readonly string[] = [POINT_CLOUD_CONTOURS_SCHEMA_VERSION_1_0_0];

/** The version a validator runs when none is named: the latest. */
export const POINT_CLOUD_CONTOURS_SCHEMA_VERSION = POINT_CLOUD_CONTOURS_SCHEMA_VERSION_1_0_0;

/** Published `point_cloud.contours` 1.0.0 contract, with the header `summary` definition. */
export const POINT_CLOUD_CONTOURS_BODY_SCHEMA_1_0_0: Readonly<Record<string, unknown>> = bodySchema;

const WGS84 = "wgs84";
const REMOVAL_OFF = "none";
const NOISE = "parameters/noise_removal";

/** The body, the summary or the version is not valid; `path` names the first problem ("" is the root). */
export class PointCloudContoursError extends Error {
  readonly path: string | null;

  constructor(message: string, path: string | null = null) {
    super(message);
    this.name = "PointCloudContoursError";
    this.path = path;
  }
}

const validators = new Map<string, ValidateFunction>();
let summaryValidator: ValidateFunction | undefined;

function compiledVersion(version: string): string {
  if (!POINT_CLOUD_CONTOURS_SCHEMA_VERSIONS.includes(version)) {
    throw new PointCloudContoursError(`Unsupported point_cloud.contours body version '${version}'`);
  }
  return version;
}

/** `$id` is dropped so instances of Ajv do not share schemas. */
function withoutId(schema: Record<string, unknown>): Record<string, unknown> {
  const copy = structuredClone(schema) as Record<string, unknown>;
  delete copy.$id;
  return copy;
}

function compiled(version: string): ValidateFunction {
  const known = compiledVersion(version);
  let validate = validators.get(known);
  if (!validate) {
    validate = new Ajv({ allErrors: true }).compile(withoutId(POINT_CLOUD_CONTOURS_BODY_SCHEMA_1_0_0));
    validators.set(known, validate);
  }
  return validate;
}

function compiledSummary(version: string): ValidateFunction {
  compiledVersion(version);
  if (!summaryValidator) {
    summaryValidator = new Ajv({ allErrors: true }).compile({
      allOf: [{ $ref: "#/definitions/summary" }],
      definitions: (POINT_CLOUD_CONTOURS_BODY_SCHEMA_1_0_0 as { definitions: Record<string, unknown> }).definitions,
    });
  }
  return summaryValidator;
}

/** The location a schema error is about, with an unexpected or missing key named as its own last step. */
function errorPath(error: ErrorObject): string {
  const steps = error.instancePath.split("/").filter((step) => step !== "");
  if (error.keyword === "additionalProperties") steps.push(String(error.params.additionalProperty));
  if (error.keyword === "required") steps.push(String(error.params.missingProperty));
  return steps.join("/");
}

function compareText(left: string, right: string): number {
  return left < right ? -1 : left > right ? 1 : 0;
}

function firstError(validate: ValidateFunction, what: string): PointCloudContoursError {
  // An "if" error only repeats that its "then" branch failed; the branch's own errors name the problem.
  const first = (validate.errors ?? [])
    .filter((error) => error.keyword !== "if")
    .sort((a, b) => compareText(errorPath(a), errorPath(b)))[0];
  if (!first) return new PointCloudContoursError(`point_cloud.contours ${what} is invalid`);
  const path = errorPath(first);
  return new PointCloudContoursError(`point_cloud.contours ${what} is invalid at ${path || "(root)"}: ${first.message}`, path);
}

function refuse(what: "body" | "summary", path: string, message: string): PointCloudContoursError {
  return new PointCloudContoursError(`point_cloud.contours ${what} is invalid at ${path}: ${message}`, path);
}

/**
 * Check a result file's header `summary` against the 1.0.0 definition.
 *
 * The extra rule: the elevation range is not reversed.
 *
 * @throws {PointCloudContoursError} Naming the first problem found, by path
 */
export function validatePointCloudContoursSummary(
  summary: unknown,
  version: string = POINT_CLOUD_CONTOURS_SCHEMA_VERSION,
): void {
  const validate = compiledSummary(version);
  if (!validate(summary)) throw firstError(validate, "summary");
  const typed = summary as ContoursSummary;
  if (typed.z_max_m < typed.z_min_m) throw refuse("summary", "z_max_m", "z_max_m is not below z_min_m");
}

/**
 * Check a body against its schema, then the rules a schema cannot state.
 *
 * The extra rules: index lines are a subset of the lines; filled cells and the elevation range sit
 * inside the grid; the stored file is WGS84 exactly when the placement is verified; noise removal
 * that is off carries no settings and removed no point, and a method that ran records its point
 * counts and kept no more points than it was offered; local bounds are ordered
 * `[xmin, ymin, xmax, ymax]`.
 *
 * @throws {PointCloudContoursError} Naming the first problem found, by path
 */
export function validatePointCloudContoursBody(
  body: unknown,
  version: string = POINT_CLOUD_CONTOURS_SCHEMA_VERSION,
): void {
  const validate = compiled(version);
  if (!validate(body)) throw firstError(validate, "body");
  const typed = body as ContoursBody;
  const counts = typed.counts;
  if (counts.index_features > counts.features) {
    throw refuse("body", "counts/index_features", "index lines are contour lines, so there cannot be more of them");
  }
  const dem = typed.dem;
  if (dem.cells_filled > dem.cells_total) throw refuse("body", "dem/cells_filled", "cells_filled cannot exceed cells_total");
  if (dem.z_max_m < dem.z_min_m) throw refuse("body", "dem/z_max_m", "z_max_m is not below z_min_m");
  const stored = typed.files[0]!;
  const fileIsWgs84 = stored.crs_space === WGS84;
  if (fileIsWgs84 !== (typed.spatial.placement === WGS84)) {
    throw refuse(
      "body",
      "files/0/crs_space",
      "the file is wgs84 exactly when the placement is wgs84; any other placement stores local metres",
    );
  }
  checkNoiseRemoval(typed.parameters.noise_removal);
  const [xmin, ymin, xmax, ymax] = typed.spatial.bbox_local as [number, number, number, number];
  if (xmin! > xmax! || ymin! > ymax!) {
    throw refuse("body", "spatial/bbox_local", "bounds are [xmin, ymin, xmax, ymax]: xmin must not exceed xmax, nor ymin ymax");
  }
}

interface NoiseRemoval {
  method: string;
  parameters?: Record<string, number>;
  points_before?: number;
  points_after?: number;
}

interface ContoursBody {
  counts: { features: number; index_features: number };
  dem: { cells_filled: number; cells_total: number; z_min_m: number; z_max_m: number };
  files: { crs_space: string }[];
  parameters: { noise_removal: NoiseRemoval };
  spatial: { placement: string; bbox_local: number[] };
}

interface ContoursSummary {
  z_min_m: number;
  z_max_m: number;
}

function checkNoiseRemoval(noise: NoiseRemoval): void {
  const before = noise.points_before;
  const after = noise.points_after;
  if (noise.method === REMOVAL_OFF) {
    if (noise.parameters !== undefined && Object.keys(noise.parameters).length > 0) {
      throw refuse("body", `${NOISE}/parameters`, "noise removal is off, so it carries no settings");
    }
    if (before !== undefined && after !== undefined && before !== after) {
      throw refuse("body", `${NOISE}/points_after`, "noise removal is off, so it removed no point");
    }
  } else if (before === undefined || after === undefined) {
    throw refuse("body", `${NOISE}/points_before`, "a noise-removal method records points_before and points_after");
  }
  if (before !== undefined && after !== undefined && after > before) {
    throw refuse("body", `${NOISE}/points_after`, "noise removal cannot add points");
  }
}
