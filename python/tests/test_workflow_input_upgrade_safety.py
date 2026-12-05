"""Upgrade safety of the workflow input contract (#357): upgrading to 1.15.0 stops no node registering.

Three proofs, each mechanical:

- ``WorkflowNodeManifest.input_warnings`` is a plain property and never serializes.
- No validator reads ``x-input-type`` or ``x-allowed``: the raising ``x-verdict`` validation
  classifies by shape exactly as the 1.14 private classifier did (compared here against a
  verbatim copy of it, over an exhaustive synthetic corpus), and a declared key never changes
  a validation result.
- Both directions: a manifest carrying the new keys validates under a 1.13-equivalent model,
  and a manifest without them validates under 1.15 with warnings only.
"""

from __future__ import annotations

import ast
import copy
import itertools
import json
import sys
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel, ConfigDict, model_validator

import canvastekk_workflow_sdk
from canvastekk_workflow_sdk import WorkflowNodeManifest
from canvastekk_workflow_sdk.check_verdict import CheckVerdictError, rules_from_inputs, verdict_mark_errors
from canvastekk_workflow_sdk.workflow_inputs import (
    ALLOWED_MARK,
    INPUT_TYPE_MARK,
    TekkWorkflowInputTypeEnum,
    WorkflowInputBuilder,
    WorkflowInputWarning,
    workflow_input_type_of,
    workflow_input_verdict_type_of,
    workflow_input_warnings,
)
from canvastekk_workflow_sdk.workflow_node_manifest import export_workflow_node_manifest
from canvastekk_workflow_sdk.workflow_node_manifest_diff import _ANNOTATIONS, diff_workflow_node_manifests
from canvastekk_workflow_sdk.workflow_node_registry import build_workflow_node_registry_payload

from .test_check_verdict import BEAM_SCHEMA

SDK_ROOT = Path(canvastekk_workflow_sdk.__file__).parent
NEW_KEYS = (INPUT_TYPE_MARK, ALLOWED_MARK)

# The manifest's fields at 1.14 (unchanged since 1.13): #357 adds none.
FIELDS_BEFORE_1357 = {
    "slug", "version", "name", "description", "input_schema", "output_schema", "token_cost", "default_retry",
    "category", "timeout_seconds", "hard_max_runtime_seconds", "role", "styles", "deprecation", "checks",
    "docs_url", "changelog_url", "contract",
}


def _helper_inputs() -> dict[str, Any]:
    """Every input type, written by the helpers, plus a check node's x-verdict marks."""
    return {
        "min_confidence": WorkflowInputBuilder.number(description="Smallest confidence.", allowed={"GT": 0, "LTE": 1}, default=0.6),
        "max_count": WorkflowInputBuilder.integer(description="Most rows.", allowed={"LTE": 10}, default=5),
        "verbose": WorkflowInputBuilder.boolean(description="Print more.", default=False),
        "level": WorkflowInputBuilder.choice(description="Level.", choices=("low", "high"), default="low"),
        "label": WorkflowInputBuilder.text(description="A label.", allowed={"NE": ""}),
        "tags": WorkflowInputBuilder.text_list(description="Tags.", allowed={"IN": ["a", "b"]}, default=["a"]),
        "model_file": WorkflowInputBuilder.file(description="The model."),
        "model_files": WorkflowInputBuilder.file_list(description="The models."),
        "width_min": {**WorkflowInputBuilder.number(description="Minimum width.", allowed={"GTE": 0}, default=1000), "x-verdict": {"check": "width", "role": "LIMIT", "operator": "GTE"}},
        "modes": {**WorkflowInputBuilder.text_list(description="Modes.", allowed={"IN": ["a", "b"]}), "x-verdict": {"check": "width", "role": "LIMIT", "operator": "NOT_IN"}},
    }


def _manifest(input_schema: dict[str, Any]) -> WorkflowNodeManifest:
    return WorkflowNodeManifest(
        slug="demo", version="1.0.0", name="Demo", description="A demo node.",
        input_schema={"type": "object", "properties": input_schema},
        output_schema={"type": "object", "properties": {"out": {"type": "string"}}},
        checks={"width": {"label": "Width"}},
    )


