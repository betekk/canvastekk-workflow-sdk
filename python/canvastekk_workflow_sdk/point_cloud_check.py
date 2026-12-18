"""Loader and validator for the ``point_cloud_check.check`` result body (2.0.0, 2.1.0 and 3.0.0).

A Point Cloud Checker result file carries one body of this kind. At 2.0.0 and
2.1.0 a deviation-report (``check.kind`` ``deviation-report``) holds one
``measurements[]`` row per IFC element or user surface with signed deviation
statistics on shared histogram bins, and takes no verdict and no tolerance.
The Absolute Deviation old-input path is written in the same shape with
``check.kind`` ``deviation-scalar``, keeping its verdict and its 1.0.0 counts
until that path is phased out. Never per-point data: every point lives in the
one result layer the body's ``files[]`` describes (LAS, or LAZ/COPC in 2.1.0).

3.0.0 is a new major: the minimal structure any point-cloud check can use.
``check`` and one ``files[]`` entry are required; a ``measurements[]`` row
carries ``points`` and ``max_abs_mm`` on the row; every object accepts extra
keys; no statistic is defined. ``actual`` equals ``max_abs_mm`` when present,
and the validator checks that. 3.0.0 is not additive with 2.x: a producer opts
in per call with ``version="3.0.0"`` and the default stays 2.0.0.

The SDK neither writes nor reads the file in a node. It publishes the body
schema, the header-summary definition and the histogram edges so the
publisher, the frontend reader and the backend nodes share one contract, the
same way it ships the ``model_check.check`` and ``ifc.consolidation`` schemas.
"""

from __future__ import annotations

import json
import math
from bisect import bisect_right
from collections.abc import Mapping, Sequence
from functools import cache
from importlib import resources
from typing import Any

from jsonschema import Draft7Validator

from canvastekk_workflow_sdk.surface_triangles import SurfaceSplitError, split_into_triangles

POINT_CLOUD_CHECK_SCHEMA = "point_cloud_check.check"
POINT_CLOUD_CHECK_SCHEMA_VERSION_2_0_0 = "2.0.0"
POINT_CLOUD_CHECK_SCHEMA_VERSION_2_1_0 = "2.1.0"
POINT_CLOUD_CHECK_SCHEMA_VERSION_3_0_0 = "3.0.0"
POINT_CLOUD_CHECK_SCHEMA_VERSIONS = (
    POINT_CLOUD_CHECK_SCHEMA_VERSION_2_0_0,
    POINT_CLOUD_CHECK_SCHEMA_VERSION_2_1_0,
    POINT_CLOUD_CHECK_SCHEMA_VERSION_3_0_0,
)
POINT_CLOUD_CHECK_SCHEMA_VERSION = POINT_CLOUD_CHECK_SCHEMA_VERSION_2_0_0

DEVIATION_REPORT_KIND = "deviation-report"
DEVIATION_SCALAR_KIND = "deviation-scalar"

DEVIATION_HISTOGRAM_BIN_COUNT = 500
DEVIATION_HISTOGRAM_OVERFLOW_BELOW_INDEX = 500
DEVIATION_HISTOGRAM_OVERFLOW_ABOVE_INDEX = 501



def _histogram_bins() -> tuple[float, ...]:
    """0.5 mm wide bins from -10 to +10, 1 mm wide to +-50, 5 mm wide to +-1000: 501 edges."""
    edges: list[float] = []
    for start, stop, step in ((-1000, -50, 5), (-49, -10, 1), (-9.5, 10, 0.5), (11, 50, 1), (55, 1000, 5)):
        value = start
        while value <= stop:
            edges.append(float(value))
            value += step
    return tuple(edges)


DEVIATION_HISTOGRAM_BINS_MM: tuple[float, ...] = _histogram_bins()
"""The shared signed bin edges (millimetres) every 2.0.0 histogram counts into."""


class PointCloudCheckError(ValueError):
    """The body, the summary or the version is not valid; ``path`` names the first problem."""

    def __init__(self, message: str, path: str | None = None) -> None:
        super().__init__(message)
        self.path = path


