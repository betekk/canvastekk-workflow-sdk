"""Federation schemas: shipped copies, the embedded header and the header-fixtures runner (#372)."""

from __future__ import annotations

import ast
import copy
import json
import re
import sys
from collections.abc import Callable, Iterator
from importlib import resources
from pathlib import Path
from typing import Any

import pytest
from jsonschema import Draft7Validator

import canvastekk_workflow_sdk.federation as federation
from canvastekk_workflow_sdk.canonical_json import canonical_json, write_canonical_json
from canvastekk_workflow_sdk.federation import (
    EXCLUDED_ALIGNMENT_REASON,
    FEDERATION_HEADER_VERSION,
    FEDERATION_HEADER_VERSIONS,
    FEDERATION_SCHEMA_VERSION,
    FEDERATION_SCHEMAS,
    IFC_CLASH_SCHEMA,
    IFC_ELEMENT_INDEX_SCHEMA,
    IFC_GEOMETRY_DIFF_SCHEMA,
    IFC_IDENTITY_MATCHES_SCHEMA,
    IFC_MERGE_PLAN_SCHEMA,
    IFC_PREFLIGHT_SCHEMA,
    IFC_PROPERTY_DIFF_SCHEMA,
    IFC_RECONCILIATION_SCHEMA,
    RENAME_ACTION,
    FederationSchemaError,
    load_federation_header,
    load_federation_schema,
    read_federation_document,
    validate_federation_document,
    validate_federation_header,
)

REPO = Path(__file__).resolve().parents[2]
CANONICAL = REPO / "schemas" / "federation"
LABELS = (
    IFC_PREFLIGHT_SCHEMA,
    IFC_IDENTITY_MATCHES_SCHEMA,
    IFC_MERGE_PLAN_SCHEMA,
    IFC_PROPERTY_DIFF_SCHEMA,
    IFC_GEOMETRY_DIFF_SCHEMA,
    IFC_CLASH_SCHEMA,
    IFC_ELEMENT_INDEX_SCHEMA,
    IFC_RECONCILIATION_SCHEMA,
)
VECTORS = json.loads((CANONICAL / "vectors" / "header.json").read_text(encoding="utf-8"))
RUNS = [(case, label) for case in VECTORS["cases"] for label in case.get("bases", LABELS)]
UNIT_SUFFIXES = {"mm", "m", "m2", "m3"}
# Generic property values keep their original precision regardless of the property's unit.
UNROUNDED_NUMBERS = {
    "unit_scale", "rotation", "aabb_iou", "overlap_ratio", "rotation_rad", "property_value", "obb_axes", "principal_axis",
}
SCHEMA_KEYWORDS = frozenset({"items", "not", "if", "then", "else", "allOf", "anyOf", "oneOf", "additionalProperties", "properties", "definitions"})
NARROWING = frozenset({"if", "then", "else", "not", "allOf", "anyOf", "oneOf"})


def _packaged(*parts: str) -> bytes:
    """Read the copy that ships in the wheel."""
    return resources.files("canvastekk_workflow_sdk").joinpath("data", "schemas", "federation", *parts).read_bytes()  # type: ignore[no-any-return, union-attr]


def _walk(node: Any, trail: tuple[str, ...] = ()) -> Iterator[tuple[Any, tuple[str, ...]]]:
    yield node, trail
    if isinstance(node, dict):
        for key, value in node.items():
            yield from _walk(value, trail + (str(key),))
    elif isinstance(node, list):
        for index, value in enumerate(node):
            yield from _walk(value, trail + (str(index),))


def _number_members(node: Any, name: str = "") -> Iterator[str]:
    """Yield the member name of every number subschema; array items keep their member's name."""
    if isinstance(node, dict):
        if node.get("type") == "number":
            yield name
        for key, value in node.items():
            yield from _number_members(value, name if key in SCHEMA_KEYWORDS else str(key))
    elif isinstance(node, list):
        for value in node:
            yield from _number_members(value, name)


# --- the vectors runner (the TypeScript suite runs the same cases) ---------------------------------


