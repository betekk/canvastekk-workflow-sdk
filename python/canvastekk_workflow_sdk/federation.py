"""The IFC federation artifact schemas and their shared header (#372, epic betekk/canvastekk-tracker#4429).

Federation nodes hand each other files that any consumer must understand
without knowing which node wrote them: which schema a file follows, which
files went into it and in which coordinate frame it is expressed. Every
artifact therefore carries the same self-describing header and the same
unit-keyed output. The schemas live in ``schemas/federation/`` and ship with
the wheel; the canonical writer (:mod:`canvastekk_workflow_sdk.canonical_json`)
writes the files.

This module reads them. It loads a shipped schema, validates the shared
header on its own, validates a whole artifact and reads one from a file. A
schema states most of the contract; the rules a schema cannot state are
checked here, in the same order and with the same paths as the TypeScript
SDK's ``federation.ts``:

- header: files are in priority order with no file listed twice, there is one
  alignment per file, and a file has an alignment exactly when it is not
  excluded;
- units: they rise by ``unit_id`` with none repeated, and each unit's ``step`` and
  file indexes agree with its ``unit_id`` and the header (the schema already ties
  a unit's ``scope`` to its ``unit_id``);
- merge plan: a copy is renamed exactly when it has a new GlobalId, and an
  excluded file has no decision;
- reconciliation: every GlobalId of the built model belongs to one source
   copy, so a ``model_global_id`` listed twice is refused;
- clash: each element's source priority agrees with the unit's file pair.

Two runtimes must refuse the same files, so ``pattern`` is read as ECMA-262
reads it, the way JSON Schema defines it and Ajv applies it: a pattern ending
in ``$`` does not match a string that ends in a newline. Python's ``re`` would
accept that.

The merge plan judges nothing and neither does this module: a refused file is
one that breaks its own contract, never one whose content is unwelcome.
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Iterator, Mapping
from functools import cache
from importlib import resources
from pathlib import Path
from types import MappingProxyType
from typing import Any

from jsonschema import Draft7Validator, ValidationError
from jsonschema.validators import extend

FEDERATION_HEADER_VERSION = "1.0.0"
"""Version of the shared header this SDK ships."""

FEDERATION_HEADER_VERSIONS = (FEDERATION_HEADER_VERSION,)
"""Every header version this SDK ships."""

FEDERATION_SCHEMA_VERSION = "1.0.0"
"""Version of every federation artifact schema this SDK ships."""

IFC_PREFLIGHT_SCHEMA = "ifc.preflight"
"""Label of the readiness facts of each file and of each file pair."""

IFC_IDENTITY_MATCHES_SCHEMA = "ifc.identity_matches"
"""Label of the identity facts: GlobalId groups, coincident pairs, offsets between files."""

IFC_MERGE_PLAN_SCHEMA = "ifc.merge_plan"
"""Label of the merge plan, the decision record the consolidated model is built from."""

IFC_PROPERTY_DIFF_SCHEMA = "ifc.property_diff"
"""Label of the property differences between copies of a GlobalId."""

IFC_GEOMETRY_DIFF_SCHEMA = "ifc.geometry_diff"
"""Label of the geometry comparisons between copies of a GlobalId."""

IFC_CLASH_SCHEMA = "ifc.clash"
"""Label of the tiled hard clash facts with source attribution for both elements."""

IFC_ELEMENT_INDEX_SCHEMA = "ifc.element_index"
"""Label of the per-file GlobalId inventory and physical-element facts."""

IFC_RECONCILIATION_SCHEMA = "ifc.reconciliation"
"""Label of the reconciliation of a consolidated model built from a merge plan."""

FEDERATION_SCHEMAS: Mapping[str, tuple[str, ...]] = MappingProxyType(
    {
        IFC_PREFLIGHT_SCHEMA: (FEDERATION_SCHEMA_VERSION,),
        IFC_IDENTITY_MATCHES_SCHEMA: (FEDERATION_SCHEMA_VERSION,),
        IFC_MERGE_PLAN_SCHEMA: (FEDERATION_SCHEMA_VERSION,),
        IFC_PROPERTY_DIFF_SCHEMA: (FEDERATION_SCHEMA_VERSION,),
        IFC_GEOMETRY_DIFF_SCHEMA: (FEDERATION_SCHEMA_VERSION,),
        IFC_CLASH_SCHEMA: (FEDERATION_SCHEMA_VERSION,),
        IFC_ELEMENT_INDEX_SCHEMA: (FEDERATION_SCHEMA_VERSION,),
        IFC_RECONCILIATION_SCHEMA: (FEDERATION_SCHEMA_VERSION,),
    }
)
"""Every federation artifact schema, with the versions this SDK ships for it."""

EXCLUDED_ALIGNMENT_REASON = "crs_mismatch"
"""`alignment_reason` of a file that is kept out because its georeferencing does not align."""

RENAME_ACTION = "rename"
"""`action` of a merge-plan decision that gives a copy a new GlobalId."""


class FederationSchemaError(ValueError):
    """A federation header or artifact is not valid; ``path`` names the first problem, ``None`` when there is none."""

    def __init__(self, message: str, path: str | None = None) -> None:
        super().__init__(message)
        self.path = path


def _load(parts: tuple[str, ...], what: str, label: str, version: str, versions: tuple[str, ...]) -> dict[str, Any]:
    """Return a shipped federation schema file; never substitute another version."""
    if version not in versions:
        raise FederationSchemaError(f"Unsupported {what} version {version!r} for {label!r}")
    root = resources.files("canvastekk_workflow_sdk").joinpath("data", "schemas", "federation", *parts)
    try:
        return json.loads(root.joinpath(f"{version}.json").read_text(encoding="utf-8"))  # type: ignore[no-any-return]
    except FileNotFoundError as exc:
        raise FederationSchemaError(f"Unsupported {what} version {version!r} for {label!r}") from exc


@cache
def load_federation_header(version: str = FEDERATION_HEADER_VERSION) -> dict[str, Any]:
    """Return the shipped shared header file: the header definition and the other shared definitions.

    Raises:
        FederationSchemaError: If the version has no packaged file.
    """
    return _load(("header",), "federation header", "header", version, FEDERATION_HEADER_VERSIONS)


@cache
def load_federation_schema(schema: str, version: str = FEDERATION_SCHEMA_VERSION) -> dict[str, Any]:
    """Return a shipped federation artifact schema, which embeds the shared definitions unchanged.

    Args:
        schema: The artifact's label, a key of :data:`FEDERATION_SCHEMAS`.
        version: The schema version to load.

    Raises:
        FederationSchemaError: If the label is not a federation schema or the version has no packaged file.
    """
    if schema not in FEDERATION_SCHEMAS:
        raise FederationSchemaError(f"Unsupported federation schema {schema!r}")
    return _load((schema,), "federation schema", schema, version, FEDERATION_SCHEMAS[schema])


def _ecma_pattern(validator: Any, pattern: str, instance: Any, schema: Any) -> Iterator[ValidationError]:
    """``pattern`` as ECMA-262 reads it: ``$`` is the end of the string, not the end of its last line."""
    if not validator.is_type(instance, "string"):
        return
    found = re.search(pattern, instance) is not None
    if found and instance.endswith("\n") and pattern.endswith("$") and not pattern.endswith(r"\$"):
        found = re.search(pattern[:-1] + r"\Z", instance) is not None
    if not found:
        yield ValidationError(f"{instance!r} is not a {pattern!r}", validator="pattern")


_Validator = extend(Draft7Validator, {"pattern": _ecma_pattern})


@cache
def _header_validator(version: str) -> Draft7Validator:
    return _Validator(load_federation_header(version))


@cache
def _validator(schema: str, version: str) -> Draft7Validator:
    return _Validator(load_federation_schema(schema, version))


@cache
def _unit_id() -> re.Pattern[str]:
    """The unit id grammar, read from the schema so the two cannot drift."""
    return re.compile(str(load_federation_header()["definitions"]["unit_id"]["pattern"]))


# Capture groups of the unit id grammar: the index of a file unit, the step index, and the earlier
# file of an across unit.
_FILE, _STEP, _AGAINST = 2, 3, 5


def _error_path(error: Any) -> list[str]:
    """Sort key: the instance path as text, an unexpected or missing key named as its own last step."""
    steps = [str(step) for step in error.absolute_path]
    if error.validator == "additionalProperties":
        known = set(error.schema.get("properties", {}))
        steps += [str(key) for key in error.instance if key not in known][:1]
    if error.validator == "required":
        steps += [str(key) for key in error.validator_value if key not in error.instance][:1]
    return steps


def _first_error(errors: list[Any], what: str) -> FederationSchemaError:
    first = errors[0]
    path = "/".join(_error_path(first)) or "(root)"
    return FederationSchemaError(f"{what} is invalid at {path}: {first.message}", path)


def _refuse(what: str, path: str, message: str) -> FederationSchemaError:
    return FederationSchemaError(f"{what} is invalid at {path}: {message}", path)


def _named(value: Any) -> str:
    """A value as JSON text, for messages (the same text in the TypeScript SDK)."""
    return json.dumps(value)


def _check_header(header: Mapping[str, Any]) -> None:
    """The header rules. Paths sit inside the document (`header/...`), as the schema's own errors do."""
    what = "federation header"
    files = header["files"]
    seen: set[Any] = set()
    for index, entry in enumerate(files):
        if entry["priority"] != index:
            raise _refuse(what, f"header/files/{index}/priority", f"files are in priority order; entry {index} has priority {entry['priority']}")
        file_id = entry["file_id"]
        if file_id in seen:
            raise _refuse(what, f"header/files/{index}/file_id", f"file_id {_named(file_id)} is listed twice")
        seen.add(file_id)
    alignments = header["frame"]["files"]
    if len(alignments) != len(files):
        raise _refuse(what, "header/frame/files", f"one alignment per file, in priority order; {len(alignments)} entries for {len(files)} files")
    for index, entry in enumerate(alignments):
        excluded = entry["alignment_reason"] == EXCLUDED_ALIGNMENT_REASON
        if excluded and entry["alignment"] is not None:
            raise _refuse(what, f"header/frame/files/{index}/alignment", f"a file with alignment_reason {EXCLUDED_ALIGNMENT_REASON} has no alignment")
        if not excluded and entry["alignment"] is None:
            raise _refuse(what, f"header/frame/files/{index}/alignment", f"a file with alignment_reason {entry['alignment_reason']} has an alignment")