def _strip_new_keys(node: Any) -> Any:
    """Remove x-input-type and x-allowed wherever they occur."""
    if isinstance(node, dict):
        return {key: _strip_new_keys(value) for key, value in node.items() if key not in NEW_KEYS}
    if isinstance(node, list):
        return [_strip_new_keys(item) for item in node]
    return node


# --- input_warnings never serializes -----------------------------------------------------------


class TestInputWarningsStaysOffTheWire:
    def test_absent_from_every_serialized_form(self, tmp_path: Path) -> None:
        manifest = _manifest(_helper_inputs())
        assert manifest.input_warnings == []  # the helpers' output is clean, so the property is computed
        exported = json.loads(export_workflow_node_manifest(manifest, tmp_path / "manifest.json").read_text(encoding="utf-8"))
        payload = build_workflow_node_registry_payload(manifest)
        assert "input_warnings" not in manifest.model_dump()
        assert "input_warnings" not in manifest.model_dump(mode="json")
        assert "input_warnings" not in manifest.to_dict()
        assert "input_warnings" not in payload and "input_warnings" not in json.dumps(payload)
        assert "input_warnings" not in exported and "input_warnings" not in json.dumps(exported)
        assert "input_warnings" not in WorkflowNodeManifest.model_json_schema()["properties"]

    def test_it_is_a_plain_property_not_a_field(self) -> None:
        assert "input_warnings" not in WorkflowNodeManifest.model_fields
        assert "input_warnings" not in WorkflowNodeManifest.model_computed_fields
        assert sorted(WorkflowNodeManifest.model_computed_fields) == ["id", "sdk_version"]
        assert type(WorkflowNodeManifest.__dict__["input_warnings"]) is property

    def test_no_manifest_field_was_added(self) -> None:
        # #371 adds the optional node profile; every other field is the 1.14 set.
        assert set(WorkflowNodeManifest.model_fields) == FIELDS_BEFORE_1357 | {"profile"}

    def test_registration_payload_shape_is_unchanged_by_the_keys(self) -> None:
        with_keys = build_workflow_node_registry_payload(_manifest(_helper_inputs()))
        without = build_workflow_node_registry_payload(_manifest(_strip_new_keys(_helper_inputs())))
        assert set(with_keys) == set(without)
        # the keys ride inside the authored dict; nothing else in the payload moves
        assert with_keys["input_schema"]["properties"] == _helper_inputs()
        assert {k: v for k, v in with_keys.items() if k != "input_schema"} == {k: v for k, v in without.items() if k != "input_schema"}


# --- no validator reads the new keys -----------------------------------------------------------


def _code_string_literals(module_name: str) -> set[str]:
    """String constants of an SDK module, excluding docstrings and comments."""
    tree = ast.parse((SDK_ROOT / module_name).read_text(encoding="utf-8"))
    docstrings: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str):
                docstrings.add(id(first.value))
    return {node.value for node in ast.walk(tree) if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docstrings}


def test_the_raising_modules_never_read_the_new_keys() -> None:
    """check_verdict, the manifest model and the registry builder never name x-input-type or x-allowed in code."""
    for name in ("check_verdict.py", "workflow_node_manifest.py", "workflow_node_registry.py"):
        literals = _code_string_literals(name)
        assert INPUT_TYPE_MARK not in literals and ALLOWED_MARK not in literals, name
        assert not any("x-input-type" in lit or "x-allowed" in lit for lit in literals), name


def _legacy_type_set(prop: Mapping[str, Any]) -> set[str]:
    """Verbatim from canvastekk_workflow_sdk/check_verdict.py at 1.14.0 (e96a167)."""
    declared = prop.get("type")
    types = set(declared) if isinstance(declared, list) else ({declared} if isinstance(declared, str) else set())
    types.discard("null")
    return types


def _legacy_value_kind(prop: Mapping[str, Any]) -> str | None:
    """Verbatim from canvastekk_workflow_sdk/check_verdict.py at 1.14.0 (e96a167)."""
    types = _legacy_type_set(prop)
    if types and types <= {"number", "integer"}:
        return "number"
    if types == {"string"}:
        return "string"
    if types == {"boolean"}:
        return "boolean"
    if types == {"array"}:
        items = prop.get("items")
        if isinstance(items, Mapping) and _legacy_type_set(items) == {"string"}:
            return "string_list"
    return None


