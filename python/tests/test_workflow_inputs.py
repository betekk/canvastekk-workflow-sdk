"""Tests for the workflow input contract (#357): input types, x-allowed operators, checked defaults."""

from __future__ import annotations

import importlib
import json
from dataclasses import FrozenInstanceError, asdict
from importlib import resources
from typing import Any

import pytest

import canvastekk_workflow_sdk
from canvastekk_workflow_sdk import TekkCheckOperatorEnum, check_verdict, workflow_inputs
from canvastekk_workflow_sdk.check_verdict import _ALLOWED_OPERATORS
from canvastekk_workflow_sdk.workflow_inputs import (
    _VERDICT_MARK,
    ALLOWED_MARK,
    ENGINE_INJECTED_MARK,
    FILE_FORMAT,
    INPUT_TYPE_MARK,
    PLATFORM_FILLED_INPUTS,
    WORKFLOW_INPUT_TYPES,
    WORKFLOW_INPUT_TYPES_VERSION,
    WORKFLOW_INPUT_VERDICT_OPERATORS,
    WORKFLOW_INPUT_WARNING_CODES,
    TekkWorkflowInputTypeEnum,
    WorkflowInputBuilder,
    WorkflowInputWarning,
    json_text,
    load_workflow_input_types,
    read_workflow_input_requirements,
    validate_workflow_input_requirements,
    workflow_definition_input_warnings,
    workflow_input_contract_differences,
    workflow_input_type_of,
    workflow_input_verdict_type_of,
    workflow_input_warnings,
)


def _packaged(*parts: str) -> dict:
    return json.loads(resources.files("canvastekk_workflow_sdk").joinpath("data", "schemas", "workflow-input-types", *parts).read_text(encoding="utf-8"))  # type: ignore[no-any-return]


CONTRACT = _packaged(f"{WORKFLOW_INPUT_TYPES_VERSION}.json")
VECTORS = _packaged("vectors", "1.0.0.json")["cases"]
WIRING_VECTORS = _packaged("vectors", "1.0.0.json")["wiring"]
REQUIREMENT_VECTORS = _packaged("vectors", "1.1.0.json")
DEFINITION_VECTORS = _packaged("vectors", "1.2.0.json")
DEFINITION_CASES = DEFINITION_VECTORS["cases"]
OPERATORS = list(TekkCheckOperatorEnum)
INPUT_TYPES = list(TekkWorkflowInputTypeEnum)


# --- the shared contract ------------------------------------------------------------------------


def test_contract_pins_the_code_constants() -> None:
    assert CONTRACT["version"] == WORKFLOW_INPUT_TYPES_VERSION
    assert CONTRACT["marks"] == {"input_type": INPUT_TYPE_MARK, "allowed": ALLOWED_MARK, "engine_injected": ENGINE_INJECTED_MARK}
    assert (INPUT_TYPE_MARK, ALLOWED_MARK) == ("x-input-type", "x-allowed")
    assert list(CONTRACT["input_types"]) == [member.value for member in TekkWorkflowInputTypeEnum]
    assert list(CONTRACT["operators"]) == [member.value for member in TekkCheckOperatorEnum]
    assert set(PLATFORM_FILLED_INPUTS) == set(CONTRACT["platform_filled_inputs"]) == {"project_id", "report_id", "run_id", "started_at"}
    assert {name: frozenset(ops) for name, ops in WORKFLOW_INPUT_VERDICT_OPERATORS.items()} == _ALLOWED_OPERATORS
    assert load_workflow_input_types() is load_workflow_input_types()  # cached: one read per process
    assert load_workflow_input_types() == CONTRACT
    assert _VERDICT_MARK == check_verdict.VERDICT_MARK  # the leaf module cannot import it; pinned instead


def test_requirement_contract_keeps_the_previous_tables() -> None:
    previous = _packaged("1.0.0.json")
    assert REQUIREMENT_VECTORS["version"] == "1.1.0"
    assert set(CONTRACT["cross_input_requirements"]) == {"scope", "anyOf", "oneOf", "dependentRequired", "filled"}
    for key in previous.keys() - {"$id", "version"}:
        assert CONTRACT[key] == previous[key], key


