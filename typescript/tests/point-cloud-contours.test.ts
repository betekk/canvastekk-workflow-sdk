import { readFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import AjvModule, { type ValidateFunction } from "ajv";
import { afterEach, describe, expect, it, vi } from "vitest";
import * as sdk from "../src/index.js";
import {
  POINT_CLOUD_CONTOURS_BODY_SCHEMA_1_0_0,
  POINT_CLOUD_CONTOURS_SCHEMA,
  POINT_CLOUD_CONTOURS_SCHEMA_VERSION,
  POINT_CLOUD_CONTOURS_SCHEMA_VERSIONS,
  POINT_CLOUD_CONTOURS_SCHEMA_VERSION_1_0_0,
  PointCloudContoursError,
  validatePointCloudContoursBody,
  validatePointCloudContoursSummary,
} from "../src/point-cloud-contours.js";

const Ajv = AjvModule.default ?? AjvModule;
const REPO = resolve(dirname(fileURLToPath(import.meta.url)), "..", "..");
const LABEL = "point_cloud.contours";
const CANONICAL = join(REPO, "schemas", "result-body", LABEL);
const PACKAGED = join(REPO, "python", "canvastekk_workflow_sdk", "data", "schemas", "result-body", LABEL);
const TS_COPY = join(REPO, "typescript", "src", "point-cloud-contours-1.0.0.json");

type Json = null | boolean | number | string | Json[] | { [key: string]: Json };
type Body = Record<string, Json>;
type Example = Record<string, Json> & { body: Body; summary: Json };
type Case = { name: string; base: string; valid: boolean; set?: Record<string, Json>; remove?: string[]; path?: string };
type SummaryCase = { name: string; summary: Json; valid: boolean; path?: string };
type Vectors = { schema: string; examples: string[]; cases: Case[]; summary_cases: SummaryCase[] };

const REQUIRED_REFUSALS = [
  "lines_inline_in_the_body",
  "coordinates_inline_in_the_file_entry",
  "verdict_in_the_body",
  "file_id_zero",
  "file_frame_disagrees_with_the_placement",
  "pattern_ending_in_a_newline",
];

const load = <T>(...parts: string[]): T => JSON.parse(readFileSync(join(CANONICAL, ...parts), "utf8")) as T;
const vectors = load<Vectors>("vectors", "results.json");
const example = (name: string): Example => load<Example>("examples", name);

/** `path` steps walk objects and arrays; returns the parent container and the last step. */
function parent(target: Json, path: string): { container: Record<string, Json> | Json[]; key: string } {
  let node: Json = target;
  const steps = path.split("/");
  for (const step of steps.slice(0, -1)) {
    if (node === null || typeof node !== "object") throw new Error(`vector path ${path} leaves the document at ${step}`);
    node = Array.isArray(node) ? node[Number(step)]! : node[step]!;
  }
  return { container: node as Record<string, Json> | Json[], key: steps.at(-1)! };
}

function apply(body: Body, set?: Record<string, Json>, remove?: string[]): Body {
  for (const [path, value] of Object.entries(set ?? {})) {
    const { container, key } = parent(body, path);
    if (Array.isArray(container)) {
      const index = Number(key);
      if (index === container.length) container.push(value);
      else container[index] = value;
    } else {
      container[key] = value;
    }
  }
  for (const path of remove ?? []) {
    const { container, key } = parent(body, path);
    if (Array.isArray(container)) container.splice(Number(key), 1);
    else delete container[key];
  }
  return body;
}

const outcome = (run: () => void): { ok: boolean; path: string | null; message: string } => {
  try {
    run();
    return { ok: true, path: null, message: "" };
  } catch (error) {
    if (!(error instanceof PointCloudContoursError)) throw error;
    return { ok: false, path: error.path, message: error.message };
  }
};

const strictValidate: ValidateFunction = new Ajv().compile(POINT_CLOUD_CONTOURS_BODY_SCHEMA_1_0_0);

afterEach(() => {
  vi.restoreAllMocks();
});

describe("point_cloud.contours embedded schema 1.0.0 (#400)", () => {
  it("is a byte-identical copy of the canonical file and of the Python package's file", () => {
    const canonical = readFileSync(join(CANONICAL, "1.0.0.json"));
    expect(readFileSync(TS_COPY).equals(canonical)).toBe(true);
    expect(readFileSync(join(PACKAGED, "1.0.0.json")).equals(canonical)).toBe(true);
    expect(POINT_CLOUD_CONTOURS_BODY_SCHEMA_1_0_0).toEqual(JSON.parse(canonical.toString("utf8")));
    expect((POINT_CLOUD_CONTOURS_BODY_SCHEMA_1_0_0 as { $id: string }).$id).toBe(`urn:canvastekk:result-body:${LABEL}:1.0.0`);
  });

  it("is a well-formed draft-07 schema that Ajv compiles in strict mode without a warning", () => {
    const logged = [vi.spyOn(console, "log"), vi.spyOn(console, "warn"), vi.spyOn(console, "error")].map((spy) => spy.mockImplementation(() => {}));
    expect(new Ajv().validateSchema(POINT_CLOUD_CONTOURS_BODY_SCHEMA_1_0_0)).toBe(true);
    new Ajv().compile(POINT_CLOUD_CONTOURS_BODY_SCHEMA_1_0_0);
    for (const spy of logged) expect(spy).not.toHaveBeenCalled();
  });

  it("accepts both shipped examples under the strict compile", () => {
    for (const name of vectors.examples) expect(strictValidate(example(name).body), name).toBe(true);
  });

  it("is exported from the package root with its constants", () => {
    expect(sdk.POINT_CLOUD_CONTOURS_SCHEMA).toBe(POINT_CLOUD_CONTOURS_SCHEMA);
    expect(POINT_CLOUD_CONTOURS_SCHEMA).toBe(LABEL);
    expect(sdk.POINT_CLOUD_CONTOURS_SCHEMA_VERSION_1_0_0).toBe(POINT_CLOUD_CONTOURS_SCHEMA_VERSION_1_0_0);
    expect(POINT_CLOUD_CONTOURS_SCHEMA_VERSION_1_0_0).toBe("1.0.0");
    expect([...POINT_CLOUD_CONTOURS_SCHEMA_VERSIONS]).toEqual(["1.0.0"]);
    expect(POINT_CLOUD_CONTOURS_SCHEMA_VERSION).toBe(POINT_CLOUD_CONTOURS_SCHEMA_VERSION_1_0_0);
    expect(sdk.POINT_CLOUD_CONTOURS_SCHEMA_VERSION).toBe(POINT_CLOUD_CONTOURS_SCHEMA_VERSION);
    expect(sdk.POINT_CLOUD_CONTOURS_SCHEMA_VERSIONS).toBe(POINT_CLOUD_CONTOURS_SCHEMA_VERSIONS);
    expect(sdk.POINT_CLOUD_CONTOURS_BODY_SCHEMA_1_0_0).toBe(POINT_CLOUD_CONTOURS_BODY_SCHEMA_1_0_0);
    expect(sdk.PointCloudContoursError).toBe(PointCloudContoursError);
    expect(sdk.validatePointCloudContoursBody).toBe(validatePointCloudContoursBody);
    expect(sdk.validatePointCloudContoursSummary).toBe(validatePointCloudContoursSummary);
    expect(new PointCloudContoursError("x").path).toBeNull();
    expect(new PointCloudContoursError("x")).toBeInstanceOf(Error);
  });
});

describe("point_cloud.contours examples", () => {
  it.each(vectors.examples)("validates the body and the summary of %s", (name) => {
    const { body, summary } = example(name);
    expect(() => validatePointCloudContoursBody(body)).not.toThrow();
    expect(() => validatePointCloudContoursSummary(summary)).not.toThrow();
  });

  it.each(vectors.examples)("is a layout 1.1.0 report for %s: a valid header with no verdict and no verdict inputs", (name) => {
    const { body, ...header } = example(name);
    expect(() => sdk.validateResultFileHeader(header)).not.toThrow();
    expect(header.result_file_version).toBe("1.1.0");
    expect(header.result_schema).toBe(LABEL);
    expect(header.result_schema_version).toBe("1.0.0");
    expect(header).not.toHaveProperty("verdict");
    expect(header).not.toHaveProperty("inputs");
    expect(body).not.toHaveProperty("verdict");
  });

  it("shows a verified WGS84 placement and a local scan without a CRS", () => {
    const georeferenced = example("georeferenced-1.0.0.json");
    expect(georeferenced.body.spatial).toMatchObject({ length_unit: "m", georef_source: "embedded", epsg_src: 3414, placement: "wgs84" });
    expect(georeferenced.body.files).toEqual([expect.objectContaining({ role: "contours", format: "geojson", crs_space: "wgs84", file_id: 19007 })]);
    expect((georeferenced.summary as Record<string, Json>).placement).toBe("wgs84");

    const local = example("local-1.0.0.json");
    expect(local.body.spatial).toEqual({
      length_unit: "m",
      georef_source: "none",
      placement: "local",
      bbox_local: [-5.3, -4.65, 5.3, 4.65],
    });
    expect(local.body.source).toEqual({ file_id: 18341, format: "e57", point_count: 11815443 });
    expect(local.body.files).toEqual([expect.objectContaining({ crs_space: "local", file_id: 19008 })]);
    expect((local.summary as Record<string, Json>).placement).toBe("local");
  });
});

describe("point_cloud.contours vectors in TypeScript", () => {
  it("runs every body vector and is refused at the named path", () => {
    expect(vectors.schema).toBe("point-cloud-contours-results/v1");
    const names = vectors.cases.map((c) => c.name);
    expect(new Set(names).size).toBe(names.length);
    for (const required of REQUIRED_REFUSALS) expect(names).toContain(required);
    for (const c of vectors.cases) {
      const body = apply(structuredClone(example(c.base).body), c.set, c.remove);
      const result = outcome(() => validatePointCloudContoursBody(body));
      expect(result.ok, `${c.name}: ${result.message}`).toBe(c.valid);
      if (!c.valid) expect(result.path, c.name).toBe(c.path);
    }
  });

  it("runs every summary vector", () => {
    for (const c of vectors.summary_cases) {
      const result = outcome(() => validatePointCloudContoursSummary(c.summary));
      expect(result.ok, `${c.name}: ${result.message}`).toBe(c.valid);
      if (!c.valid) expect(result.path, c.name).toBe(c.path);
    }
  });

  it("refuses an unknown version", () => {
    expect(() => validatePointCloudContoursBody(example(vectors.examples[0]!).body, "9.9.9")).toThrowError(
      /Unsupported point_cloud\.contours body version '9\.9\.9'/,
    );
    expect(() => validatePointCloudContoursSummary({}, "9.9.9")).toThrowError(PointCloudContoursError);
  });

  it.each([Number.NaN, Number.POSITIVE_INFINITY])("refuses a nonfinite local bound: %s", (value) => {
    const body = apply(example("local-1.0.0.json").body, { "spatial/bbox_local/2": value });
    expect(outcome(() => validatePointCloudContoursBody(body))).toMatchObject({
      ok: false,
      path: "spatial/bbox_local/2",
    });
  });

  it("names the unexpected key in its path, and the root as an empty path", () => {
    const inline = apply(structuredClone(example("georeferenced-1.0.0.json").body), { features: [] });
    const refused = outcome(() => validatePointCloudContoursBody(inline));
    expect(refused.path).toBe("features");
    expect(refused.message).toMatch(/^point_cloud\.contours body is invalid at features: /);
    const root = outcome(() => validatePointCloudContoursBody([]));
    expect(root.path).toBe("");
    expect(root.message).toMatch(/invalid at \(root\): /);
  });
});
