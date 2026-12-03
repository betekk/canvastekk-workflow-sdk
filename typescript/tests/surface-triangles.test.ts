import { readFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import * as sdk from "../src/index.js";
import {
  MIN_SURFACE_VERTICES,
  SURFACE_MAX_VERTICES,
  SURFACE_SPLIT_ERROR_CODES,
  SURFACE_TRIANGLE_SPLIT_SCHEMA,
  SURFACE_TRIANGLE_TEST_VECTORS,
  SurfaceSplitError,
  splitIntoTriangles,
  type SurfacePoint,
  type SurfaceTriangle,
} from "../src/surface-triangles.js";

const REPO = resolve(dirname(fileURLToPath(import.meta.url)), "..", "..");
const CANONICAL = join(REPO, "schemas", "surface-triangles", "vectors", "split.json");

type SplitCase = { name: string; points: number[][]; expected?: number[][]; error?: string };
type SplitVectors = { schema: string; description: string; cases: SplitCase[] };

const load = (): SplitVectors => JSON.parse(readFileSync(CANONICAL, "utf8")) as SplitVectors;
const vectors = SURFACE_TRIANGLE_TEST_VECTORS as unknown as SplitVectors;
const points = (triples: number[][]): SurfacePoint[] =>
  triples.map(([x, y, z]) => ({ x: x as number, y: y as number, z: z as number }));
const triples = (triangles: SurfaceTriangle[]): number[][] => triangles.map((t) => [...t]);
const normal = (a: SurfacePoint, b: SurfacePoint, c: SurfacePoint): number[] => {
  const u = [b.x - a.x, b.y - a.y, b.z - a.z];
  const v = [c.x - a.x, c.y - a.y, c.z - a.z];
  return [u[1]! * v[2]! - u[2]! * v[1]!, u[2]! * v[0]! - u[0]! * v[2]!, u[0]! * v[1]! - u[1]! * v[0]!];
};

describe("surface-triangles shared vectors (#353)", () => {
  it("embed the canonical vector file", () => {
    expect(SURFACE_TRIANGLE_TEST_VECTORS).toEqual(load());
    expect(sdk.SURFACE_TRIANGLE_TEST_VECTORS).toBe(SURFACE_TRIANGLE_TEST_VECTORS);
    expect(SURFACE_TRIANGLE_SPLIT_SCHEMA).toBe("surface-triangles-split/v1");
    expect(SURFACE_TRIANGLE_SPLIT_SCHEMA).toBe(load().schema);
  });

  it("are exported from the package root with their constants", () => {
    expect(sdk.splitIntoTriangles).toBe(splitIntoTriangles);
    expect(sdk.SurfaceSplitError).toBe(SurfaceSplitError);
    expect(sdk.MIN_SURFACE_VERTICES).toBe(MIN_SURFACE_VERTICES);
    expect(MIN_SURFACE_VERTICES).toBe(3);
    expect(sdk.SURFACE_MAX_VERTICES).toBe(SURFACE_MAX_VERTICES);
    expect(SURFACE_MAX_VERTICES).toBe(1000);
    expect([...sdk.SURFACE_SPLIT_ERROR_CODES]).toEqual([...SURFACE_SPLIT_ERROR_CODES]);
  });

  it("cover every acceptance case once", () => {
    const names = vectors.cases.map((c) => c.name);
    expect(new Set(names).size).toBe(names.length);
    for (const name of [
      "square_folds_along_first_diagonal",
      "square_reordered_folds_along_other_diagonal",
      "concave_l_from_a_convex_vertex",
      "concave_l_from_the_reflex_vertex",
      "repeated_point",
      "two_points",
      "collinear_points",
      "bow_tie",
    ]) {
      expect(names).toContain(name);
    }
    for (const c of vectors.cases) {
      expect("expected" in c).not.toBe("error" in c);
      if (c.error) expect(SURFACE_SPLIT_ERROR_CODES).toContain(c.error);
    }
  });

  it.each(vectors.cases.map((c) => [c.name, c] as const))("reproduce %s in TypeScript", (_name, c) => {
    const outline = points(c.points);
    if (c.expected) {
      expect(triples(splitIntoTriangles(outline))).toEqual(c.expected);
      expect(c.expected).toHaveLength(c.points.length - 2);
    } else {
      expect(() => splitIntoTriangles(outline)).toThrowError(SurfaceSplitError);
      try {
        splitIntoTriangles(outline);
      } catch (error) {
        expect((error as SurfaceSplitError).code).toBe(c.error);
      }
    }
  });

  it.each(
    [
      "square_folds_along_first_diagonal",
      "square_clockwise_keeps_its_winding",
      "square_vertical",
      "square_non_planar_folds_along_first_diagonal",
      "pentagon_is_a_fan_from_the_first_point",
      "concave_l_from_a_convex_vertex",
      "concave_l_from_the_reflex_vertex",
      "u_shape",
      "dart_first_triangle_is_not_an_ear",
    ].map((name) => [name, name] as const),
  )("keeps every triangle on the outline side: %s", (_label, name) => {
    const outline = points(vectors.cases.find((c) => c.name === name)!.points);
    let nx = 0;
    let ny = 0;
    let nz = 0;
    outline.forEach((p, i) => {
      const q = outline[(i + 1) % outline.length]!;
      nx += (p.y - q.y) * (p.z + q.z);
      ny += (p.z - q.z) * (p.x + q.x);
      nz += (p.x - q.x) * (p.y + q.y);
    });
    expect([nx, ny, nz]).not.toEqual([0, 0, 0]);
    for (const [i, j, k] of splitIntoTriangles(outline)) {
      const t = normal(outline[i]!, outline[j]!, outline[k]!);
      expect(t[0]! * nx + t[1]! * ny + t[2]! * nz).toBeGreaterThan(0);
    }
  });
});

describe("splitIntoTriangles rules", () => {
  const square: SurfacePoint[] = [
    { x: 0, y: 0, z: 0 },
    { x: 1, y: 0, z: 0 },
    { x: 1, y: 1, z: 0 },
    { x: 0, y: 1, z: 0 },
  ];

  it("is the fan from the first point, and reordering moves the fold", () => {
    expect(triples(splitIntoTriangles(square))).toEqual([
      [0, 1, 2],
      [0, 2, 3],
    ]);
    const reordered = [square[1]!, square[2]!, square[3]!, square[0]!];
    expect(triples(splitIntoTriangles(reordered))).toEqual([
      [0, 1, 2],
      [0, 2, 3],
    ]);
  });

  it("does not move or add points", () => {
    const outline = points([
      [0, 0, 0],
      [4, 0, 0],
      [4, 4, 0.02],
      [0, 4, 0],
    ]);
    const copy = JSON.stringify(outline);
    for (const [i, j, k] of splitIntoTriangles(outline)) {
      expect(i).toBeGreaterThanOrEqual(0);
      expect(j).toBeLessThan(4);
      expect(k).toBeLessThan(4);
    }
    expect(JSON.stringify(outline)).toBe(copy);
  });

  it("refuses fewer than three points", () => {
    expect(() => splitIntoTriangles(square.slice(0, 2))).toThrowError(/at least 3 points; got 2/);
  });

  it("refuses more than SURFACE_MAX_VERTICES points", () => {
    const count = SURFACE_MAX_VERTICES + 1;
    const circle = Array.from({ length: count }, (_, i) => ({
      x: Math.cos((2 * Math.PI * i) / count),
      y: Math.sin((2 * Math.PI * i) / count),
      z: 0,
    }));
    try {
      splitIntoTriangles(circle);
      throw new Error("expected a refusal");
    } catch (error) {
      expect(error).toBeInstanceOf(SurfaceSplitError);
      expect((error as SurfaceSplitError).code).toBe("TOO_MANY_POINTS");
      expect((error as SurfaceSplitError).message).toMatch(/at most 1000 points; got 1001/);
    }
  });

  it.each([
    ["missing z", { x: 0, y: 0 }],
    ["NaN", { x: 0, y: 0, z: Number.NaN }],
    ["infinite", { x: 0, y: Number.POSITIVE_INFINITY, z: 0 }],
    ["text", { x: 0, y: 0, z: "0" }],
  ] as const)("refuses a point that is %s", (_label, point) => {
    const bad = [square[0]!, point as unknown as SurfacePoint, square[2]!];
    try {
      splitIntoTriangles(bad);
      throw new Error("expected a refusal");
    } catch (error) {
      expect(error).toBeInstanceOf(SurfaceSplitError);
      expect((error as SurfaceSplitError).code).toBe("INVALID_POINT");
    }
  });

  it("names a repeated point and explains a closed ring", () => {
    const repeated = [square[0]!, square[1]!, square[1]!];
    expect(() => splitIntoTriangles(repeated)).toThrowError(/point 2 repeats point 1/);
    const ring = [...square, square[0]!];
    try {
      splitIntoTriangles(ring);
    } catch (error) {
      expect((error as SurfaceSplitError).code).toBe("REPEATED_POINT");
      expect((error as SurfaceSplitError).message).toMatch(/without closing the ring/);
    }
  });

  it("tells a flat outline from a crossing one", () => {
    const line = points([
      [0, 0, 0],
      [1, 1, 1],
      [2, 2, 2],
    ]);
    try {
      splitIntoTriangles(line);
    } catch (error) {
      expect((error as SurfaceSplitError).code).toBe("ZERO_AREA");
    }
    const symmetricBowTie = points([
      [0, 0, 0],
      [2, 2, 0],
      [2, 0, 0],
      [0, 2, 0],
    ]);
    expect(() => splitIntoTriangles(symmetricBowTie)).toThrowError(/area cancels out/);
    const bowTie = points([
      [0, 0, 0],
      [2, 3, 0],
      [2, 0, 0],
      [0, 2, 0],
    ]);
    expect(() => splitIntoTriangles(bowTie)).toThrowError(/edge 0-1 meets edge 2-3/);
  });

  it("has the Python error codes", () => {
    expect([...SURFACE_SPLIT_ERROR_CODES]).toEqual([
      "TOO_FEW_POINTS",
      "TOO_MANY_POINTS",
      "INVALID_POINT",
      "REPEATED_POINT",
      "ZERO_AREA",
      "SELF_INTERSECTING",
      "ZERO_AREA_TRIANGLE",
    ]);
    expect(new SurfaceSplitError("x", "ZERO_AREA")).toBeInstanceOf(Error);
    expect(new SurfaceSplitError("x", "ZERO_AREA").name).toBe("SurfaceSplitError");
  });
});
