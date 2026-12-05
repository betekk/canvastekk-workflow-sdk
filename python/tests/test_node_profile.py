"""The optional node ``profile`` (#371): absent from the wire when unset, its rules enforced at manifest build."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, get_args

import pydantic
import pytest
from fastapi.testclient import TestClient

from canvastekk_workflow_sdk import (
    CheckNodeBase,
    NodeExecutionContext,
    WorkflowNodeBase,
    WorkflowNodeManifest,
    WorkflowNodeProfile,
    build_workflow_node_registry_payload,
    check_node_conformance_errors,
    create_workflow_node_app,
)
from canvastekk_workflow_sdk.check_verdict import VERDICT_MARK
from canvastekk_workflow_sdk.result_file import RESULT_FILE_OUTPUT_FIELD, result_file_output_schema

PROFILES = ("check", "analysis", "merge", "advisory", "transform", "transfer")
TS_MANIFEST = Path(__file__).resolve().parents[2] / "typescript" / "src" / "workflow-node-manifest.ts"

# The manifest's serialized keys in their order; a declared profile sits after contract.
MANIFEST_KEYS = [
    "slug",
    "version",
    "name",
    "description",
    "input_schema",
    "output_schema",
    "token_cost",
    "default_retry",
    "category",
    "timeout_seconds",
    "hard_max_runtime_seconds",
    "role",
    "styles",
    "deprecation",
    "checks",
    "docs_url",
    "changelog_url",
    "contract",
    "sdk_version",
    "id",
]

PLAIN_INPUTS: dict[str, Any] = {"type": "object"}
PLAIN_OUTPUTS: dict[str, Any] = {"type": "object"}
BEAM_INPUTS = {
    "type": "object",
    "properties": {
        "beam_length_min": {
            "type": "number",
            "default": 1000,
            VERDICT_MARK: {"check": "beam_length", "role": "LIMIT", "operator": "GTE"},
        },
    },
}
RESULT_OUTPUTS = {
    "type": "object",
    "properties": {RESULT_FILE_OUTPUT_FIELD: result_file_output_schema("The judged result.")},
}

# Every optional field, no profile.
FULL: dict[str, Any] = {
    "slug": "ifc-beam-length",
    "version": "1.2.0",
    "name": "Beam length",
    "description": "Measures each beam's length.",
    "input_schema": BEAM_INPUTS,
    "output_schema": RESULT_OUTPUTS,
    "token_cost": 0.5,
    "category": "inspection",
    "timeout_seconds": 60,
    "hard_max_runtime_seconds": 14400,
    "styles": {"icon": "Ruler", "color": "sky-dark"},
    "deprecation": {"deprecated_at": "2026-08-01", "notice": "use v2"},
    "checks": {"beam_length": {"label": "Beam length", "unit": "mm", "resolution": {"step": 1}}},
    "docs_url": "https://example.com/docs",
    "changelog_url": "https://example.com/changelog",
    "contract": {"routes": ["/execute", "/health", "/manifest", "/hook"]},
}
MINIMAL: dict[str, Any] = {
    "slug": "echo",
    "version": "1.0.0",
    "name": "Echo",
    "description": "Returns input unchanged",
    "input_schema": {"type": "object", "properties": {"message": {"type": "string"}}},
    "output_schema": {"type": "object", "properties": {"message": {"type": "string"}}},
}


def _manifest(base: dict[str, Any] = FULL, **overrides: Any) -> WorkflowNodeManifest:
    return WorkflowNodeManifest(**{**base, **overrides})


def test_manifest_without_profile_serializes_as_before() -> None:
    """AC1: no `profile` key in any serialized form, and the key order is today's
    (`test_manifest_without_checks_serializes_unchanged` is the precedent; the byte comparison against
    `origin/dev` is the PLAN's step 4.1)."""
    served_manifest = _manifest(input_schema=PLAIN_INPUTS, checks=None)  # a plain node: no verdict marks
    for base in (FULL, MINIMAL):
        manifest = _manifest(base)
        assert manifest.profile is None
        data = manifest.to_dict()
        assert list(data) == (MANIFEST_KEYS if base is FULL else [key for key in MANIFEST_KEYS if key in data])
        for form in (data, manifest.model_dump(), json.loads(manifest.model_dump_json())):
            assert "profile" not in form
        assert "profile" not in json.dumps(build_workflow_node_registry_payload(manifest))

    class PlainNode(WorkflowNodeBase):
        manifest = served_manifest

        def execute(self, inputs: dict[str, Any], context: NodeExecutionContext) -> dict[str, Any]:
            return {}

    served = TestClient(create_workflow_node_app(PlainNode())).get("/manifest").json()
    assert "profile" not in served
    # code_digest (this file's source) and mode (CANVASTEKK_NODE_ENV) are the adapter's stamps, not the manifest.
    assert {k: v for k, v in served.items() if k not in ("code_digest", "mode")} == served_manifest.to_dict()


@pytest.mark.parametrize(
    ("profile", "overrides", "broken_rules"),
    [
        ("check", {"checks": None, "input_schema": PLAIN_INPUTS}, "needs a non-empty 'checks' map"),
        ("check", {"output_schema": PLAIN_OUTPUTS}, "needs a 'result_file' output"),
        ("analysis", {}, "must not carry x-verdict marks; must not declare a 'result_file' output"),
        ("analysis", {"input_schema": PLAIN_INPUTS}, "must not declare a 'result_file' output"),
        ("analysis", {"output_schema": PLAIN_OUTPUTS}, "must not carry x-verdict marks"),
        ("merge", {}, "must not judge (found x-verdict marks and a 'checks' map)"),
        ("merge", {"input_schema": PLAIN_INPUTS}, "must not judge (found a 'checks' map)"),
        ("merge", {"checks": None}, "must not judge (found x-verdict marks)"),
        (
            "advisory",
            {"output_schema": PLAIN_OUTPUTS},
            "needs a 'result_file' output; must not judge (found x-verdict marks and a 'checks' map)",
        ),
        ("advisory", {}, "must not judge (found x-verdict marks and a 'checks' map)"),
    ],
)
def test_profile_rules_raise_at_manifest_build(profile: str, overrides: dict[str, Any], broken_rules: str) -> None:
    """AC2: every must and must-not rule a manifest can show fails construction, naming the profile."""
    expected = f"Node profile '{profile}' is invalid: {broken_rules}"
    with pytest.raises(pydantic.ValidationError, match=re.escape(expected)):
        _manifest(profile=profile, **overrides)


@pytest.mark.parametrize(
    ("profile", "overrides"),
    [
        ("check", {}),
        ("analysis", {"checks": None, "input_schema": PLAIN_INPUTS, "output_schema": PLAIN_OUTPUTS}),
        ("merge", {"checks": None, "input_schema": PLAIN_INPUTS}),
        ("advisory", {"checks": None, "input_schema": PLAIN_INPUTS}),
        ("transform", {"checks": None, "input_schema": PLAIN_INPUTS}),
        ("transfer", {}),
    ],
)
def test_each_profile_builds_with_a_conforming_manifest(profile: str, overrides: dict[str, Any]) -> None:
    assert _manifest(profile=profile, **overrides).profile == profile


def test_rules_leave_manifests_without_a_profile_alone() -> None:
    """AC2: nothing fires while unset, even where a declared profile would break a rule."""
    assert _manifest(output_schema=PLAIN_OUTPUTS).profile is None
    assert _manifest(input_schema=PLAIN_INPUTS, checks=None).checks is None


def test_check_profile_requires_check_node_base() -> None:
    """AC2: the one rule a manifest cannot see fails at node class creation and is reported by the helper."""
    # No verdict marks, so the #283 marked-inputs rule stays out of the way of the profile rule.
    check_manifest = _manifest(profile="check", input_schema=PLAIN_INPUTS)
    with pytest.raises(TypeError, match="profile='check' but does not subclass CheckNodeBase"):

        class Plain(WorkflowNodeBase):
            manifest = check_manifest

            def execute(self, inputs: dict[str, Any], context: NodeExecutionContext) -> dict[str, Any]:
                return {}

    class BeamNode(CheckNodeBase):
        manifest = check_manifest

        def measure(self, inputs: dict[str, Any], context: NodeExecutionContext) -> list[Any]:
            return []

    assert BeamNode().manifest.profile == "check"
    assert check_node_conformance_errors(BeamNode) == []
    fake = type("Fake", (), {"manifest": check_manifest})
    assert check_node_conformance_errors(fake) == ["Fake declares profile 'check' but does not subclass CheckNodeBase"]


def test_a_declared_profile_is_supported_on_every_wire() -> None:
    """AC3: the vocabulary is closed, a declared profile serializes after contract, and registration carries it
    inside constraints."""
    assert get_args(WorkflowNodeProfile) == PROFILES
    with pytest.raises(
        pydantic.ValidationError, match="'check', 'analysis', 'merge', 'advisory', 'transform' or 'transfer'"
    ):
        _manifest(profile="judge")

    manifest = _manifest(profile="check")
    assert list(manifest.to_dict()) == MANIFEST_KEYS[:-2] + ["profile", "sdk_version", "id"]
    assert json.loads(manifest.model_dump_json())["profile"] == "check"
    payload = build_workflow_node_registry_payload(manifest)
    assert "profile" not in payload and payload["constraints"]["profile"] == "check"
    assert (
        build_workflow_node_registry_payload(manifest, constraints={"profile": "caller"})["constraints"]["profile"]
        == "caller"
    )

    from canvastekk_workflow_sdk.__main__ import _probe_definition

    report = _probe_definition(_manifest(profile="merge", checks=None, input_schema=PLAIN_INPUTS))
    assert report["valid"] is True, report["errors"]


@pytest.mark.skipif(not TS_MANIFEST.is_file(), reason="typescript/src absent (e.g. wheel-only checkout)")
def test_the_typescript_vocabulary_is_the_same() -> None:
    """AC3: the TypeScript enum, read from source, is the Python `Literal`."""
    enum = re.search(
        r"export const WorkflowNodeProfileSchema = z\.enum\(\[([^]]*)\]\)", TS_MANIFEST.read_text(encoding="utf-8")
    )
    assert enum and tuple(re.findall(r'"([a-z]+)"', enum.group(1))) == PROFILES
