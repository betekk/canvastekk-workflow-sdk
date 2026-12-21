"""Typed readers and packaged fixtures for the HS photo workflow output."""

from __future__ import annotations

import json
import math
from copy import deepcopy
from functools import cache
from importlib import resources
from typing import Any, Literal, NotRequired, TypedDict, cast

from jsonschema import Draft7Validator, validators

PHOTO_ASSESSMENT_VERSION = "assessment.v1"
PHOTO_ASSESSMENT_VERSION_KEY = "v1"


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


class PhotoAssessmentV1(TypedDict):
    """Findings at the canonical assessment.v1 path."""

    model: PhotoAssessmentModel
    subjects: list[PhotoAssessmentSubject]
    checks: list[PhotoAssessmentCheck]
    unit_ref: NotRequired[str]


class PhotoAssessment(PhotoAssessmentV1):
    """Findings in the v1.30 reader's discriminator shape."""

    schema_version: Literal["assessment.v1"]


class PhotoAssessmentOutput(TypedDict):
    """The v1.30 reader's output shape."""

    assessment: PhotoAssessment


class PhotoAssessmentVersions(TypedDict):
    """Assessment versions supported by the writer."""

    v1: PhotoAssessmentV1


class PhotoAssessmentEnvelope(TypedDict):
    """Canonical workflow output; findings are at assessment.v1."""

    assessment: PhotoAssessmentVersions


def _resource(name: str) -> str:
    root = resources.files("canvastekk_workflow_sdk").joinpath("data", "schemas", "workflow-output", "assessment")
    return root.joinpath(name).read_text(encoding="utf-8")


def load_photo_assessment_output_schema() -> dict[str, object]:
    """Return a fresh copy of the published v1.30 discriminator writer schema."""
    return json.loads(_resource("1.0.0.json"))


def load_photo_assessment_envelope_schema() -> dict[str, object]:
    """Return a fresh Draft 7 writer schema for the literal assessment.v1 envelope."""
    return deepcopy(_envelope_schema())


@cache
def _envelope_schema() -> dict[str, object]:
    # Reuse the published findings contract; only replace its version field.
    schema: dict[str, Any] = load_photo_assessment_output_schema()
    findings = schema["properties"]["assessment"]
    del findings["properties"]["schema_version"]
    findings["required"].remove("schema_version")
    schema["$id"] = "urn:canvastekk:workflow-output:assessment-envelope:1.0.0"
    schema["title"] = "HS photo assessment envelope 1.0.0"
    schema["properties"]["assessment"] = {
        "type": "object",
        "additionalProperties": False,
        "description": "Versioned photo assessment.",
        "required": [PHOTO_ASSESSMENT_VERSION_KEY],
        "properties": {PHOTO_ASSESSMENT_VERSION_KEY: findings},
    }
    return schema


def _is_json_number(checker: object, value: object) -> bool:
    # Python's decoder also accepts NaN and Infinity; these are not JSON numbers.
    return type(value) in (int, float) and (not isinstance(value, float) or math.isfinite(value))


@cache
def _validator() -> Draft7Validator:
    json_types = Draft7Validator.TYPE_CHECKER.redefine("number", _is_json_number)
    return validators.extend(Draft7Validator, type_checker=json_types)(_envelope_schema())


def read_photo_assessment_envelope(value: object) -> PhotoAssessmentEnvelope:
    """Validate either wire form and return the canonical nested envelope.

    Raises:
        PhotoAssessmentError: The shape, schema version or subject links are invalid.
    """
    envelope, _ = _read(value)
    return envelope


def read_photo_assessment_output(value: object) -> PhotoAssessmentOutput:
    """Validate either wire form and retain the v1.30 discriminator return shape."""
    envelope, legacy = _read(value)
    if legacy is not None:
        return legacy
    return _legacy_output(envelope)


def _legacy_output(envelope: PhotoAssessmentEnvelope) -> PhotoAssessmentOutput:
    return {"assessment": {**envelope["assessment"]["v1"], "schema_version": PHOTO_ASSESSMENT_VERSION}}


def _read(value: object) -> tuple[PhotoAssessmentEnvelope, PhotoAssessmentOutput | None]:
    candidate = value
    assessment = value.get("assessment") if isinstance(value, dict) else None
    if isinstance(value, dict) and isinstance(assessment, dict) and "schema_version" in assessment:
        version = assessment["schema_version"]
        if not isinstance(version, str):
            raise PhotoAssessmentError("Invalid photo assessment schema_version")
        if version != PHOTO_ASSESSMENT_VERSION:
            raise PhotoAssessmentError("Unsupported photo assessment schema_version")
        # Retain all other keys so a mixed envelope or an extra field still fails.
        findings = {key: field for key, field in assessment.items() if key != "schema_version"}
        candidate = {**value, "assessment": {PHOTO_ASSESSMENT_VERSION_KEY: findings}}
    error = next(_validator().iter_errors(candidate), None)
    if error is not None:
        path = "/" + "/".join(map(str, error.absolute_path))
        raise PhotoAssessmentError(f"Invalid photo assessment output at {path} ({error.validator})")

    envelope = cast(PhotoAssessmentEnvelope, candidate)
    _check_subject_links(envelope["assessment"]["v1"])
    return envelope, cast(PhotoAssessmentOutput, value) if candidate is not value else None


def _check_subject_links(assessment: PhotoAssessmentV1) -> None:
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
    """Return the bundled pilot examples in the v1.30 reader's return shape."""
    return {name: _legacy_output(value) for name, value in load_photo_assessment_envelope_examples().items()}


def load_photo_assessment_envelope_examples() -> dict[str, PhotoAssessmentEnvelope]:
    """Return independent, validated copies of the canonical nested pilot outputs."""
    return {name: read_photo_assessment_envelope(value) for name, value in json.loads(_resource("examples.json")).items()}
