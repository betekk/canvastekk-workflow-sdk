"""``split_into_triangles``: the shared split vectors, rejections and normal side (#353)."""

from __future__ import annotations

import json
import math
from collections.abc import Mapping
from importlib import resources
from pathlib import Path
from typing import Any

import pytest

import canvastekk_workflow_sdk.surface_triangles as surface_triangles
from canvastekk_workflow_sdk.surface_triangles import (
    MIN_SURFACE_VERTICES,
    SURFACE_MAX_VERTICES,
    SURFACE_SPLIT_ERROR_CODES,
    SURFACE_TRIANGLE_SPLIT_SCHEMA,
    SurfaceSplitError,
    split_into_triangles,
)

CANONICAL = Path(__file__).parents[2] / "schemas" / "surface-triangles" / "vectors" / "split.json"
EXPECTED_CASES = {
    "square_folds_along_first_diagonal",
    "square_reordered_folds_along_other_diagonal",
    "concave_l_from_a_convex_vertex",
    "concave_l_from_the_reflex_vertex",
    "repeated_point",
    "two_points",
    "collinear_points",
    "bow_tie",
}


def _packaged_vectors() -> dict[str, Any]:
    root = resources.files("canvastekk_workflow_sdk").joinpath(
        "data", "schemas", "surface-triangles", "vectors", "split.json"
    )
    return json.loads(root.read_text(encoding="utf-8"))


def _points(case: Mapping[str, Any]) -> list[dict[str, float]]:
    return [{"x": p[0], "y": p[1], "z": p[2]} for p in case["points"]]


def _normal(a: Mapping[str, float], b: Mapping[str, float], c: Mapping[str, float]) -> tuple[float, float, float]:
    u = (b["x"] - a["x"], b["y"] - a["y"], b["z"] - a["z"])
    v = (c["x"] - a["x"], c["y"] - a["y"], c["z"] - a["z"])
    return (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])


def test_packaged_vectors_match_canonical_and_cover_the_acceptance_cases() -> None:
    vectors = _packaged_vectors()
    assert vectors == json.loads(CANONICAL.read_text(encoding="utf-8"))
    assert vectors["schema"] == SURFACE_TRIANGLE_SPLIT_SCHEMA == "surface-triangles-split/v1"
    names = {case["name"] for case in vectors["cases"]}
    assert len(names) == len(vectors["cases"]), "case names are unique"
    assert EXPECTED_CASES <= names
    for case in vectors["cases"]:
        assert ("expected" in case) != ("error" in case), case["name"]
        assert case["error"] in SURFACE_SPLIT_ERROR_CODES if "error" in case else True


def test_every_vector_reproduces_in_python() -> None:
    vectors = _packaged_vectors()
    for case in vectors["cases"]:
        points = _points(case)
        if "expected" in case:
            actual = [list(triangle) for triangle in split_into_triangles(points)]
            assert actual == case["expected"], case["name"]
            assert len(actual) == len(points) - 2, case["name"]
        else:
            with pytest.raises(SurfaceSplitError) as refused:
                split_into_triangles(points)
            assert refused.value.code == case["error"], case["name"]


def test_square_is_the_fan_from_the_first_point_and_reordering_moves_the_fold() -> None:
    a, b, c, d = (0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)
    square = [dict(zip("xyz", p)) for p in (a, b, c, d)]
    assert split_into_triangles(square) == [(0, 1, 2), (0, 2, 3)]
    reordered = [dict(zip("xyz", p)) for p in (b, c, d, a)]
    assert split_into_triangles(reordered) == [(0, 1, 2), (0, 2, 3)]
    # B, C, D, A: the second triangle is (B, D, A), so the fold runs along B-D.
    assert reordered[0]["x"] == 1 and reordered[2]["x"] == 0


def test_concave_l_shape_splits_into_four_triangles() -> None:
    outline = [dict(zip("xyz", p)) for p in ((0, 0, 0), (2, 0, 0), (2, 1, 0), (1, 1, 0), (1, 2, 0), (0, 2, 0))]
    assert split_into_triangles(outline) == [(0, 1, 2), (0, 2, 3), (0, 3, 4), (0, 4, 5)]


@pytest.mark.parametrize(
    "case",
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
    ],
)
def test_every_triangle_keeps_the_outline_side(case: str) -> None:
    """Each triangle's right-hand normal points the same way as the outline's own normal."""
    vectors = _packaged_vectors()
    points = _points(next(c for c in vectors["cases"] if c["name"] == case))
    xyz = [(p["x"], p["y"], p["z"]) for p in points]
    outline_normal = surface_triangles._newell(xyz)
    assert outline_normal != (0.0, 0.0, 0.0)
    for i, j, k in split_into_triangles(points):
        triangle = _normal(points[i], points[j], points[k])
        assert sum(t * n for t, n in zip(triangle, outline_normal, strict=True)) > 0, (case, (i, j, k))


