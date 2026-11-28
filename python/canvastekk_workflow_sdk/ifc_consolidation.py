"""Loader and validator for the ``ifc.consolidation`` result body (#300).

The IFC consolidate node merges several member IFC files into one model. This
body records which member file each element came from, so a later reader can
name the original file of a flagged element instead of guessing.

It is an intermediate node artifact. It is never the run's result, never the
reserved ``result_file`` output, and never the ``__end__`` key.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from functools import cache
from importlib import resources
from typing import Any

from jsonschema import Draft7Validator

IFC_CONSOLIDATION_SCHEMA = "ifc.consolidation"
IFC_CONSOLIDATION_SCHEMA_VERSION = "1.0.0"
IFC_CONSOLIDATION_SCHEMA_VERSIONS = (IFC_CONSOLIDATION_SCHEMA_VERSION,)


class IfcConsolidationError(ValueError):
    """The ``ifc.consolidation`` body or version is not valid."""


@cache
def load_ifc_consolidation_schema(version: str = IFC_CONSOLIDATION_SCHEMA_VERSION) -> dict[str, Any]:
    """Return a shipped ``ifc.consolidation`` schema; never substitute another version.

    Raises:
        IfcConsolidationError: If the version has no packaged schema resource.
    """
    if version not in IFC_CONSOLIDATION_SCHEMA_VERSIONS:
        raise IfcConsolidationError(f"Unsupported ifc.consolidation body version {version!r}")
    root = resources.files("canvastekk_workflow_sdk").joinpath(
        "data", "schemas", "result-body", IFC_CONSOLIDATION_SCHEMA
    )
    try:
        return json.loads(root.joinpath(f"{version}.json").read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise IfcConsolidationError(f"Unsupported ifc.consolidation body version {version!r}") from exc


@cache
def _validator(version: str) -> Draft7Validator:
    return Draft7Validator(load_ifc_consolidation_schema(version))


def validate_ifc_consolidation_body(body: Mapping[str, Any], version: str = IFC_CONSOLIDATION_SCHEMA_VERSION) -> None:
    """Check a body against its schema, then the rules a schema cannot state.

    The extra rules: every ``duplicate_global_ids`` entry lists two or more
    files, every element listing two or more files is a duplicate, and every
    listed file is a member file.

    Raises:
        IfcConsolidationError: Naming the first problem found.
    """
    errors = sorted(_validator(version).iter_errors(body), key=lambda e: list(e.absolute_path))
    if errors:
        first = errors[0]
        where = "/".join(str(p) for p in first.absolute_path) or "(root)"
        raise IfcConsolidationError(f"ifc.consolidation body is invalid at {where}: {first.message}")
    members = {m["file_id"] for m in body["member_files"]}
    sources: Mapping[str, list[int]] = body["element_sources"]
    duplicates = set(body["duplicate_global_ids"])
    for guid, file_ids in sources.items():
        stray = [f for f in file_ids if f not in members]
        if stray:
            raise IfcConsolidationError(f"ifc.consolidation element {guid!r} names non-member files {stray}")
        if (len(file_ids) > 1) != (guid in duplicates):
            raise IfcConsolidationError(
                f"ifc.consolidation element {guid!r} must be in duplicate_global_ids exactly when it lists 2+ files"
            )
    missing = duplicates - sources.keys()
    if missing:
        raise IfcConsolidationError(f"ifc.consolidation duplicate_global_ids not in element_sources: {sorted(missing)}")


__all__ = [
    "IFC_CONSOLIDATION_SCHEMA",
    "IFC_CONSOLIDATION_SCHEMA_VERSION",
    "IFC_CONSOLIDATION_SCHEMA_VERSIONS",
    "IfcConsolidationError",
    "load_ifc_consolidation_schema",
    "validate_ifc_consolidation_body",
]
