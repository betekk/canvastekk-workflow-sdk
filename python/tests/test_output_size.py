"""Tests for the engine-stated output size check (CWE#1629, SDK#308)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

from canvastekk_workflow_sdk import (
    NodeExecutionContext,
    NodeExecutionRequest,
    NodeOutputTooLargeError,
    WorkflowNodeBase,
    WorkflowNodeContractCapabilities,
    WorkflowNodeManifest,
    WorkflowNodeManifestContract,
)
from canvastekk_workflow_sdk.workflow_node_base import _wire_error_type

OVER = 1_100_000  # "x" characters; with the JSON quotes the field is over 1.1 MB
UNDER = 900_000

_VECTORS = Path(__file__).resolve().parents[2] / "schemas/node-manifest/vectors/output-size.json"
_CASES = json.loads(_VECTORS.read_text(encoding="utf-8"))


def wire_bytes(value: Any) -> int:
    """The engine's measurement: UTF-8 length of json.dumps(value, default=str)."""
    return len(json.dumps(value, default=str).encode("utf-8"))


class SizedNode(WorkflowNodeBase):
    """Returns one string field of a requested size, and one small field."""

    manifest = WorkflowNodeManifest(
        slug="sized",
        version="1.0.0",
        name="Sized",
        description="Returns a payload of a chosen size",
        input_schema={
            "type": "object",
            "properties": {"size": {"type": "integer", "minimum": 0}},
            "required": ["size"],
        },
        output_schema={"type": "object"},
    )

    def execute(self, inputs: dict[str, Any], context: NodeExecutionContext) -> dict[str, Any]:
        return {"blob": "x" * inputs["size"], "note": "small"}


def run_sized(size: int, **request_kwargs: Any) -> Any:
    """Run SizedNode for a blob of ``size`` characters under the given request keys."""
    request = NodeExecutionRequest(run_id="run-1", node_id="sized-1", inputs={"size": size}, **request_kwargs)
    return SizedNode().run(request)


@pytest.mark.parametrize("case", _CASES, ids=[case["name"] for case in _CASES])
@pytest.mark.parametrize("limit_offset", [None, 1, 0, -1])
def test_shared_output_size_boundaries(case: dict, limit_offset: int | None) -> None:
    class FixtureNode(SizedNode):
        def execute(self, inputs: dict[str, Any], context: NodeExecutionContext) -> dict[str, Any]:
            return case["outputs"]

    assert wire_bytes(case["outputs"]) == case["wire_bytes"]
    request = NodeExecutionRequest(run_id="fixture", node_id="sized", inputs={"size": 0})
    if limit_offset is not None:
        request = NodeExecutionRequest(
            run_id="fixture", node_id="sized", inputs={"size": 0},
            limits={"node_output_max_bytes": case["wire_bytes"] + limit_offset},
        )
    result = FixtureNode().run(request)
    if limit_offset == -1:
        assert (result.status, result.error_type, result.error_code, result.outputs) == (
            "fail", "NodeOutputTooLarge", "OUTPUT_TOO_LARGE", None,
        )
    else:
        assert (result.status, result.outputs) == ("pass", case["outputs"])


class TestStatedLimit:
    def test_no_stated_limit_reads_as_none(self) -> None:
        assert NodeExecutionRequest(run_id="r", node_id="n").node_output_max_bytes is None

    def test_stated_limit_is_read_from_the_request(self) -> None:
        request = NodeExecutionRequest(run_id="r", node_id="n", limits={"node_output_max_bytes": 123_456})

        assert request.node_output_max_bytes == 123_456

    def test_unknown_keys_inside_limits_are_ignored(self) -> None:
        request = NodeExecutionRequest(
            run_id="r", node_id="n", limits={"node_output_max_bytes": 10, "other": 1}
        )

        assert request.node_output_max_bytes == 10


class TestOutputSizeCheck:
    def test_oversized_output_fails_with_the_field_sizes(self) -> None:
        response = run_sized(OVER, limits={"node_output_max_bytes": 1_000_000})

        assert response.status == "fail"
        assert response.error_type == "NodeOutputTooLarge"
        assert response.error_code == "OUTPUT_TOO_LARGE"
        assert response.outputs is None
        assert response.error is not None
        assert f"blob {wire_bytes('x' * OVER)} bytes" in response.error
        assert "(1000000 bytes)" in response.error

    def test_output_under_the_limit_passes_unchanged(self) -> None:
        response = run_sized(UNDER, limits={"node_output_max_bytes": 1_000_000})

        assert response.status == "pass"
        assert response.outputs == {"blob": "x" * UNDER, "note": "small"}

    def test_no_stated_limit_runs_no_check(self) -> None:
        response = run_sized(OVER)

        assert response.status == "pass"
        assert response.outputs is not None
        assert len(response.outputs["blob"]) == OVER

    def test_the_stated_limit_is_the_one_enforced(self) -> None:
        assert run_sized(OVER, limits={"node_output_max_bytes": 5_000_000}).status == "pass"
        assert run_sized(300, limits={"node_output_max_bytes": 200}).error_type == "NodeOutputTooLarge"

    def test_dry_run_is_never_measured(self) -> None:
        class DrySizedNode(SizedNode):
            pass

        DrySizedNode.manifest = SizedNode.manifest.model_copy(deep=True)
        DrySizedNode.manifest.contract = WorkflowNodeManifestContract(
            routes=["/execute", "/health", "/manifest"],
            capabilities=WorkflowNodeContractCapabilities(dry_run=True),
        )
        request = NodeExecutionRequest(
            run_id="r", node_id="n", inputs={"size": OVER}, dry_run=True, limits={"node_output_max_bytes": 10}
        )

        with patch.object(WorkflowNodeBase, "_check_output_size") as check:
            response = DrySizedNode().run(request)

        check.assert_not_called()
        assert response.status == "pass"
        assert response.dry_run is True


class TestErrorShape:
    def test_wire_name_and_details(self) -> None:
        error = NodeOutputTooLargeError(
            "too big",
            total_bytes=2_000_000,
            limit_bytes=1_000_000,
            largest_fields=[{"field": "blob", "bytes": 1_999_000}],
        )

        assert _wire_error_type(error) == "NodeOutputTooLarge"
        assert error.error_code == "OUTPUT_TOO_LARGE"
        assert error.details["largest_fields"] == [{"field": "blob", "bytes": 1_999_000}]
