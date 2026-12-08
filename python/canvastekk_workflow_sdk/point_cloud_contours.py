"""Loader and validator for the ``point_cloud.contours`` result body (1.0.0, #400).

A contour run stores its GeoJSON in CDS first and then writes one result
file whose body names that file by ID: ``files`` holds exactly one
``contours`` GeoJSON and geometry never travels in the body. The body
records the scan (``source``), the settings (``parameters``), the coordinate
frames and the placement (``spatial``), the grid (``dem``), the line counts
(``counts``) and the algorithm version. It is a report: no verdict, no
verdict inputs, one interval per run, result-file layout ``1.1.0``. The
header ``summary`` repeats what a run row shows without a download.

A scan may legitimately declare no CRS: its lines are stored in the scan's
own frame and the placement is ``local``. When a CRS is declared but its
geographic placement cannot be verified, the lines are still stored locally
and the placement is ``needs_review``; only a verified placement stores
WGS84.

The SDK neither writes nor reads the file in a node. It publishes the body
schema and the summary definition so the publisher, the frontend reader and
the engine share one contract, the way it ships the
``point_cloud_check.check`` and ``ifc.consolidation`` schemas.
"""

from __future__ import annotations

import json
import math
from collections.abc import Mapping, Sequence
from functools import cache
from importlib import resources
from typing import Any

from jsonschema import Draft7Validator
from jsonschema.validators import extend

# Both runtimes must refuse the same document at the same path, so `pattern` is read as ECMA-262
# reads it (docs/decisions.md, "A JSON Schema `pattern` is read as ECMA-262 reads it").
from canvastekk_workflow_sdk.federation import _ecma_pattern

POINT_CLOUD_CONTOURS_SCHEMA = "point_cloud.contours"
POINT_CLOUD_CONTOURS_SCHEMA_VERSION_1_0_0 = "1.0.0"
POINT_CLOUD_CONTOURS_SCHEMA_VERSIONS = (POINT_CLOUD_CONTOURS_SCHEMA_VERSION_1_0_0,)
POINT_CLOUD_CONTOURS_SCHEMA_VERSION = POINT_CLOUD_CONTOURS_SCHEMA_VERSION_1_0_0

_WGS84 = "wgs84"
_REMOVAL_OFF = "none"
_NOISE = "parameters/noise_removal"


def _is_finite_number(_checker: Any, value: Any) -> bool:
    """JSON numbers have no representation for NaN or infinity."""
    if isinstance(value, int):
        return not isinstance(value, bool)
    return isinstance(value, float) and math.isfinite(value)


_Validator = extend(
    Draft7Validator,
    {"pattern": _ecma_pattern},
    type_checker=Draft7Validator.TYPE_CHECKER.redefine("number", _is_finite_number),
)


class PointCloudContoursError(ValueError):
    """The body, the summary or the version is not valid; ``path`` names the first problem (empty is the root)."""

    def __init__(self, message: str, path: str | None = None) -> None:
        super().__init__(message)
        self.path = path


