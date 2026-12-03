/**
 * Split a user surface into triangles using only its own points (#353).
 *
 * TypeScript mirror of the Python `surface_triangles` module. A user surface
 * is an ordered outline of points, anticlockwise seen from the side that reads
 * positive. The split keeps the given order and the given points: no best-fit
 * plane, no new or moved points. Ear clipping starts at the first point, so a
 * convex outline becomes the fan from it: A, B, C, D gives (A, B, C) and
 * (A, C, D), folded along A-C. Reordering the points to B, C, D, A folds along
 * B-D instead. Every triangle keeps the outline's order, so all its normals
 * point to the same side as the outline.
 *
 * Only `+ - * /`, comparisons and `sqrt` are used, in the same order as the
 * Python module, so both runtimes give the same triangles for the same points.
 * Both run the shared vectors in `schemas/surface-triangles/vectors/split.json`.
 */

import vectors from "./surface-triangles-vectors.json" with { type: "json" };

/** Fewest points a surface needs. */
export const MIN_SURFACE_VERTICES = 3;

/** Most points a surface takes: bounds the quadratic clipping and keeps a result row free of per-point arrays. */
export const SURFACE_MAX_VERTICES = 1000;

/** `schema` value of the shared vector file {@link SURFACE_TRIANGLE_TEST_VECTORS}. */
export const SURFACE_TRIANGLE_SPLIT_SCHEMA = "surface-triangles-split/v1";

export const SURFACE_SPLIT_ERROR_CODES = [
  "TOO_FEW_POINTS",
  "TOO_MANY_POINTS",
  "INVALID_POINT",
  "REPEATED_POINT",
  "ZERO_AREA",
  "SELF_INTERSECTING",
  "ZERO_AREA_TRIANGLE",
] as const;

export type SurfaceSplitErrorCode = (typeof SURFACE_SPLIT_ERROR_CODES)[number];

/** A point as the workflow input carries it. */
export interface SurfacePoint {
  readonly x: number;
  readonly y: number;
  readonly z: number;
}

/** Three indices into the outline, in its order. */
export type SurfaceTriangle = readonly [number, number, number];

/** The outline cannot be split; `code` names the rule it broke. */
export class SurfaceSplitError extends Error {
  readonly code: SurfaceSplitErrorCode;

  constructor(message: string, code: SurfaceSplitErrorCode) {
    super(message);
    this.name = "SurfaceSplitError";
    this.code = code;
  }
}

/** Shared split cases; each has `expected` triangles or an `error` code. */
export const SURFACE_TRIANGLE_TEST_VECTORS = vectors as Readonly<Record<string, unknown>>;

type Xyz = readonly [number, number, number];
type Flat = readonly [number, number];

function coordinates(points: readonly SurfacePoint[]): Xyz[] {
  const count = points.length;
  if (count < MIN_SURFACE_VERTICES) {
    throw new SurfaceSplitError(`a surface needs at least ${MIN_SURFACE_VERTICES} points; got ${count}`, "TOO_FEW_POINTS");
  }
  if (count > SURFACE_MAX_VERTICES) {
    throw new SurfaceSplitError(`a surface takes at most ${SURFACE_MAX_VERTICES} points; got ${count}`, "TOO_MANY_POINTS");
  }
  const xyz: Xyz[] = [];
  points.forEach((point, index) => {
    const values: number[] = [];
    (["x", "y", "z"] as const).forEach((axis) => {
      const value: unknown = point?.[axis];
      if (typeof value !== "number" || !Number.isFinite(value)) {
        throw new SurfaceSplitError(`point ${index} ${axis} is not a finite number; got ${String(value)}`, "INVALID_POINT");
      }
      values.push(value);
    });
    xyz.push([values[0]!, values[1]!, values[2]!]);
  });
  for (let i = 0; i < count; i += 1) {
    for (let j = i + 1; j < count; j += 1) {
      const a = xyz[i]!;
      const b = xyz[j]!;
      if (a[0] === b[0] && a[1] === b[1] && a[2] === b[2]) {
        if (j === count - 1 && i === 0) {
          throw new SurfaceSplitError(
            `point ${j} repeats point ${i}; give each point once, without closing the ring`,
            "REPEATED_POINT",
          );
        }
        throw new SurfaceSplitError(`point ${j} repeats point ${i}`, "REPEATED_POINT");
      }
    }
  }
  return xyz;
}