def test_too_few_points() -> None:
    with pytest.raises(SurfaceSplitError, match="at least 3 points; got 2") as refused:
        split_into_triangles([{"x": 0, "y": 0, "z": 0}, {"x": 1, "y": 0, "z": 0}])
    assert refused.value.code == "TOO_FEW_POINTS"
    assert MIN_SURFACE_VERTICES == 3


def test_too_many_points() -> None:
    count = SURFACE_MAX_VERTICES + 1
    assert SURFACE_MAX_VERTICES == 1000
    circle = [
        {"x": math.cos(2 * math.pi * i / count), "y": math.sin(2 * math.pi * i / count), "z": 0.0} for i in range(count)
    ]
    with pytest.raises(SurfaceSplitError, match="at most 1000 points; got 1001") as refused:
        split_into_triangles(circle)
    assert refused.value.code == "TOO_MANY_POINTS"


@pytest.mark.parametrize(
    ("point", "message"),
    [
        ({"x": 0, "y": 0}, "point 1 needs x, y and z"),
        ({"x": 0, "y": 0, "z": float("nan")}, "point 1 z is not finite"),
        ({"x": 0, "y": float("inf"), "z": 0}, "point 1 y is not finite"),
        ({"x": 10**400, "y": 0, "z": 0}, "point 1 x is not finite"),
        ({"x": 0, "y": 0, "z": "0"}, "point 1 z is not a number"),
        ({"x": 0, "y": 0, "z": True}, "point 1 z is not a number"),
        ("not a point", "point 1 needs x, y and z"),
    ],
    ids=["missing z", "nan", "inf", "huge int", "text", "boolean", "text point"],
)
def test_invalid_point(point: Any, message: str) -> None:
    with pytest.raises(SurfaceSplitError, match=message) as refused:
        split_into_triangles([{"x": 0, "y": 0, "z": 0}, point, {"x": 1, "y": 1, "z": 0}])
    assert refused.value.code == "INVALID_POINT"


def test_integer_coordinates_are_numbers() -> None:
    assert split_into_triangles([{"x": 0, "y": 0, "z": 0}, {"x": 2, "y": 0, "z": 0}, {"x": 0, "y": 2, "z": 0}]) == [(0, 1, 2)]


def test_repeated_point_names_both_and_a_closed_ring_explains_itself() -> None:
    with pytest.raises(SurfaceSplitError, match="point 2 repeats point 1") as repeated:
        split_into_triangles([{"x": 0, "y": 0, "z": 0}, {"x": 1, "y": 0, "z": 0}, {"x": 1, "y": 0, "z": 0}])
    assert repeated.value.code == "REPEATED_POINT"
    with pytest.raises(SurfaceSplitError, match="without closing the ring") as ring:
        split_into_triangles([{"x": 0, "y": 0, "z": 0}, {"x": 1, "y": 0, "z": 0}, {"x": 1, "y": 1, "z": 0}, {"x": 0, "y": 0, "z": 0}])
    assert ring.value.code == "REPEATED_POINT"


def test_zero_area_and_self_crossing_are_told_apart() -> None:
    with pytest.raises(SurfaceSplitError, match="lie on one line") as flat:
        split_into_triangles([{"x": 0, "y": 0, "z": 0}, {"x": 1, "y": 1, "z": 1}, {"x": 2, "y": 2, "z": 2}])
    assert flat.value.code == "ZERO_AREA"
    bow_tie = [dict(zip("xyz", p)) for p in ((0, 0, 0), (2, 2, 0), (2, 0, 0), (0, 2, 0))]
    with pytest.raises(SurfaceSplitError, match="area cancels out") as cancels:
        split_into_triangles(bow_tie)
    assert cancels.value.code == "SELF_INTERSECTING"
    with pytest.raises(SurfaceSplitError, match="edge 0-1 meets edge 2-3") as crosses:
        split_into_triangles([dict(zip("xyz", p)) for p in ((0, 0, 0), (2, 3, 0), (2, 0, 0), (0, 2, 0))])
    assert crosses.value.code == "SELF_INTERSECTING"


def test_error_is_a_value_error_with_a_code_and_every_code_is_listed() -> None:
    assert issubclass(SurfaceSplitError, ValueError)
    assert set(SURFACE_SPLIT_ERROR_CODES) == {
        "TOO_FEW_POINTS",
        "TOO_MANY_POINTS",
        "INVALID_POINT",
        "REPEATED_POINT",
        "ZERO_AREA",
        "SELF_INTERSECTING",
        "ZERO_AREA_TRIANGLE",
    }
    exported = {
        "MIN_SURFACE_VERTICES",
        "SURFACE_MAX_VERTICES",
        "SURFACE_SPLIT_ERROR_CODES",
        "SURFACE_TRIANGLE_SPLIT_SCHEMA",
        "SurfaceSplitError",
        "split_into_triangles",
    }
    assert exported <= set(surface_triangles.__all__)
