import { readFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import AjvModule, { type ValidateFunction } from "ajv";
import { describe, expect, it } from "vitest";
import * as sdk from "../src/index.js";
import {
  SURFACE_BUNDLE_SCHEMA,
  SURFACE_BUNDLE_SCHEMA_1_0_0,
  SURFACE_BUNDLE_SCHEMA_VERSION,
  SURFACE_BUNDLE_SCHEMA_VERSIONS,
  SURFACE_BUNDLE_SOURCE_IFC,
  SURFACE_BUNDLE_SOURCE_USER,
  SurfaceBundleError,
  validateSurfaceBundleMetadata,
} from "../src/surface-bundle.js";

const Ajv = AjvModule.default ?? AjvModule;
const REPO = resolve(dirname(fileURLToPath(import.meta.url)), "..", "..");
const CANONICAL = join(REPO, "schemas", "surface-bundle");

type Metadata = Record<string, unknown>;
type Case = { name: string; base: string; valid: boolean; set?: Record<string, unknown>; remove?: string[]; path?: string };
type Vectors = { schema: string; examples: string[]; bases: Record<string, string>; cases: Case[] };

const load = <T>(...parts: string[]): T => JSON.parse(readFileSync(join(CANONICAL, ...parts), "utf8")) as T;
const example = (name: string): Metadata => load<Metadata>("examples", name);
const vectors = load<Vectors>("vectors", "metadata.json");

function parent(body: unknown, path: string): { container: Record<string, unknown> | unknown[]; key: string } {
  const steps = path.split("/");
  let node: unknown = body;
  for (const step of steps.slice(0, -1)) {
    node = Array.isArray(node) ? node[Number(step)] : (node as Record<string, unknown>)[step];
  }
  return { container: node as Record<string, unknown> | unknown[], key: steps.at(-1)! };
}

function apply(body: Metadata, set?: Record<string, unknown>, remove?: string[]): Metadata {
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
    if (!(error instanceof SurfaceBundleError)) throw error;
    return { ok: false, path: error.path, message: error.message };
  }
};

const strictValidate: ValidateFunction = new Ajv().compile(SURFACE_BUNDLE_SCHEMA_1_0_0);

describe("surface bundle metadata schema 1.0.0 (#353)", () => {
  it("equals the canonical file", () => {
    expect(SURFACE_BUNDLE_SCHEMA_1_0_0).toEqual(load("1.0.0.json"));
    expect((SURFACE_BUNDLE_SCHEMA_1_0_0 as { $id: string }).$id).toBe("urn:canvastekk:surface-bundle:1.0.0");
  });

  it("is a well-formed draft-07 schema that Ajv compiles in strict mode", () => {
    expect(new Ajv().validateSchema(SURFACE_BUNDLE_SCHEMA_1_0_0)).toBe(true);
    expect(strictValidate(example("ifc-surfaces.json"))).toBe(true);
  });

  it("is exported from the package root with its constants", () => {
    expect(sdk.SURFACE_BUNDLE_SCHEMA).toBe(SURFACE_BUNDLE_SCHEMA);
    expect(sdk.SURFACE_BUNDLE_SCHEMA).toBe("surface-bundle");
    expect(sdk.SURFACE_BUNDLE_SCHEMA_VERSION).toBe(SURFACE_BUNDLE_SCHEMA_VERSION);
    expect(sdk.SURFACE_BUNDLE_SCHEMA_VERSION).toBe("1.0.0");
    expect([...SURFACE_BUNDLE_SCHEMA_VERSIONS]).toEqual(["1.0.0"]);
    expect(sdk.SURFACE_BUNDLE_SCHEMA_1_0_0).toBe(SURFACE_BUNDLE_SCHEMA_1_0_0);
    expect(sdk.SURFACE_BUNDLE_SOURCE_IFC).toBe(SURFACE_BUNDLE_SOURCE_IFC);
    expect(SURFACE_BUNDLE_SOURCE_IFC).toBe("ifc");
    expect(sdk.SURFACE_BUNDLE_SOURCE_USER).toBe(SURFACE_BUNDLE_SOURCE_USER);
    expect(SURFACE_BUNDLE_SOURCE_USER).toBe("user");
    expect(sdk.SurfaceBundleError).toBe(SurfaceBundleError);
    expect(sdk.validateSurfaceBundleMetadata).toBe(validateSurfaceBundleMetadata);
  });
});

describe("surface bundle examples and vectors in TypeScript", () => {
  it.each(vectors.examples)("accepts the example %s", (name) => {
    expect(() => validateSurfaceBundleMetadata(example(name))).not.toThrow();
  });

  it("runs every vector and is refused at the named path", () => {
    expect(vectors.schema).toBe("surface-bundle-metadata/v1");
    const names = vectors.cases.map((c) => c.name);
    expect(new Set(names).size).toBe(names.length);
    for (const required of ["triangle_counts_do_not_add_up", "surface_names_an_unknown_element", "user_surface_owned_by_an_element"]) {
      expect(names).toContain(required);
    }
    for (const c of vectors.cases) {
      const body = apply(structuredClone(example(vectors.bases[c.base]!)), c.set, c.remove);
      const result = outcome(() => validateSurfaceBundleMetadata(body));
      expect(result.ok, `${c.name}: ${result.message}`).toBe(c.valid);
      if (!c.valid) expect(result.path, c.name).toBe(c.path);
    }
  });

  it("refuses an unknown version", () => {
    expect(() => validateSurfaceBundleMetadata(example(vectors.examples[0]!), "9.9.9")).toThrowError(/Unsupported surface bundle metadata version '9.9.9'/);
  });

  it("names the unexpected key in its path", () => {
    const body = apply(structuredClone(example("ifc-surfaces.json")), { geometry: {} });
    const result = outcome(() => validateSurfaceBundleMetadata(body));
    expect(result.path).toBe("geometry");
    expect(result.message).toMatch(/invalid at geometry/);
    expect(new SurfaceBundleError("x").path).toBeNull();
  });
});
