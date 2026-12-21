"""Run the shared HS assessment fixtures through the Python package boundary."""

import json
from copy import deepcopy
from pathlib import Path

import pytest
from jsonschema import Draft7Validator

from canvastekk_workflow_sdk.photo_assessment import (
    PHOTO_ASSESSMENT_VERSION,
    PhotoAssessmentError,
    load_photo_assessment_envelope_examples,
    load_photo_assessment_envelope_schema,
    load_photo_assessment_examples,
    load_photo_assessment_output_schema,
    read_photo_assessment_envelope,
    read_photo_assessment_output,
)

CANONICAL = Path(__file__).resolve().parents[2] / "schemas" / "workflow-output" / "assessment"
EXAMPLES = json.loads((CANONICAL / "examples.json").read_text(encoding="utf-8"))
INVALID = json.loads((CANONICAL / "invalid.json").read_text(encoding="utf-8"))


def legacy_example(output):
    return {"assessment": {"schema_version": PHOTO_ASSESSMENT_VERSION, **output["assessment"]["v1"]}}


def test_packaged_resources_preserve_the_published_schema_and_canonical_fixtures():
    schema = load_photo_assessment_output_schema()
    assert schema == json.loads((CANONICAL / "1.0.0.json").read_text(encoding="utf-8"))
    Draft7Validator.check_schema(schema)
    Draft7Validator.check_schema(load_photo_assessment_envelope_schema())
    assert load_photo_assessment_envelope_examples() == EXAMPLES
    assert load_photo_assessment_examples() == {name: legacy_example(output) for name, output in EXAMPLES.items()}


@pytest.mark.parametrize("name", EXAMPLES)
def test_examples_work_as_node_output_and_embedded_assessment(name):
    output = load_photo_assessment_envelope_examples()[name]
    legacy = legacy_example(output)
    schema = load_photo_assessment_envelope_schema()
    Draft7Validator(schema).validate(output)
    Draft7Validator(schema["properties"]["assessment"]).validate(output["assessment"])
    assert not Draft7Validator(schema).is_valid(legacy)
    legacy_validator = Draft7Validator(load_photo_assessment_output_schema())
    legacy_validator.validate(legacy)
    assert not legacy_validator.is_valid(output)
    assert read_photo_assessment_envelope(output) is output
    assert read_photo_assessment_envelope(legacy) == EXAMPLES[name]
    assert read_photo_assessment_output(legacy) is legacy
    assert read_photo_assessment_output(output) == legacy


def test_writer_schema_copies_do_not_share_mutable_state():
    envelope = load_photo_assessment_envelope_schema()
    legacy = load_photo_assessment_output_schema()
    envelope["properties"]["assessment"]["properties"]["v1"]["required"].clear()
    legacy["properties"]["assessment"]["required"].clear()
    assert load_photo_assessment_envelope_schema()["properties"]["assessment"]["properties"]["v1"]["required"] == [
        "model", "subjects", "checks"
    ]
    assert load_photo_assessment_output_schema()["properties"]["assessment"]["required"][0] == "schema_version"


INVALID_WIRES = [(case, wire) for case in INVALID for wire in ([case["wire"]] if "wire" in case else ["nested", "legacy"])]


@pytest.mark.parametrize("case,wire", INVALID_WIRES, ids=[f"{wire}: {case['name']}" for case, wire in INVALID_WIRES])
def test_invalid_outputs_fail_closed(case, wire):
    output = deepcopy(EXAMPLES[case["base"]])
    path = case["path"]
    if wire == "legacy":
        output = legacy_example(output)
    elif "wire" not in case:
        path = ["assessment", "v1", *path[1:]]
    parent = output
    for key in path[:-1]:
        parent = parent[key]
    key = path[-1]
    if isinstance(parent, list) and key == len(parent):
        parent.append(case["value"])
    else:
        parent[key] = case["value"]
    for reader in [read_photo_assessment_envelope, read_photo_assessment_output]:
        with pytest.raises(PhotoAssessmentError, match=case.get("error", "Invalid photo assessment")):
            reader(output)
    if "wire" in case:
        assert not Draft7Validator(load_photo_assessment_output_schema()).is_valid(output)
        assert not Draft7Validator(load_photo_assessment_envelope_schema()).is_valid(output)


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
