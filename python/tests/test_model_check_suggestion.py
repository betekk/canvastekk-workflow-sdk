"""``model_check.suggestion`` body schemas 0.2.0 and 0.3.0: shipped copies, examples and bounds (#330)."""

from __future__ import annotations

import json
from importlib import resources
from pathlib import Path
from typing import Any

import pytest
from jsonschema import Draft7Validator

import canvastekk_workflow_sdk.model_check_suggestion as model_check_suggestion
from canvastekk_workflow_sdk.model_check_suggestion import (
    MODEL_CHECK_SUGGESTION_SCHEMA,
    MODEL_CHECK_SUGGESTION_SCHEMA_VERSION,
    MODEL_CHECK_SUGGESTION_SCHEMA_VERSION_0_2_0,
    MODEL_CHECK_SUGGESTION_SCHEMA_VERSION_0_3_0,
    MODEL_CHECK_SUGGESTION_SCHEMA_VERSIONS,
    ModelCheckSuggestionError,
    load_model_check_suggestion_schema,
    validate_model_check_suggestion_body,
)

LABEL = "model_check.suggestion"
CANONICAL = Path(__file__).parents[2] / "schemas" / "result-body" / LABEL
WHEEL = Path(__file__).parents[1] / "canvastekk_workflow_sdk" / "data" / "schemas" / "result-body" / LABEL
VERSIONS = (MODEL_CHECK_SUGGESTION_SCHEMA_VERSION_0_2_0, MODEL_CHECK_SUGGESTION_SCHEMA_VERSION_0_3_0)
EXAMPLES = {
    MODEL_CHECK_SUGGESTION_SCHEMA_VERSION_0_2_0: "two-failed-checks-0.2.0.json",
    MODEL_CHECK_SUGGESTION_SCHEMA_VERSION_0_3_0: "with-requirement-0.3.0.json",
}


def _canonical(*parts: str) -> Any:
    return json.loads(CANONICAL.joinpath(*parts).read_text(encoding="utf-8"))


def _packaged(*parts: str) -> Any:
    """Read the copy that ships in the wheel."""
    packaged = resources.files("canvastekk_workflow_sdk").joinpath("data", "schemas", "result-body", LABEL, *parts)
    return json.loads(packaged.read_text(encoding="utf-8"))


def _example(version: str = MODEL_CHECK_SUGGESTION_SCHEMA_VERSION_0_2_0) -> dict[str, Any]:
    return _canonical("examples", EXAMPLES[version])


def _walk(node: Any) -> Any:
    if isinstance(node, dict):
        yield node
        for value in node.values():
            yield from _walk(value)
    elif isinstance(node, list):
        for value in node:
            yield from _walk(value)


@pytest.mark.parametrize("version", VERSIONS)
def test_shipped_schema_is_the_packaged_canonical_copy(version: str) -> None:
    schema = load_model_check_suggestion_schema(version)
    assert schema["$id"] == f"urn:canvastekk:result-body:{LABEL}:{version}"
    assert schema == _canonical(f"{version}.json") == _packaged(f"{version}.json")
    Draft7Validator.check_schema(schema)


def test_version_constants_name_both_versions_and_the_latest_is_the_default() -> None:
    assert MODEL_CHECK_SUGGESTION_SCHEMA == LABEL
    assert MODEL_CHECK_SUGGESTION_SCHEMA_VERSIONS == VERSIONS
    assert MODEL_CHECK_SUGGESTION_SCHEMA_VERSION == MODEL_CHECK_SUGGESTION_SCHEMA_VERSION_0_3_0
    exported = {
        "MODEL_CHECK_SUGGESTION_SCHEMA",
        "MODEL_CHECK_SUGGESTION_SCHEMA_VERSION",
        "MODEL_CHECK_SUGGESTION_SCHEMA_VERSION_0_2_0",
        "MODEL_CHECK_SUGGESTION_SCHEMA_VERSION_0_3_0",
        "MODEL_CHECK_SUGGESTION_SCHEMA_VERSIONS",
    }
    assert exported <= set(model_check_suggestion.__all__)