def test_definition_contract_keeps_the_previous_tables() -> None:
    previous = _packaged("1.1.0.json")
    assert CONTRACT["version"] == WORKFLOW_INPUT_TYPES_VERSION == "1.2.0"
    assert set(CONTRACT) - set(previous) == {"definition_input_warnings"}
    for key in previous.keys() - {"$id", "version"}:
        assert CONTRACT[key] == previous[key], key
    rule = CONTRACT["definition_input_warnings"]
    assert (rule["code"], rule["start_node_slug"], rule["end_node_slug"]) == ("wired_input_mismatch", "__start__", "__end__")
    assert DEFINITION_VECTORS["version"] == WORKFLOW_INPUT_TYPES_VERSION
    assert "wired_input_mismatch" in WORKFLOW_INPUT_WARNING_CODES


def test_operator_keyword_table_is_the_tickets() -> None:
    assert {op: spec["keyword"] for op, spec in CONTRACT["operators"].items()} == {
        "GT": "exclusiveMinimum",
        "GTE": "minimum",
        "LT": "exclusiveMaximum",
        "LTE": "maximum",
        "IN": "enum",
        "NOT_IN": "not.enum",
        "EQ": "const",
        "NE": "not.const",
    }
    assert CONTRACT["operators"]["IN"]["items_keyword"] == "enum"
    assert {op: spec["word"] for op, spec in CONTRACT["operators"].items()} == {
        "GT": "more than", "GTE": "at least", "LT": "less than", "LTE": "at most",
        "EQ": "exactly", "NE": "not", "IN": "one of", "NOT_IN": "none of",
    }
    assert [spec["symbol"] for spec in CONTRACT["operators"].values()] == [">", "≥", "<", "≤", "=", "≠", "∈", "∉"]


@pytest.mark.parametrize("input_type", INPUT_TYPES, ids=lambda t: t.value)
def test_every_input_type_shape_infers_to_itself(input_type: TekkWorkflowInputTypeEnum) -> None:
    spec = WORKFLOW_INPUT_TYPES[input_type.value]
    assert workflow_input_type_of(spec["shape"]) is input_type
    assert spec["label"] and spec["help"] and spec["value_help"]
    assert set(spec["allowed_operators"]) <= set(OPERATORS)
    assert spec["default_allowed"] is (input_type not in (TekkWorkflowInputTypeEnum.FILE, TekkWorkflowInputTypeEnum.FILE_LIST))


def test_allowed_operators_follow_the_tickets_table() -> None:
    def fits(operator: str) -> list[str]:
        return [t.value for t in INPUT_TYPES if operator in WORKFLOW_INPUT_TYPES[t.value]["allowed_operators"]]

    assert fits("GT") == fits("GTE") == fits("LT") == fits("LTE") == ["NUMBER", "INTEGER"]
    assert fits("IN") == ["CHOICE", "TEXT_LIST"]
    assert fits("NOT_IN") == fits("NE") == ["NUMBER", "INTEGER", "TEXT"]
    assert fits("EQ") == [t.value for t in INPUT_TYPES]


# --- the shared vectors -------------------------------------------------------------------------


def _run_case(case: dict[str, Any]) -> tuple[str | None, list[WorkflowInputWarning]]:
    schema = case["schema"]
    if "helper" in case:
        args = dict(case["args"])
        schema = getattr(WorkflowInputBuilder, case["helper"])(args.pop("description"), **args)
        assert schema == case["schema"], case["name"]
    input_type = workflow_input_type_of(schema)
    return (input_type.value if input_type else None), workflow_input_warnings({"type": "object", "properties": {case["input"]: schema}})


@pytest.mark.parametrize("case", VECTORS, ids=[case["name"] for case in VECTORS])
def test_shared_vectors(case: dict) -> None:
    input_type, warnings = _run_case(case)
    assert input_type == case["input_type"]
    assert [(w.code, w.input, w.message) for w in warnings] == [(w["code"], case["input"], w["message"]) for w in case["warnings"]]


@pytest.mark.parametrize("case", WIRING_VECTORS, ids=lambda case: case["name"])
def test_wiring_vectors_match_canonical_json(case: dict) -> None:
    differences = canvastekk_workflow_sdk.workflow_input_contract_differences
    to_copy = canvastekk_workflow_sdk.workflow_input_contract_to_copy
    assert json_text(differences(case["start"], case["node"])) == json_text(case["differences"])
    assert json_text(differences(case["node"], case["start"])) == json_text(case["differences"])
    assert json_text(to_copy(case["node"])) == json_text(case["copy"])