def _unit_index(document: dict[str, Any], token: str) -> int:
    units = document["units"]
    if token == "@first":
        return 0
    if token == "@last":
        return len(units) - 1
    return next(index for index, unit in enumerate(units) if unit["scope"] == token[1:])


def _resolve(document: dict[str, Any], path: str) -> str:
    return "/".join(str(_unit_index(document, step)) if step.startswith("@") else step for step in path.split("/"))


def _parent(body: Any, path: str) -> tuple[Any, str]:
    node = body
    steps = path.split("/")
    for step in steps[:-1]:
        node = node[int(step)] if isinstance(node, list) else node[step]
    return node, steps[-1]


def _apply(base: dict[str, Any], case: dict[str, Any]) -> dict[str, Any]:
    document = copy.deepcopy(base)
    for path, value in (case.get("set") or {}).items():
        container, key = _parent(document, _resolve(base, path))
        if isinstance(container, list):
            index = int(key)
            if index == len(container):
                container.append(value)
            else:
                container[index] = value
        else:
            container[key] = value
    for path in case.get("remove") or []:
        container, key = _parent(document, _resolve(base, path))
        if isinstance(container, list):
            container.pop(int(key))
        else:
            del container[key]
    for path in case.get("reverse") or []:
        container, key = _parent(document, path)
        container[key].reverse()
    if "copy_to_end" in case:
        container, key = _parent(document, case["copy_to_end"])
        container.append(copy.deepcopy(container[int(key)]))
    return document


def _outcome(run: Callable[[], Any]) -> tuple[bool, str | None]:
    try:
        run()
    except FederationSchemaError as error:
        return False, error.path
    return True, None


# --- shipped files ------------------------------------------------------------------------------


def test_shipped_copies_are_the_canonical_files() -> None:
    published = sorted(path.relative_to(CANONICAL) for path in CANONICAL.rglob("*.json"))
    assert {"header/1.0.0.json", "vectors/canonical.json", "vectors/header.json", "vectors/thresholds.json"} <= {str(p) for p in published}
    for path in published:
        assert _packaged(*path.parts) == (CANONICAL / path).read_bytes(), path


def test_constants_name_every_shipped_schema() -> None:
    assert FEDERATION_HEADER_VERSION == FEDERATION_SCHEMA_VERSION == "1.0.0"
    assert FEDERATION_HEADER_VERSIONS == (FEDERATION_HEADER_VERSION,)
    assert FEDERATION_SCHEMAS == {
        IFC_PREFLIGHT_SCHEMA: ("1.0.0",),
        IFC_IDENTITY_MATCHES_SCHEMA: ("1.0.0",),
        IFC_MERGE_PLAN_SCHEMA: ("1.0.0",),
        IFC_PROPERTY_DIFF_SCHEMA: ("1.0.0",),
        IFC_GEOMETRY_DIFF_SCHEMA: ("1.0.0",),
        IFC_CLASH_SCHEMA: ("1.0.0",),
        IFC_ELEMENT_INDEX_SCHEMA: ("1.0.0",),
        IFC_RECONCILIATION_SCHEMA: ("1.0.0",),
    }
    assert LABELS == (
        "ifc.preflight",
        "ifc.identity_matches",
        "ifc.merge_plan",
        "ifc.property_diff",
        "ifc.geometry_diff",
        "ifc.clash",
        "ifc.element_index",
        "ifc.reconciliation",
    )
    assert EXCLUDED_ALIGNMENT_REASON == "crs_mismatch"
    assert RENAME_ACTION == "rename"
    assert sorted(VECTORS["bases"]) == sorted(LABELS), "the header fixtures cover every shipped schema"


def test_unknown_label_or_version_is_refused() -> None:
    for run in (
        lambda: load_federation_schema("ifc.nope"),
        lambda: load_federation_schema(IFC_PREFLIGHT_SCHEMA, "9.9.9"),
        lambda: load_federation_header("9.9.9"),
        lambda: validate_federation_header({}, "9.9.9"),
        lambda: validate_federation_document({}, "ifc.nope"),
        lambda: validate_federation_document(VECTORS["bases"][IFC_PREFLIGHT_SCHEMA], IFC_PREFLIGHT_SCHEMA, "9.9.9"),
        lambda: read_federation_document("unused.json", "ifc.nope"),
    ):
        with pytest.raises(FederationSchemaError, match="^Unsupported federation "):
            run()


