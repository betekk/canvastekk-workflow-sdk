"""``ifc.consolidation`` body schema, loader and validator (#300)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from canvastekk_workflow_sdk.ifc_consolidation import (
    IfcConsolidationError,
    load_ifc_consolidation_schema,
    validate_ifc_consolidation_body,
)

ROOT = Path(__file__).parents[2] / "schemas/result-body/ifc.consolidation"
WHEEL = Path(__file__).parents[1] / "canvastekk_workflow_sdk/data/schemas/result-body/ifc.consolidation"


def _walk(node):
    if isinstance(node, dict):
        yield node
        for v in node.values():
            yield from _walk(v)
    elif isinstance(node, list):
        for v in node:
            yield from _walk(v)


def test_loader_returns_schema_by_version():
    schema = load_ifc_consolidation_schema("1.0.0")
    assert schema["$id"] == "urn:canvastekk:result-body:ifc.consolidation:1.0.0"


def test_unknown_version_is_refused():
    with pytest.raises(IfcConsolidationError, match="Unsupported"):
        load_ifc_consolidation_schema("9.9.9")


def test_every_object_closes_additional_properties():
    for node in _walk(load_ifc_consolidation_schema()):
        if node.get("type") == "object" and "properties" in node:
            assert node.get("additionalProperties") is False, node


def test_published_copy_matches_the_wheel_copy():
    for path in sorted(ROOT.rglob("*.json")):
        assert json.loads(path.read_text()) == json.loads((WHEEL / path.relative_to(ROOT)).read_text()), path


def test_shipped_example_is_valid():
    example = json.loads((ROOT / "examples/duplicate-2-files.json").read_text())
    validate_ifc_consolidation_body(example["body"])


def _body(sources, duplicates):
    return {
        "member_files": [{"file_id": 101, "fingerprint": "a"}, {"file_id": 102, "fingerprint": "b"}],
        "element_sources": sources,
        "duplicate_global_ids": duplicates,
    }


def test_vectors():
    vectors = json.loads((ROOT / "vectors/attribution.json").read_text())
    for case in vectors["cases"]:
        body = _body(case["element_sources"], case["duplicate_global_ids"])
        if case["valid"]:
            validate_ifc_consolidation_body(body)
        else:
            with pytest.raises(IfcConsolidationError):
                validate_ifc_consolidation_body(body)


@pytest.mark.parametrize(
    "sources,duplicates",
    [
        ({"A": [101, 102]}, []),
        ({"A": [101]}, ["A"]),
        ({"A": [999]}, []),
        ({"A": [101]}, ["B"]),
    ],
)
def test_cross_field_rules(sources, duplicates):
    with pytest.raises(IfcConsolidationError):
        validate_ifc_consolidation_body(_body(sources, duplicates))


def test_extra_key_is_refused():
    body = _body({"A": [101]}, [])
    body["surprise"] = 1
    with pytest.raises(IfcConsolidationError):
        validate_ifc_consolidation_body(body)