@pytest.mark.parametrize("case", REQUIREMENT_VECTORS["cases"], ids=lambda case: case["name"])
def test_start_requirement_vectors(case: dict) -> None:
    schema = {"type": "object", "properties": REQUIREMENT_VECTORS["properties"], **case["schema"]}
    result = read_workflow_input_requirements(schema, case["values"])
    expected_warnings = case["warnings"]
    assert workflow_input_warnings(schema) == []
    assert [asdict(warning) for warning in workflow_input_warnings(schema, start=True)] == expected_warnings
    assert [asdict(warning) for warning in result.warnings] == expected_warnings

    titles = REQUIREMENT_VECTORS["titles"]

    def field(name: str) -> dict[str, str]:
        return {"name": name, "title": titles.get(name, name)}

    expected_rules = [
        {
            "keyword": keyword,
            "trigger": field(trigger) if trigger is not None else None,
            "groups": [
                {"required": [field(name) for name in group], "missing": [field(name) for name in empty]}
                for group, empty in zip(required, missing, strict=True)
            ],
            "status": status,
        }
        for keyword, status, trigger, required, missing in case["rules"]
    ]
    assert [asdict(rule) for rule in result.rules] == expected_rules
    unmet = [rule for rule in expected_rules if rule["status"] in ("missing", "conflict")]
    assert asdict(validate_workflow_input_requirements(schema, case["values"])) == {
        "valid": not expected_warnings and not unmet, "warnings": expected_warnings, "unmet": unmet,
    }


def test_start_requirement_lint_rejects_non_string_python_mapping_keys() -> None:
    (warning,) = workflow_input_warnings({"dependentRequired": {1: []}}, start=True)
    assert warning.code == "requirement_invalid"


def _definition_case(case: dict[str, Any]) -> tuple[Any, Any]:
    """A definition vector's spec and node input schemas: its own when it brings a spec, else its edges over the shared ones."""
    if "spec" in case:
        return case["spec"], case.get("node_input_schemas")
    spec = {"input_schema": case.get("input_schema", DEFINITION_VECTORS["input_schema"]), "edges": case["edges"]}
    return spec, case.get("node_input_schemas", DEFINITION_VECTORS["node_input_schemas"])


SKIP_RULE_CASES = [case["name"] for case in DEFINITION_CASES if case["name"].startswith("skip_")]


def _check_definition_vector(case: dict) -> None:
    spec, node_input_schemas = _definition_case(case)
    warnings = [asdict(warning) for warning in workflow_definition_input_warnings(spec, node_input_schemas)]
    assert json_text(warnings) == json_text(case["expected"]), case["name"]


@pytest.mark.parametrize("case", DEFINITION_CASES, ids=lambda case: case["name"])
def test_definition_input_warning_vectors(case: dict) -> None:
    _check_definition_vector(case)


