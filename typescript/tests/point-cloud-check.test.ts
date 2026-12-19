import { readdirSync, readFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import AjvModule, { type ValidateFunction } from "ajv";
import { describe, expect, it } from "vitest";
import * as sdk from "../src/index.js";
import {
  DEVIATION_HISTOGRAM_BIN_COUNT,
  DEVIATION_HISTOGRAM_BINS_MM,
  DEVIATION_HISTOGRAM_OVERFLOW_ABOVE_INDEX,
  DEVIATION_HISTOGRAM_OVERFLOW_BELOW_INDEX,
  DEVIATION_REPORT_KIND,
  DEVIATION_SCALAR_KIND,
  POINT_CLOUD_CHECK_BODY_SCHEMA_2_0_0,
  POINT_CLOUD_CHECK_SCHEMA,
  POINT_CLOUD_CHECK_SCHEMA_VERSION,
  POINT_CLOUD_CHECK_SCHEMA_VERSIONS,
  POINT_CLOUD_CHECK_SCHEMA_VERSION_2_0_0,
  POINT_CLOUD_CHECK_SCHEMA_VERSION_2_1_0,
  POINT_CLOUD_CHECK_SCHEMA_VERSION_3_0_0,
  PointCloudCheckError,
  deviationHistogramBinIndex,
  validatePointCloudCheckBody,
  validatePointCloudCheckSummary,
} from "../src/point-cloud-check.js";

const Ajv = AjvModule.default ?? AjvModule;
const REPO = resolve(dirname(fileURLToPath(import.meta.url)), "..", "..");
const CANONICAL = join(REPO, "schemas", "result-body", "point_cloud_check.check");

type Body = Record<string, unknown> & { check: { kind: string }; measurements: unknown[] };
type Case = {
  name: string;
  base: string;
  valid: boolean;
  set?: Record<string, unknown>;
  remove?: string[];
  path?: string;
};
type SummaryCase = { name: string; summary: unknown; valid: boolean; path?: string };
type Vectors = { schema: string; body_version?: string; examples: string[]; cases: Case[]; summary_cases: SummaryCase[] };
type SchemaWithBins = { definitions: { histogram_bins_mm: { "const": number[] } } };
type SchemaNode = {
  $id?: string;
  required?: string[];
  properties?: Record<string, SchemaNode>;
  additionalProperties?: unknown;
  definitions?: Record<string, SchemaNode>;
};

const EXAMPLES_3_0_0 = ["scan-to-ifc-3.0.0.json", "absolute-deviation-surfaces-3.0.0.json", "ruler-gap-3.0.0.json"];
/** Keys 3.0.0 defines nowhere: the 2.x statistics, and the file-level counts and rates. */
const STATISTICS = new Set([
  "mean_mm",
  "std_mm",
  "rms_mm",
  "p50_mm",
  "p95_abs_mm",
  "histogram",
  "histogram_bins_mm",
  "face_points",
  "edge_points",
  "vertex_points",
  "p95_abs_deviation_mm",
  "max_abs_deviation_mm",
  "max_deviation_mm",
  "points_total",
  "points_measured",
  "points_checked",
  "points_failed",
  "pass_rate",
  "coverage_share",
  "surfaces_measured",
  "elements_measured",
  "elements_without_points",
  "elements_skipped",
  "duplicates_dropped",
]);

const load = <T>(...parts: string[]): T => JSON.parse(readFileSync(join(CANONICAL, ...parts), "utf8")) as T;
const example = (name: string): Body => load<Body>("examples", name) as Body;
const vectors = load<Vectors>("vectors", "bodies.json");
const vectorFiles = readdirSync(join(CANONICAL, "vectors")).filter((name) => name.endsWith(".json")).sort();

/** Every object of a parsed schema document, depth first. */
function schemaNodes(value: unknown): Record<string, unknown>[] {
  if (Array.isArray(value)) return value.flatMap(schemaNodes);
  if (value === null || typeof value !== "object") return [];
  const node = value as Record<string, unknown>;
  return [node, ...Object.values(node).flatMap(schemaNodes)];
}

/** `path` steps walk objects and arrays; returns the parent container and the last step. */
function parent(body: unknown, path: string): { container: Record<string, unknown> | unknown[]; key: string } {
  const steps = path.split("/");
  let node: unknown = body;
  for (const step of steps.slice(0, -1)) {
    node = Array.isArray(node) ? node[Number(step)] : (node as Record<string, unknown>)[step];
  }
  return { container: node as Record<string, unknown> | unknown[], key: steps.at(-1)! };
}

function apply(body: Body, set?: Record<string, unknown>, remove?: string[]): Body {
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
    if (!(error instanceof PointCloudCheckError)) throw error;
    return { ok: false, path: error.path, message: error.message };
  }
};

