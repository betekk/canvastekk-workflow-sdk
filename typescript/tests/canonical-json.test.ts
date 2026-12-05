import { mkdtempSync, readdirSync, readFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import * as sdk from "../src/index.js";
import {
  CanonicalJsonError,
  UNIT_ID_KEY,
  UNIT_ROUNDING_STEPS,
  UNITS_KEY,
  canonicalJson,
  writeCanonicalJson,
} from "../src/canonical-json.js";

const REPO = resolve(dirname(fileURLToPath(import.meta.url)), "..", "..");
const VECTORS_DIR = join(REPO, "schemas", "federation", "vectors");
type CanonicalCase = { name: string; why: string; document: unknown; expected: string };
type ThresholdCase = {
  name: string;
  value_mm: number;
  operator: "GT" | "GTE" | "LT" | "LTE";
  threshold_mm: number;
  holds: boolean;
};
const VECTORS = JSON.parse(readFileSync(join(VECTORS_DIR, "canonical.json"), "utf8")) as { cases: CanonicalCase[] };
const THRESHOLDS = JSON.parse(readFileSync(join(VECTORS_DIR, "thresholds.json"), "utf8")) as { cases: ThresholdCase[] };
const OPERATORS: Record<ThresholdCase["operator"], (value: number, threshold: number) => boolean> = {
  GT: (value, threshold) => value > threshold,
  GTE: (value, threshold) => value >= threshold,
  LT: (value, threshold) => value < threshold,
  LTE: (value, threshold) => value <= threshold,
};

/** The value as a reader of the canonical file sees it: rounded to 0.1 mm by the writer. */
function writtenMm(value: number): number {
  return (JSON.parse(canonicalJson({ value_mm: value })) as { value_mm: number }).value_mm;
}

const outcome = (run: () => void): { ok: boolean; path: string | null; message: string } => {
  try {
    run();
    return { ok: true, path: null, message: "" };
  } catch (error) {
    if (!(error instanceof CanonicalJsonError)) throw error;
    return { ok: false, path: error.path, message: error.message };
  }
};

describe("canonical JSON writer (#372)", () => {
  it.each(VECTORS.cases)("writes $name as the shared vector expects, byte for byte", (vector) => {
    const document = vector.document;
    const before = structuredClone(document);
    const text = canonicalJson(document);
    expect(text).toBe(vector.expected);
    expect(Buffer.from(text, "utf8").equals(Buffer.from(vector.expected, "utf8"))).toBe(true);
    expect(document).toEqual(before); // the writer changed the document it was given
  });

  it("follows the rules stated in literals", () => {
    expect(canonicalJson({ b: 1, a: 2 })).toBe('{"a":2,"b":1}');
    // A tie goes away from zero, on the shortest decimal digits rather than the exact binary value.
    expect(canonicalJson({ z_mm: 1.25, y_mm: -1.25, x_mm: 1.24 })).toBe('{"x_mm":1.2,"y_mm":-1.3,"z_mm":1.3}');
    expect(canonicalJson({ a_mm: [0.049999, 0.05, 0.0500001], b: [0.049999, 0.05] })).toBe('{"a_mm":[0,0.1,0.1],"b":[0.049999,0.05]}');
    expect(canonicalJson({ m: { e: 1.00005, d_m: 1.00005 } })).toBe('{"m":{"d_m":1.0001,"e":1.00005}}');
    expect(canonicalJson({ whole: 5, negative_zero: -0, small: 1e-7, large: 1e21 })).toBe('{"large":1e+21,"negative_zero":0,"small":1e-7,"whole":5}');
    expect(canonicalJson({ k: "é😀", s: "a\ud800", c: "x\u2028y\u2029" })).toBe('{"c":"x\u2028y\u2029","k":"é😀","s":"a\\ud800"}');
    expect(canonicalJson({ "😀": 1, "￿": 2 })).toBe('{"😀":1,"￿":2}'); // by UTF-16 code unit, not by code point
    expect(canonicalJson({ units: [{ unit_id: "file:2" }, { unit_id: "file:0" }], kept: [2, 1] })).toBe(
      '{"kept":[2,1],"units":[{"unit_id":"file:0"},{"unit_id":"file:2"}]}',
    );
    expect(canonicalJson(["a", 1])).toBe('["a",1]');
    expect(canonicalJson({ n: null, t: true, f: false, e: [], o: {} })).toBe('{"e":[],"f":false,"n":null,"o":{},"t":true}');
  });

  it("writes exactly the canonical bytes, and nothing when the document is refused", () => {
    const root = mkdtempSync(join(tmpdir(), "canonical-json-"));
    const document = { units: [{ unit_id: "file:1", a_mm: 1.234567 }, { unit_id: "file:0" }], b: 1, a: 2 };
    writeCanonicalJson(join(root, "out.json"), document);
    expect(readFileSync(join(root, "out.json")).toString("utf8")).toBe(
      '{"a":2,"b":1,"units":[{"unit_id":"file:0"},{"a_mm":1.2,"unit_id":"file:1"}]}',
    );
    expect(document.units[0]?.unit_id).toBe("file:1");
    expect(() => writeCanonicalJson(join(root, "refused.json"), { a: NaN })).toThrowError(CanonicalJsonError);
    expect(readdirSync(root)).toEqual(["out.json"]);
  });

  it.each([
    ["nan", { a: [NaN] }, "a/0"],
    ["infinity", { a: Infinity }, "a"],
    ["negative infinity nested", { a: { b: -Infinity } }, "a/b"],
    ["nan in a root array", [NaN], "0"],
    ["undefined member", { a: { b: undefined } }, "a/b"],
    ["undefined in an array", { a: [1, undefined] }, "a/1"],
    ["a sparse array", { a: new Array(3) }, "a/0"],
    ["a sparse array with a value", { a: Object.assign(new Array(3), { 1: "x" }) }, "a/0"],
    ["a Date", { a: new Date(0) }, "a"],
    ["a Map", { a: new Map() }, "a"],
    ["a class instance", { a: new (class Node {})() }, "a"],
    ["a bigint", { a: 1n }, "a"],
    ["a function", { a: () => 1 }, "a"],
    ["unit without unit_id", { units: [{ step: 1 }] }, "units/0/unit_id"],
    ["unit that is not an object", { units: [{ unit_id: "file:0" }, "x"] }, "units/1/unit_id"],
    ["unit_id not a string", { units: [{ unit_id: 3 }] }, "units/0/unit_id"],
    ["unit nested", { a: { units: [[]] } }, "a/units/0/unit_id"],
  ] as const)("refuses %s and names the path", (_name, document, path) => {
    const result = outcome(() => canonicalJson(document));
    expect(result.ok).toBe(false);
    expect(result.path).toBe(path);
    expect(result.message.startsWith(`${path} `)).toBe(true);
  });

  it("refuses a value that is not JSON at the root", () => {
    const result = outcome(() => canonicalJson(NaN));
    expect(result).toEqual({ ok: false, path: null, message: "(root) is not a finite number" });
    expect(outcome(() => canonicalJson(new Array(2)))).toEqual({
      ok: false,
      path: "0",
      message: "0 is not a JSON value: undefined",
    });
    expect(new CanonicalJsonError("x").path).toBeNull();
  });

  it("keeps its rounding steps read-only and powers of ten", () => {
    expect({ ...UNIT_ROUNDING_STEPS }).toEqual({ mm: 0.1, m: 0.0001, m2: 1e-8, m3: 1e-12 });
    expect(Object.isFrozen(UNIT_ROUNDING_STEPS)).toBe(true);
    expect(UNITS_KEY).toBe("units");
    expect(UNIT_ID_KEY).toBe("unit_id");
  });

  it("imports no SDK module and nothing from Node beyond node:fs", () => {
    const source = readFileSync(join(REPO, "typescript", "src", "canonical-json.ts"), "utf8");
    const specifiers = [...source.matchAll(/\bfrom\s+["']([^"']+)["']/g)].map((match) => match[1]);
    expect(specifiers).toEqual(["node:fs"]);
  });

  it("is exported from the package root", () => {
    expect(sdk.canonicalJson).toBe(canonicalJson);
    expect(sdk.writeCanonicalJson).toBe(writeCanonicalJson);
    expect(sdk.CanonicalJsonError).toBe(CanonicalJsonError);
    expect(sdk.UNIT_ROUNDING_STEPS).toBe(UNIT_ROUNDING_STEPS);
    expect(sdk.UNITS_KEY).toBe(UNITS_KEY);
    expect(sdk.UNIT_ID_KEY).toBe(UNIT_ID_KEY);
  });
});

describe("rounding and thresholds (O18)", () => {
  it.each(THRESHOLDS.cases)("keeps the verdict of $name before and after rounding", (vector) => {
    const compare = OPERATORS[vector.operator];
    expect(compare(vector.value_mm, vector.threshold_mm)).toBe(vector.holds);
    expect(compare(writtenMm(vector.value_mm), vector.threshold_mm)).toBe(vector.holds);
  });

  it("would report flipped verdicts under a coarser step, so the runner is not vacuous", () => {
    const changed = THRESHOLDS.cases.filter((vector) => writtenMm(vector.value_mm) !== vector.value_mm);
    expect(changed).toHaveLength(8);
    const flipped = THRESHOLDS.cases.filter((vector) => OPERATORS[vector.operator](Math.round(vector.value_mm), vector.threshold_mm) !== vector.holds);
    expect(flipped.map((vector) => vector.name)).toEqual([
      "smallest_tolerance_half_step_over_rounds_away",
      "smallest_tolerance_over",
      "smallest_tolerance_clearly_over",
      "strictly_under",
      "clearance_missed",
      "strictly_over",
    ]);
  });
});
