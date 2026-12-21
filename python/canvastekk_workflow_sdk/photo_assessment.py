"""Typed readers and packaged fixtures for the HS photo workflow output."""

from __future__ import annotations

import json
import math
from functools import cache
from importlib import resources
from typing import Literal, NotRequired, TypedDict, cast

from jsonschema import Draft7Validator, validators

PHOTO_ASSESSMENT_VERSION = "assessment.v1"


class PhotoAssessmentError(ValueError):
    """An invalid or unsupported HS photo assessment output."""


class PhotoAssessmentConfidence(TypedDict):
    """An explicitly identified confidence measure in the closed interval 0–1."""

    value: float
    type: Literal["probability", "model_score"]


class PhotoAssessmentModel(TypedDict):
    """Provenance of the model that assessed the photos."""

    provider: str
    name: str


class PhotoAssessmentSubject(TypedDict):
    """Classification of a submitted photo, keyed by its workflow slot."""

    subject_id: str
    classification: Literal["matched", "wrong_object", "insufficient_evidence", "unavailable"]
    confidence: PhotoAssessmentConfidence | None


class _BooleanAnswer(TypedDict):
    type: Literal["boolean"]
    value: bool


class _NumberAnswer(TypedDict):
    type: Literal["number"]
    value: float


class _StringAnswer(TypedDict):
    type: Literal["string"]
    value: str


type PhotoAssessmentAnswer = _BooleanAnswer | _NumberAnswer | _StringAnswer


class _Reading(TypedDict):
    subject_id: str
    confidence: PhotoAssessmentConfidence | None


class _AnsweredReading(_Reading):
    status: Literal["answered"]
    answer: PhotoAssessmentAnswer


class _UnansweredReading(_Reading):
    status: Literal["uncertain", "not_evaluated"]
    answer: None


type PhotoAssessmentReading = _AnsweredReading | _UnansweredReading


class PhotoAssessmentCheck(TypedDict):
    """A named check with a saved display label and one reading per photo."""

    check: str
    label: str
    readings: list[PhotoAssessmentReading]


class PhotoAssessment(TypedDict):
    """Versioned findings payload for a set of submitted photos."""

    schema_version: Literal["assessment.v1"]
    model: PhotoAssessmentModel
    subjects: list[PhotoAssessmentSubject]
    checks: list[PhotoAssessmentCheck]
    unit_ref: NotRequired[str]


class PhotoAssessmentOutput(TypedDict):
    """Workflow node output that carries an assessment under its output key."""

    assessment: PhotoAssessment


def _resource(name: str) -> str:
    root = resources.files("canvastekk_workflow_sdk").joinpath("data", "schemas", "workflow-output", "assessment")
    return root.joinpath(name).read_text(encoding="utf-8")


def load_photo_assessment_output_schema() -> dict[str, object]:
    """Return a fresh Draft 7 schema for use as a workflow node's output_schema."""
    return json.loads(_resource("1.0.0.json"))


def _is_json_number(checker: object, value: object) -> bool:
    # Python's decoder also accepts NaN and Infinity; these are not JSON numbers.
    return type(value) in (int, float) and (not isinstance(value, float) or math.isfinite(value))


@cache
def _validator() -> Draft7Validator:
    json_types = Draft7Validator.TYPE_CHECKER.redefine("number", _is_json_number)
    return validators.extend(Draft7Validator, type_checker=json_types)(load_photo_assessment_output_schema())


def read_photo_assessment_output(value: object) -> PhotoAssessmentOutput:
    """Validate and type a decoded workflow output.

    Raises:
        PhotoAssessmentError: The shape, schema version or subject links are invalid.
    """
    assessment = value.get("assessment") if isinstance(value, dict) else None
    version = assessment.get("schema_version") if isinstance(assessment, dict) else None
    if isinstance(version, str) and version != PHOTO_ASSESSMENT_VERSION:
        raise PhotoAssessmentError("Unsupported photo assessment schema_version")
    error = next(_validator().iter_errors(value), None)
    if error is not None:
        path = "/" + "/".join(map(str, error.absolute_path))
        raise PhotoAssessmentError(f"Invalid photo assessment output at {path} ({error.validator})")

    output = cast(PhotoAssessmentOutput, value)
    _check_subject_links(output["assessment"])
    return output


def _check_subject_links(assessment: PhotoAssessment) -> None:
    subjects = {subject["subject_id"]: subject["classification"] for subject in assessment["subjects"]}
    if len(subjects) != len(assessment["subjects"]):
        raise PhotoAssessmentError("Duplicate subject_id in assessment.subjects")
    if len({check["check"] for check in assessment["checks"]}) != len(assessment["checks"]):
        raise PhotoAssessmentError("Duplicate check ID in assessment.checks")
    for check in assessment["checks"]:
        readings = check["readings"]
        if len(readings) != len(subjects) or {reading["subject_id"] for reading in readings} != subjects.keys():
            raise PhotoAssessmentError("Each check must have one reading per declared subject_id")
        for reading in readings:
            if subjects[reading["subject_id"]] != "matched" and reading["status"] != "not_evaluated":
                raise PhotoAssessmentError("A subject that did not match must have status not_evaluated")


def load_photo_assessment_examples() -> dict[str, PhotoAssessmentOutput]:
    """Return independent, validated copies of the bundled pilot outputs by name."""
    return {name: read_photo_assessment_output(value) for name, value in json.loads(_resource("examples.json")).items()}