def _sort_key(text: str) -> bytes:
    return text.encode("utf-16-be", "surrogatepass")


def _check_units(document: Mapping[str, Any]) -> None:
    """The unit rules the schema cannot state. It already ties each unit's `scope` to its `unit_id`."""
    what = "federation document"
    file_count = len(document["header"]["files"])
    is_clash = document["header"]["schema"] == IFC_CLASH_SCHEMA
    grammar = _unit_id()
    previous: str | None = None
    for index, unit in enumerate(document["units"]):
        unit_id, step = unit["unit_id"], unit["step"]
        match = grammar.fullmatch(unit_id)
        if match is None:
            raise _refuse(what, f"units/{index}/unit_id", f"{_named(unit_id)} is not a unit id")
        file_index = match.group(_FILE)
        step_index = int(file_index if file_index is not None else match.group(_STEP))
        if step_index >= file_count:
            raise _refuse(what, f"units/{index}/unit_id", f"names file {step_index}, which is not in header.files ({file_count} files)")
        if step != step_index:
            raise _refuse(what, f"units/{index}/step", f"step is {step} but unit_id {unit_id} belongs to step {step_index}")
        against = match.group(_AGAINST)
        if against is not None and int(against) >= step_index:
            raise _refuse(what, f"units/{index}/unit_id", f"across unit {unit_id} names file {against}, which is not earlier than step {step_index}")
        if previous is not None and _sort_key(unit_id) <= _sort_key(previous):
            raise _refuse(what, f"units/{index}/unit_id", f"unit_id values rise from record to record; got {unit_id} after {previous}")
        previous = unit_id
        if is_clash:
            earlier = int(against) if against is not None else step_index
            _check_clash_sources(unit, index, (earlier, step_index))