/** The outline's normal by Newell's method; it points to the positive side. */
function newell(xyz: readonly Xyz[]): Xyz {
  let nx = 0;
  let ny = 0;
  let nz = 0;
  const count = xyz.length;
  for (let i = 0; i < count; i += 1) {
    const [x, y, z] = xyz[i]!;
    const [xn, yn, zn] = xyz[(i + 1) % count]!;
    nx += (y - yn) * (z + zn);
    ny += (z - zn) * (x + xn);
    nz += (x - xn) * (y + yn);
  }
  return [nx, ny, nz];
}

function collinear(xyz: readonly Xyz[]): boolean {
  const [x0, y0, z0] = xyz[0]!;
  let far = xyz[0]!;
  let farDistance = -1;
  for (const p of xyz) {
    const distance = (p[0] - x0) * (p[0] - x0) + (p[1] - y0) * (p[1] - y0) + (p[2] - z0) * (p[2] - z0);
    if (distance > farDistance) {
      far = p;
      farDistance = distance;
    }
  }
  const dx = far[0] - x0;
  const dy = far[1] - y0;
  const dz = far[2] - z0;
  for (const [x, y, z] of xyz) {
    const rx = x - x0;
    const ry = y - y0;
    const rz = z - z0;
    if (dy * rz - dz * ry !== 0 || dz * rx - dx * rz !== 0 || dx * ry - dy * rx !== 0) return false;
  }
  return true;
}

/**
 * Flat coordinates in the plane perpendicular to `normal`.
 * The basis (u, v, n) is right-handed, so the outline reads anticlockwise in
 * the (u, v) plane whatever its winding in world coordinates.
 */
function project(xyz: readonly Xyz[], normal: Xyz): Flat[] {
  const [nx, ny, nz] = normal;
  const length = Math.sqrt(nx * nx + ny * ny + nz * nz);
  const hx = nx / length;
  const hy = ny / length;
  const hz = nz / length;
  // The reference axis is the one the normal leans on least, so u never degenerates.
  let ax = 0;
  let ay = 0;
  let az = 1;
  if (Math.abs(hx) < Math.abs(hy) && Math.abs(hx) < Math.abs(hz)) {
    ax = 1;
    ay = 0;
    az = 0;
  } else if (Math.abs(hy) < Math.abs(hz)) {
    ax = 0;
    ay = 1;
    az = 0;
  }
  let ux = ay * hz - az * hy;
  let uy = az * hx - ax * hz;
  let uz = ax * hy - ay * hx;
  const uLength = Math.sqrt(ux * ux + uy * uy + uz * uz);
  ux /= uLength;
  uy /= uLength;
  uz /= uLength;
  const vx = hy * uz - hz * uy;
  const vy = hz * ux - hx * uz;
  const vz = hx * uy - hy * ux;
  return xyz.map(([x, y, z]) => [x * ux + y * uy + z * uz, x * vx + y * vy + z * vz]);
}

/** Positive when c lies to the left of a-b for an anticlockwise outline. */
function orient(a: Flat, b: Flat, c: Flat): number {
  return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]);
}

/** p is collinear with a-b: is it between them? */
function onSegment(p: Flat, a: Flat, b: Flat): boolean {
  return (
    Math.min(a[0], b[0]) <= p[0] &&
    p[0] <= Math.max(a[0], b[0]) &&
    Math.min(a[1], b[1]) <= p[1] &&
    p[1] <= Math.max(a[1], b[1])
  );
}