_TYPES: list[Any] = [
    None, "number", "integer", "string", "boolean", "array", "object", "null", ["number", "null"],
    ["integer", "null"], ["string", "null"], ["number", "integer"], ["string", "number"], ["boolean", "null"],
    ["array", "null"], ["object", "null"], ["null"], [None],
]
_ITEMS: list[Any] = [
    None, {"type": "string"}, {"type": ["string", "null"]}, {"type": "integer"}, {"type": "number"},
    {"type": "string", "format": "file"}, {"type": "string", "format": "cds-file-id"},
    {"type": "integer", "format": "cds-file-id"}, {"type": "object"}, True, {"enum": ["a"]},
]
_FORMATS: list[Any] = [None, "file", "cds-file-id", "date-time"]
_ENUMS: list[Any] = [None, ["a", "b"]]
_ANY_OF: list[Any] = [
    [{"type": "string"}, {"type": "null"}], [{"type": "number"}, {"type": "null"}],
    [{"type": "array", "items": {"type": "string"}}, {"type": "null"}], [{"type": "string"}, {"type": "number"}],
    [{"type": "null"}], [{"enum": ["a"]}, {"type": "null"}], "not-a-list", [{"type": "integer", "format": "cds-file-id"}, {"type": "null"}],
]


def _corpus() -> Iterator[dict[str, Any]]:
    for declared, items, fmt, enum in itertools.product(_TYPES, _ITEMS, _FORMATS, _ENUMS):
        prop: dict[str, Any] = {}
        if declared is not None:
            prop["type"] = declared
        if items is not None:
            prop["items"] = copy.deepcopy(items)
        if fmt is not None:
            prop["format"] = fmt
        if enum is not None:
            prop["enum"] = enum
        yield prop
    for branches in _ANY_OF:
        yield {"anyOf": branches}
    yield {}


_MARKS = [
    {"check": "c", "role": "LIMIT", "operator": op}
    for op in ("GT", "GTE", "LT", "LTE", "EQ", "NE", "IN", "NOT_IN")
] + [{"check": "c", "role": "WARNING_LIMIT", "operator": "EQ"}, {"check": "c", "role": "TOLERANCE"}, {"check": "c", "role": "FILTER"}]


def _verdict_outcome(prop: dict[str, Any], mark: dict[str, Any]) -> tuple[list[str], str]:
    """What the raising validators say about ``prop`` carrying ``mark``: the mark problems and the rules (or the error)."""
    schema = {"type": "object", "properties": {"x": {**prop, "x-verdict": mark}}}
    problems = verdict_mark_errors(schema, {"c": {"label": "C"}})
    try:
        rules = repr(rules_from_inputs(schema, {"x": prop.get("default", "sample")}))
    except CheckVerdictError as exc:
        rules = f"CheckVerdictError: {exc}"
    return problems, rules


def test_verdict_classification_matches_the_114_classifier_on_an_exhaustive_corpus() -> None:
    props = list(_corpus())
    assert len(props) > 1500
    assert all(workflow_input_verdict_type_of(prop) == _legacy_value_kind(prop) for prop in props)


def test_every_existing_check_verdict_shape_classifies_as_before() -> None:
    props = [dict(prop) for prop in BEAM_SCHEMA["properties"].values()]
    props += [
        {"type": "string", "enum": ["a"], "default": "a"},
        {"type": "boolean", "const": False},
        {"type": "array", "items": {"type": "string"}},
        {"type": "array", "items": {"type": "integer"}},
        {"type": "object"},
        {"type": "integer", "format": "cds-file-id"},
        {"type": "array", "items": {"type": "integer", "format": "cds-file-id"}},
        {"type": "string", "format": "file"},
    ]
    for prop in props:
        assert workflow_input_verdict_type_of(prop) == _legacy_value_kind(prop), prop


def test_classification_and_warnings_never_raise_on_the_corpus() -> None:
    for prop in _corpus():
        assert workflow_input_type_of(prop) is None or isinstance(workflow_input_type_of(prop), TekkWorkflowInputTypeEnum)
        assert all(isinstance(w, WorkflowInputWarning) for w in workflow_input_warnings({"type": "object", "properties": {"x": prop}}))


_PROBE_MARKS = [_MARKS[0], {"check": "c", "role": "LIMIT", "operator": "IN"}, {"check": "c", "role": "TOLERANCE"}]


