"""Loader and validator for surface bundle metadata (1.0.0, #353).

A surface bundle is the triangle set a deviation run measures against: the
ordered triangles with their positive side, produced once and read by the
shared measurement node. One bundle has one source: IFC element geometry
grouped into surfaces, or user-drawn surfaces split into triangles by
:mod:`canvastekk_workflow_sdk.surface_triangles`. The big arrays (vertex
coordinates, triangle vertex indices, per-triangle surface index) stay
node-owned files the metadata describes; this module validates the metadata
and never reads or writes the arrays, so the SDK needs no numpy.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from functools import cache
from importlib import resources
from typing import Any

from jsonschema import Draft7Validator

SURFACE_BUNDLE_SCHEMA = "surface-bundle"
SURFACE_BUNDLE_SCHEMA_VERSION = "1.0.0"
SURFACE_BUNDLE_SCHEMA_VERSIONS = (SURFACE_BUNDLE_SCHEMA_VERSION,)

SURFACE_BUNDLE_SOURCE_IFC = "ifc"
SURFACE_BUNDLE_SOURCE_USER = "user"


class SurfaceBundleError(ValueError):
    """The bundle metadata or version is not valid; ``path`` names the first problem."""

    def __init__(self, message: str, path: str | None = None) -> None:
        super().__init__(message)
        self.path = path


@cache
def load_surface_bundle_schema(version: str = SURFACE_BUNDLE_SCHEMA_VERSION) -> dict[str, Any]:
    """Return a shipped surface bundle metadata schema; never substitute another version.

    Raises:
        SurfaceBundleError: If the version has no packaged schema resource.
    """
    if version not in SURFACE_BUNDLE_SCHEMA_VERSIONS:
        raise SurfaceBundleError(f"Unsupported surface bundle metadata version {version!r}")
    root = resources.files("canvastekk_workflow_sdk").joinpath("data", "schemas", SURFACE_BUNDLE_SCHEMA)
    try:
        return json.loads(root.joinpath(f"{version}.json").read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise SurfaceBundleError(f"Unsupported surface bundle metadata version {version!r}") from exc


@cache
def _validator(version: str) -> Draft7Validator:
    return Draft7Validator(load_surface_bundle_schema(version))


def validate_surface_bundle_metadata(
    metadata: Mapping[str, Any], version: str = SURFACE_BUNDLE_SCHEMA_VERSION
) -> None:
    """Check bundle metadata against its schema, then the rules a schema cannot state.

    The extra rules: the three arrays describe the same triangle count and a
    three-wide vertex and triangle table, each in its own file; ``elements``
    and ``surfaces`` rise by index with no repeated element; the surface
    triangle counts add up to the triangle array; an IFC bundle's surfaces
    name known elements, every element has a surface, and every integer
    source file is a member file; a user bundle carries nothing of the IFC
    side and its surfaces have no element.

    Raises:
        SurfaceBundleError: Naming the first problem found, by path.
    """
    errors = sorted(_validator(version).iter_errors(metadata), key=_error_path)
    if errors:
        raise _first_error(errors)
    _check_arrays(metadata["arrays"], metadata["surfaces"])
    _check_tables(metadata)


def _error_path(error: Any) -> list[str]:
    """Sort key: the instance path as text, an unexpected or missing key named as its own last step."""
    steps = [str(p) for p in error.absolute_path]
    if error.validator == "additionalProperties":
        known = set(error.schema.get("properties", {}))
        steps += [str(key) for key in error.instance if key not in known][:1]
    if error.validator == "required":
        steps += [str(key) for key in error.validator_value if key not in error.instance][:1]
    return steps


def _first_error(errors: list[Any]) -> SurfaceBundleError:
    first = errors[0]
    path = "/".join(_error_path(first)) or "(root)"
    return SurfaceBundleError(f"surface bundle metadata is invalid at {path}: {first.message}", path)


def _refuse(path: str, message: str) -> SurfaceBundleError:
    return SurfaceBundleError(f"surface bundle metadata is invalid at {path}: {message}", path)


def _check_arrays(arrays: Mapping[str, Any], surfaces: list[Mapping[str, Any]]) -> None:
    files = {name: arrays[name]["file"] for name in ("vertices", "triangles", "triangle_surface_index")}
    for name in ("triangles", "triangle_surface_index"):
        for other in ("vertices", "triangles"):
            if other != name and files[name] == files[other]:
                raise _refuse(f"arrays/{name}/file", "each array is its own file")
    vertices, triangles, owners = arrays["vertices"]["shape"], arrays["triangles"]["shape"], arrays["triangle_surface_index"]["shape"]
    if len(vertices) != 2 or vertices[1] != 3:
        raise _refuse("arrays/vertices/shape", "vertices are [x, y, z] rows: shape is [n_vertices, 3]")
    if len(triangles) != 2 or triangles[1] != 3:
        raise _refuse("arrays/triangles/shape", "triangles are three vertex indices each: shape is [n_triangles, 3]")
    count = triangles[0]
    if len(owners) != 1 or owners[0] != count:
        raise _refuse(
            "arrays/triangle_surface_index/shape", f"one surface index per triangle: shape is [{count}]"
        )
    declared = sum(surface["triangle_count"] for surface in surfaces)
    if declared != count:
        raise _refuse(
            "arrays/triangles/shape", f"surfaces[].triangle_count adds up to {declared} but the array holds {count} triangles"
        )


def _check_tables(metadata: Mapping[str, Any]) -> None:
    elements = metadata.get("elements", [])
    surfaces = metadata["surfaces"]
    _rising([element["element_index"] for element in elements], "elements", "element_index")
    _rising([surface["surface_index"] for surface in surfaces], "surfaces", "surface_index")
    _unique([element["element_id"] for element in elements], "elements", "element_id")
    if metadata["source"] == SURFACE_BUNDLE_SOURCE_IFC:
        _check_ifc(metadata, elements, surfaces)
        return
    for key in ("ifc", "elements", "skipped", "duplicates_dropped"):
        if key in metadata:
            raise _refuse(key, f"a user bundle carries no {key}")
    for index, surface in enumerate(surfaces):
        if "element_index" in surface:
            raise _refuse(f"surfaces/{index}/element_index", "a user surface is not owned by an IFC element")


def _check_ifc(metadata: Mapping[str, Any], elements: list[Mapping[str, Any]], surfaces: list[Mapping[str, Any]]) -> None:
    known = {element["element_index"] for element in elements}
    owners: set[int] = set()
    for index, surface in enumerate(surfaces):
        if "element_index" not in surface:
            raise _refuse(f"surfaces/{index}/element_index", "an IFC surface names the element that owns it")
        if surface["element_index"] not in known:
            raise _refuse(f"surfaces/{index}/element_index", "names an element that is not in elements")
        owners.add(surface["element_index"])
    for index, element in enumerate(elements):
        if element["element_index"] not in owners:
            raise _refuse(f"elements/{index}/element_index", "an element with triangles has at least one surface")
    member_files = metadata["ifc"]["member_files"]
    _unique([member["file_id"] for member in member_files], "ifc/member_files", "file_id")
    members = {member["file_id"] for member in member_files}
    rows = [
        *[(f"elements/{index}", element) for index, element in enumerate(elements)],
        *[(f"skipped/{index}", row) for index, row in enumerate(metadata.get("skipped", []))],
        *[(f"duplicates_dropped/{index}/{side}", row[side]) for index, row in enumerate(metadata.get("duplicates_dropped", [])) for side in ("kept", "dropped")],
    ]
    for where, row in rows:
        file_id = row.get("element_id_source_file")
        if isinstance(file_id, int) and file_id not in members:
            raise _refuse(f"{where}/element_id_source_file", "names a file that is not in ifc.member_files")
    for index, row in enumerate(metadata.get("duplicates_dropped", [])):
        if row["kept"]["element_id"] != row["dropped"]["element_id"]:
            raise _refuse(f"duplicates_dropped/{index}/dropped/element_id", "a dropped copy has the kept copy's GlobalId")


def _rising(values: list[int], table: str, key: str) -> None:
    for index in range(1, len(values)):
        if values[index] <= values[index - 1]:
            raise _refuse(f"{table}/{index}/{key}", f"{key} values rise from row to row; got {values[index]} after {values[index - 1]}")


def _unique(values: list[Any], table: str, key: str) -> None:
    seen: set[Any] = set()
    for index, value in enumerate(values):
        if value in seen:
            raise _refuse(f"{table}/{index}/{key}", f"{key} {value!r} is listed twice")
        seen.add(value)


__all__ = [
    "SURFACE_BUNDLE_SCHEMA",
    "SURFACE_BUNDLE_SCHEMA_VERSION",
    "SURFACE_BUNDLE_SCHEMA_VERSIONS",
    "SURFACE_BUNDLE_SOURCE_IFC",
    "SURFACE_BUNDLE_SOURCE_USER",
    "SurfaceBundleError",
    "load_surface_bundle_schema",
    "validate_surface_bundle_metadata",
]
