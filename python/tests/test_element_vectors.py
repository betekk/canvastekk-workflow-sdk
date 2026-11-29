"""Published ``elements[]`` contract for result body 2.3.0: shipped schema, example and accept/refuse vectors."""

from __future__ import annotations

import json
from importlib import resources
from pathlib import Path
from typing import Any

import pytest
from jsonschema import Draft7Validator

import canvastekk_workflow_sdk.check_verdict as check_verdict
from canvastekk_workflow_sdk.check_verdict import (
    CHECK_RESULT_SCHEMA_VERSION_2_3_0,
    GROUPED_CHECK_RESULT_SCHEMA_VERSIONS,
    load_check_body_schema,
)

VERSION = "2.3.0"
CANONICAL = Path(__file__).parents[2] / "schemas" / "result-body" / "model_check.check"
GUID = "2h7VCQmP56uPcWBc9vN$1A"
OTHER = "2h7VCQmP56uPcWBc9vN$1B"
THIRD = "3k9WDpLn67vQdXCt8wO$2C"
RUN = [THIRD, "1m4YFsRp89wReYDu9xP$3D", "0n5ZGtSq90xSfZEv0yQ$4E"]
VECTOR_CASES = frozenset(
    {
        "pair_with_roles_and_source_files",
        "run_with_only_required_entry_members",
        "single_element_id",
        "no_element_identity",
        "entries_across_two_source_files",
        "string_source_file_id",
        "repeated_element",
        "both_element_id_and_elements",
        "single_entry",
        "empty_list",
        "entry_without_type",
        "entry_unknown_member",
        "entry_id_not_a_guid",
        "entry_source_file_below_one",
        "role_over_64_characters",
        "source_file_on_untyped_single_element",
    }
)


def _canonical(*parts: str) -> Any:
    return json.loads(CANONICAL.joinpath(*parts).read_text(encoding="utf-8"))


def _packaged(*parts: str) -> Any:
    """Read the copy that ships in the wheel."""
    packaged = resources.files("canvastekk_workflow_sdk").joinpath(
        "data", "schemas", "result-body", "model_check.check", *parts
    )
    return json.loads(packaged.read_text(encoding="utf-8"))


def _body(measurement: dict[str, Any]) -> dict[str, Any]:
    """Nest one measurement under a check, the smallest valid grouped body."""
    return {
        "checks": [
            {
                "check": "basin_spacing",
                "verdict": "FAIL",
                "verdict_counts": {"PASS": 0, "WARNING": 0, "FAIL": 1, "NOT_EVALUABLE": 0},
                "measurements": [measurement],
            }
        ]
    }


def _cases() -> list[dict[str, Any]]:
    return _canonical("vectors", "elements.json")["cases"]


def test_shipped_schema_is_the_packaged_canonical_copy() -> None:
    schema = load_check_body_schema(VERSION)
    assert schema["$id"].endswith(":2.3.0")
    assert schema == _canonical("2.3.0.json") == _packaged("2.3.0.json")
    Draft7Validator.check_schema(schema)


def test_loader_entry_and_version_table_name_2_3_0() -> None:
    """Downstream producers gate ``result_body_version`` on the table, so it must list the version."""
    assert CHECK_RESULT_SCHEMA_VERSION_2_3_0 == VERSION
    assert VERSION in GROUPED_CHECK_RESULT_SCHEMA_VERSIONS
    exported = {"CHECK_RESULT_SCHEMA_VERSION_2_2_0", "CHECK_RESULT_SCHEMA_VERSION_2_3_0"}
    assert exported <= set(check_verdict.__all__)


def test_2_3_0_accepts_every_2_2_0_body() -> None:
    """Adding a field is a minor version: the previous example validates unchanged."""
    assert Draft7Validator(load_check_body_schema(VERSION)).is_valid(_canonical("examples", "nested-2.2.0.json"))


def test_2_3_0_example_keeps_every_2_2_0_member_and_shows_both_identity_forms() -> None:
    example = _canonical("examples", f"nested-{VERSION}.json")
    previous = _canonical("examples", "nested-2.2.0.json")
    assert example == _packaged("examples", f"nested-{VERSION}.json")
    Draft7Validator(load_check_body_schema(VERSION)).validate(example)
    single, pair, run = (row for check in example["checks"] for row in check["measurements"])
    identity = {"element_id", "element_id_type", "element_id_source_file"}
    assert {key: value for key, value in single.items() if key not in identity} == previous["checks"][0]["measurements"][0]
    assert example["spatial_reference"] == previous["spatial_reference"]
    assert example["report_visuals"] == previous["report_visuals"]
    assert "elements" not in single and single["element_id"] == GUID
    assert [entry["element_id"] for entry in pair["elements"]] == [GUID, OTHER]
    assert [entry["element_id"] for entry in run["elements"]] == RUN
    assert all(set(entry) == {"element_id", "element_id_type"} for entry in run["elements"])


def test_vectors_ship_in_the_wheel_and_name_every_rule() -> None:
    vectors = _canonical("vectors", "elements.json")
    assert vectors == _packaged("vectors", "elements.json")
    assert {case["name"] for case in vectors["cases"]} == VECTOR_CASES


@pytest.mark.parametrize("case", _cases(), ids=lambda case: case["name"])
def test_shipped_schema_agrees_with_every_vector(case: dict[str, Any]) -> None:
    """The TypeScript lane runs the same file through Ajv."""
    assert Draft7Validator(load_check_body_schema(VERSION)).is_valid(_body(case["measurement"])) is case["valid"]