const strictValidate: ValidateFunction = new Ajv().compile(POINT_CLOUD_CHECK_BODY_SCHEMA_2_0_0);

describe("point_cloud_check.check embedded schema 2.0.0 (#353)", () => {
  it("equals the canonical file", () => {
    expect(POINT_CLOUD_CHECK_BODY_SCHEMA_2_0_0).toEqual(load("2.0.0.json"));
    expect((POINT_CLOUD_CHECK_BODY_SCHEMA_2_0_0 as { $id: string }).$id).toBe("urn:canvastekk:result-body:point_cloud_check.check:2.0.0");
  });

  it("is a well-formed draft-07 schema that Ajv compiles in strict mode", () => {
    expect(new Ajv().validateSchema(POINT_CLOUD_CHECK_BODY_SCHEMA_2_0_0)).toBe(true);
    expect(strictValidate(example("scan-to-ifc-2.0.0.json"))).toBe(true);
  });

  it("is exported from the package root with its constants", () => {
    expect(sdk.POINT_CLOUD_CHECK_SCHEMA).toBe(POINT_CLOUD_CHECK_SCHEMA);
    expect(sdk.POINT_CLOUD_CHECK_SCHEMA).toBe("point_cloud_check.check");
    expect(sdk.POINT_CLOUD_CHECK_SCHEMA_VERSION_2_0_0).toBe(POINT_CLOUD_CHECK_SCHEMA_VERSION_2_0_0);
    expect(sdk.POINT_CLOUD_CHECK_SCHEMA_VERSION_2_0_0).toBe("2.0.0");
    expect([...POINT_CLOUD_CHECK_SCHEMA_VERSIONS]).toEqual(["2.0.0", "2.1.0", "3.0.0"]);
    expect(POINT_CLOUD_CHECK_SCHEMA_VERSION).toBe(POINT_CLOUD_CHECK_SCHEMA_VERSION_2_0_0);
    expect(sdk.POINT_CLOUD_CHECK_SCHEMA_VERSION).toBe(POINT_CLOUD_CHECK_SCHEMA_VERSION);
    expect(sdk.POINT_CLOUD_CHECK_BODY_SCHEMA_2_0_0).toBe(POINT_CLOUD_CHECK_BODY_SCHEMA_2_0_0);
    expect(sdk.DEVIATION_REPORT_KIND).toBe(DEVIATION_REPORT_KIND);
    expect(DEVIATION_REPORT_KIND).toBe("deviation-report");
    expect(sdk.DEVIATION_SCALAR_KIND).toBe(DEVIATION_SCALAR_KIND);
    expect(DEVIATION_SCALAR_KIND).toBe("deviation-scalar");
    expect(sdk.DEVIATION_HISTOGRAM_BINS_MM).toBe(DEVIATION_HISTOGRAM_BINS_MM);
    expect(sdk.DEVIATION_HISTOGRAM_BIN_COUNT).toBe(DEVIATION_HISTOGRAM_BIN_COUNT);
    expect(sdk.DEVIATION_HISTOGRAM_OVERFLOW_BELOW_INDEX).toBe(DEVIATION_HISTOGRAM_OVERFLOW_BELOW_INDEX);
    expect(sdk.DEVIATION_HISTOGRAM_OVERFLOW_ABOVE_INDEX).toBe(DEVIATION_HISTOGRAM_OVERFLOW_ABOVE_INDEX);
    expect(sdk.PointCloudCheckError).toBe(PointCloudCheckError);
    expect(sdk.validatePointCloudCheckBody).toBe(validatePointCloudCheckBody);
    expect(sdk.validatePointCloudCheckSummary).toBe(validatePointCloudCheckSummary);
    expect(sdk.deviationHistogramBinIndex).toBe(deviationHistogramBinIndex);
  });
});