def test_unknown_version_is_refused() -> None:
    with pytest.raises(ModelCheckSuggestionError, match="Unsupported"):
        load_model_check_suggestion_schema("9.9.9")


@pytest.mark.parametrize("version", VERSIONS)
def test_every_object_closes_additional_properties(version: str) -> None:
    for node in _walk(load_model_check_suggestion_schema(version)):
        if node.get("type") == "object" and "properties" in node:
            assert node.get("additionalProperties") is False, node


def test_published_copy_matches_the_wheel_copy() -> None:
    """Schemas and examples alike: every JSON under the canonical folder ships unchanged."""
    published = sorted(p.relative_to(CANONICAL) for p in CANONICAL.rglob("*.json"))
    assert published == sorted(p.relative_to(WHEEL) for p in WHEEL.rglob("*.json"))
    assert {f"{v}.json" for v in VERSIONS} <= {str(p) for p in published}
    for path in published:
        assert json.loads((CANONICAL / path).read_text(encoding="utf-8")) == json.loads(
            (WHEEL / path).read_text(encoding="utf-8")
        ), path


@pytest.mark.parametrize("version", VERSIONS)
def test_shipped_example_is_valid(version: str) -> None:
    validate_model_check_suggestion_body(_example(version), version)


def test_0_3_0_accepts_the_0_2_0_example_and_0_2_0_refuses_requirement() -> None:
    """Adding a field is a minor version: the previous example validates unchanged, the new one does not."""
    validate_model_check_suggestion_body(
        _example(MODEL_CHECK_SUGGESTION_SCHEMA_VERSION_0_2_0), MODEL_CHECK_SUGGESTION_SCHEMA_VERSION_0_3_0
    )
    with pytest.raises(ModelCheckSuggestionError, match=r"invalid at checks/0: .*'requirement' was unexpected"):
        validate_model_check_suggestion_body(
            _example(MODEL_CHECK_SUGGESTION_SCHEMA_VERSION_0_3_0), MODEL_CHECK_SUGGESTION_SCHEMA_VERSION_0_2_0
        )


def test_requirement_is_optional_in_0_3_0() -> None:
    body = _example(MODEL_CHECK_SUGGESTION_SCHEMA_VERSION_0_3_0)
    assert "requirement" in body["checks"][0]
    del body["checks"][0]["requirement"]
    validate_model_check_suggestion_body(body, MODEL_CHECK_SUGGESTION_SCHEMA_VERSION_0_3_0)


@pytest.mark.parametrize("version", VERSIONS)
def test_unknown_top_level_key_is_refused(version: str) -> None:
    body = {**_example(), "verdict": "FAIL"}
    with pytest.raises(ModelCheckSuggestionError, match=r"invalid at \(root\): .*'verdict' was unexpected"):
        validate_model_check_suggestion_body(body, version)


def test_validator_names_the_path_of_the_first_problem() -> None:
    body = _example()
    body["checks"][0]["suggestions"][0]["implication"] = ""
    with pytest.raises(
        ModelCheckSuggestionError, match=r"invalid at checks/0/suggestions/0/implication: '' should be non-empty"
    ):
        validate_model_check_suggestion_body(body)


def _seven_suggestions(body: dict[str, Any]) -> dict[str, Any]:
    body["checks"][0]["suggestions"] = body["checks"][0]["suggestions"] * 7
    return body


def _at_limit(body: dict[str, Any]) -> dict[str, Any]:
    """Every bounded field sits exactly on its limit."""
    body["workflow_definition_version"] = "v" * 64
    body["source"]["check_workflow_run_id"] = "r" * 128
    body["source"]["check_workflow_definition_id"] = "d" * 256
    body["ai"]["provider"] = "p" * 64
    body["checks"][0]["check"] = "c" * 128
    body["checks"][0]["suggestions"] = [{"text": "t" * 400, "implication": "i" * 400} for _ in range(6)]
    return body


