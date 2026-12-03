"""Split a user surface into triangles using only its own points (#353).

A user surface is an ordered outline of points, anticlockwise seen from the
side that reads positive. The split keeps the given order and the given
points: no best-fit plane, no new or moved points. Ear clipping starts at the
first point, so a convex outline becomes the fan from it: A, B, C, D gives
(A, B, C) and (A, C, D), folded along A-C. Reordering the points to B, C, D, A
folds along B-D instead. Every triangle keeps the outline's order, so all its
normals point to the same side as the outline.

The TypeScript SDK ships the same function (``splitIntoTriangles``); both
runtimes run the shared vectors in ``schemas/surface-triangles/vectors/split.json``.
Only ``+ - * /``, comparisons and ``sqrt`` are used, in the same order in both
languages, so the two give the same triangles for the same points.

Array read/write stays in the nodes: this module takes and returns plain
Python values only.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any

MIN_SURFACE_VERTICES = 3
SURFACE_MAX_VERTICES = 1000
SURFACE_TRIANGLE_SPLIT_SCHEMA = "surface-triangles-split/v1"

TOO_FEW_POINTS = "TOO_FEW_POINTS"
TOO_MANY_POINTS = "TOO_MANY_POINTS"
INVALID_POINT = "INVALID_POINT"
REPEATED_POINT = "REPEATED_POINT"
ZERO_AREA = "ZERO_AREA"
SELF_INTERSECTING = "SELF_INTERSECTING"
ZERO_AREA_TRIANGLE = "ZERO_AREA_TRIANGLE"

SURFACE_SPLIT_ERROR_CODES = (
    TOO_FEW_POINTS,
    TOO_MANY_POINTS,
    INVALID_POINT,
    REPEATED_POINT,
    ZERO_AREA,
    SELF_INTERSECTING,
    ZERO_AREA_TRIANGLE,
)

SurfacePoint = Mapping[str, Any]
"""A point as the workflow input carries it: ``{"x": …, "y": …, "z": …}``."""

SurfaceTriangle = tuple[int, int, int]


class SurfaceSplitError(ValueError):
    """The outline cannot be split; ``code`` names the rule it broke."""

    def __init__(self, message: str, code: str) -> None:
        super().__init__(message)
        self.code = code


def split_into_triangles(points: Sequence[SurfacePoint]) -> list[SurfaceTriangle]:
    """Split an outline into triangles that use its points in its order.

    Args:
        points: The outline's points, at least :data:`MIN_SURFACE_VERTICES` and
            at most :data:`SURFACE_MAX_VERTICES`, each ``{"x", "y", "z"}`` with
            finite numbers, every point once (do not repeat the first point at
            the end).

    Returns:
        ``n - 2`` index triples into ``points``. Each triple follows the
        outline's order, so its right-hand normal points to the outline's
        positive side.

    Raises:
        SurfaceSplitError: With one of :data:`SURFACE_SPLIT_ERROR_CODES`.
    """
    xyz = _coordinates(points)
    normal = _newell(xyz)
    if normal == (0.0, 0.0, 0.0):
        if _collinear(xyz):
            raise SurfaceSplitError("the points lie on one line, so the surface has no area", ZERO_AREA)
        raise SurfaceSplitError("the outline crosses itself, so its area cancels out", SELF_INTERSECTING)
    flat = _project(xyz, normal)
    _reject_crossing_edges(flat)
    return _clip_ears(flat)


def _coordinates(points: Sequence[SurfacePoint]) -> list[tuple[float, float, float]]:
    count = len(points)
    if count < MIN_SURFACE_VERTICES:
        raise SurfaceSplitError(
            f"a surface needs at least {MIN_SURFACE_VERTICES} points; got {count}", TOO_FEW_POINTS
        )
    if count > SURFACE_MAX_VERTICES:
        raise SurfaceSplitError(
            f"a surface takes at most {SURFACE_MAX_VERTICES} points; got {count}", TOO_MANY_POINTS
        )
    xyz: list[tuple[float, float, float]] = []
    for index, point in enumerate(points):
        try:
            raw = (point["x"], point["y"], point["z"])
        except (KeyError, TypeError, IndexError) as exc:
            raise SurfaceSplitError(f"point {index} needs x, y and z; got {point!r}", INVALID_POINT) from exc
        values: list[float] = []
        for axis, value in zip("xyz", raw, strict=True):
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise SurfaceSplitError(f"point {index} {axis} is not a number; got {value!r}", INVALID_POINT)
            number = float(value)
            if not math.isfinite(number):
                raise SurfaceSplitError(f"point {index} {axis} is not finite; got {value!r}", INVALID_POINT)
            values.append(number)
        xyz.append((values[0], values[1], values[2]))
    for i in range(count):
        for j in range(i + 1, count):
            if xyz[i] == xyz[j]:
                if j == count - 1 and i == 0:
                    raise SurfaceSplitError(
                        f"point {j} repeats point {i}; give each point once, without closing the ring",
                        REPEATED_POINT,
                    )
                raise SurfaceSplitError(f"point {j} repeats point {i}", REPEATED_POINT)
    return xyz


def _newell(xyz: Sequence[tuple[float, float, float]]) -> tuple[float, float, float]:
    """The outline's normal by Newell's method; it points to the positive side."""
    nx = ny = nz = 0.0
    for i, (x, y, z) in enumerate(xyz):
        xn, yn, zn = xyz[(i + 1) % len(xyz)]
        nx += (y - yn) * (z + zn)
        ny += (z - zn) * (x + xn)
        nz += (x - xn) * (y + yn)
    return (nx, ny, nz)


def _collinear(xyz: Sequence[tuple[float, float, float]]) -> bool:
    x0, y0, z0 = xyz[0]
    far = max(
        xyz, key=lambda p: (p[0] - x0) * (p[0] - x0) + (p[1] - y0) * (p[1] - y0) + (p[2] - z0) * (p[2] - z0)
    )
    dx, dy, dz = far[0] - x0, far[1] - y0, far[2] - z0
    for x, y, z in xyz:
        rx, ry, rz = x - x0, y - y0, z - z0
        if dy * rz - dz * ry != 0.0 or dz * rx - dx * rz != 0.0 or dx * ry - dy * rx != 0.0:
            return False
    return True


def _project(
    xyz: Sequence[tuple[float, float, float]], normal: tuple[float, float, float]
) -> list[tuple[float, float]]:
    """Flat coordinates in the plane perpendicular to ``normal``.

    The basis (u, v, n) is right-handed, so the outline reads anticlockwise in
    the (u, v) plane whatever its winding in world coordinates.
    """
    nx, ny, nz = normal
    length = math.sqrt(nx * nx + ny * ny + nz * nz)
    hx, hy, hz = nx / length, ny / length, nz / length
    # The reference axis is the one the normal leans on least, so u never degenerates.
    if abs(hx) < abs(hy) and abs(hx) < abs(hz):
        ax, ay, az = 1.0, 0.0, 0.0
    elif abs(hy) < abs(hz):
        ax, ay, az = 0.0, 1.0, 0.0
    else:
        ax, ay, az = 0.0, 0.0, 1.0
    ux, uy, uz = ay * hz - az * hy, az * hx - ax * hz, ax * hy - ay * hx
    ulength = math.sqrt(ux * ux + uy * uy + uz * uz)
    ux, uy, uz = ux / ulength, uy / ulength, uz / ulength
    vx, vy, vz = hy * uz - hz * uy, hz * ux - hx * uz, hx * uy - hy * ux
    return [(x * ux + y * uy + z * uz, x * vx + y * vy + z * vz) for x, y, z in xyz]


def _orient(a: tuple[float, float], b: tuple[float, float], c: tuple[float, float]) -> float:
    """Positive when c lies to the left of a-b for an anticlockwise outline."""
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def _on_segment(p: tuple[float, float], a: tuple[float, float], b: tuple[float, float]) -> bool:
    """p is collinear with a-b: is it between them?"""
    return (
        min(a[0], b[0]) <= p[0] <= max(a[0], b[0]) and min(a[1], b[1]) <= p[1] <= max(a[1], b[1])
    )


def _segments_touch(a: tuple[float, float], b: tuple[float, float], c: tuple[float, float], d: tuple[float, float]) -> bool:
    """Do a-b and c-d share a point, crossing or merely touching?"""
    d1 = _orient(a, b, c)
    d2 = _orient(a, b, d)
    d3 = _orient(c, d, a)
    d4 = _orient(c, d, b)
    if ((d1 > 0 and d2 < 0) or (d1 < 0 and d2 > 0)) and ((d3 > 0 and d4 < 0) or (d3 < 0 and d4 > 0)):
        return True
    if d1 == 0 and _on_segment(c, a, b):
        return True
    if d2 == 0 and _on_segment(d, a, b):
        return True
    if d3 == 0 and _on_segment(a, c, d):
        return True
    return d4 == 0 and _on_segment(b, c, d)


def _reject_crossing_edges(flat: Sequence[tuple[float, float]]) -> None:
    count = len(flat)
    for i in range(count):
        a, b = flat[i], flat[(i + 1) % count]
        for j in range(i + 1, count):
            if j == i + 1 or (i == 0 and j == count - 1):
                continue
            c, d = flat[j], flat[(j + 1) % count]
            if _segments_touch(a, b, c, d):
                raise SurfaceSplitError(
                    f"edge {i}-{i + 1} meets edge {j}-{j + 1}; the outline crosses itself", SELF_INTERSECTING
                )


def _inside(p: tuple[float, float], a: tuple[float, float], b: tuple[float, float], c: tuple[float, float]) -> bool:
    """Is p inside or on the anticlockwise triangle a-b-c?"""
    return _orient(a, b, p) >= 0 and _orient(b, c, p) >= 0 and _orient(c, a, p) >= 0


def _clip_ears(flat: Sequence[tuple[float, float]]) -> list[SurfaceTriangle]:
    vertices = list(range(len(flat)))
    triangles: list[SurfaceTriangle] = []
    while len(vertices) > 3:
        ear = None
        # Tips are tried from the second point onward, the first point last, so a
        # convex outline is the fan from its first point.
        for position in [*range(1, len(vertices)), 0]:
            a = vertices[position - 1]
            b = vertices[position]
            c = vertices[(position + 1) % len(vertices)]
            if _orient(flat[a], flat[b], flat[c]) <= 0:
                continue
            if any(_inside(flat[p], flat[a], flat[b], flat[c]) for p in vertices if p not in (a, b, c)):
                continue
            ear = (a, b, c, position)
            break
        if ear is None:
            raise SurfaceSplitError(
                "no triangle with an area is left to cut; the outline folds flat", ZERO_AREA_TRIANGLE
            )
        triangles.append((ear[0], ear[1], ear[2]))
        del vertices[ear[3]]
    triangles.append((vertices[0], vertices[1], vertices[2]))
    return triangles


__all__ = [
    "INVALID_POINT",
    "MIN_SURFACE_VERTICES",
    "REPEATED_POINT",
    "SELF_INTERSECTING",
    "SURFACE_MAX_VERTICES",
    "SURFACE_SPLIT_ERROR_CODES",
    "SURFACE_TRIANGLE_SPLIT_SCHEMA",
    "SurfaceSplitError",
    "TOO_FEW_POINTS",
    "TOO_MANY_POINTS",
    "SurfaceTriangle",
    "ZERO_AREA",
    "ZERO_AREA_TRIANGLE",
    "split_into_triangles",
]