def _check_clash_sources(unit: Mapping[str, Any], unit_index: int, expected: tuple[int, int]) -> None:
    """Require the two source priorities to match the tile's validated file pair."""
    for clash_index, clash in enumerate(unit["clashes"]):
        for element_index, (element, priority) in enumerate(zip(clash["elements"], expected, strict=True)):
            if element["priority"] != priority:
                raise _refuse(
                    "federation document",
                    f"units/{unit_index}/clashes/{clash_index}/elements/{element_index}/priority",
                    f"element must come from file {priority} in unit {unit['unit_id']}, got file {element['priority']}",
                )


def _check_merge_plan(document: Mapping[str, Any]) -> None:
    what = "federation document"
    units = document["units"]
    excluded = {unit["step"] for unit in units if unit["scope"] == "file" and unit["merge_blockers"]}
    for unit_index, unit in enumerate(units):
        for decision_index, decision in enumerate(unit["decisions"]):
            where = f"units/{unit_index}/decisions/{decision_index}"
            if (decision["action"] == RENAME_ACTION) != ("new_global_id" in decision):
                raise _refuse(what, f"{where}/new_global_id", f"a copy with action {RENAME_ACTION} has new_global_id, and only such a copy has one")
            if decision["priority"] in excluded:
                raise _refuse(what, f"{where}/priority", f"file {decision['priority']} is excluded by its merge_blockers, so none of its copies enter the plan")


def _check_reconciliation(document: Mapping[str, Any]) -> None:
    """The reconciliation rule the schema cannot state: a GlobalId of the built model belongs to one source copy."""
    what = "federation document"
    seen: set[str] = set()
    for unit_index, unit in enumerate(document["units"]):
        for copy_index, copy in enumerate(unit["copies"]):
            model_global_id = copy.get("model_global_id")
            if model_global_id is None:
                continue
            if model_global_id in seen:
                raise _refuse(
                    what,
                    f"units/{unit_index}/copies/{copy_index}/model_global_id",
                    f"model_global_id {_named(model_global_id)} is listed twice; "
                    "every GlobalId in the built model belongs to one source copy",
                )
            seen.add(model_global_id)