/** Do a-b and c-d share a point, crossing or merely touching? */
function segmentsTouch(a: Flat, b: Flat, c: Flat, d: Flat): boolean {
  const d1 = orient(a, b, c);
  const d2 = orient(a, b, d);
  const d3 = orient(c, d, a);
  const d4 = orient(c, d, b);
  if (((d1 > 0 && d2 < 0) || (d1 < 0 && d2 > 0)) && ((d3 > 0 && d4 < 0) || (d3 < 0 && d4 > 0))) return true;
  if (d1 === 0 && onSegment(c, a, b)) return true;
  if (d2 === 0 && onSegment(d, a, b)) return true;
  if (d3 === 0 && onSegment(a, c, d)) return true;
  return d4 === 0 && onSegment(b, c, d);
}

function rejectCrossingEdges(flat: readonly Flat[]): void {
  const count = flat.length;
  for (let i = 0; i < count; i += 1) {
    const a = flat[i]!;
    const b = flat[(i + 1) % count]!;
    for (let j = i + 1; j < count; j += 1) {
      if (j === i + 1 || (i === 0 && j === count - 1)) continue;
      const c = flat[j]!;
      const d = flat[(j + 1) % count]!;
      if (segmentsTouch(a, b, c, d)) {
        throw new SurfaceSplitError(
          `edge ${i}-${i + 1} meets edge ${j}-${j + 1}; the outline crosses itself`,
          "SELF_INTERSECTING",
        );
      }
    }
  }
}

/** Is p inside or on the anticlockwise triangle a-b-c? */
function inside(p: Flat, a: Flat, b: Flat, c: Flat): boolean {
  return orient(a, b, p) >= 0 && orient(b, c, p) >= 0 && orient(c, a, p) >= 0;
}

function clipEars(flat: readonly Flat[]): SurfaceTriangle[] {
  const vertices: number[] = flat.map((_, index) => index);
  const triangles: SurfaceTriangle[] = [];
  while (vertices.length > 3) {
    let ear: [number, number, number, number] | null = null;
    // Tips are tried from the second point onward, the first point last, so a
    // convex outline is the fan from its first point.
    const order = [...Array.from({ length: vertices.length - 1 }, (_, k) => k + 1), 0];
    for (const position of order) {
      const size = vertices.length;
      const a = vertices[position - 1]!;
      const b = vertices[position]!;
      const c = vertices[(position + 1) % size]!;
      if (orient(flat[a]!, flat[b]!, flat[c]!) <= 0) continue;
      let blocked = false;
      for (const p of vertices) {
        if (p !== a && p !== b && p !== c && inside(flat[p]!, flat[a]!, flat[b]!, flat[c]!)) {
          blocked = true;
          break;
        }
      }
      if (blocked) continue;
      ear = [a, b, c, position];
      break;
    }
    if (ear === null) {
      throw new SurfaceSplitError("no triangle with an area is left to cut; the outline folds flat", "ZERO_AREA_TRIANGLE");
    }
    triangles.push([ear[0], ear[1], ear[2]]);
    vertices.splice(ear[3], 1);
  }
  return [...triangles, [vertices[0]!, vertices[1]!, vertices[2]!]];
}

/**
 * Split an outline into triangles that use its points in its order.
 *
 * @param points - The outline's points, at least {@link MIN_SURFACE_VERTICES} and at most
 *   {@link SURFACE_MAX_VERTICES}, each with finite `x`, `y`, `z`, every point once
 *   (do not repeat the first point at the end)
 * @returns `n - 2` index triples into `points`; each follows the outline's order, so its
 *   right-hand normal points to the outline's positive side
 * @throws {SurfaceSplitError} With one of {@link SURFACE_SPLIT_ERROR_CODES}
 */
export function splitIntoTriangles(points: readonly SurfacePoint[]): SurfaceTriangle[] {
  const xyz = coordinates(points);
  const normal = newell(xyz);
  if (normal[0] === 0 && normal[1] === 0 && normal[2] === 0) {
    if (collinear(xyz)) {
      throw new SurfaceSplitError("the points lie on one line, so the surface has no area", "ZERO_AREA");
    }
    throw new SurfaceSplitError("the outline crosses itself, so its area cancels out", "SELF_INTERSECTING");
  }
  const flat = project(xyz, normal);
  rejectCrossingEdges(flat);
  return clipEars(flat);
}