@cache
def load_point_cloud_check_schema(version: str = POINT_CLOUD_CHECK_SCHEMA_VERSION) -> dict[str, Any]:
    """Return a shipped ``point_cloud_check.check`` schema; never substitute another version.

    Raises:
        PointCloudCheckError: If the version has no packaged schema resource.
    """
    if version not in POINT_CLOUD_CHECK_SCHEMA_VERSIONS:
        raise PointCloudCheckError(f"Unsupported point_cloud_check.check body version {version!r}")
    root = resources.files("canvastekk_workflow_sdk").joinpath(
        "data", "schemas", "result-body", POINT_CLOUD_CHECK_SCHEMA
    )
    try:
        return json.loads(root.joinpath(f"{version}.json").read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise PointCloudCheckError(f"Unsupported point_cloud_check.check body version {version!r}") from exc


@cache
def _validator(version: str) -> Draft7Validator:
    return Draft7Validator(load_point_cloud_check_schema(version))


@cache
def _summary_validator(version: str) -> Draft7Validator:
    return Draft7Validator(
        {"allOf": [{"$ref": "#/definitions/summary"}], "definitions": load_point_cloud_check_schema(version)["definitions"]}
    )


def deviation_histogram_bin_index(value_mm: float) -> int | None:
    """The shared histogram bin a signed deviation in millimetres counts into.

    Bin ``i`` covers ``[edges[i], edges[i+1])`` for ``i`` in ``0..499``;
    :data:`DEVIATION_HISTOGRAM_OVERFLOW_BELOW_INDEX` holds values below the
    lowest edge and :data:`DEVIATION_HISTOGRAM_OVERFLOW_ABOVE_INDEX` values at
    or above the highest. Returns ``None`` for a value that is not a finite
    number (not measured), as the TypeScript twin does.
    """
    if isinstance(value_mm, bool) or not isinstance(value_mm, (int, float)):
        return None
    try:
        number = float(value_mm)
    except OverflowError:
        return None
    if not math.isfinite(number):
        return None
    if number < DEVIATION_HISTOGRAM_BINS_MM[0]:
        return DEVIATION_HISTOGRAM_OVERFLOW_BELOW_INDEX
    if number >= DEVIATION_HISTOGRAM_BINS_MM[-1]:
        return DEVIATION_HISTOGRAM_OVERFLOW_ABOVE_INDEX
    return bisect_right(DEVIATION_HISTOGRAM_BINS_MM, number) - 1


def validate_point_cloud_check_summary(
    summary: Mapping[str, Any], version: str = POINT_CLOUD_CHECK_SCHEMA_VERSION
) -> None:
    """Check a result file's header ``summary`` against the selected version's definition.

    Raises:
        PointCloudCheckError: Naming the first problem found, by path.
    """
    errors = sorted(_summary_validator(version).iter_errors(summary), key=_error_path)
    if errors:
        raise _first_error(errors, "summary")


def validate_point_cloud_check_body(
    body: Mapping[str, Any], version: str = POINT_CLOUD_CHECK_SCHEMA_VERSION
) -> None:
    """Check a body against its schema, then the rules a schema cannot state.

    At 3.0.0 the one extra rule is that ``actual`` equals ``max_abs_mm`` when
    present. At 2.x the extra rules are: histogram pairs rise by bin index; an
    element or duplicate row names its element; a user-surface row carries no
    element identity and records the vertices and triangles the SDK split
    gives for them; face, edge and vertex point counts add up to the row's
    points.

    Raises:
        PointCloudCheckError: Naming the first problem found, by path.
    """
    errors = sorted(_validator(version).iter_errors(body), key=_error_path)
    if errors:
        raise _first_error(errors, "body")
    if version == POINT_CLOUD_CHECK_SCHEMA_VERSION_3_0_0:
        _check_minimal_rows(body)
        return
    if body["check"]["kind"] == DEVIATION_REPORT_KIND:
        for key in body.get("parameters", {}):
            if "tolerance" in key:
                raise _refuse(f"parameters/{key}", "a deviation-report takes no tolerance parameter; tolerance is the user's choice on the results page")
    for index, row in enumerate(body["measurements"]):
        _check_row(row, f"measurements/{index}")


def _error_path(error: Any) -> list[str]:
    """Sort key: the instance path as text, an unexpected key named as its own last step."""
    return [str(p) for p in error.absolute_path] + _named_key(error)


def _named_key(error: Any) -> list[str]:
    """The key a schema error is about, when it names one: an unexpected key or a missing required one."""
    if error.validator == "additionalProperties":
        known = set(error.schema.get("properties", {}))
        for key in error.instance:
            if key not in known:
                return [str(key)]
    if error.validator == "required":
        missing = [key for key in error.validator_value if key not in error.instance]
        if missing:
            return [str(missing[0])]
    return []


def _first_error(errors: Sequence[Any], what: str) -> PointCloudCheckError:
    first = errors[0]
    steps = _error_path(first)
    path = "/".join(steps) or "(root)"
    return PointCloudCheckError(f"point_cloud_check.check {what} is invalid at {path}: {first.message}", "/".join(steps))


def _refuse(path: str, message: str) -> PointCloudCheckError:
    return PointCloudCheckError(f"point_cloud_check.check body is invalid at {path}: {message}", path)


def _check_minimal_rows(body: Mapping[str, Any]) -> None:
    """3.0.0's one rule a schema cannot state: ``actual`` equals ``max_abs_mm`` when present."""
    for index, row in enumerate(body.get("measurements", [])):
        if "actual" in row and row["actual"] != row["max_abs_mm"]:
            raise _refuse(f"measurements/{index}/actual", "actual must equal max_abs_mm")


def _check_row(row: Mapping[str, Any], where: str) -> None:
    check = row["check"]
    kind = row["kind"]
    if check in ("element_deviation", "duplicate_dropped") and "element_id" not in row:
        raise _refuse(where, f"a {check} row names its element with element_id and element_id_type")
    if check == "surface_deviation" and "element_id" in row:
        raise _refuse(where, "a surface_deviation row describes a user surface and carries no element_id")
    extra = row.get("extra")
    if kind != "observation" or "points" not in extra:
        return
    _check_histogram(extra["histogram"], f"{where}/extra/histogram")
    counts = [extra.get(key) for key in ("face_points", "edge_points", "vertex_points")]
    if None not in counts and sum(counts) != extra["points"]:
        raise _refuse(where, f"face_points + edge_points + vertex_points must equal points ({extra['points']})")
    for index, surface in enumerate(extra.get("surfaces", [])):
        surface_where = f"{where}/extra/surfaces/{index}"
        _check_histogram(surface["histogram"], f"{surface_where}/histogram")
        if surface["points"] > extra["points"]:
            raise _refuse(surface_where, "a surface cannot hold more points than its element")
    has_outline = "vertices" in extra or "triangles" in extra
    if check == "surface_deviation":
        if not ("vertices" in extra and "triangles" in extra):
            raise _refuse(f"{where}/extra", "a user surface row records the vertices and the triangles used")
        _check_triangles(extra, f"{where}/extra")
    elif has_outline:
        raise _refuse(f"{where}/extra", "vertices and triangles belong to surface_deviation rows")


def _check_histogram(pairs: Sequence[Sequence[int]], where: str) -> None:
    previous = -1
    for pair in pairs:
        if pair[0] <= previous:
            raise _refuse(where, "histogram pairs must rise by bin_index, one pair per bin")
        previous = pair[0]


def _check_triangles(extra: Mapping[str, Any], where: str) -> None:
    try:
        expected = [list(triangle) for triangle in split_into_triangles(extra["vertices"])]
    except SurfaceSplitError as exc:
        raise _refuse(f"{where}/vertices", f"the outline cannot be split: {exc}") from exc
    if extra["triangles"] != expected:
        raise _refuse(f"{where}/triangles", "triangles must be the SDK split of vertices (split_into_triangles)")


__all__ = [
    "DEVIATION_HISTOGRAM_BIN_COUNT",
    "DEVIATION_HISTOGRAM_BINS_MM",
    "DEVIATION_HISTOGRAM_OVERFLOW_ABOVE_INDEX",
    "DEVIATION_HISTOGRAM_OVERFLOW_BELOW_INDEX",
    "DEVIATION_REPORT_KIND",
    "DEVIATION_SCALAR_KIND",
    "POINT_CLOUD_CHECK_SCHEMA",
    "POINT_CLOUD_CHECK_SCHEMA_VERSION",
    "POINT_CLOUD_CHECK_SCHEMA_VERSIONS",
    "POINT_CLOUD_CHECK_SCHEMA_VERSION_2_0_0",
    "POINT_CLOUD_CHECK_SCHEMA_VERSION_2_1_0",
    "POINT_CLOUD_CHECK_SCHEMA_VERSION_3_0_0",
    "PointCloudCheckError",
    "deviation_histogram_bin_index",
    "load_point_cloud_check_schema",
    "validate_point_cloud_check_body",
    "validate_point_cloud_check_summary",
]