describe("point_cloud_check.check embedded schema 2.1.0", () => {
  it("is exported from the package root and matches the strict Ajv schema", () => {
    expect(sdk.POINT_CLOUD_CHECK_SCHEMA_VERSION_2_1_0).toBe(POINT_CLOUD_CHECK_SCHEMA_VERSION_2_1_0);
    expect(sdk.POINT_CLOUD_CHECK_BODY_SCHEMA_2_1_0).toEqual(load("2.1.0.json"));
    const validate = new Ajv().compile(sdk.POINT_CLOUD_CHECK_BODY_SCHEMA_2_1_0);
    expect(validate(example("scan-to-ifc-2.0.0.json"))).toBe(true);
  });

  it.each(vectors.examples)("accepts the 2.0.0 example %s", (name) => {
    expect(() => validatePointCloudCheckBody(example(name), "2.1.0")).not.toThrow();
  });

  it("keeps the header summary contract", () => {
    const { summary } = vectors.summary_cases[0]!;
    expect(() => validatePointCloudCheckSummary(summary, "2.1.0")).not.toThrow();
  });

  it.each([
    ["2.0.0", "laz", false],
    ["2.1.0", "las", true],
    ["2.1.0", "laz", true],
    ["2.1.0", "copc", true],
    ["2.1.0", "ply", false],
  ] as const)("validates %s result-layer format %s (valid: %s)", (version, format, valid) => {
    const body = apply(example("scan-to-ifc-2.0.0.json"), { "files/0/format": format });
    const validateSchema = new Ajv().compile(load<object>(`${version}.json`));
    expect(validateSchema(body)).toBe(valid);
    const result = outcome(() => validatePointCloudCheckBody(body, version));
    expect(result.ok, result.message).toBe(valid);
    expect(result.path).toBe(valid ? null : "files/0/format");
  });
});

describe("point_cloud_check.check embedded schema 3.0.0 (#419)", () => {
  const schema = sdk.POINT_CLOUD_CHECK_BODY_SCHEMA_3_0_0 as SchemaNode;

  it("equals the canonical file", () => {
    expect(schema).toEqual(load("3.0.0.json"));
    expect(schema.$id).toBe("urn:canvastekk:result-body:point_cloud_check.check:3.0.0");
  });

  it("is a well-formed draft-07 schema that Ajv compiles in strict mode", () => {
    expect(new Ajv().validateSchema(schema)).toBe(true);
    expect(new Ajv().compile(schema)(example("ruler-gap-3.0.0.json"))).toBe(true);
  });

  it("requires exactly the core, and no object closes", () => {
    const definitions = schema.definitions ?? {};
    expect(schema.required).toEqual(["check", "files"]);
    expect(definitions.check?.required).toEqual(["id", "label", "short_label", "scalar_field", "unit"]);
    expect(definitions.measurement?.required).toEqual(["check", "subject_id", "kind", "points", "max_abs_mm"]);
    expect(definitions.file?.required).toEqual(["role", "check_id", "file_name", "format"]);
    expect(definitions.file?.properties?.format).toMatchObject({ enum: ["las", "laz", "copc"] });
    expect(definitions.summary?.required).toEqual(["check_id", "label", "short_label", "scalar_field"]);
    expect(Object.keys(schema.properties ?? {})).toEqual(expect.arrayContaining(["check", "files", "measurements"]));
    expect(Object.keys(definitions.check?.properties ?? {})).toEqual(
      expect.arrayContaining(["kind", "sign", "reference", "color"]),
    );
    for (const node of schemaNodes(schema)) expect(node.additionalProperties, JSON.stringify(node)).not.toBe(false);
  });

  it("defines no statistic anywhere", () => {
    expect(STATISTICS.intersection(new Set(Object.keys(schema.definitions ?? {})))).toEqual(new Set());
    for (const node of schemaNodes(schema)) {
      expect(STATISTICS.intersection(new Set(Object.keys(node.properties ?? {}))), JSON.stringify(node.properties)).toEqual(
        new Set(),
      );
    }
  });

  it("is exported from the package root with its constant, and the default stays 2.0.0", () => {
    expect(sdk.POINT_CLOUD_CHECK_SCHEMA_VERSION_3_0_0).toBe(POINT_CLOUD_CHECK_SCHEMA_VERSION_3_0_0);
    expect(POINT_CLOUD_CHECK_SCHEMA_VERSION_3_0_0).toBe("3.0.0");
    expect(sdk.POINT_CLOUD_CHECK_BODY_SCHEMA_3_0_0).toBe(schema);
    expect(POINT_CLOUD_CHECK_SCHEMA_VERSION).toBe(POINT_CLOUD_CHECK_SCHEMA_VERSION_2_0_0);
  });
});