@cache
def load_point_cloud_contours_schema(version: str = POINT_CLOUD_CONTOURS_SCHEMA_VERSION) -> dict[str, Any]:
    """Return a shipped ``point_cloud.contours`` schema; never substitute another version.

    Raises:
        PointCloudContoursError: If the version has no packaged schema resource.
    """
    if version not in POINT_CLOUD_CONTOURS_SCHEMA_VERSIONS:
        raise PointCloudContoursError(f"Unsupported point_cloud.contours body version {version!r}")
    root = resources.files("canvastekk_workflow_sdk").joinpath(
        "data", "schemas", "result-body", POINT_CLOUD_CONTOURS_SCHEMA
    )
    try:
        return json.loads(root.joinpath(f"{version}.json").read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise PointCloudContoursError(f"Unsupported point_cloud.contours body version {version!r}") from exc


@cache
def _validator(version: str) -> Draft7Validator:
    return _Validator(load_point_cloud_contours_schema(version))


@cache
def _summary_validator(version: str) -> Draft7Validator:
    return _Validator(
        {"allOf": [{"$ref": "#/definitions/summary"}], "definitions": load_point_cloud_contours_schema(version)["definitions"]}
    )


def validate_point_cloud_contours_summary(
    summary: Mapping[str, Any], version: str = POINT_CLOUD_CONTOURS_SCHEMA_VERSION
) -> None:
    """Check a result file's header ``summary`` against the 1.0.0 definition.

    The extra rule: the elevation range is not reversed.

    Raises:
        PointCloudContoursError: Naming the first problem found, by path.
    """
    errors = sorted(_summary_validator(version).iter_errors(summary), key=_error_path)
    if errors:
        raise _first_error(errors, "summary")
    if summary["z_max_m"] < summary["z_min_m"]:
        raise _refuse("summary", "z_max_m", "z_max_m is not below z_min_m")


def validate_point_cloud_contours_body(
    body: Mapping[str, Any], version: str = POINT_CLOUD_CONTOURS_SCHEMA_VERSION
) -> None:
    """Check a body against its schema, then the rules a schema cannot state.

    The extra rules: index lines are a subset of the lines; filled cells and
    the elevation range sit inside the grid; the stored file is WGS84 exactly
    when the placement is verified; noise removal that is off carries no
    settings and removed no point, and a method that ran records its point
    counts and kept no more points than it was offered; local bounds are
    ordered ``[xmin, ymin, xmax, ymax]``.

    Raises:
        PointCloudContoursError: Naming the first problem found, by path.
    """
    errors = sorted(_validator(version).iter_errors(body), key=_error_path)
    if errors:
        raise _first_error(errors, "body")
    counts = body["counts"]
    if counts["index_features"] > counts["features"]:
        raise _refuse("body", "counts/index_features", "index lines are contour lines, so there cannot be more of them")
    dem = body["dem"]
    if dem["cells_filled"] > dem["cells_total"]:
        raise _refuse("body", "dem/cells_filled", "cells_filled cannot exceed cells_total")
    if dem["z_max_m"] < dem["z_min_m"]:
        raise _refuse("body", "dem/z_max_m", "z_max_m is not below z_min_m")
    stored = body["files"][0]
    if (stored["crs_space"] == _WGS84) != (body["spatial"]["placement"] == _WGS84):
        raise _refuse("body", "files/0/crs_space", "the file is wgs84 exactly when the placement is wgs84; any other placement stores local metres")
    _check_noise_removal(body["parameters"]["noise_removal"])
    xmin, ymin, xmax, ymax = body["spatial"]["bbox_local"]
    if xmin > xmax or ymin > ymax:
        raise _refuse("body", "spatial/bbox_local", "bounds are [xmin, ymin, xmax, ymax]: xmin must not exceed xmax, nor ymin ymax")


def _check_noise_removal(noise: Mapping[str, Any]) -> None:
    before = noise.get("points_before")
    after = noise.get("points_after")
    if noise["method"] == _REMOVAL_OFF:
        if noise.get("parameters"):
            raise _refuse("body", f"{_NOISE}/parameters", "noise removal is off, so it carries no settings")
        if before is not None and after is not None and before != after:
            raise _refuse("body", f"{_NOISE}/points_after", "noise removal is off, so it removed no point")
    elif before is None or after is None:
        raise _refuse("body", f"{_NOISE}/points_before", "a noise-removal method records points_before and points_after")
    if before is not None and after is not None and after > before:
        raise _refuse("body", f"{_NOISE}/points_after", "noise removal cannot add points")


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


def _first_error(errors: Sequence[Any], what: str) -> PointCloudContoursError:
    first = errors[0]
    steps = _error_path(first)
    return PointCloudContoursError(
        f"point_cloud.contours {what} is invalid at {'/'.join(steps) or '(root)'}: {first.message}", "/".join(steps)
    )


def _refuse(what: str, path: str, message: str) -> PointCloudContoursError:
    return PointCloudContoursError(f"point_cloud.contours {what} is invalid at {path}: {message}", path)


__all__ = [
    "POINT_CLOUD_CONTOURS_SCHEMA",
    "POINT_CLOUD_CONTOURS_SCHEMA_VERSION",
    "POINT_CLOUD_CONTOURS_SCHEMA_VERSIONS",
    "POINT_CLOUD_CONTOURS_SCHEMA_VERSION_1_0_0",
    "PointCloudContoursError",
    "load_point_cloud_contours_schema",
    "validate_point_cloud_contours_body",
    "validate_point_cloud_contours_summary",
]
