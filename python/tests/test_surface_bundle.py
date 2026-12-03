"""Surface bundle metadata 1.0.0: shipped copies, examples and vectors (#353)."""

from __future__ import annotations

import json
from importlib import resources
from pathlib import Path
from typing import Any

import pytest
from jsonschema import Draft7Validator

import canvastekk_workflow_sdk.surface_bundle as surface_bundle
from canvastekk_workflow_sdk.surface_bundle import (
    SURFACE_BUNDLE_SCHEMA,
    SURFACE_BUNDLE_SCHEMA_VERSION,
    SURFACE_BUNDLE_SCHEMA_VERSIONS,
    SURFACE_BUNDLE_SOURCE_IFC,
    SURFACE_BUNDLE_SOURCE_USER,
    SurfaceBundleError,
    load_surface_bundle_schema,
    validate_surface_bundle_metadata,
)

LABEL = "surface-bundle"
CANONICAL = Path(__file__).parents[2] / "schemas" / LABEL
WHEEL = Path(__file__).parents[1] / "canvastekk_workflow_sdk" / "data" / "schemas" / LABEL
EXAMPLES = ("ifc-surfaces.json", "user-surfaces.json")
REQUIRED_REFUSALS = {"triangle_counts_do_not_add_up", "surface_names_an_unknown_element", "user_surface_owned_by_an_element"}


def _canonical(*parts: str) -> Any:
    return json.loads(CANONICAL.joinpath(*parts).read_text(encoding="utf-8"))


def _packaged(*parts: str) -> Any:
    """Read the copy that ships in the wheel."""
    packaged = resources.files("canvastekk_workflow_sdk").joinpath("data", "schemas", LABEL, *parts)
    return json.loads(packaged.read_text(encoding="utf-8"))


def _walk(node: Any, partial: bool = False):
    yield node, partial
    if isinstance(node, dict):
        for key, value in node.items():
            yield from _walk(value, partial or key in ("if", "then", "else", "not"))
    elif isinstance(node, list):
        for value in node:
            yield from _walk(value, partial)


def _parent(body: Any, path: str) -> tuple[Any, str]:
    steps = path.split("/")
    node = body
    for step in steps[:-1]:
        node = node[int(step)] if isinstance(node, list) else node[step]
    return node, steps[-1]


def _apply(body: dict[str, Any], set_values: dict[str, Any] | None, remove: list[str] | None) -> dict[str, Any]:
    for path, value in (set_values or {}).items():
        container, key = _parent(body, path)
        if isinstance(container, list):
            index = int(key)
            if index == len(container):
                container.append(value)
            else:
                container[index] = value
        else:
            container[key] = value
    for path in remove or []:
        container, key = _parent(body, path)
        if isinstance(container, list):
            container.pop(int(key))
        else:
            del container[key]
    return body


def _outcome(run: Any) -> tuple[bool, str | None]:
    try:
        run()
    except SurfaceBundleError as error:
        return False, error.path
    return True, None


def test_shipped_schema_is_the_packaged_canonical_copy() -> None:
    schema = load_surface_bundle_schema()
    assert schema["$id"] == f"urn:canvastekk:{LABEL}:1.0.0"
    assert schema == _canonical("1.0.0.json") == _packaged("1.0.0.json")
    Draft7Validator.check_schema(schema)


def test_version_constants_and_the_unknown_version_is_refused() -> None:
    assert SURFACE_BUNDLE_SCHEMA == LABEL == "surface-bundle"
    assert SURFACE_BUNDLE_SCHEMA_VERSIONS == (SURFACE_BUNDLE_SCHEMA_VERSION,) == ("1.0.0",)
    with pytest.raises(SurfaceBundleError, match="Unsupported"):
        load_surface_bundle_schema("9.9.9")
    with pytest.raises(SurfaceBundleError, match="Unsupported"):
        validate_surface_bundle_metadata(_example(), "9.9.9")


def test_every_object_definition_closes_additional_properties() -> None:
    for node, partial in _walk(load_surface_bundle_schema()):
        if isinstance(node, dict) and node.get("type") == "object" and "properties" in node and not partial:
            assert node.get("additionalProperties") is False, node