describe("point_cloud_check.check 3.0.0 contract in TypeScript (#419)", () => {
  it("ships the 3.0.0 vectors", () => {
    expect(vectorFiles).toContain("bodies-3.0.0.json");
    expect(load<Vectors>("vectors", "bodies-3.0.0.json").body_version).toBe("3.0.0");
  });

  it.each(EXAMPLES_3_0_0)("accepts the example %s", (name) => {
    expect(() => validatePointCloudCheckBody(example(name), "3.0.0")).not.toThrow();
  });

  it("shows the three checks in its examples", () => {
    const report = example("scan-to-ifc-3.0.0.json");
    expect(report.measurements[0]).toMatchObject({ points: 12480, max_abs_mm: 12.7, actual: 12.7 });
    expect(report.measurements[0]).not.toHaveProperty("extra");
    expect(report).not.toHaveProperty("histogram");
    const surfaces = example("absolute-deviation-surfaces-3.0.0.json");
    for (const row of surfaces.measurements) {
      expect(row).toMatchObject({ check: "surface_deviation" });
      expect(row).toHaveProperty("area_m2");
    }
    const core = example("ruler-gap-3.0.0.json");
    expect(Object.keys(core.check)).toEqual(["id", "label", "short_label", "scalar_field", "unit"]);
    expect(Object.keys(core)).toEqual(["check", "measurements", "files"]);
    expect(core.files).toMatchObject([{ format: "laz" }]);
  });

  it("accepts a body with only the required core", () => {
    const core = {
      check: { id: "ruler-gap", label: "Ruler Gap", short_label: "Ruler Gap", scalar_field: "deviation_mm", unit: "mm" },
      measurements: [{ check: "surface_deviation", subject_id: "Ruler strip", kind: "observation", points: 4, max_abs_mm: 0 }],
      files: [{ role: "result-layer", check_id: "ruler-gap", file_name: "ruler-gap.laz", format: "laz" }],
    };
    expect(() => validatePointCloudCheckBody(core, "3.0.0")).not.toThrow();
    const { check, files } = core;
    expect(() => validatePointCloudCheckBody({ check, files }, "3.0.0")).not.toThrow();
  });

  it("accepts extra keys at every level", () => {
    const body = apply(example("ruler-gap-3.0.0.json"), {
      producer: { node: "ruler-gap", version: "2.0.0" },
      "check/display_order": 3,
      "files/0/storage": "standard",
      "measurements/0/note": "measured along the ruler",
    });
    expect(() => validatePointCloudCheckBody(body, "3.0.0")).not.toThrow();
  });

  it.each<{ name: string; set?: Record<string, unknown>; remove?: string[]; path: string }>([
    { name: "missing files", remove: ["files"], path: "files" },
    { name: "a measurement without points", remove: ["measurements/0/points"], path: "measurements/0/points" },
    {
      name: "a measurement without max_abs_mm",
      remove: ["measurements/0/max_abs_mm"],
      path: "measurements/0/max_abs_mm",
    },
    { name: "a format outside the enum", set: { "files/0/format": "ply" }, path: "files/0/format" },
  ])("refuses $name at $path", ({ set, remove, path }) => {
    const result = outcome(() => validatePointCloudCheckBody(apply(example("ruler-gap-3.0.0.json"), set, remove), "3.0.0"));
    expect(result).toMatchObject({ ok: false, path });
  });

  it("requires actual to equal max_abs_mm when present", () => {
    const equal = apply(example("ruler-gap-3.0.0.json"), { "measurements/0/actual": 0 });
    expect(() => validatePointCloudCheckBody(equal, "3.0.0")).not.toThrow();
    const differing = apply(example("ruler-gap-3.0.0.json"), { "measurements/0/actual": 0.5 });
    const result = outcome(() => validatePointCloudCheckBody(differing, "3.0.0"));
    expect(result).toMatchObject({ ok: false, path: "measurements/0/actual", message: expect.stringContaining("actual must equal max_abs_mm") });
  });

  it("is not additive with 2.x", () => {
    // A 2.x row lacks both row-level keys. The two stacks name a different one of two missing
    // required keys first (jsonschema: schema order; Ajv with allErrors: sorted paths), so the
    // assertion names the pair.
    const twoXBody = outcome(() => validatePointCloudCheckBody(example("scan-to-ifc-2.0.0.json"), "3.0.0"));
    expect(twoXBody.ok).toBe(false);
    expect(["measurements/0/points", "measurements/0/max_abs_mm"]).toContain(twoXBody.path);
    for (const version of ["2.0.0", "2.1.0"]) {
      expect(outcome(() => validatePointCloudCheckBody(example("ruler-gap-3.0.0.json"), version)), version).toMatchObject({
        ok: false,
        path: "check/kind",
      });
    }
  });

  it("validates the summary core and an optional verdict", () => {
    const summary = { check_id: "ruler-gap", label: "Ruler Gap", short_label: "Ruler Gap", scalar_field: "deviation_mm" };
    expect(() => validatePointCloudCheckSummary(summary, "3.0.0")).not.toThrow();
    expect(() => validatePointCloudCheckSummary({ ...summary, verdict: "PASS", run_label: "S3-EL-01" }, "3.0.0")).not.toThrow();
    const { scalar_field: _field, ...withoutField } = summary;
    expect(outcome(() => validatePointCloudCheckSummary(withoutField, "3.0.0"))).toMatchObject({ ok: false, path: "scalar_field" });
  });
});

