import { mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import AjvModule, { type ValidateFunction } from "ajv";
import { describe, expect, it } from "vitest";
import * as sdk from "../src/index.js";
import { canonicalJson, writeCanonicalJson } from "../src/canonical-json.js";
import {
  EXCLUDED_ALIGNMENT_REASON,
  FEDERATION_HEADER_SCHEMA_1_0_0,
  FEDERATION_HEADER_VERSION,
  FEDERATION_HEADER_VERSIONS,
  FEDERATION_SCHEMAS,
  FEDERATION_SCHEMA_VERSION,
  IFC_CLASH_SCHEMA,
  IFC_CLASH_SCHEMA_1_0_0,
  IFC_ELEMENT_INDEX_SCHEMA,
  IFC_ELEMENT_INDEX_SCHEMA_1_0_0,
  IFC_GEOMETRY_DIFF_SCHEMA,
  IFC_GEOMETRY_DIFF_SCHEMA_1_0_0,
  IFC_IDENTITY_MATCHES_SCHEMA,
  IFC_IDENTITY_MATCHES_SCHEMA_1_0_0,
  IFC_MERGE_PLAN_SCHEMA,
  IFC_MERGE_PLAN_SCHEMA_1_0_0,
  IFC_PREFLIGHT_SCHEMA,
  IFC_PREFLIGHT_SCHEMA_1_0_0,
  IFC_PROPERTY_DIFF_SCHEMA,
  IFC_PROPERTY_DIFF_SCHEMA_1_0_0,
  IFC_RECONCILIATION_SCHEMA,
  IFC_RECONCILIATION_SCHEMA_1_0_0,
  RENAME_ACTION,
  FederationSchemaError,
  readFederationDocument,
  validateFederationDocument,
  validateFederationHeader,
} from "../src/federation.js";

const Ajv = AjvModule.default ?? AjvModule;
const REPO = resolve(dirname(fileURLToPath(import.meta.url)), "..", "..");
const CANONICAL = join(REPO, "schemas", "federation");
const PACKAGED = join(REPO, "python", "canvastekk_workflow_sdk", "data", "schemas", "federation");
const SRC = join(REPO, "typescript", "src");
const LABELS = [
  IFC_PREFLIGHT_SCHEMA,
  IFC_IDENTITY_MATCHES_SCHEMA,
  IFC_MERGE_PLAN_SCHEMA,
  IFC_PROPERTY_DIFF_SCHEMA,
  IFC_GEOMETRY_DIFF_SCHEMA,
  IFC_CLASH_SCHEMA,
  IFC_ELEMENT_INDEX_SCHEMA,
  IFC_RECONCILIATION_SCHEMA,
];
const EMBEDDED: Record<string, Readonly<Record<string, unknown>>> = {
  header: FEDERATION_HEADER_SCHEMA_1_0_0,
  [IFC_PREFLIGHT_SCHEMA]: IFC_PREFLIGHT_SCHEMA_1_0_0,
  [IFC_IDENTITY_MATCHES_SCHEMA]: IFC_IDENTITY_MATCHES_SCHEMA_1_0_0,
  [IFC_MERGE_PLAN_SCHEMA]: IFC_MERGE_PLAN_SCHEMA_1_0_0,
  [IFC_PROPERTY_DIFF_SCHEMA]: IFC_PROPERTY_DIFF_SCHEMA_1_0_0,
  [IFC_GEOMETRY_DIFF_SCHEMA]: IFC_GEOMETRY_DIFF_SCHEMA_1_0_0,
  [IFC_CLASH_SCHEMA]: IFC_CLASH_SCHEMA_1_0_0,
  [IFC_ELEMENT_INDEX_SCHEMA]: IFC_ELEMENT_INDEX_SCHEMA_1_0_0,
  [IFC_RECONCILIATION_SCHEMA]: IFC_RECONCILIATION_SCHEMA_1_0_0,
};

type Json = null | boolean | number | string | Json[] | { [key: string]: Json };
type Case = {
  name: string;
  bases?: string[];
  set?: Record<string, Json>;
  remove?: string[];
  reverse?: string[];
  copy_to_end?: string;
  path?: string;
};
type Vectors = { schema: string; bases: Record<string, Json>; cases: Case[] };
type FileEntry = { priority: number; file_id: number | string; sha256: string };
type Document = {
  header: { schema: string; files: FileEntry[]; frame: { files: { alignment: unknown; alignment_reason: string }[] } };
  units: { unit_id: string; scope: string }[];
};

const load = <T>(...parts: string[]): T => JSON.parse(readFileSync(join(CANONICAL, ...parts), "utf8")) as T;
const vectors = load<Vectors>("vectors", "header.json");
const RUNS = vectors.cases.flatMap((testCase) => (testCase.bases ?? LABELS).map((label) => ({ testCase, label })));

// --- the vectors runner (the Python suite runs the same cases) ------------------------------------

const clone = <T>(value: T): T => structuredClone(value);

function unitIndex(document: Json, token: string): number {
  const units = (document as Document).units;
  if (token === "@first") return 0;
  if (token === "@last") return units.length - 1;
  return units.findIndex((unit) => unit.scope === token.slice(1));
}

const resolvePath = (document: Json, path: string): string =>
  path.split("/").map((step) => (step.startsWith("@") ? String(unitIndex(document, step)) : step)).join("/");

function parent(body: Json, path: string): { container: Json; key: string } {
  let node = body;
  const steps = path.split("/");
  for (const step of steps.slice(0, -1)) node = Array.isArray(node) ? node[Number(step)] : (node as Record<string, Json>)[step];
  return { container: node, key: steps.at(-1)! };
}

function apply(base: Json, testCase: Case): Json {
  const document = clone(base);
  for (const [path, value] of Object.entries(testCase.set ?? {})) {
    const { container, key } = parent(document, resolvePath(base, path));
    if (Array.isArray(container)) {
      const index = Number(key);
      if (index === container.length) container.push(value);
      else container[index] = value;
    } else {
      (container as Record<string, Json>)[key] = value;
    }
  }
  for (const path of testCase.remove ?? []) {
    const { container, key } = parent(document, resolvePath(base, path));
    if (Array.isArray(container)) container.splice(Number(key), 1);
    else delete (container as Record<string, Json>)[key];
  }
  for (const path of testCase.reverse ?? []) {
    const { container, key } = parent(document, path);
    (container as Record<string, Json[]>)[key].reverse();
  }
  if (testCase.copy_to_end) {
    const { container, key } = parent(document, testCase.copy_to_end);
    (container as Json[]).push(clone((container as Json[])[Number(key)]));
  }
  return document;
}

const outcome = (run: () => void): { ok: boolean; path: string | null; message: string } => {
  try {
    run();
    return { ok: true, path: null, message: "" };
  } catch (error) {
    if (!(error instanceof FederationSchemaError)) throw error;
    return { ok: false, path: error.path, message: error.message };
  }
};

// --- schema authoring rules -------------------------------------------------------------------------

const KEYWORDS = new Set(["items", "not", "if", "then", "else", "allOf", "anyOf", "oneOf", "additionalProperties", "properties", "definitions"]);
const NARROWING = new Set(["if", "then", "else", "not", "allOf", "anyOf", "oneOf"]);

function* walk(node: unknown, trail: string[] = []): Generator<[unknown, string[]]> {
  yield [node, trail];
  if (node && typeof node === "object" && !Array.isArray(node)) {
    for (const [key, value] of Object.entries(node)) yield* walk(value, [...trail, key]);
  } else if (Array.isArray(node)) {
    for (const [index, value] of node.entries()) yield* walk(value, [...trail, String(index)]);
  }
}

function* numberMembers(node: unknown, name = ""): Generator<string> {
  if (node && typeof node === "object" && !Array.isArray(node)) {
    const record = node as Record<string, unknown>;
    if (record.type === "number") yield name;
    for (const [key, value] of Object.entries(record)) yield* numberMembers(value, KEYWORDS.has(key) ? name : key);
  } else if (Array.isArray(node)) {
    for (const value of node) yield* numberMembers(value, name);
  }
}

describe("federation schemas (#372)", () => {
  it.each([...LABELS, "header"])("ships %s as a byte-identical copy of the Python package's file", (label) => {
    const embedded = readFileSync(join(SRC, `federation-${label}-1.0.0.json`));
    expect(embedded.equals(readFileSync(join(CANONICAL, label, "1.0.0.json")))).toBe(true);
    expect(embedded.equals(readFileSync(join(PACKAGED, label, "1.0.0.json")))).toBe(true);
    expect(EMBEDDED[label]).toEqual(JSON.parse(embedded.toString("utf8")));
  });

  it("names every shipped schema in its constants", () => {
    expect(FEDERATION_HEADER_VERSION).toBe(FEDERATION_SCHEMA_VERSION);
    expect(FEDERATION_HEADER_VERSION).toBe("1.0.0");
    expect([...FEDERATION_HEADER_VERSIONS]).toEqual(["1.0.0"]);
    expect(FEDERATION_SCHEMAS).toEqual({
      [IFC_PREFLIGHT_SCHEMA]: ["1.0.0"],
      [IFC_IDENTITY_MATCHES_SCHEMA]: ["1.0.0"],
      [IFC_MERGE_PLAN_SCHEMA]: ["1.0.0"],
      [IFC_PROPERTY_DIFF_SCHEMA]: ["1.0.0"],
      [IFC_GEOMETRY_DIFF_SCHEMA]: ["1.0.0"],
      [IFC_CLASH_SCHEMA]: ["1.0.0"],
      [IFC_ELEMENT_INDEX_SCHEMA]: ["1.0.0"],
      [IFC_RECONCILIATION_SCHEMA]: ["1.0.0"],
    });
    expect(Object.isFrozen(FEDERATION_SCHEMAS)).toBe(true);
    expect(EXCLUDED_ALIGNMENT_REASON).toBe("crs_mismatch");
    expect(RENAME_ACTION).toBe("rename");
    expect(Object.keys(vectors.bases).sort()).toEqual([...LABELS].sort());
  });

  it.each(LABELS)("embeds the shared definitions unchanged in %s", (label) => {
    const schema = EMBEDDED[label];
    const header = FEDERATION_HEADER_SCHEMA_1_0_0;
    expect(schema.$id).toBe(`urn:canvastekk:federation:${label}:1.0.0`);
    expect(schema.properties).toEqual({ header: { $ref: "#/definitions/header" }, units: expect.any(Object) });
    expect(header.properties).toEqual({ header: { $ref: "#/definitions/header" } });
    for (const [name, definition] of Object.entries(header.definitions as Record<string, unknown>)) {
      expect((schema.definitions as Record<string, unknown>)[name]).toEqual(definition);
    }
    expect(Object.keys(header.definitions as Record<string, unknown>)).toHaveLength(15);
  });

  it.each([...LABELS, "header"])("compiles %s in Ajv strict mode with no warning", (label) => {
    const warnings: string[] = [];
    const warn = console.warn;
    console.warn = (...args: unknown[]) => warnings.push(args.join(" "));
    try {
      const schema = structuredClone(EMBEDDED[label]) as Record<string, unknown>;
      delete schema.$id;
      const validate: ValidateFunction = new Ajv({ allErrors: true }).compile(schema);
      expect(typeof validate).toBe("function");
      expect(new Ajv({ strict: false }).validateSchema(EMBEDDED[label])).toBe(true);
    } finally {
      console.warn = warn;
    }
    expect(warnings).toEqual([]);
  });

  it.each(LABELS)("closes every object that shapes a document in %s", (label) => {
    const open: string[] = [];
    for (const [node, trail] of walk(EMBEDDED[label])) {
      const record = node as Record<string, unknown>;
      if (record && record.type === "object" && "properties" in record && !trail.some((step) => NARROWING.has(step))) {
        if (record.additionalProperties !== false) open.push(trail.join("/"));
      }
    }
    expect(open).toEqual([]);
  });

  it.each(LABELS)("rounds numbers in %s by unit suffix unless declared unrounded", (label) => {
    const suffixes = new Set(["mm", "m", "m2", "m3"]);
    // Generic property values keep their original precision regardless of the property's unit.
    const unrounded = new Set([
      "unit_scale", "rotation", "aabb_iou", "overlap_ratio", "rotation_rad", "property_value", "obb_axes", "principal_axis",
    ]);
    const members = new Set(numberMembers(EMBEDDED[label].definitions));
    expect(members.size).toBeGreaterThan(0);
    const outside = [...members].filter((member) => {
      const index = member.lastIndexOf("_");
      return !suffixes.has(index === -1 ? "" : member.slice(index + 1)) && !unrounded.has(member);
    });
    expect(outside).toEqual([]);
  });

  it("refuses an unknown label or version", () => {
    for (const run of [
      () => validateFederationDocument({}, "ifc.nope"),
      () => validateFederationDocument(vectors.bases[IFC_PREFLIGHT_SCHEMA], IFC_PREFLIGHT_SCHEMA, "9.9.9"),
      () => validateFederationHeader({}, "9.9.9"),
      () => readFederationDocument("unused.json", "ifc.nope"),
    ]) {
      expect(outcome(run).message).toMatch(/^Unsupported federation /);
    }
    expect(new FederationSchemaError("x").path).toBeNull();
  });
});

describe("the header fixtures in TypeScript (AC3)", () => {
  it.each(Object.entries(vectors.bases))("accepts the %s base and refuses it under another label", (label, base) => {
    expect(outcome(() => validateFederationDocument(base, label)).ok).toBe(true);
    expect(outcome(() => validateFederationHeader((base as Document).header)).ok).toBe(true);
    for (const other of LABELS) {
      if (other !== label) {
        const result = outcome(() => validateFederationDocument(base, other));
        expect(result.ok, `${label} read as ${other}`).toBe(false);
        expect(result.path, `${label} read as ${other}`).toBe("header/schema");
      }
    }
  });

  it.each(RUNS)("judges $testCase.name for $label as the vector says", ({ testCase, label }) => {
    const base = vectors.bases[label];
    const result = outcome(() => validateFederationDocument(apply(base, testCase), label));
    const expected = testCase.path;
    if (expected !== undefined) {
      expect(result.ok, `${testCase.name}: ${result.message}`).toBe(false);
      expect(result.path, testCase.name).toBe(resolvePath(base, expected));
    } else {
      expect(result, testCase.name).toEqual({ ok: true, path: null, message: "" });
    }
  });

  it("runs every rule and every schema", () => {
    const cases = new Map(vectors.cases.map((testCase) => [testCase.name, testCase]));
    for (const name of [
      "priority_out_of_order",
      "file_id_listed_twice",
      "frame_alignments_not_parallel_to_files",
      "excluded_file_keeps_its_alignment",
      "aligned_file_has_no_alignment",
      "units_not_in_rising_order",
      "unit_listed_twice",
      "unit_names_a_file_beyond_the_header",
      "unit_step_disagrees_with_unit_id",
      "across_unit_names_a_file_not_earlier",
      "renamed_copy_without_a_new_global_id",
      "new_global_id_on_a_copy_that_is_not_renamed",
      "excluded_file_with_a_decision",
      "sha256_with_a_trailing_newline",
      "unit_id_with_a_trailing_newline",
      "global_id_with_a_trailing_newline",
      "reconciliation_model_global_id_listed_twice",
      "reconciliation_dropped_copy_in_the_model",
      "reconciliation_renamed_copy_left_out_of_the_model",
      "reconciliation_unit_with_a_tile_suffix",
      "clash_across_with_wrong_earlier_source",
      "clash_within_with_different_source",
      "element_index_open_mesh_with_volume",
      "element_index_reserved_units_in_geometry",
    ]) {
      expect(cases.get(name), name).toHaveProperty("path");
    }
    expect(cases.get("priority_out_of_order")).not.toHaveProperty("bases");
    expect(RUNS).toHaveLength(424);
  });
});

describe("the rules a schema cannot state, and the reader", () => {
  it("does not let a pattern match a string that ends in a newline", () => {
    const base = clone(vectors.bases[IFC_PREFLIGHT_SCHEMA]) as Document;
    base.header.files[0] = { priority: 0, file_id: 4101, sha256: `${"a".repeat(64)}\n` };
    expect(outcome(() => validateFederationDocument(base, IFC_PREFLIGHT_SCHEMA)).path).toBe("header/files/0/sha256");
    expect(outcome(() => validateFederationHeader(base.header)).path).toBe("header/files/0/sha256");
  });

  it("names a header rule's path inside the document", () => {
    const base = clone(vectors.bases[IFC_MERGE_PLAN_SCHEMA]) as Document;
    base.header.files[1] = { ...base.header.files[1], priority: 0 };
    expect(outcome(() => validateFederationDocument(base, IFC_MERGE_PLAN_SCHEMA)).path).toBe("header/files/1/priority");
    expect(outcome(() => validateFederationHeader(base.header)).path).toBe("header/files/1/priority");
    const short = clone(vectors.bases[IFC_MERGE_PLAN_SCHEMA]) as Document;
    short.header.frame.files.pop();
    expect(outcome(() => validateFederationHeader(short.header)).path).toBe("header/frame/files");
    const unaligned = clone(vectors.bases[IFC_MERGE_PLAN_SCHEMA]) as Document;
    unaligned.header.frame.files[0] = { ...unaligned.header.frame.files[0], alignment: null };
    expect(outcome(() => validateFederationHeader(unaligned.header)).path).toBe("header/frame/files/0/alignment");
  });

  it("names the second copy that lists a model_global_id, as the Python SDK does", () => {
    // Every GlobalId of the built model belongs to one source copy: the rule names the later copy, never the first.
    const held = clone(vectors.bases[IFC_RECONCILIATION_SCHEMA]) as Document & {
      units: { copies: { model_global_id?: string }[] }[];
    };
    held.units[2]!.copies[2]!.model_global_id = "3ZkQwErTyUiOpAsDfGh_jK"; // the unified copy the model does not hold
    expect(outcome(() => validateFederationDocument(held, IFC_RECONCILIATION_SCHEMA)).ok).toBe(true);
    held.units[1]!.copies[0]!.model_global_id = held.units[0]!.copies[0]!.model_global_id;
    const refused = outcome(() => validateFederationDocument(held, IFC_RECONCILIATION_SCHEMA));
    expect(refused.ok).toBe(false);
    expect(refused.path).toBe("units/1/copies/0/model_global_id");
    expect(refused.message).toBe(
      'federation document is invalid at units/1/copies/0/model_global_id: model_global_id "3S1w52o6yaCizPjUg44o0x" is listed twice; ' +
        "every GlobalId in the built model belongs to one source copy",
    );
  });

  it("reads the canonical reconciliation vector as a valid reconciliation", () => {
    const canonical = JSON.parse(readFileSync(join(CANONICAL, "vectors", "canonical.json"), "utf8")) as {
      cases: { name: string; document: unknown; expected: string }[];
    };
    const vector = canonical.cases.find(({ name }) => name === "reconciliation_sorts_units_and_rounds_only_the_frame")!;
    const root = mkdtempSync(join(tmpdir(), "federation-reconciliation-"));
    const target = join(root, "reconciliation.json");
    writeCanonicalJson(target, vector.document);
    expect(readFileSync(target, "utf8")).toBe(vector.expected);
    const read = readFederationDocument(target, IFC_RECONCILIATION_SCHEMA) as unknown as Document & {
      units: { copies: { action: string; model_global_id?: string }[] }[];
    };
    expect(read.units.flatMap((unit) => unit.copies.map((copy) => [copy.action, copy.model_global_id ?? null]))).toEqual([
      ["keep", "3S1w52o6yaCizPjUg44o0x"],
      ["rename", "2rB2ZbG1jF7wQm0YtQZxSL"],
      ["drop", null],
      ["rename", "0WNn1wHpjxN3cl6U7ivD5y"],
    ]);
  });

  it("reports a document that is not an object at the root, as the Python SDK does", () => {
    for (const label of LABELS) {
      const result = outcome(() => validateFederationDocument([], label));
      expect(result.path, label).toBe("(root)");
      expect(result.message.startsWith(`${label} document is invalid at (root): `), label).toBe(true);
    }
    expect(outcome(() => validateFederationHeader([])).path).toBe("header");
  });

  it("reads what the writer wrote, byte for byte", () => {
    const root = mkdtempSync(join(tmpdir(), "federation-"));
    for (const [label, base] of Object.entries(vectors.bases)) {
      const document = clone(base) as Document;
      document.units.reverse();
      const target = join(root, `${label}.json`);
      writeCanonicalJson(target, document);
      const read = readFederationDocument(target, label);
      expect(read, label).toEqual(base);
      expect(canonicalJson(read)).toBe(readFileSync(target, "utf8"));
      expect(canonicalJson(read)).toBe(canonicalJson(base));
    }
    expect(readFederationDocument(join(root, `${LABELS[0]}.json`), LABELS[0]).header.schema).toBe(LABELS[0]);
  });

  it("refuses what is not JSON or not valid, and lets a missing file be a file error", () => {
    const root = mkdtempSync(join(tmpdir(), "federation-"));
    for (const text of ['{"header": NaN}', '{"header": Infinity}', "{not json"]) {
      const target = join(root, "bad.json");
      writeFileSync(target, text, "utf8");
      const result = outcome(() => readFederationDocument(target, IFC_PREFLIGHT_SCHEMA));
      expect(result.ok, text).toBe(false);
      expect(result.message.startsWith(`${target} is not JSON: `), text).toBe(true);
    }
    const mislabeled = join(root, "mislabeled.json");
    writeCanonicalJson(mislabeled, vectors.bases[IFC_PREFLIGHT_SCHEMA]);
    const refused = outcome(() => readFederationDocument(mislabeled, IFC_IDENTITY_MATCHES_SCHEMA));
    expect(refused.path).toBe("header/schema");
    expect(refused.message.startsWith("ifc.identity_matches document is invalid at header/schema: ")).toBe(true);
    expect(() => readFederationDocument(join(root, "absent.json"), IFC_PREFLIGHT_SCHEMA)).toThrowError(
      expect.objectContaining({ code: "ENOENT" }) as Error,
    );
  });

  it("is exported from the package root", () => {
    expect(sdk.validateFederationDocument).toBe(validateFederationDocument);
    expect(sdk.validateFederationHeader).toBe(validateFederationHeader);
    expect(sdk.readFederationDocument).toBe(readFederationDocument);
    expect(sdk.FederationSchemaError).toBe(FederationSchemaError);
    expect(sdk.FEDERATION_SCHEMAS).toBe(FEDERATION_SCHEMAS);
    expect(sdk.IFC_CLASH_SCHEMA).toBe(IFC_CLASH_SCHEMA);
    expect(sdk.IFC_CLASH_SCHEMA_1_0_0).toBe(IFC_CLASH_SCHEMA_1_0_0);
    expect(sdk.IFC_ELEMENT_INDEX_SCHEMA).toBe(IFC_ELEMENT_INDEX_SCHEMA);
    expect(sdk.IFC_ELEMENT_INDEX_SCHEMA_1_0_0).toBe(IFC_ELEMENT_INDEX_SCHEMA_1_0_0);
    expect(sdk.IFC_PREFLIGHT_SCHEMA).toBe(IFC_PREFLIGHT_SCHEMA);
    expect(sdk.IFC_MERGE_PLAN_SCHEMA).toBe(IFC_MERGE_PLAN_SCHEMA);
    expect(sdk.IFC_PROPERTY_DIFF_SCHEMA).toBe(IFC_PROPERTY_DIFF_SCHEMA);
    expect(sdk.IFC_PROPERTY_DIFF_SCHEMA_1_0_0).toBe(IFC_PROPERTY_DIFF_SCHEMA_1_0_0);
    expect(sdk.IFC_GEOMETRY_DIFF_SCHEMA).toBe(IFC_GEOMETRY_DIFF_SCHEMA);
    expect(sdk.IFC_GEOMETRY_DIFF_SCHEMA_1_0_0).toBe(IFC_GEOMETRY_DIFF_SCHEMA_1_0_0);
    expect(sdk.IFC_RECONCILIATION_SCHEMA).toBe(IFC_RECONCILIATION_SCHEMA);
    expect(sdk.IFC_RECONCILIATION_SCHEMA_1_0_0).toBe(IFC_RECONCILIATION_SCHEMA_1_0_0);
    expect(sdk.FEDERATION_HEADER_SCHEMA_1_0_0).toBe(FEDERATION_HEADER_SCHEMA_1_0_0);
  });
});