REFUSED = {
    "no checks": lambda b: b.update(checks=[]),
    "seven suggestions": _seven_suggestions,
    "no suggestions": lambda b: b["checks"][0].update(suggestions=[]),
    "401-character text": lambda b: b["checks"][0]["suggestions"][0].update(text="t" * 401),
    "empty text": lambda b: b["checks"][0]["suggestions"][0].update(text=""),
    "401-character implication": lambda b: b["checks"][0]["suggestions"][0].update(implication="i" * 401),
    "empty implication": lambda b: b["checks"][0]["suggestions"][0].update(implication=""),
    "unknown suggestion key": lambda b: b["checks"][0]["suggestions"][0].update(clause_ref="2.6.1"),
    "129-character check": lambda b: b["checks"][0].update(check="c" * 129),
    "empty check": lambda b: b["checks"][0].update(check=""),
    "unknown group key": lambda b: b["checks"][0].update(clause_ref="2.6.1"),
    "project_id below one": lambda b: b["source"].update(project_id=0),
    "report_id below one": lambda b: b["source"].update(report_id=0),
    "129-character run id": lambda b: b["source"].update(check_workflow_run_id="r" * 129),
    "257-character definition id": lambda b: b["source"].update(check_workflow_definition_id="d" * 257),
    "unknown source key": lambda b: b["source"].update(workflow_run_id="r"),
    "65-character version": lambda b: b.update(workflow_definition_version="v" * 65),
    "missing ai": lambda b: b.pop("ai"),
    "missing version": lambda b: b.pop("workflow_definition_version"),
    "65-character provider": lambda b: b["ai"].update(provider="p" * 65),
    "empty provider": lambda b: b["ai"].update(provider=""),
    "string prompt_overridden": lambda b: b["ai"].update(prompt_overridden="false"),
    "unknown ai key": lambda b: b["ai"].update(model="m"),
    "checks not a list": lambda b: b.update(checks={}),
}


@pytest.mark.parametrize("version", VERSIONS)
@pytest.mark.parametrize("label", sorted(REFUSED), ids=str)
def test_bounds_are_refused(label: str, version: str) -> None:
    """The bounds are the validator's, and 0.3.0 keeps every one of them: the table runs under both versions."""
    body = _example()
    REFUSED[label](body)
    with pytest.raises(ModelCheckSuggestionError):
        validate_model_check_suggestion_body(body, version)


@pytest.mark.parametrize("version", VERSIONS)
def test_fields_at_their_limit_are_accepted(version: str) -> None:
    validate_model_check_suggestion_body(_at_limit(_example()), version)


@pytest.mark.parametrize(
    "patch",
    [{"requirement": "r" * 129}, {"requirement": ""}, {"requirement": 7}],
    ids=["129-character", "empty", "integer"],
)
def test_0_3_0_refuses_a_malformed_requirement(patch: dict[str, Any]) -> None:
    body = _example(MODEL_CHECK_SUGGESTION_SCHEMA_VERSION_0_3_0)
    body["checks"][0].update(patch)
    with pytest.raises(ModelCheckSuggestionError, match="checks/0"):
        validate_model_check_suggestion_body(body, MODEL_CHECK_SUGGESTION_SCHEMA_VERSION_0_3_0)


def test_0_3_0_cannot_check_what_check_refers_to() -> None:
    """The FAIL rule is a contract with the producer: a key no run ever held still validates."""
    body = _example(MODEL_CHECK_SUGGESTION_SCHEMA_VERSION_0_3_0)
    body["checks"][0]["check"] = "no_such_check_in_any_run"
    validate_model_check_suggestion_body(body, MODEL_CHECK_SUGGESTION_SCHEMA_VERSION_0_3_0)


def test_not_an_object_is_refused() -> None:
    with pytest.raises(ModelCheckSuggestionError, match=r"invalid at \(root\): .* is not of type 'object'"):
        validate_model_check_suggestion_body([])
