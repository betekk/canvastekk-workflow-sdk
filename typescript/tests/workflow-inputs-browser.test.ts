/**
 * Browser safety of `@betekk/canvastekk-workflow-sdk/workflow-inputs` (#357).
 *
 * The root export pulls in Node-only SDK modules and tsup's node-platform ESM shims, so
 * browser consumers import this subpath instead. Three guards:
 *
 * 1. the source import graph reachable from the entry imports only zod, the JSON copy and
 *    relative files (so never `node:` or a Node-only SDK module);
 * 2. the package wiring: the `exports` entry, the sequential browser build and its config;
 * 3. a real browser bundle (esbuild, `platform: "browser"`, IIFE) executed in a bare `vm`
 *    context with no `require`, `process` or `Buffer` in scope, running every shared vector.
 *
 * Plus, whenever a build is present, the shipped `dist/workflow-inputs.*` files are checked
 * (CI checks them again after its build through scripts/pack-test.sh).
 */
import { buildSync as esbuildSync } from "esbuild";
import { existsSync, readFileSync } from "node:fs";
import { dirname, join, relative, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { createContext, runInContext } from "node:vm";
import { describe, expect, it } from "vitest";

import vectors from "../src/workflow-input-vectors.json" with { type: "json" };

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

interface BrowserApi {
  workflowInputTypeOf(schema: unknown): string | null;
  workflowInputWarnings(inputSchema: unknown): { code: string; input: string; message: string }[];
  WorkflowInputBuilder: Record<string, (description: string, options: Record<string, unknown>) => unknown>;
}

function bundleForBrowser(): string {
  const result = esbuildSync({
    entryPoints: [ENTRY],
    bundle: true,
    format: "iife",
    platform: "browser",
    target: "es2022",
    globalName: "WorkflowInputs",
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

describe("the subpath is wired for the browser", () => {
  const pkg = JSON.parse(readFileSync(join(ROOT, "package.json"), "utf8")) as {
    exports: Record<string, unknown>;
    scripts: Record<string, string>;
  };

  it("exports ./workflow-inputs with types, import and require", () => {
    expect(pkg.exports["./workflow-inputs"]).toEqual({
      types: "./dist/workflow-inputs.d.ts",
      import: "./dist/workflow-inputs.js",
      require: "./dist/workflow-inputs.cjs",
    });
    expect(pkg.exports["."]).toBeDefined();
    expect(pkg.exports["./express"]).toBeDefined();
  });

  it("builds it in a second, sequential browser run", () => {
    expect(pkg.scripts.build).toBe("tsup && tsup --config tsup.workflow-inputs.config.ts");
    const config = readFileSync(join(ROOT, "tsup.workflow-inputs.config.ts"), "utf8");
    expect(config).toMatch(/entry:\s*\["src\/workflow-inputs\.ts"\]/);
    expect(config).toMatch(/platform:\s*"browser"/);
    expect(config).toMatch(/target:\s*"es2022"/);
    expect(config).toMatch(/clean:\s*false/); // the main run cleans; a second clean would race it
  });
});

describe("a real browser bundle", () => {
  // Built once; a module the browser cannot resolve (a `node:` import) fails the first test
  // with esbuild's message instead of erroring the whole suite.
  let code = "";
  let bundleError: unknown = null;
  try {
    code = bundleForBrowser();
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
  });
});

describe("the shipped build (when present)", () => {
  const js = join(DIST, "workflow-inputs.js");
  const cjs = join(DIST, "workflow-inputs.cjs");
  const dts = join(DIST, "workflow-inputs.d.ts");

  it.skipIf(!existsSync(js) || !existsSync(cjs) || !existsSync(dts))("imports only zod and carries no node: shim", () => {
    const esm = readFileSync(js, "utf8");
    const specifiers = [...esm.matchAll(/\bfrom\s*["']([^"']+)["']|\bimport\s*["']([^"']+)["']/g)].map((m) => m[1] ?? m[2]);
    expect(specifiers.length).toBeGreaterThan(0);
    expect([...new Set(specifiers)].sort()).toEqual([...ALLOWED_EXTERNALS]);
    const requires = [...readFileSync(cjs, "utf8").matchAll(/\brequire\s*\(\s*["']([^"']+)["']\s*\)/g)].map((m) => m[1]);
    expect([...new Set(requires)].sort()).toEqual([...ALLOWED_EXTERNALS]);
    for (const file of [js, cjs, dts]) expect(readFileSync(file, "utf8")).not.toMatch(/node:/);
  });
});