@pytest.mark.parametrize("label", LABELS)
def test_each_artifact_schema_embeds_the_shared_definitions_unchanged(label: str) -> None:
    schema = load_federation_schema(label)
    assert schema["$id"] == f"urn:canvastekk:federation:{label}:1.0.0"
    assert schema["properties"]["header"] == {"$ref": "#/definitions/header"}
    Draft7Validator.check_schema(schema)
    for name, definition in load_federation_header()["definitions"].items():
        assert schema["definitions"][name] == definition, (label, name)


def test_the_header_file_publishes_the_header_definition() -> None:
    header = load_federation_header()
    assert header["$id"] == "urn:canvastekk:federation:header:1.0.0"
    assert header["properties"] == {"header": {"$ref": "#/definitions/header"}}
    assert header["definitions"]["header"]["required"] == ["schema", "schema_version", "files", "frame"]
    Draft7Validator.check_schema(header)


@pytest.mark.parametrize("label", LABELS)
def test_every_object_that_shapes_a_document_closes_additional_properties(label: str) -> None:
    schema = load_federation_schema(label)
    open_objects = [
        "/".join(trail)
        for node, trail in _walk(schema)
        if isinstance(node, dict)
        and node.get("type") == "object"
        and "properties" in node
        and not (set(trail) & NARROWING)
        and node.get("additionalProperties") is not False
    ]
    assert open_objects == []


@pytest.mark.parametrize("label", LABELS)
def test_every_number_has_a_unit_suffix_or_is_declared_unrounded(label: str) -> None:
    """The writer rounds by the member's unit suffix; a number member with another name would be written unrounded."""
    members = set(_number_members(load_federation_schema(label)["definitions"]))
    for member in members:
        suffix = member.rpartition("_")[2] if "_" in member else ""
        assert suffix in UNIT_SUFFIXES or member in UNROUNDED_NUMBERS, (label, member)
    assert members, label


# --- the header fixtures (AC3) -------------------------------------------------------------------


@pytest.mark.parametrize(("label", "base"), sorted(VECTORS["bases"].items()))
def test_every_base_is_valid_and_is_refused_under_another_label(label: str, base: dict[str, Any]) -> None:
    validate_federation_document(base, label)
    validate_federation_header(base["header"])
    for other in LABELS:
        if other != label:
            accepted, path = _outcome(lambda: validate_federation_document(base, other))  # noqa: B023 — run at once
            assert (accepted, path) == (False, "header/schema"), (label, other)


@pytest.mark.parametrize(
    ("case", "label"), RUNS, ids=[f"{case['name']}[{label}]" for case, label in RUNS]
)
def test_header_fixtures_are_judged_as_the_vector_says(case: dict[str, Any], label: str) -> None:
    accepted, path = _outcome(lambda: validate_federation_document(_apply(VECTORS["bases"][label], case), label))
    if "path" in case:
        assert (accepted, path) == (False, _resolve(VECTORS["bases"][label], case["path"])), case["name"]
    else:
        assert accepted, (case["name"], path)