def test_published_copy_matches_the_wheel_copy() -> None:
    """Schema, examples and vectors alike: every JSON under the canonical folder ships unchanged."""
    published = sorted(p.relative_to(CANONICAL) for p in CANONICAL.rglob("*.json"))
    assert published == sorted(p.relative_to(WHEEL) for p in WHEEL.rglob("*.json"))
    assert {"1.0.0.json", "vectors/metadata.json", *(f"examples/{name}" for name in EXAMPLES)} <= {str(p) for p in published}
    for path in published:
        assert _canonical(str(path)) == _packaged(str(path)), path


def _example(name: str = EXAMPLES[0]) -> dict[str, Any]:
    return _canonical("examples", name)


@pytest.mark.parametrize("name", EXAMPLES)
def test_shipped_example_is_valid(name: str) -> None:
    validate_surface_bundle_metadata(_example(name))


def test_examples_show_both_sources() -> None:
    ifc = _example(EXAMPLES[0])
    assert ifc["source"] == SURFACE_BUNDLE_SOURCE_IFC
    assert {key for key in ifc} == {"bundle_version", "source", "coordinate_unit", "arrays", "elements", "surfaces", "skipped", "duplicates_dropped", "ifc"}
    assert set(ifc["arrays"]) == {"vertices", "triangles", "triangle_surface_index"}
    user = _example(EXAMPLES[1])
    assert user["source"] == SURFACE_BUNDLE_SOURCE_USER
    assert {key for key in user} == {"bundle_version", "source", "coordinate_unit", "arrays", "surfaces"}


def test_shared_vectors_pass_or_are_refused_at_the_named_path() -> None:
    vectors = _canonical("vectors", "metadata.json")
    assert vectors["schema"] == "surface-bundle-metadata/v1"
    names = {case["name"] for case in vectors["cases"]}
    assert len(names) == len(vectors["cases"])
    assert REQUIRED_REFUSALS <= names
    examples = {name: _example(name) for name in vectors["examples"]}
    for case in vectors["cases"]:
        body = _apply(json.loads(json.dumps(examples[vectors["bases"][case["base"]]])), case.get("set"), case.get("remove"))
        accepted, path = _outcome(lambda: validate_surface_bundle_metadata(body))  # noqa: B023 — run at once
        assert accepted is case["valid"], (case["name"], path)
        if not case["valid"]:
            assert path == case["path"], case["name"]


def test_validator_names_the_path_of_the_first_problem() -> None:
    body = _example()
    body["surfaces"][0]["triangle_count"] = 499
    with pytest.raises(SurfaceBundleError, match="invalid at arrays/triangles/shape: surfaces\\[\\].triangle_count adds up to 1199") as refused:
        validate_surface_bundle_metadata(body)
    assert refused.value.path == "arrays/triangles/shape"
    body = _example(EXAMPLES[1])
    body["surfaces"][0]["element_index"] = 1
    with pytest.raises(SurfaceBundleError, match="invalid at surfaces/0/element_index: a user surface is not owned"):
        validate_surface_bundle_metadata(body)


def test_not_an_object_is_refused() -> None:
    with pytest.raises(SurfaceBundleError, match=r"invalid at \(root\): .* is not of type 'object'"):
        validate_surface_bundle_metadata([])


def test_error_is_a_value_error_with_a_path_and_the_surface_is_exported() -> None:
    assert issubclass(SurfaceBundleError, ValueError)
    assert SurfaceBundleError("x").path is None
    assert set(surface_bundle.__all__) == {
        "SURFACE_BUNDLE_SCHEMA",
        "SURFACE_BUNDLE_SCHEMA_VERSION",
        "SURFACE_BUNDLE_SCHEMA_VERSIONS",
        "SURFACE_BUNDLE_SOURCE_IFC",
        "SURFACE_BUNDLE_SOURCE_USER",
        "SurfaceBundleError",
        "load_surface_bundle_schema",
        "validate_surface_bundle_metadata",
    }