def test_declaring_the_new_keys_never_changes_a_validation_result() -> None:
    """For every shape, mark and declared value, x-verdict validation gives the same answer with and without the keys."""
    declared_values = [member.value for member in TekkWorkflowInputTypeEnum] + ["FLOAT", 5, None]
    checked = 0
    for prop in _corpus():
        for mark in _PROBE_MARKS:
            baseline = _verdict_outcome(prop, mark)
            for declared in declared_values:
                with_keys = {**prop, INPUT_TYPE_MARK: declared, ALLOWED_MARK: {"GT": 0, "IN": ["a"], "EQ": "a"}}
                assert _verdict_outcome(with_keys, mark) == baseline, (prop, declared)
                checked += 1
    assert checked > 50000


# --- both directions ----------------------------------------------------------------------------


class _ManifestBefore1357(BaseModel):
    """A 1.13-equivalent consumer: the same fields, the same raising verdict validator, no knowledge of the new keys."""

    model_config = ConfigDict(extra="ignore")

    slug: str
    version: str
    name: str
    description: str
    input_schema: dict[str, Any]
    output_schema: dict[str, Any]
    token_cost: float = 0.0
    category: str = "utility"
    timeout_seconds: int = 30
    checks: dict[str, Any] | None = None

    @model_validator(mode="after")
    def _validate_verdict_marks(self) -> _ManifestBefore1357:
        problems = verdict_mark_errors(self.input_schema, self.checks)
        if problems:
            raise ValueError("Invalid verdict marks: " + " ".join(problems))
        return self


def test_a_manifest_with_the_new_keys_validates_under_a_113_equivalent_model() -> None:
    manifest = _manifest(_helper_inputs())
    legacy = _ManifestBefore1357.model_validate(manifest.to_dict())
    assert legacy.input_schema == manifest.input_schema
    assert legacy.model_dump()["input_schema"] == manifest.input_schema
    assert INPUT_TYPE_MARK in json.dumps(legacy.model_dump())  # the keys survive the older consumer intact


def test_a_113_manifest_without_the_keys_validates_under_115_with_warnings_only() -> None:
    old_inputs = _strip_new_keys(_helper_inputs())
    assert not any(key in json.dumps(old_inputs) for key in NEW_KEYS)
    manifest = _manifest(old_inputs)  # no exception
    assert verdict_mark_errors(manifest.input_schema, manifest.checks) == []
    warnings = manifest.input_warnings
    assert warnings and all(isinstance(w, WorkflowInputWarning) for w in warnings)
    assert {w.code for w in warnings} == {"input_type_missing"}  # everything else was already clean
    # the helpers' output differs from it only by the new keys, and produces no warnings
    assert _strip_new_keys(_helper_inputs()) == old_inputs
    assert _manifest(_helper_inputs()).input_warnings == []


def test_stripping_the_keys_leaves_the_same_manifest_and_verdicts() -> None:
    with_keys = _manifest(_helper_inputs())
    without = _manifest(_strip_new_keys(_helper_inputs()))
    assert _strip_new_keys(with_keys.to_dict()) == without.to_dict()
    assert verdict_mark_errors(with_keys.input_schema, with_keys.checks) == verdict_mark_errors(without.input_schema, without.checks) == []

    def rules(prop: dict[str, Any]) -> list[str]:
        return [repr(rule) for rule in rules_from_inputs({"type": "object", "properties": {"width_min": prop}}, {"width_min": 1200})]

    assert rules(with_keys.input_schema["properties"]["width_min"]) == rules(without.input_schema["properties"]["width_min"])


# --- the manifest diff treats the new keys as annotations (#357 upgrade safety) ------------------