describe("shared histogram bins", () => {
  it("are the schema's constant edges", () => {
    const edges = load<SchemaWithBins>("2.0.0.json").definitions.histogram_bins_mm["const"];
    expect([...DEVIATION_HISTOGRAM_BINS_MM]).toEqual(edges);
    expect(edges).toHaveLength(501);
    expect(DEVIATION_HISTOGRAM_BIN_COUNT).toBe(500);
    expect(DEVIATION_HISTOGRAM_OVERFLOW_BELOW_INDEX).toBe(500);
    expect(DEVIATION_HISTOGRAM_OVERFLOW_ABOVE_INDEX).toBe(501);
    // 0.5 mm wide from -10 to +10, 1 mm wide to +-50, 5 mm wide to +-1000.
    const widths = (from: number, to: number) => edges.slice(from, to).map((edge, i) => edge - edges[from + i - 1]!);
    expect(new Set(widths(231, 271))).toEqual(new Set([0.5]));
    expect(new Set(widths(272, 311))).toEqual(new Set([1]));
    expect(new Set(widths(312, 501))).toEqual(new Set([5]));
    expect(new Set(widths(1, 231))).toEqual(new Set([5, 1]));
    expect(edges.slice(230, 233)).toEqual([-10, -9.5, -9]);
    expect(edges.slice(270, 273)).toEqual([10, 11, 12]);
    expect(edges.slice(310, 313)).toEqual([50, 55, 60]);
    expect([edges[0], edges.at(-1)]).toEqual([-1000, 1000]);
  });

  it.each([
    [-1000.5, 500],
    [-1000, 0],
    [-10, 230],
    [-0.5, 249],
    [0, 250],
    [0.49, 250],
    [0.5, 251],
    [3, 256],
    [9.999, 269],
    [10, 270],
    [999.9, 499],
    [1000, 501],
    [2500, 501],
  ] as const)("map %s mm to bin %s", (value, index) => {
    expect(deviationHistogramBinIndex(value)).toBe(index);
  });

  it("returns null for a value that is not finite", () => {
    expect(deviationHistogramBinIndex(Number.NaN)).toBeNull();
    expect(deviationHistogramBinIndex(Number.POSITIVE_INFINITY)).toBeNull();
  });
});

