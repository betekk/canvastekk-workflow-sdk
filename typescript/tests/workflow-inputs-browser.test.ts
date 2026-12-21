/**
 * Browser safety of the SDK's workflow-inputs (#357) and surface-triangles (#360) subpaths.
 *
 * The root export pulls in Node-only SDK modules and tsup's node-platform ESM shims, so
 * browser consumers import these subpaths instead. Three guards:
 *
 * 1. the workflow-inputs source import graph reaches only zod and browser-safe SDK files;
 * 2. the package wiring: the `exports` entry, the sequential browser build and its config;
 * 3. a real browser bundle (esbuild, `platform: "browser"`, IIFE) executed in a bare `vm`
 *    context with no `require`, `process` or `Buffer` in scope, running every shared vector.
 *
 * CI checks the shipped files after the build through scripts/pack-test.sh.
 */
import { buildSync as esbuildSync } from "esbuild";
import { existsSync, readFileSync } from "node:fs";
import { dirname, join, relative, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { createContext, runInContext } from "node:vm";
import { describe, expect, it } from "vitest";

import splitVectors from "../src/surface-triangles-vectors.json" with { type: "json" };
import type * as SurfaceTriangles from "../src/surface-triangles.js";
import definitionVectors from "../src/workflow-input-definition-vectors.json" with { type: "json" };
import requirementVectors from "../src/workflow-input-requirement-vectors.json" with { type: "json" };
import vectors from "../src/workflow-input-vectors.json" with { type: "json" };
import type * as WiringApi from "../src/workflow-inputs.js";
import { minimumBumpCases } from "./workflow-minimum-bump-cases.js";

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const SRC = join(ROOT, "src");
const ENTRY = join(SRC, "workflow-inputs.ts");
const DIST = join(ROOT, "dist");
const ALLOWED_EXTERNALS: ReadonlySet<string> = new Set(["zod"]);

type VectorCase = {
  name: string;
  input: string;
  schema: Record<string, unknown>;
  input_type: string | null;
  warnings: { code: string; message: string }[];
  helper?: string;
  args?: Record<string, unknown>;
};
const CASES = (vectors as { cases: VectorCase[] }).cases;

/** Every module specifier imported by `file` (static imports, re-exports and bare imports). */
function specifiersOf(file: string): string[] {
  const source = readFileSync(file, "utf8");
  const matches = source.matchAll(/(?:^|\n)\s*(?:import|export)\b[^;'"`]*?\bfrom\s*["']([^"']+)["']|(?:^|\n)\s*import\s*["']([^"']+)["']/g);
  return [...matches].map((match) => match[1] ?? match[2]);
}

function resolveSpecifier(from: string, specifier: string): string {
  const base = resolve(dirname(from), specifier);
  for (const candidate of [base, `${base}.ts`, `${base}.tsx`, join(base, "index.ts")]) {
    if (existsSync(candidate) && !candidate.endsWith(".js")) return candidate;
  }
  if (base.endsWith(".js") && existsSync(`${base.slice(0, -3)}.ts`)) return `${base.slice(0, -3)}.ts`;
  throw new Error(`cannot resolve ${specifier} from ${relative(ROOT, from)}`);
}

function importGraph(entry: string): { files: string[]; externals: Set<string> } {
  const files: string[] = [];
  const externals = new Set<string>();
  const queue = [entry];
  while (queue.length > 0) {
    const file = queue.shift() as string;
    if (files.includes(file) || file.endsWith(".json")) continue;
    files.push(file);
    for (const specifier of specifiersOf(file)) {
      if (specifier.startsWith(".") || specifier.startsWith("/")) queue.push(resolveSpecifier(file, specifier));
      else externals.add(specifier);
    }
  }
  return { files, externals };
}

interface BrowserApi extends Pick<typeof WiringApi,
  | "TekkCheckRoleEnum"
  | "VERDICT_MARK"
  | "readWorkflowInputRequirements"
  | "validateWorkflowInputRequirements"
  | "workflowDefinitionMinimumBump"
  | "workflowInputContractDifferences"
  | "workflowInputContractToCopy"
  | "workflowInputWarnings"
  | "workflowDefinitionInputWarnings"
> {
  workflowInputTypeOf(schema: unknown): string | null;
  WorkflowInputBuilder: Record<string, (description: string, options: Record<string, unknown>) => unknown>;
}

function bundleForBrowser(entry: string, globalName: string): string {
  const result = esbuildSync({
    entryPoints: [entry],
    bundle: true,
    format: "iife",
    platform: "browser",
    target: "es2022",
    globalName,
    write: false,
    logLevel: "silent",
  });
  return result.outputFiles[0]?.text ?? "";
}

describe("workflow-inputs import graph", () => {
  it("reaches only zod and the SDK modules that are browser-safe", () => {
    const { files, externals } = importGraph(ENTRY);
    expect([...externals].sort()).toEqual([...ALLOWED_EXTERNALS]);
    expect(files.map((file) => relative(SRC, file)).sort()).toEqual(["check-verdict.ts", "workflow-inputs.ts"]);
  });

  it("never imports node: or a Node built-in", () => {
    const { files, externals } = importGraph(ENTRY);
    for (const file of files) {
      expect(readFileSync(file, "utf8")).not.toMatch(/["']node:/);
    }
    for (const external of externals) {
      expect(external.startsWith("node:")).toBe(false);
      expect(ALLOWED_EXTERNALS.has(external)).toBe(true);
    }
  });
});

describe("the subpaths are wired for the browser", () => {
  const browserEntries = ["workflow-inputs", "surface-triangles", "photo-assessment"];
  const pkg = JSON.parse(readFileSync(join(ROOT, "package.json"), "utf8")) as {
    exports: Record<string, unknown>;
    scripts: Record<string, string>;
  };

  it.each(browserEntries)("exports ./%s with types, import and require", (entry) => {
    expect(pkg.exports[`./${entry}`]).toEqual({
      types: `./dist/${entry}.d.ts`,
      import: `./dist/${entry}.js`,
      require: `./dist/${entry}.cjs`,
    });
    expect(pkg.exports["."]).toBeDefined();
    expect(pkg.exports["./express"]).toBeDefined();
  });

  it("builds the browser entries sequentially after the main build", () => {
    expect(pkg.scripts.build.split(/\s*&&\s*/)).toEqual([
      "tsup",
      ...browserEntries.map((entry) => `tsup --config tsup.${entry}.config.ts`),
    ]);
  });

  it.each(browserEntries)("configures %s for the browser", (entry) => {
    const config = readFileSync(join(ROOT, `tsup.${entry}.config.ts`), "utf8");
    expect(config).toContain(`entry: ["src/${entry}.ts"]`);
    expect(config).toMatch(/platform:\s*"browser"/);
    expect(config).toMatch(/target:\s*"es2022"/);
    expect(config).toMatch(/clean:\s*false/); // only the main run may clean dist/
  });
});

describe("a real browser bundle", () => {
  // Built once; a module the browser cannot resolve (a `node:` import) fails the first test
  // with esbuild's message instead of erroring the whole suite.
  let code = "";
  let bundleError: unknown = null;
  try {
    code = bundleForBrowser(ENTRY, "WorkflowInputs");
  } catch (error) {
    bundleError = error;
  }

  it("bundles for the browser (no Node-only module reachable)", () => {
    expect(bundleError, String(bundleError)).toBeNull();
    expect(code.length).toBeGreaterThan(1000);
    expect(code).not.toMatch(/node:/);
    expect(code).not.toMatch(/\brequire\(/);
  });

  it("runs every shared vector with no require, process or Buffer in scope", () => {
    if (bundleError) throw bundleError;
    const context = createContext({}); // a bare context: JS builtins only
    runInContext(code, context, { filename: "workflow-inputs.browser.js" });
    const api = context.WorkflowInputs as BrowserApi;
    expect(typeof api.workflowInputTypeOf).toBe("function");
    expect(typeof api.WorkflowInputBuilder.number).toBe("function");
    expect(runInContext("typeof process", context)).toBe("undefined");
    expect(runInContext("typeof require", context)).toBe("undefined");
    expect(runInContext("typeof Buffer", context)).toBe("undefined");
    expect(api.TekkCheckRoleEnum.WARNING_LIMIT).toBe("WARNING_LIMIT");
    expect(api.VERDICT_MARK).toBe("x-verdict");

    for (const testCase of CASES) {
      let schema = testCase.schema;
      if (testCase.helper) {
        const { description, ...rest } = testCase.args as { description: string };
        const key = testCase.helper.replace(/_([a-z])/g, (_match, letter: string) => letter.toUpperCase());
        schema = api.WorkflowInputBuilder[key](description, rest) as Record<string, unknown>;
        expect(schema, testCase.name).toEqual(testCase.schema);
      }
      const label = `${testCase.name} (browser bundle)`;
      expect(api.workflowInputTypeOf(schema), label).toBe(testCase.input_type);
      expect(api.workflowInputWarnings({ type: "object", properties: { [testCase.input]: schema } }), label).toEqual(
        testCase.warnings.map((w) => ({ code: w.code, input: testCase.input, message: w.message })),
      );
    }
    for (const { name, start, node, differences, copy } of vectors.wiring) {
      expect(api.workflowInputContractDifferences(start, node), name).toEqual(differences);
      expect(api.workflowInputContractToCopy(node), name).toEqual(copy);
    }
  });

  it("reads and validates the shared START requirement vectors in the browser", () => {
    if (bundleError) throw bundleError;
    const context = createContext({});
    runInContext(code, context, { filename: "workflow-inputs.browser.js" });
    const api = context.WorkflowInputs as BrowserApi;
    type RuleVector = [string, string, string | null, string[][], string[][]];
    const titles: Readonly<Record<string, string>> = requirementVectors.titles;
    const field = (name: string) => ({ name, title: Object.hasOwn(titles, name) ? titles[name] : name });
    for (const testCase of requirementVectors.cases) {
      const schema = { type: "object", properties: requirementVectors.properties, ...testCase.schema };
      const expectedRules = (testCase.rules as RuleVector[]).map(([keyword, status, trigger, required, missing]) => ({
        keyword,
        trigger: trigger === null ? null : field(trigger),
        groups: required.map((group, index) => ({ required: group.map(field), missing: missing[index].map(field) })),
        status,
      }));
      const warnings = testCase.warnings;
      expect(api.workflowInputWarnings(schema), testCase.name).toEqual([]);
      expect(api.workflowInputWarnings(schema, { start: true }), testCase.name).toEqual(warnings);
      expect(api.readWorkflowInputRequirements(schema, testCase.values), testCase.name).toEqual({ rules: expectedRules, warnings });
      const unmet = expectedRules.filter(({ status }) => status === "missing" || status === "conflict");
      expect(api.validateWorkflowInputRequirements(schema, testCase.values), testCase.name).toEqual({
        valid: warnings.length === 0 && unmet.length === 0, warnings, unmet,
      });
    }
    const schema = { properties: requirementVectors.properties, anyOf: [{ required: ["a"] }] };
    expect(api.validateWorkflowInputRequirements(schema, { a: undefined }).valid).toBe(false);
    const sparse = { ...schema, anyOf: [{ required: Array<string>(1) }] };
    expect(api.workflowInputWarnings(sparse, { start: true })[0].code).toBe("requirement_invalid");
  });

  it("runs every shared definition vector in the browser", () => {
    if (bundleError) throw bundleError;
    const context = createContext({});
    runInContext(code, context, { filename: "workflow-inputs.browser.js" });
    const api = context.WorkflowInputs as BrowserApi;
    expect(typeof api.workflowDefinitionInputWarnings).toBe("function");
    expect(runInContext("typeof process", context)).toBe("undefined");
    type DefinitionVector = { name: string; expected: unknown; spec?: unknown; edges?: unknown; input_schema?: unknown; node_input_schemas?: unknown };
    const vectors = definitionVectors as unknown as { input_schema: unknown; node_input_schemas: unknown; cases: DefinitionVector[] };
    let ran = 0;
    for (const testCase of vectors.cases) {
      const own = (key: string): boolean => Object.hasOwn(testCase, key);
      const spec = own("spec")
        ? testCase.spec
        : { input_schema: own("input_schema") ? testCase.input_schema : vectors.input_schema, edges: testCase.edges };
      const nodeInputSchemas = own("node_input_schemas") ? testCase.node_input_schemas : own("spec") ? undefined : vectors.node_input_schemas;
      expect(api.workflowDefinitionInputWarnings(spec, nodeInputSchemas as Parameters<typeof WiringApi.workflowDefinitionInputWarnings>[1]), testCase.name).toEqual(
        testCase.expected,
      );
      ran += 1;
    }
    expect(ran).toBe(vectors.cases.length);
    expect(ran).toBeGreaterThanOrEqual(29);
  });
});

it("runs the shared minimum bump vectors in the browser", () => {
  const code = bundleForBrowser(join(SRC, "workflow-inputs.ts"), "WorkflowInputs");
  const context = createContext({});
  runInContext(code, context, { filename: "workflow-inputs.browser.js" });
  const api = context.WorkflowInputs as BrowserApi;
  expect(runInContext("typeof process", context)).toBe("undefined");
  for (const { name, previous, following, expected } of minimumBumpCases) {
    expect(JSON.stringify(api.workflowDefinitionMinimumBump(previous, following)), name).toBe(JSON.stringify(expected));
  }
});

describe("the surface-triangles browser bundle", () => {
  it("runs all shared split vectors without Node built-ins", () => {
    const code = bundleForBrowser(join(SRC, "surface-triangles.ts"), "SurfaceTriangles");
    expect(code).not.toMatch(/node:|\brequire\(/);
    const context = createContext({});
    runInContext(code, context, { filename: "surface-triangles.browser.js" });
    const api = context.SurfaceTriangles as typeof SurfaceTriangles;
    expect(api.SURFACE_TRIANGLE_TEST_VECTORS).toEqual(splitVectors);

    for (const testCase of splitVectors.cases) {
      const outline = testCase.points.map(([x, y, z]) => ({ x: x!, y: y!, z: z! }));
      if (testCase.expected) {
        expect(api.splitIntoTriangles(outline), testCase.name).toEqual(testCase.expected);
      } else {
        expect(() => api.splitIntoTriangles(outline), testCase.name).toThrow(
          expect.objectContaining({ name: "SurfaceSplitError", code: testCase.error }),
        );
      }
    }
  });
});

describe("the shipped build (when present)", () => {
  const js = join(DIST, "workflow-inputs.js");
  const cjs = join(DIST, "workflow-inputs.cjs");
  const dts = join(DIST, "workflow-inputs.d.ts");

  it.skipIf(!existsSync(js) || !existsSync(cjs) || !existsSync(dts))("imports only zod and carries no node: shim", () => {
    const specifiers = specifiersOf(js);
    expect(specifiers.length).toBeGreaterThan(0);
    expect([...new Set(specifiers)].sort()).toEqual([...ALLOWED_EXTERNALS]);
    const requires = [...readFileSync(cjs, "utf8").matchAll(/\brequire\s*\(\s*["']([^"']+)["']\s*\)/g)].map((m) => m[1]);
    expect([...new Set(requires)].sort()).toEqual([...ALLOWED_EXTERNALS]);
    for (const file of [js, cjs, dts]) expect(readFileSync(file, "utf8")).not.toMatch(/node:/);
  });
});