def _unsupported(schema: str, version: str) -> FederationSchemaError:
    if schema not in FEDERATION_SCHEMAS:
        return FederationSchemaError(f"Unsupported federation schema {schema!r}")
    return FederationSchemaError(f"Unsupported federation schema version {version!r} for {schema!r}")


def validate_federation_header(header: Any, version: str = FEDERATION_HEADER_VERSION) -> None:
    """Check the shared header of a federation artifact against its schema, then the rules a schema cannot state.

    The extra rules: files are in priority order with no file listed twice, there is one alignment per
    file, and a file has an alignment exactly when it is not excluded.

    Args:
        header: The ``header`` member of a federation artifact.
        version: The header version to check against.

    Raises:
        FederationSchemaError: If the version has no packaged file, or naming the first problem found, by path.
    """
    errors = sorted(_header_validator(version).iter_errors({"header": header}), key=_error_path)
    if errors:
        raise _first_error(errors, "federation header")
    _check_header(header)


def validate_federation_document(document: Any, schema: str, version: str = FEDERATION_SCHEMA_VERSION) -> None:
    """Check a federation artifact against its schema, the shared header and the rules a schema cannot state.

    The schema pins the artifact's label and version, so a document that names another artifact is
    refused at ``header/schema``. The extra rules are those of :func:`validate_federation_header`, the
    unit rules (units rise by ``unit_id``; each unit's ``step`` and file indexes agree with its
    ``unit_id`` and the header), for the merge plan that a copy is renamed exactly when it has a new
    GlobalId and that an excluded file has no decision, for the reconciliation that a GlobalId
    of the built model is listed once, and for a clash that both sources match the unit's file pair.

    Args:
        document: The parsed artifact.
        schema: The artifact's label, a key of :data:`FEDERATION_SCHEMAS`.
        version: The schema version to check against.

    Raises:
        FederationSchemaError: If the label or version is not shipped, or naming the first problem found, by path.
    """
    if version not in FEDERATION_SCHEMAS.get(schema, ()):
        raise _unsupported(schema, version)
    errors = sorted(_validator(schema, version).iter_errors(document), key=_error_path)
    if errors:
        raise _first_error(errors, f"{schema} document")
    _check_header(document["header"])
    _check_units(document)
    if schema == IFC_MERGE_PLAN_SCHEMA:
        _check_merge_plan(document)
    if schema == IFC_RECONCILIATION_SCHEMA:
        _check_reconciliation(document)


def _refuse_constant(name: str) -> Any:
    raise ValueError(f"{name} is not JSON")


def read_federation_document(
    path: str | os.PathLike[str], schema: str, version: str = FEDERATION_SCHEMA_VERSION
) -> dict[str, Any]:
    """Read a federation artifact from a JSON file and validate it.

    Args:
        path: The file to read.
        schema: The artifact's label, a key of :data:`FEDERATION_SCHEMAS`.
        version: The schema version to check against.

    Returns:
        The parsed artifact.

    Raises:
        FederationSchemaError: If the label or version is not shipped, the file is not JSON (``NaN``
            and ``Infinity`` are not JSON, although :func:`json.loads` would accept them), or the
            artifact is invalid, naming the first problem found, by path.
    """
    if version not in FEDERATION_SCHEMAS.get(schema, ()):
        raise _unsupported(schema, version)
    text = Path(path).read_text(encoding="utf-8")
    try:
        document = json.loads(text, parse_constant=_refuse_constant)
    except ValueError as exc:
        raise FederationSchemaError(f"{path} is not JSON: {exc}") from exc
    validate_federation_document(document, schema, version)
    return document  # type: ignore[no-any-return]


__all__ = [
    "EXCLUDED_ALIGNMENT_REASON",
    "FEDERATION_HEADER_VERSION",
    "FEDERATION_HEADER_VERSIONS",
    "FEDERATION_SCHEMAS",
    "FEDERATION_SCHEMA_VERSION",
    "IFC_CLASH_SCHEMA",
    "IFC_ELEMENT_INDEX_SCHEMA",
    "IFC_GEOMETRY_DIFF_SCHEMA",
    "IFC_IDENTITY_MATCHES_SCHEMA",
    "IFC_MERGE_PLAN_SCHEMA",
    "IFC_PREFLIGHT_SCHEMA",
    "IFC_PROPERTY_DIFF_SCHEMA",
    "IFC_RECONCILIATION_SCHEMA",
    "RENAME_ACTION",
    "FederationSchemaError",
    "load_federation_header",
    "load_federation_schema",
    "read_federation_document",
    "validate_federation_document",
    "validate_federation_header",
]