describe("point_cloud_check.check examples and vectors in TypeScript", () => {
  it.each(vectors.examples)("accepts the example %s", (name) => {
    expect(() => validatePointCloudCheckBody(example(name))).not.toThrow();
    expect(strictValidate(example(name))).toBe(true);
  });

  it("accepts the Ruler Gap LAZ example only from 2.1.0", () => {
    const body = example("ruler-gap-2.1.0.json");
    expect(body.check).toMatchObject({ reference: "user-surface" });
    expect(body.files).toMatchObject([{ check_id: "ruler-gap", format: "laz" }]);
    expect(() => validatePointCloudCheckBody(body, "2.1.0")).not.toThrow();
    const result = outcome(() => validatePointCloudCheckBody(body, "2.0.0"));
    expect(result).toMatchObject({ ok: false, path: "files/0/format" });
  });

  it("ships both versions of the vectors", () => {
    expect(vectorFiles).toEqual(expect.arrayContaining(["bodies.json", "bodies-2.1.0.json"]));
    expect(load<Vectors>("vectors", "bodies-2.1.0.json").body_version).toBe("2.1.0");
  });

  describe.each(vectorFiles)("shared vectors: %s", (name) => {
    const cases = load<Vectors>("vectors", name);
    const version = cases.body_version ?? POINT_CLOUD_CHECK_SCHEMA_VERSION_2_0_0;

    it("runs every body vector and is refused at the named path", () => {
      expect(cases.schema).toBe("point-cloud-check-bodies/v1");
      const names = cases.cases.map((c) => c.name);
      expect(new Set(names).size).toBe(names.length);
      if (name === "bodies.json") {
        for (const required of ["per_point_deviations_in_extra", "scalar_scan_file_ids", "old_path_without_verdict"]) {
          expect(names).toContain(required);
        }
      }
      if (name === "bodies-3.0.0.json") {
        expect(cases.body_version).toBe("3.0.0");
        for (const required of [
          "missing_files",
          "measurement_without_points",
          "measurement_without_max_abs_mm",
          "unknown_result_layer_format",
        ]) {
          expect(names).toContain(required);
        }
        // No case has a statistics field as its subject: 3.0.0 defines none.
        for (const c of cases.cases) {
          for (const path of [...Object.keys(c.set ?? {}), ...(c.remove ?? [])]) {
            expect(STATISTICS.has(path.split("/").at(-1)!), `${c.name}: ${path}`).toBe(false);
          }
        }
      }
      for (const c of cases.cases) {
        const body = apply(example(c.base), c.set, c.remove);
        const result = outcome(() => validatePointCloudCheckBody(body, version));
        expect(result.ok, `${c.name}: ${result.message}`).toBe(c.valid);
        if (!c.valid) expect(result.path, c.name).toBe(c.path);
      }
    });

    it("runs every summary vector", () => {
      for (const c of cases.summary_cases) {
        const result = outcome(() => validatePointCloudCheckSummary(c.summary, version));
        expect(result.ok, `${c.name}: ${result.message}`).toBe(c.valid);
        if (!c.valid) expect(result.path, c.name).toBe(c.path);
      }
    });
  });

  it("refuses an unknown version", () => {
    expect(() => validatePointCloudCheckBody(example(vectors.examples[0]!), "9.9.9")).toThrowError(/Unsupported point_cloud_check.check body version '9.9.9'/);
    const { summary } = vectors.summary_cases[0]!;
    expect(() => validatePointCloudCheckSummary(summary, "9.9.9")).toThrowError(
      /Unsupported point_cloud_check\.check body version '9\.9\.9'/,
    );
  });

  it("names the unexpected key in its path", () => {
    const body = apply(structuredClone(example("scan-to-ifc-2.0.0.json")), { "measurements/0/extra/deviation_mm": [0.1, 0.2] });
    const result = outcome(() => validatePointCloudCheckBody(body));
    expect(result.path).toBe("measurements/0/extra/deviation_mm");
    expect(result.message).toMatch(/invalid at measurements\/0\/extra\/deviation_mm/);
    expect(new PointCloudCheckError("x").path).toBeNull();
  });
});