class TestManifestDiffTreatsTheNewKeysAsAnnotations:
    """Adopting x-input-type or x-allowed on an existing node must not be reported as breaking."""

    OLD = {
        "slug": "demo", "version": "1.0.0",
        "input_schema": {"type": "object", "properties": {"confidence": {"type": "number", "exclusiveMinimum": 0, "maximum": 1}}},
        "output_schema": {"type": "object", "properties": {}},
    }

    @staticmethod
    def _adopted(version: str, **changes: Any) -> dict[str, Any]:
        confidence = {"type": "number", "exclusiveMinimum": 0, "maximum": 1, INPUT_TYPE_MARK: "NUMBER", ALLOWED_MARK: {"GT": 0, "LTE": 1}, **changes}
        return {**TestManifestDiffTreatsTheNewKeysAsAnnotations.OLD, "version": version, "input_schema": {"type": "object", "properties": {"confidence": confidence}}}

    def test_both_keys_are_annotations(self) -> None:
        assert INPUT_TYPE_MARK in _ANNOTATIONS and ALLOWED_MARK in _ANNOTATIONS

    def test_adopting_the_keys_is_not_breaking(self) -> None:
        diff = diff_workflow_node_manifests(self.OLD, self._adopted("1.1.0"))
        assert diff.breaking is False and diff.errors == []
        assert sorted(diff.non_breaking_changes) == ["input 'confidence': x-allowed changed", "input 'confidence': x-input-type changed"]

    def test_adopting_the_keys_needs_a_version_bump(self) -> None:
        diff = diff_workflow_node_manifests(self.OLD, self._adopted("1.0.0"))
        assert diff.breaking is False
        assert any("same version" in error for error in diff.errors)

    def test_a_real_bound_change_is_still_caught(self) -> None:
        tightened = self._adopted("1.1.0", exclusiveMinimum=1, **{ALLOWED_MARK: {"GT": 1, "LTE": 1}})
        diff = diff_workflow_node_manifests(self.OLD, tightened)
        assert diff.breaking is True and any("minimum changed" in change for change in diff.breaking_changes)
        loosened = self._adopted("1.1.0", maximum=2, **{ALLOWED_MARK: {"GT": 0, "LTE": 2}})
        diff = diff_workflow_node_manifests(self.OLD, loosened)
        assert diff.breaking is False and any("maximum changed" in change for change in diff.non_breaking_changes)


# --- validate report keeps `warnings` exactly as in 1.14 (#357 review) --------------------------


class TestValidateReportKeepsWarningsUnchanged:
    """Gates that fail on any `warnings` entry (e.g. ifc-service-app's SDK validate gate) must not
    turn red on upgrade: input-contract warnings go to `input_warnings`, never to `warnings`."""

    def test_input_contract_warnings_live_in_their_own_key(self) -> None:
        from canvastekk_workflow_sdk.__main__ import _validate_definition

        manifest = _manifest({
            "threshold_mm": {"type": "number", "default": 5},  # no x-input-type, no description
            "scan": {"type": "string", "format": "file"},  # 1.14 file warnings: x-accept, x-maxSizeBytes
        })
        report = _validate_definition(manifest)

        assert report["valid"] is True
        assert report["warnings"] == [
            "File input field 'scan' has no x-accept extension (recommended)",
            "File input field 'scan' has no x-maxSizeBytes extension (recommended)",
        ]
        assert report["input_warnings"] == [str(w) for w in manifest.input_warnings]
        assert any("threshold_mm" in w for w in report["input_warnings"])
        assert not any("threshold_mm" in w for w in report["warnings"])

    def test_clean_manifest_has_empty_input_warnings(self) -> None:
        from canvastekk_workflow_sdk.__main__ import _validate_definition

        report = _validate_definition(_manifest(_helper_inputs()))
        assert report["input_warnings"] == []
        assert report["warnings"] == []

    @pytest.mark.parametrize("command", ["validate", "probe"])
    @pytest.mark.parametrize("json_output", [False, True], ids=["human", "json"])
    def test_cli_reports_input_warnings_separately(self, command, json_output, monkeypatch, capsys) -> None:
        from canvastekk_workflow_sdk import __main__ as cli

        manifest = _manifest({"threshold_mm": {"type": "number", "default": 5}})
        monkeypatch.setattr(cli, "_load_definition", lambda _: manifest)
        args = ["ctk", command, "handler:manifest"]
        if json_output:
            args.append("--json")
        monkeypatch.setattr(sys, "argv", args)

        with pytest.raises(SystemExit) as exc:
            cli.main()
        assert exc.value.code == 0
        out = capsys.readouterr().out
        if json_output:
            report = json.loads(out)
            assert report["valid"] is True
            assert report["warnings"] == ["registry diff skipped (no --engine-url — offline probes only)"]
            assert report["input_warnings"] == [str(warning) for warning in manifest.input_warnings]
        else:
            assert "  WARN: registry diff skipped" in out
            assert "  INPUT: Input 'threshold_mm'" in out
            assert "  WARN: Input 'threshold_mm'" not in out