@pytest.mark.parametrize(
    ("name", "attribute", "mutant"),
    [
        ("skip_generic_from_output", "_GENERIC_FROM_OUTPUTS", frozenset()),
        ("skip_generic_to_input", "_GENERIC_TO_INPUTS", frozenset()),
        ("skip_literal_from_output_prefix", "_LITERAL_FROM_OUTPUT_PREFIX", "lit:"),
        ("skip_edges_into_end", "_END_NODE_SLUG", "__finish__"),
        ("skip_edges_not_from_start", "_START_NODE_SLUG", "__begin__"),
    ],
)
def test_a_skip_rule_vector_fails_when_its_rule_stops_applying(
    name: str, attribute: str, mutant: Any, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A rule's vector must go red once that rule no longer silences its edge.

    An edge can be silenced by two rules at once (a generic name, a dot); such a vector
    cannot tell its own rule from the other. The dotted-path and failure rules are inline
    predicates: their vectors cover them because a lost rule adds a warning of its own.
    """
    case = next(case for case in DEFINITION_CASES if case["name"] == name)
    _check_definition_vector(case)
    monkeypatch.setattr(workflow_inputs, attribute, mutant)
    with pytest.raises(AssertionError):
        _check_definition_vector(case)


@pytest.mark.parametrize("case", DEFINITION_CASES, ids=lambda case: case["name"])
def test_definition_warnings_differ_from_the_engine_rule_only_by_cross_input_warnings(case: dict) -> None:
    """The engine lints START without ``start=True``: the requirement codes are the only warnings it does not return."""
    spec, _ = _definition_case(case)
    input_schema = spec.get("input_schema") if isinstance(spec, dict) else None
    engine_rule = [asdict(warning) for warning in workflow_input_warnings(input_schema)]
    engine_rule += [warning for warning in case["expected"] if warning["code"] == "wired_input_mismatch"]
    assert [warning for warning in case["expected"] if not warning["code"].startswith("requirement_")] == engine_rule, case["name"]


@pytest.mark.parametrize("name", SKIP_RULE_CASES)
def test_every_edge_a_skip_rule_silences_would_otherwise_report(name: str) -> None:
    """Each edge a skip rule covers declares both sides with differing contracts, so a lost rule would surface."""
    spec, node_input_schemas = _definition_case(next(case for case in DEFINITION_CASES if case["name"] == name))
    start_properties = spec["input_schema"]["properties"]
    compared = 0
    for edge in spec["edges"]:
        target_properties = (node_input_schemas.get(edge["to_node"]) or {}).get("input_schema", {}).get("properties", {})
        if edge["from_output"] in start_properties and edge["to_input"] in target_properties:
            compared += 1
            assert workflow_input_contract_differences(start_properties[edge["from_output"]], target_properties[edge["to_input"]]), edge
    assert compared == len(spec["edges"]), name


def test_definition_vectors_cover_the_tickets_list() -> None:
    cases = {case["name"]: case for case in DEFINITION_CASES}
    for name in (
        "cwe_one_sided_input_type", "cwe_different_allowed_values", "cwe_different_descriptions", "cwe_pcc_absolute_deviation_seed_is_clean",
        "clean_definition", "start_lint_and_cross_input_warnings_precede_wired_mismatches",
        "cross_input_requirement_warning_without_wired_mismatch", "mismatched_wired_inputs_report_in_edge_order",
        "skip_generic_from_output", "skip_generic_to_input", "skip_literal_from_output_prefix", "skip_dotted_paths", "skip_failure_edge",
        "skip_edges_not_from_start", "skip_edges_into_end", "missing_node_schemas_lints_start_only",
        "unresolved_node_skips_only_its_edges", "malformed_edges_are_skipped_and_later_edges_still_report",
    ):
        assert name in cases, name
    assert len(SKIP_RULE_CASES) == 7
    for name in SKIP_RULE_CASES:
        assert [(w["code"], w["input"]) for w in cases[name]["expected"]] == [("wired_input_mismatch", "limit")], name
    covered = {tag for case in DEFINITION_CASES for tag in case["covers"]}
    assert covered == {
        "clean_spec", "start_lint", "cross_input_requirement_warnings", "cwe_case", "matching_wired_inputs",
        "mismatched_wired_inputs", "missing_node_schemas", "malformed_spec", "skip_generic_from_output", "skip_generic_to_input",
        "skip_literal_from_output", "skip_dotted_path", "skip_failure_edge", "skip_edge_not_from_start", "skip_edge_into_end",
    }


def test_vectors_cover_the_tickets_list() -> None:
    cases = {case["name"]: case for case in VECTORS}
    declared_valid = {case["input_type"] for case in cases.values() if case["name"].startswith("type_") and not case["warnings"]}
    assert declared_valid == {t.value for t in INPUT_TYPES}
    pairs = {tuple(name.removeprefix("operator_").split("_on_")) for name in cases if name.startswith("operator_")}
    assert pairs == {(op.value.lower(), t.value.lower()) for op in TekkCheckOperatorEnum for t in INPUT_TYPES}
    for name in (
        "allowed_disagrees_missing_keyword", "verdict_in_does_not_fit_number", "description_missing",
        "default_step1_integer_fraction", "default_step2_gt", "default_step3_minimum",
        "nullable_type_list_valid", "nullable_any_of_valid", "node_file_has_no_input_type",
        "type_file_valid", "platform_project_id", "engine_injected_described", "warning_order",
    ):
        assert name in cases, name
    assert {case["helper"] for case in VECTORS if "helper" in case} == {
        name for name in dir(WorkflowInputBuilder) if not name.startswith("_")
    }
    exercised = {w["code"] for case in [*VECTORS, *REQUIREMENT_VECTORS["cases"]] for w in case["warnings"]}
    exercised |= {w["code"] for case in DEFINITION_CASES for w in case["expected"]}
    assert exercised == WORKFLOW_INPUT_WARNING_CODES - {"check_failed"}


def test_vector_messages_name_their_input() -> None:
    for case in VECTORS:
        for warning in case["warnings"]:
            assert warning["message"].startswith(f"Input '{case['input']}' "), case["name"]


# --- helpers ------------------------------------------------------------------------------------


@pytest.mark.parametrize("helper", sorted(n for n in dir(WorkflowInputBuilder) if not n.startswith("_")))
def test_helpers_require_description(helper: str) -> None:
    build = getattr(WorkflowInputBuilder, helper)
    with pytest.raises(TypeError):
        build()  # type: ignore[call-arg]
    for blank in ("", "   ", None, 5):
        with pytest.raises(ValueError, match="description is required"):
            build(blank, **({"choices": ["a"]} if helper == "choice" else {}))  # type: ignore[arg-type]


def test_helpers_write_the_type_the_operators_and_the_keywords() -> None:
    schema = WorkflowInputBuilder.number(description="Smallest confidence.", allowed={"GT": 0, "LTE": 1}, default=0.6)
    assert schema == {
        "type": "number", "exclusiveMinimum": 0, "maximum": 1, "default": 0.6,
        "description": "Smallest confidence.", INPUT_TYPE_MARK: "NUMBER", ALLOWED_MARK: {"GT": 0, "LTE": 1},
    }
    assert WorkflowInputBuilder.text(description="A label.", allowed={"NE": ""})["not"] == {"const": ""}
    assert WorkflowInputBuilder.text_list(description="Tags.", allowed={"IN": ["a"]})["items"] == {"type": "string", "enum": ["a"]}
    assert WorkflowInputBuilder.choice(description="Level.", choices=("low", "high"))["x-allowed"] == {"IN": ["low", "high"]}
    assert WorkflowInputBuilder.file(description="The model.")[INPUT_TYPE_MARK] == "FILE"
    assert WorkflowInputBuilder.file_list(description="The models.")["items"] == {"type": "integer", "format": FILE_FORMAT}


@pytest.mark.parametrize("helper", sorted(n for n in dir(WorkflowInputBuilder) if not n.startswith("_")))
def test_helper_output_has_zero_warnings(helper: str) -> None:
    args: dict[str, Any] = {"choices": ["a", "b"]} if helper == "choice" else {"allowed": {"IN": ["a"]}} if helper in ("text_list",) else {}
    schema = getattr(WorkflowInputBuilder, helper)("Described.", **args)
    assert workflow_input_warnings({"type": "object", "properties": {"x": schema}}) == []
    assert workflow_input_type_of(schema) is not None


def test_helpers_refuse_what_they_write() -> None:
    for refused in ("type", "format", "items", "enum", "const", "minimum", "exclusiveMaximum", "not", INPUT_TYPE_MARK, ALLOWED_MARK):
        with pytest.raises(ValueError, match="the helper writes"):
            WorkflowInputBuilder.number("D.", **{refused: 1})
    with pytest.raises(ValueError, match="unknown operator"):
        WorkflowInputBuilder.number("D.", allowed={"OVER": 1})
    with pytest.raises(ValueError, match="GT does not fit a TEXT input"):
        WorkflowInputBuilder.text("D.", allowed={"GT": 1})
    with pytest.raises(ValueError, match="IN does not fit a NUMBER input"):
        WorkflowInputBuilder.number("D.", allowed={"IN": [1]})
    with pytest.raises(ValueError, match="takes no default"):
        WorkflowInputBuilder.file("D.", **{"default": 7})  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="non-empty list of strings"):
        WorkflowInputBuilder.choice("D.", choices=[])
    with pytest.raises(ValueError, match="non-empty list of strings"):
        WorkflowInputBuilder.choice("D.", choices=["a", 2])  # type: ignore[list-item]


def test_helpers_pass_other_keywords_through_and_support_nullable() -> None:
    schema = WorkflowInputBuilder.text(description="A code.", nullable=True, pattern=r"^\d+$", title="Code")
    assert schema["type"] == ["string", "null"]
    assert schema["pattern"] == r"^\d+$" and schema["title"] == "Code"
    assert WorkflowInputBuilder.text_list(description="Tags.", nullable=True)["type"] == ["array", "null"]
    assert workflow_input_warnings({"type": "object", "properties": {"code": {**schema, "default": None}}}) == []


def test_helper_output_does_not_share_state() -> None:
    allowed = {"IN": ["a"]}
    first = WorkflowInputBuilder.text_list(description="One.", allowed=allowed)
    first["items"]["enum"].append("b")
    second = WorkflowInputBuilder.text_list(description="Two.", allowed=allowed)
    assert second["items"]["enum"] == ["a"] and allowed == {"IN": ["a"]}


# --- behaviour ----------------------------------------------------------------------------------


def test_declared_type_wins_and_an_unknown_value_falls_back() -> None:
    assert workflow_input_type_of({"type": "number", INPUT_TYPE_MARK: "TEXT"}) is TekkWorkflowInputTypeEnum.TEXT
    assert workflow_input_type_of({"type": "number", INPUT_TYPE_MARK: "FLOAT"}) is TekkWorkflowInputTypeEnum.NUMBER
    assert workflow_input_type_of({"type": "number", INPUT_TYPE_MARK: 5}) is TekkWorkflowInputTypeEnum.NUMBER
    assert workflow_input_type_of({"enum": ["a"], INPUT_TYPE_MARK: "CHOICE"}) is TekkWorkflowInputTypeEnum.CHOICE
    # like the TypeScript SDK, anything that is not a schema object classifies as None
    assert workflow_input_type_of(None) is None  # type: ignore[arg-type]
    assert workflow_input_type_of("number") is None  # type: ignore[arg-type]
    assert workflow_input_verdict_type_of(None) is None  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("input_schema", "expected"),
    [
        (None, []),
        ({}, []),
        ({"type": "object"}, []),
        ({"type": "object", "properties": "nope"}, []),
        ({"type": "object", "properties": {"x": 5}}, []),
    ],
)
def test_warnings_tolerate_anything(input_schema: Any, expected: list) -> None:
    assert workflow_input_warnings(input_schema) == expected


@pytest.mark.parametrize(
    "schema",
    [
        {"type": "string", "pattern": 5, "default": "a"},
        {"type": "string", "pattern": "(", "default": "a"},
        {"type": "number", "minimum": "x", "default": 1},
        {"type": "array", "items": 7, "default": [1]},
        {"x-input-type": "TEXT", "x-allowed": {"GT": {"nested": 1}}, "default": {"a": 1}},
    ],
)
def test_warnings_never_raise_on_broken_schemas(schema: dict) -> None:
    warnings = workflow_input_warnings({"type": "object", "properties": {"x": schema}})
    assert all(isinstance(w, WorkflowInputWarning) and w.code in WORKFLOW_INPUT_WARNING_CODES for w in warnings)
    assert all(w.input == "x" and w.message.startswith("Input 'x' ") for w in warnings)
    assert all(str(w) == w.message for w in warnings)


def test_a_broken_pattern_reports_check_failed_instead_of_raising() -> None:
    (warning,) = workflow_input_warnings({"type": "object", "properties": {"x": {"type": "string", "pattern": "(", "default": "a", "description": "d"}}})
    assert warning.code == "check_failed" and "could not be checked" in warning.message


def test_warning_entries_are_frozen_data() -> None:
    warning = next(w for w in workflow_input_warnings({"type": "object", "properties": {"ratio": {"type": "number"}}}) if w.code == "input_type_missing")
    assert (warning.code, warning.input) == ("input_type_missing", "ratio")
    with pytest.raises(FrozenInstanceError):
        warning.code = "other"  # type: ignore[misc]


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (1500.0, "1500"),
        (0.6, "0.6"),
        (2e-07, "2e-7"),
        (1e-06, "0.000001"),
        (0.30000000000000004, "0.30000000000000004"),
        (1e21, "1e+21"),
        (1.5e21, "1.5e+21"),
        (1.2345678901234568e20, "123456789012345680000"),
        (123456789012345680000.0, "123456789012345680000"),
        (-2.5, "-2.5"),
        (-0.0, "0"),
        (float("inf"), "null"),
        (float("-inf"), "null"),
        (float("nan"), "null"),
        (7, "7"),
        (True, "true"),
        (None, "null"),
        ("a\"b", '"a\\"b"'),
        ("ü", '"ü"'),
        (["a", 1, None, False], '["a",1,null,false]'),
        ({"b": 1.0, "a": [2]}, '{"b":1,"a":[2]}'),
    ],
)
def test_json_text_matches_javascript(value: Any, expected: str) -> None:
    assert json_text(value) == expected


def test_root_package_exports_the_contract() -> None:
    for name in (
        "INPUT_TYPE_MARK", "ALLOWED_MARK", "TekkWorkflowInputTypeEnum", "WorkflowInputBuilder", "WorkflowInputWarning",
        "workflow_input_type_of", "workflow_input_warnings", "workflow_definition_input_warnings",
    ):
        assert getattr(canvastekk_workflow_sdk, name) is getattr(importlib.import_module("canvastekk_workflow_sdk.workflow_inputs"), name)
        assert name in canvastekk_workflow_sdk.__all__