def test_the_runner_covers_every_rule_and_every_schema() -> None:
    names = [case["name"] for case in VECTORS["cases"]]
    assert len(set(names)) == len(names), "a case name is repeated"
    cases = {case["name"]: case for case in VECTORS["cases"]}
    for name in (
        "priority_out_of_order",
        "file_id_listed_twice",
        "frame_alignments_not_parallel_to_files",
        "excluded_file_keeps_its_alignment",
        "aligned_file_has_no_alignment",
        "units_not_in_rising_order",
        "unit_listed_twice",
        "unit_names_a_file_beyond_the_header",
        "unit_step_disagrees_with_unit_id",
        "across_unit_names_a_file_not_earlier",
        "renamed_copy_without_a_new_global_id",
        "new_global_id_on_a_copy_that_is_not_renamed",
        "excluded_file_with_a_decision",
        "sha256_with_a_trailing_newline",
        "unit_id_with_a_trailing_newline",
        "global_id_with_a_trailing_newline",
        "reconciliation_model_global_id_listed_twice",
        "reconciliation_dropped_copy_in_the_model",
        "reconciliation_renamed_copy_left_out_of_the_model",
        "reconciliation_unit_with_a_tile_suffix",
        "clash_across_with_wrong_earlier_source",
        "clash_within_with_different_source",
        "element_index_open_mesh_with_volume",
        "element_index_reserved_units_in_geometry",
    ):
        assert "path" in cases[name], name
    assert "bases" not in cases["priority_out_of_order"], "header cases run against every schema"
    assert len(RUNS) == 424


# --- the rules a schema cannot state, and the reader ---------------------------------------------


def test_a_pattern_does_not_match_a_trailing_newline() -> None:
    """ECMA-262 and Ajv refuse a string that ends in a newline; Python's `re` would accept it."""
    base = VECTORS["bases"][IFC_PREFLIGHT_SCHEMA]
    assert Draft7Validator(load_federation_header()).is_valid(
        {"header": {**base["header"], "files": [{"priority": 0, "file_id": 4101, "sha256": "a" * 64 + "\n"}]}}
    ), "plain jsonschema accepts a sha256 that ends in a newline, which is why the SDK validator extends it"
    document = copy.deepcopy(base)
    document["header"]["files"][0]["sha256"] += "\n"
    assert _outcome(lambda: validate_federation_document(document, IFC_PREFLIGHT_SCHEMA)) == (False, "header/files/0/sha256")
    assert _outcome(lambda: validate_federation_header(document["header"])) == (False, "header/files/0/sha256")


def test_header_rules_name_their_path_inside_the_document() -> None:
    base = VECTORS["bases"][IFC_MERGE_PLAN_SCHEMA]
    document = copy.deepcopy(base)
    document["header"]["files"][1]["priority"] = 0
    assert _outcome(lambda: validate_federation_document(document, IFC_MERGE_PLAN_SCHEMA)) == (False, "header/files/1/priority")
    accepted, path = _outcome(lambda: validate_federation_header(document["header"]))
    assert (accepted, path) == (False, "header/files/1/priority"), "the same problem has the same path on its own"
    document = copy.deepcopy(base)
    document["header"]["frame"]["files"].pop()
    assert _outcome(lambda: validate_federation_header(document["header"])) == (False, "header/frame/files")
    document = copy.deepcopy(base)
    document["header"]["frame"]["files"][0]["alignment"] = None
    assert _outcome(lambda: validate_federation_header(document["header"])) == (False, "header/frame/files/0/alignment")


def test_the_reconciliation_rule_names_the_second_copy_that_lists_a_model_global_id() -> None:
    """Every GlobalId of the built model belongs to one source copy: the rule names the later copy, never the first."""
    base = VECTORS["bases"][IFC_RECONCILIATION_SCHEMA]
    document = copy.deepcopy(base)
    document["units"][2]["copies"][2]["model_global_id"] = "3ZkQwErTyUiOpAsDfGh_jK"  # the unified copy the model does not hold
    assert _outcome(lambda: validate_federation_document(document, IFC_RECONCILIATION_SCHEMA)) == (True, None)
    document["units"][1]["copies"][0]["model_global_id"] = document["units"][0]["copies"][0]["model_global_id"]
    with pytest.raises(FederationSchemaError, match='model_global_id "3S1w52o6yaCizPjUg44o0x" is listed twice') as refused:
        validate_federation_document(document, IFC_RECONCILIATION_SCHEMA)
    assert refused.value.path == "units/1/copies/0/model_global_id"
    assert str(refused.value).startswith("federation document is invalid at units/1/copies/0/model_global_id: ")


