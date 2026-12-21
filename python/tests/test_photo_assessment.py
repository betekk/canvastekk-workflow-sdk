"""Run the shared HS assessment fixtures through the Python package boundary."""

import json
from pathlib import Path

import pytest
from jsonschema import Draft7Validator

from canvastekk_workflow_sdk.photo_assessment import (
    PhotoAssessmentError,
    load_photo_assessment_examples,
    load_photo_assessment_output_schema,
    read_photo_assessment_output,
)

CANONICAL = Path(__file__).resolve().parents[2] / "schemas" / "workflow-output" / "assessment"
EXAMPLES = json.loads((CANONICAL / "examples.json").read_text(encoding="utf-8"))
INVALID = json.loads((CANONICAL / "invalid.json").read_text(encoding="utf-8"))


def test_packaged_resources_match_the_canonical_contract():
    schema = load_photo_assessment_output_schema()
    assert schema == json.loads((CANONICAL / "1.0.0.json").read_text(encoding="utf-8"))
    Draft7Validator.check_schema(schema)
    assert load_photo_assessment_examples() == EXAMPLES


@pytest.mark.parametrize("name", EXAMPLES)
def test_examples_work_as_node_output_and_embedded_assessment(name):
    output = load_photo_assessment_examples()[name]
    schema = load_photo_assessment_output_schema()
    Draft7Validator(schema).validate(output)
    Draft7Validator(schema["properties"]["assessment"]).validate(output["assessment"])
    assert read_photo_assessment_output(output) == EXAMPLES[name]


@pytest.mark.parametrize("case", INVALID, ids=lambda case: case["name"])
def test_invalid_outputs_fail_closed(case):
    output = load_photo_assessment_examples()[case["base"]]
    parent = output
    for key in case["path"][:-1]:
        parent = parent[key]
    key = case["path"][-1]
    if isinstance(parent, list) and key == len(parent):
        parent.append(case["value"])
    else:
        parent[key] = case["value"]
    with pytest.raises(PhotoAssessmentError, match=case.get("error", "Invalid photo assessment")):
        read_photo_assessment_output(output)


def test_unrecognized_check_id_and_label_are_preserved():
    output = load_photo_assessment_examples()["b2_single_photo"]
    check = output["assessment"]["checks"][0]
    check.update(check="another_check", label="A new finding")
    assert read_photo_assessment_output(output)["assessment"]["checks"][0] == check


def test_non_json_nan_does_not_bypass_confidence_range():
    output = load_photo_assessment_examples()["b2_single_photo"]
    output["assessment"]["subjects"][0]["confidence"] = {"value": float("nan"), "type": "model_score"}
    with pytest.raises(PhotoAssessmentError, match="Invalid photo assessment"):
        read_photo_assessment_output(output)