def test_the_canonical_reconciliation_vector_is_a_valid_reconciliation(tmp_path: Path) -> None:
    """The canonical vector is a reconciliation the writer and the reader both accept, read back in written unit order."""
    vectors = json.loads((CANONICAL / "vectors" / "canonical.json").read_text(encoding="utf-8"))
    case = next(case for case in vectors["cases"] if case["name"] == "reconciliation_sorts_units_and_rounds_only_the_frame")
    target = tmp_path / "reconciliation.json"
    write_canonical_json(target, case["document"])
    assert target.read_bytes() == case["expected"].encode("utf-8")
    read = read_federation_document(target, IFC_RECONCILIATION_SCHEMA)
    assert [(copy["action"], copy.get("model_global_id")) for unit in read["units"] for copy in unit["copies"]] == [
        ("keep", "3S1w52o6yaCizPjUg44o0x"),
        ("rename", "2rB2ZbG1jF7wQm0YtQZxSL"),
        ("drop", None),
        ("rename", "0WNn1wHpjxN3cl6U7ivD5y"),
    ]


def test_the_document_itself_is_reported_at_the_root() -> None:
    """The path of a document that is not an object at all; the TypeScript SDK reports the same one."""
    for label in LABELS:
        with pytest.raises(FederationSchemaError) as refused:
            validate_federation_document([], label)
        assert (refused.value.path, str(refused.value).startswith(f"{label} document is invalid at (root): ")) == ("(root)", True)
    with pytest.raises(FederationSchemaError) as refused:
        validate_federation_header([])
    assert refused.value.path == "header"


def test_the_reader_reads_what_the_writer_wrote(tmp_path: Path) -> None:
    for label, base in sorted(VECTORS["bases"].items()):
        document = copy.deepcopy(base)
        document["units"].reverse()
        target = tmp_path / f"{label}.json"
        write_canonical_json(target, document)
        read = read_federation_document(target, label)
        assert read == base, label
        assert canonical_json(read).encode("utf-8") == target.read_bytes() == canonical_json(base).encode("utf-8"), label
    assert read_federation_document(str(tmp_path / f"{LABELS[0]}.json"), LABELS[0])["header"]["schema"] == LABELS[0]


def test_the_reader_refuses_what_is_not_json_or_not_valid(tmp_path: Path) -> None:
    base = VECTORS["bases"][IFC_PREFLIGHT_SCHEMA]
    for text in ('{"header": NaN}', '{"header": Infinity}', "{not json", '{"header": -Infinity}'):
        target = tmp_path / "bad.json"
        target.write_text(text, encoding="utf-8")
        with pytest.raises(FederationSchemaError, match="^" + re.escape(str(target)) + r" is not JSON: "):
            read_federation_document(target, IFC_PREFLIGHT_SCHEMA)
    target = tmp_path / "mislabeled.json"
    write_canonical_json(target, base)
    with pytest.raises(FederationSchemaError, match="^ifc.identity_matches document is invalid at header/schema: ") as refused:
        read_federation_document(target, IFC_IDENTITY_MATCHES_SCHEMA)
    assert refused.value.path == "header/schema"
    with pytest.raises(FileNotFoundError):
        read_federation_document(tmp_path / "absent.json", IFC_PREFLIGHT_SCHEMA)


def test_error_is_a_value_error_with_a_path_and_the_surface_is_exported() -> None:
    assert issubclass(FederationSchemaError, ValueError)
    assert FederationSchemaError("x").path is None
    assert set(federation.__all__) == {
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
    }
    with pytest.raises(TypeError):
        FEDERATION_SCHEMAS["ifc.nope"] = ("1.0.0",)  # type: ignore[index]


def test_the_module_imports_only_jsonschema_and_the_standard_library() -> None:
    """The reader never imports the writer: a validator that could write would be a second writer to keep in parity."""
    tree = ast.parse(Path(federation.__file__).read_text(encoding="utf-8"))
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name.partition(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            imported.add((node.module or "").partition(".")[0])
    assert imported <= set(sys.stdlib_module_names) | {"jsonschema"}, imported - set(sys.stdlib_module_names)
    assert "canvastekk_workflow_sdk" not in imported, "the reader imports an SDK module"
