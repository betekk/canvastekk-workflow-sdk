"""Tests for registry helper."""

from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock, patch

import httpx
import pytest

from canvastekk_workflow_sdk import WorkflowNodeDeprecationInfo, WorkflowNodeManifest, WorkflowNodeManifestContract
from canvastekk_workflow_sdk.node_execution_context import NodeExecutionContext
from canvastekk_workflow_sdk.workflow_node_base import WorkflowNodeBase
from canvastekk_workflow_sdk.workflow_node_registry import (
    WorkflowNodeRegistrationError,
    WorkflowNodeRegistrationResult,
    _extract_node_data,
    build_workflow_node_registry_payload,
    register_workflow_node,
)

#: Well-formed registry credential for happy-path tests (DA-1948 shape).
CTK = "ctk_" + "k" * 43

class DummyNode(WorkflowNodeBase):
    manifest = WorkflowNodeManifest(
        name="test",
        version="1.0.0",
        title="Test Node",
        description="A test node",
        input_schema={"type": "object", "properties": {"input": {"type": "string"}}},
        output_schema={"type": "object", "properties": {"output": {"type": "string"}}},
    )

    def execute(self, inputs: dict[str, Any], context: NodeExecutionContext) -> dict[str, Any]:
        return {"output": inputs.get("input", "")}


class TestRegisterNode:
    """Tests for register_workflow_node function."""

    def test_successful_registration_returns_parsed_response(self) -> None:
        """Test that successful registration returns WorkflowNodeRegistrationResult."""
        node = DummyNode()
        registry_url = "https://registry.example.com/api/nodes"
        response_body = {"id": "node-123", "status": "registered"}

        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = response_body
        mock_response.raise_for_status = MagicMock()

        with patch("canvastekk_workflow_sdk.workflow_node_registry.httpx.post", return_value=mock_response) as mock_post:
            result = register_workflow_node(node, registry_url, service_token=CTK)

        mock_post.assert_called_once()
        assert isinstance(result, WorkflowNodeRegistrationResult)
        assert result.node == response_body
        assert result["id"] == "node-123"
        assert "status" in result

    def test_posts_correct_manifest_json(self) -> None:
        """Test that POSTs correct manifest JSON with all required fields."""
        node = DummyNode()
        registry_url = "https://registry.example.com/api/nodes"
        invoke_url = "https://node.example.com"
        service_token = CTK

        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"id": "123"}
        mock_response.raise_for_status = MagicMock()

        with patch("canvastekk_workflow_sdk.workflow_node_registry.httpx.post", return_value=mock_response) as mock_post:
            register_workflow_node(node, registry_url, invoke_url=invoke_url, service_token=service_token)

        mock_post.assert_called_once()
        call_kwargs = mock_post.call_args[1]
        assert call_kwargs["json"]["name"] == "test"
        assert call_kwargs["json"]["version"] == "1.0.0"
        assert call_kwargs["json"]["label"] == "Test Node"
        assert "title" not in call_kwargs["json"]
        assert call_kwargs["json"]["invoke_type"] == "http"
        assert call_kwargs["json"]["invoke_url"] == invoke_url
        assert call_kwargs["headers"]["Authorization"] == f"Bearer {service_token}"

    def test_api_key_alone_never_authenticates_the_registry(self) -> None:
        """#239: the X-API-Key registry leg is retired (engine #3760) — api_key
        (node-invoke auth only) without a ctk_ service_token fails fast."""
        node = DummyNode()
        with pytest.raises(ValueError, match="service_token"):
            register_workflow_node(node, "https://registry.example.com/api/nodes", api_key="secret-key")

    def test_includes_bearer_header_when_ctk_service_token_provided(self) -> None:
        """#239: a ctk_ key rides Authorization: Bearer — the only registry auth."""
        node = DummyNode()
        registry_url = "https://registry.example.com/api/nodes"
        service_token = "ctk_" + "a" * 43

        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"id": "123"}
        mock_response.raise_for_status = MagicMock()

        with patch("canvastekk_workflow_sdk.workflow_node_registry.httpx.post", return_value=mock_response) as mock_post:
            register_workflow_node(node, registry_url, service_token=service_token)

        mock_post.assert_called_once()
        call_kwargs = mock_post.call_args[1]
        assert call_kwargs["headers"]["Authorization"] == f"Bearer {service_token}"
        assert "X-Service-Token" not in call_kwargs["headers"]
        assert "X-API-Key" not in call_kwargs["headers"]

    def test_legacy_service_token_raises_rotation_error(self) -> None:
        """#239: legacy tokens fail locally with a rotation message — never a
        mystery engine 401 (the wire leg was retired, engine #3760)."""
        node = DummyNode()
        with pytest.raises(ValueError, match="ask ops to rotate"):
            register_workflow_node(node, "https://registry.example.com/api/nodes", service_token="svs_abc123")

    def test_malformed_ctk_token_raises_truncation_hint(self) -> None:
        """#239: ctk_-prefixed but wrong shape → local error with the expected
        shape (DA-1948), before any network call."""
        node = DummyNode()
        with pytest.raises(ValueError, match="truncated or mistyped"):
            register_workflow_node(node, "https://registry.example.com/api/nodes", service_token="ctk_short")

    def test_raises_value_error_when_no_auth_provided(self) -> None:
        """Test that ValueError is raised when service_token is not provided."""
        node = DummyNode()
        registry_url = "https://registry.example.com/api/nodes"

        with pytest.raises(ValueError, match="service_token"):
            register_workflow_node(node, registry_url)

    def test_raises_value_error_when_empty_string_auth_provided(self) -> None:
        """Test that ValueError is raised when auth params are empty strings."""
        node = DummyNode()
        registry_url = "https://registry.example.com/api/nodes"

        with pytest.raises(ValueError, match="service_token"):
            register_workflow_node(node, registry_url, api_key="", service_token="")

    def test_raises_registration_error_on_network_failure(self) -> None:
        """Test that WorkflowNodeRegistrationError is raised on network failure."""
        node = DummyNode()
        registry_url = "https://registry.example.com/api/nodes"

        with patch("canvastekk_workflow_sdk.workflow_node_registry.httpx.post", side_effect=httpx.ConnectError("Network error")):
            with pytest.raises(WorkflowNodeRegistrationError) as exc_info:
                register_workflow_node(node, registry_url, service_token=CTK)

        assert "Registration failed" in str(exc_info.value)
        assert exc_info.value.status_code is None
        assert exc_info.value.body is None

    def test_raises_registration_error_on_http_401(self) -> None:
        """Test that WorkflowNodeRegistrationError is raised on HTTP 401 error."""
        node = DummyNode()
        registry_url = "https://registry.example.com/api/nodes"

        mock_response = MagicMock()
        mock_response.status_code = 401
        mock_response.text = "Unauthorized"
        error = httpx.HTTPStatusError("401", request=MagicMock(), response=mock_response)

        with patch("canvastekk_workflow_sdk.workflow_node_registry.httpx.post", side_effect=error):
            with pytest.raises(WorkflowNodeRegistrationError) as exc_info:
                register_workflow_node(node, registry_url, service_token=CTK)

        assert exc_info.value.status_code == 401

    def test_raises_registration_error_on_http_500(self) -> None:
        """Test that WorkflowNodeRegistrationError is raised on HTTP 500 error."""
        node = DummyNode()
        registry_url = "https://registry.example.com/api/nodes"

        mock_response = MagicMock()
        mock_response.status_code = 500
        mock_response.text = "Internal Server Error"
        error = httpx.HTTPStatusError("500", request=MagicMock(), response=mock_response)

        with patch("canvastekk_workflow_sdk.workflow_node_registry.httpx.post", side_effect=error):
            with pytest.raises(WorkflowNodeRegistrationError) as exc_info:
                register_workflow_node(node, registry_url, service_token=CTK)

        assert exc_info.value.status_code == 500

    def test_invoke_url_included_in_manifest_when_provided(self) -> None:
        """Test that invoke_url is included in manifest when provided."""
        node = DummyNode()
        registry_url = "https://registry.example.com/api/nodes"
        invoke_url = "https://my-node.example.com"

        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"id": "123"}
        mock_response.raise_for_status = MagicMock()

        with patch("canvastekk_workflow_sdk.workflow_node_registry.httpx.post", return_value=mock_response) as mock_post:
            register_workflow_node(node, registry_url, invoke_url=invoke_url, service_token=CTK)

        mock_post.assert_called_once()
        call_kwargs = mock_post.call_args[1]
        assert "invoke_url" in call_kwargs["json"]
        assert call_kwargs["json"]["invoke_url"] == invoke_url

    def test_invoke_url_omitted_when_not_provided(self) -> None:
        """Test that invoke_url is omitted from manifest when not provided."""
        node = DummyNode()
        registry_url = "https://registry.example.com/api/nodes"

        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"id": "123"}
        mock_response.raise_for_status = MagicMock()

        with patch("canvastekk_workflow_sdk.workflow_node_registry.httpx.post", return_value=mock_response) as mock_post:
            register_workflow_node(node, registry_url, service_token=CTK)

        mock_post.assert_called_once()
        call_kwargs = mock_post.call_args[1]
        assert "invoke_url" not in call_kwargs["json"]

    def test_custom_invoke_type_in_manifest(self) -> None:
        """Test that custom invoke_type is included in manifest."""
        node = DummyNode()
        registry_url = "https://registry.example.com/api/nodes"
        invoke_type = "sagemaker"

        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"id": "123"}
        mock_response.raise_for_status = MagicMock()

        with patch("canvastekk_workflow_sdk.workflow_node_registry.httpx.post", return_value=mock_response) as mock_post:
            register_workflow_node(node, registry_url, invoke_type=invoke_type, service_token=CTK)

        mock_post.assert_called_once()
        call_kwargs = mock_post.call_args[1]
        assert call_kwargs["json"]["invoke_type"] == invoke_type

    def test_default_invoke_type_is_http(self) -> None:
        """Test that default invoke_type is 'http'."""
        node = DummyNode()
        registry_url = "https://registry.example.com/api/nodes"

        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"id": "123"}
        mock_response.raise_for_status = MagicMock()

        with patch("canvastekk_workflow_sdk.workflow_node_registry.httpx.post", return_value=mock_response) as mock_post:
            register_workflow_node(node, registry_url, service_token=CTK)

        mock_post.assert_called_once()
        call_kwargs = mock_post.call_args[1]
        assert call_kwargs["json"]["invoke_type"] == "http"

    def test_custom_timeout_passed_to_httpx(self) -> None:
        """Test that custom timeout is passed to httpx.post."""
        node = DummyNode()
        registry_url = "https://registry.example.com/api/nodes"
        timeout = 60

        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"id": "123"}
        mock_response.raise_for_status = MagicMock()

        with patch("canvastekk_workflow_sdk.workflow_node_registry.httpx.post", return_value=mock_response) as mock_post:
            register_workflow_node(node, registry_url, timeout=timeout, service_token=CTK)

        mock_post.assert_called_once()
        call_kwargs = mock_post.call_args[1]
        assert call_kwargs["timeout"] == timeout

    def test_network_error_with_service_token(self) -> None:
        """Test that WorkflowNodeRegistrationError is raised on network failure with service_token."""
        node = DummyNode()
        registry_url = "https://registry.example.com/api/nodes"

        with patch("canvastekk_workflow_sdk.workflow_node_registry.httpx.post", side_effect=httpx.ConnectError("Network error")):
            with pytest.raises(WorkflowNodeRegistrationError) as exc_info:
                register_workflow_node(node, registry_url, service_token=CTK)

        assert "Registration failed" in str(exc_info.value)

    def test_successful_registration_unwraps_register_node_response(self) -> None:
        """Test that RegisterNodeResponse wrapper is unwrapped via register_workflow_node."""
        node = DummyNode()
        registry_url = "https://registry.example.com/api/nodes"

        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"data": {"id": "node-123", "name": "test"}, "action": "created"}
        mock_response.raise_for_status = MagicMock()

        with patch("canvastekk_workflow_sdk.workflow_node_registry.httpx.post", return_value=mock_response) as mock_post:
            result = register_workflow_node(node, registry_url, service_token=CTK)

        mock_post.assert_called_once()
        assert isinstance(result, WorkflowNodeRegistrationResult)
        assert result.node == {"id": "node-123", "name": "test"}
        assert result.action == "created"
        assert "action" not in result.node

    def test_successful_registration_returns_old_format_directly(self) -> None:
        """Test that old response format (no data wrapper) is returned as-is."""
        node = DummyNode()
        registry_url = "https://registry.example.com/api/nodes"

        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"id": "node-123", "name": "test"}
        mock_response.raise_for_status = MagicMock()

        with patch("canvastekk_workflow_sdk.workflow_node_registry.httpx.post", return_value=mock_response) as mock_post:
            result = register_workflow_node(node, registry_url, service_token=CTK)

        mock_post.assert_called_once()
        assert isinstance(result, WorkflowNodeRegistrationResult)
        assert result.node == {"id": "node-123", "name": "test"}
        assert result["name"] == "test"


class TestExtractNodeData:
    """Tests for _extract_node_data helper."""

    def test_returns_data_field_from_wrapper_response(self) -> None:
        """Test that data dict is extracted from wrapper format."""
        payload = {"data": {"id": "node-123", "name": "test"}, "action": "created"}
        result = _extract_node_data(payload)
        assert result == {"id": "node-123", "name": "test"}

    def test_returns_payload_directly_when_no_data_key(self) -> None:
        """Test that payload is returned as-is when no data key."""
        payload = {"id": "node-123", "name": "test"}
        result = _extract_node_data(payload)
        assert result == {"id": "node-123", "name": "test"}

    def test_returns_payload_when_data_is_not_dict(self) -> None:
        """Test that payload is returned when data is not a dict."""
        payload = {"data": "not-a-dict", "id": "node-123"}
        result = _extract_node_data(payload)
        assert result == {"data": "not-a-dict", "id": "node-123"}

    def test_empty_data_dict(self) -> None:
        """Test that empty data dict is returned as-is."""
        payload = {"data": {}}
        result = _extract_node_data(payload)
        assert result == {}


class TestRegistrationError:
    """Tests for WorkflowNodeRegistrationError exception."""

    def test_error_message(self) -> None:
        """Test that error message is stored correctly."""
        error = WorkflowNodeRegistrationError("Failed to register")
        assert str(error) == "Failed to register"

    def test_status_code_attribute(self) -> None:
        """Test that status_code attribute is stored correctly."""
        error = WorkflowNodeRegistrationError("Failed", status_code=401)
        assert error.status_code == 401

    def test_body_attribute(self) -> None:
        """Test that body attribute is stored correctly."""
        error = WorkflowNodeRegistrationError("Failed", body='{"error": "details"}')
        assert error.body == '{"error": "details"}'

    def test_all_attributes(self) -> None:
        """Test that all attributes are stored correctly."""
        error = WorkflowNodeRegistrationError("Failed", status_code=500, body='{"error": "details"}')
        assert str(error) == "Failed"
        assert error.status_code == 500
        assert error.body == '{"error": "details"}'

    def test_chaining_from_exception(self) -> None:
        """Test that error can be chained from another exception."""
        original_error = httpx.ConnectError("Network error")
        try:
            raise WorkflowNodeRegistrationError("Registration failed", status_code=None, body=None) from original_error
        except WorkflowNodeRegistrationError as e:
            assert str(e) == "Registration failed"
            assert e.__cause__ is original_error


class TestBuildRegistryPayload:
    """Tests for build_workflow_node_registry_payload shared helper."""

    def _make_definition(self, **overrides) -> WorkflowNodeManifest:
        defaults = dict(
            name="test",
            version="1.0.0",
            title="Test Node",
            description="A test node",
            input_schema={"type": "object"},
            output_schema={"type": "object"},
        )
        defaults.update(overrides)
        return WorkflowNodeManifest(**defaults)

    def test_contract_rides_constraints_when_declared(self) -> None:
        """D8/#110: declared contract lands in constraints (engine extra=forbid wire-compat)."""
        manifest = self._make_definition(contract=WorkflowNodeManifestContract(routes=["/execute", "/health", "/manifest"]))
        payload = build_workflow_node_registry_payload(manifest)
        assert payload["constraints"]["contract"] == {
            "transport": "http",
            "routes": ["/execute", "/health", "/manifest"],
            "capabilities": {"dry_run": False},
            "openapi": "3.2",
        }
        assert "contract" not in payload

    def test_contract_absent_when_undeclared(self) -> None:
        manifest = self._make_definition()
        payload = build_workflow_node_registry_payload(manifest)
        assert "contract" not in payload.get("constraints", {})

    def test_caller_contract_wins(self) -> None:
        manifest = self._make_definition(contract=WorkflowNodeManifestContract(routes=["/execute", "/health", "/manifest"]))
        payload = build_workflow_node_registry_payload(manifest, constraints={"contract": {"caller": True}})
        assert payload["constraints"]["contract"] == {"caller": True}

    def test_maps_title_to_label(self) -> None:
        manifest = self._make_definition(title="My Node")
        payload = build_workflow_node_registry_payload(manifest)
        assert payload["label"] == "My Node"
        assert "title" not in payload

    def test_retry_not_in_request_payload(self) -> None:
        """DA-1955 B1: engine RegisterWorkflowNodeRequest is extra='forbid' with no retry key."""
        manifest = self._make_definition()
        payload = build_workflow_node_registry_payload(manifest)
        assert "retry" not in payload
        assert "default_retry" not in payload

    def test_omits_id_field(self) -> None:
        manifest = self._make_definition()
        payload = build_workflow_node_registry_payload(manifest)
        assert "id" not in payload

    def test_node_role_not_in_request_payload(self) -> None:
        """DA-1955 B1: node_role is not an engine request field."""
        from canvastekk_workflow_sdk.workflow_node_manifest import WorkflowNodeRole

        manifest = self._make_definition(role=WorkflowNodeRole.START)
        payload = build_workflow_node_registry_payload(manifest)
        assert "node_role" not in payload

    def test_hard_max_runtime_seconds_not_in_request_payload(self) -> None:
        """#3499: hard_max_runtime_seconds is a host-side contract — the
        engine's extra='forbid' register request would reject it."""
        manifest = self._make_definition(hard_max_runtime_seconds=14400)
        payload = build_workflow_node_registry_payload(manifest)
        assert "hard_max_runtime_seconds" not in payload
        assert manifest.hard_max_runtime_seconds == 14400

    def test_default_node_role_is_operation(self) -> None:
        manifest = self._make_definition()
        assert manifest.role.value == "operation"

    def test_styles_none_produces_null(self) -> None:
        manifest = self._make_definition()
        payload = build_workflow_node_registry_payload(manifest)
        assert payload["styles"] is None

    def test_styles_serialized_when_set(self) -> None:
        from canvastekk_workflow_sdk.workflow_node_manifest import WorkflowNodeStyles

        manifest = self._make_definition(styles=WorkflowNodeStyles(icon="Brain", color="emerald"))
        payload = build_workflow_node_registry_payload(manifest)
        assert payload["styles"] == {"icon": "Brain", "color": "emerald"}

    def test_default_tags_is_empty_list(self) -> None:
        manifest = self._make_definition()
        payload = build_workflow_node_registry_payload(manifest)
        assert payload["tags"] == []

    def test_custom_tags(self) -> None:
        manifest = self._make_definition()
        payload = build_workflow_node_registry_payload(manifest, tags=["ml", "segmentation"])
        assert payload["tags"] == ["ml", "segmentation"]

    def test_invoke_url_omitted_when_none(self) -> None:
        manifest = self._make_definition()
        payload = build_workflow_node_registry_payload(manifest)
        assert "invoke_url" not in payload

    def test_invoke_url_with_value(self) -> None:
        manifest = self._make_definition()
        payload = build_workflow_node_registry_payload(manifest, invoke_url="https://node.example.com")
        assert payload["invoke_url"] == "https://node.example.com"

    def test_invoke_config_included_when_provided(self) -> None:
        manifest = self._make_definition()
        payload = build_workflow_node_registry_payload(manifest, invoke_config={"region": "us-east-1"})
        assert payload["invoke_config"] == {"region": "us-east-1"}

    def test_invoke_config_not_included_by_default(self) -> None:
        manifest = self._make_definition()
        payload = build_workflow_node_registry_payload(manifest)
        assert "invoke_config" not in payload

    def test_constraints_included_when_provided(self) -> None:
        manifest = self._make_definition()
        payload = build_workflow_node_registry_payload(manifest, constraints={"gpu": True})
        assert payload["constraints"]["gpu"] is True
        assert payload["constraints"].get("sdk_version") == manifest.sdk_version

    def test_constraints_always_carry_stamp(self) -> None:
        """DA-3359/#123: provenance is always present — sdk_version is the sole version key."""
        manifest = self._make_definition()
        payload = build_workflow_node_registry_payload(manifest)
        constraints = payload.get("constraints", {})
        assert constraints.get("sdk_version") == manifest.sdk_version
        assert "minimum_sdk_version" not in constraints

    def test_constraints_merges_manifest_docs_fields(self) -> None:
        """DA-1955/#123: docs fields land in constraints; legacy version keys never do."""
        manifest = self._make_definition(
            minimum_sdk_version="0.22.0",
            docs_url="https://example.com/docs",
            changelog_url="https://example.com/changelog",
        )
        payload = build_workflow_node_registry_payload(manifest)
        assert payload["constraints"]["docs_url"] == "https://example.com/docs"
        assert payload["constraints"]["changelog_url"] == "https://example.com/changelog"
        assert "minimum_sdk_version" not in payload["constraints"]
        assert "maximum_sdk_version" not in payload["constraints"]

    def test_constraints_caller_wins_on_key_collision(self) -> None:
        """DA-1955: caller-supplied constraints override manifest compat fields."""
        manifest = self._make_definition(minimum_sdk_version="0.22.0")
        payload = build_workflow_node_registry_payload(
            manifest,
            constraints={"minimum_sdk_version": "0.21.0", "gpu_required": True},
        )
        assert payload["constraints"]["minimum_sdk_version"] == "0.21.0"
        assert payload["constraints"]["gpu_required"] is True

    def test_constraints_stamp_when_all_none(self) -> None:
        """DA-3359: no manifest fields + no caller constraints -> stamped
        provenance still lands (the old "omitted" contract is retired)."""
        manifest = self._make_definition()
        payload = build_workflow_node_registry_payload(manifest)
        constraints = payload.get("constraints", {})
        assert constraints.get("sdk_version") == manifest.sdk_version

    def test_node_status_not_in_request_payload(self) -> None:
        """DA-1955 B1: node_status is not an engine request field (param kept for compat)."""
        manifest = self._make_definition()
        payload = build_workflow_node_registry_payload(manifest, node_status="inactive")
        assert "node_status" not in payload

    def test_all_standard_fields_present(self) -> None:
        manifest = self._make_definition()
        payload = build_workflow_node_registry_payload(manifest)
        expected_keys = {
            "name",
            "label",
            "version",
            "description",
            "input_schema",
            "output_schema",
            "invoke_type",
            "category",
            "token_cost",
            "timeout_seconds",
            "tags",
            "styles",
        }
        assert expected_keys.issubset(payload.keys())

    def test_payload_keys_subset_of_engine_request_model(self) -> None:
        """DA-1955 B1 contract: every emitted key must exist on the engine request model.

        Mirrors fastapi_app/schemas/api/nodes.py RegisterWorkflowNodeRequest
        (extra='forbid') in canvastekk-workflow-engine. Update this list only
        after updating the engine schema.
        """
        engine_request_fields = {
            "name",
            "version",
            "label",
            "description",
            "input_schema",
            "output_schema",
            "invoke_type",
            "invoke_url",
            "invoke_config",
            "category",
            "tags",
            "styles",
            "constraints",
            "token_cost",
            "timeout_seconds",
            "deprecation",
        }
        manifest = self._make_definition(
            minimum_sdk_version="0.22.0",
            docs_url="https://example.com/docs",
            deprecation=WorkflowNodeDeprecationInfo(deprecated_at=None, notice="soon"),
        )
        payload = build_workflow_node_registry_payload(
            manifest,
            invoke_url="https://node.example.com",
            invoke_config={"region": "us-east-1"},
            constraints={"gpu": True},
        )
        assert set(payload.keys()) <= engine_request_fields

    def test_deprecation_omitted_when_none(self) -> None:
        """DA-1582: non-deprecated nodes never send the deprecation key."""
        manifest = self._make_definition()
        payload = build_workflow_node_registry_payload(manifest)
        assert "deprecation" not in payload

    def test_deprecation_in_request_payload_when_set(self) -> None:
        """DA-2305: deprecation IS emitted to the engine register endpoint."""
        from datetime import date

        manifest = self._make_definition(
            deprecation=WorkflowNodeDeprecationInfo(
                deprecated_at=date(2026, 8, 1),
                notice="use test-v2",
            )
        )
        payload = build_workflow_node_registry_payload(manifest)
        assert payload["deprecation"] == {
            "deprecated_at": "2026-08-01",
            "sunset_date": None,
            "replacement_slug": None,
            "migration_url": None,
            "notice": "use test-v2",
        }


class TestExtractNodeDataNewFormat:
    """Tests for _extract_node_data with new response format."""

    def test_extracts_node_key_from_new_format(self) -> None:
        payload = {
            "node": {"id": "uuid-123", "name": "test"},
            "action": "created",
            "revision_id": "rev-456",
        }
        result = _extract_node_data(payload)
        assert result == {"id": "uuid-123", "name": "test"}

    def test_prefers_node_over_data_when_both_present(self) -> None:
        payload = {
            "node": {"id": "new-format"},
            "data": {"id": "old-format"},
        }
        result = _extract_node_data(payload)
        assert result == {"id": "new-format"}


class TestRegisterNodeNewFeatures:
    """Tests for new register_workflow_node parameters and validation."""

    def test_rejects_invalid_invoke_type(self) -> None:
        node = DummyNode()
        with pytest.raises(ValueError, match="Invalid invoke_type"):
            register_workflow_node(
                node,
                "https://registry.example.com/api/nodes",
                invoke_type="invalid",
                service_token=CTK,
            )

    def test_registry_auth_header_shapes(self) -> None:
        """#239: ctk_-only wire form — the shared helper register_workflow_node, the
        registry-diff, and convergence all route through."""
        from canvastekk_workflow_sdk.workflow_node_registry import invalid_ctk_reason, registry_auth_header

        ctk = "ctk_" + "a" * 43
        assert registry_auth_header(ctk) == ("Authorization", f"Bearer {ctk}")
        with pytest.raises(ValueError, match="ask ops to rotate"):
            registry_auth_header("svs_legacy")
        # Shape validation mirrors CDS ApiKeyUtil (DA-1948): 47 chars, base62
        # minus lookalikes (0 O I l).
        assert invalid_ctk_reason(ctk) is None
        assert "truncated" in (invalid_ctk_reason("ctk_short") or "")
        assert "truncated" in (invalid_ctk_reason("ctk_" + "a" * 42) or "")
        assert "truncated" in (invalid_ctk_reason("ctk_" + "a" * 42 + "0") or "")  # alphabet: no 0/O/I/l
        assert "rotate" in (invalid_ctk_reason("") or "")

    def test_ctk_token_rides_authorization_bearer(self) -> None:
        """#133: ctk_ credentials authenticate as Authorization: Bearer (the
        engine's DA-1949 dispatch) — an X-Service-Token carrying a ctk_
        value never authenticates."""
        node = DummyNode()
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"id": "123"}
        mock_response.raise_for_status = MagicMock()
        ctk = "ctk_" + "b" * 43
        with patch("canvastekk_workflow_sdk.workflow_node_registry.httpx.post", return_value=mock_response) as mock_post:
            register_workflow_node(
                node,
                "https://registry.example.com/api/nodes",
                service_token=ctk,
            )
        headers = mock_post.call_args[1]["headers"]
        assert headers["Authorization"] == f"Bearer {ctk}"
        assert "X-Service-Token" not in headers

    def test_legacy_service_token_rejected_locally(self) -> None:
        """#239: no-regression inverse — legacy tokens now raise instead of
        riding a header the engine retired (#3760)."""
        node = DummyNode()
        with pytest.raises(ValueError, match="rotate"):
            register_workflow_node(
                node,
                "https://registry.example.com/api/nodes",
                service_token="svs_legacy",
            )

    def test_rejects_lambda_invoke_type_with_policy_error(self) -> None:
        """#131: direct AWS invoke is not a platform surface — every node is
        HTTP-contract. The rejection names the HTTP path, fires in
        build_workflow_node_registry_payload (the choke every entry point routes through),
        and happens BEFORE any HTTP call."""
        node = DummyNode()
        with patch("canvastekk_workflow_sdk.workflow_node_registry.httpx.post") as mock_post:
            with pytest.raises(ValueError, match="not a\\s+supported platform surface.*invoke_type='http'"):
                register_workflow_node(
                    node,
                    "https://registry.example.com/api/nodes",
                    invoke_type="lambda",
                    invoke_url="arn:aws:lambda:ap-southeast-1:123456789:function:x",
                    service_token=CTK,
                )
        mock_post.assert_not_called()

    def test_build_registry_payload_rejects_lambda(self) -> None:
        """The export_workflow_node_manifest path hits the same choke guard (no HTTP
        involved at all)."""
        from canvastekk_workflow_sdk.workflow_node_registry import build_workflow_node_registry_payload

        manifest = WorkflowNodeManifest(
            slug="lambda-node",
            version="1.0.0",
            name="Lambda Node",
            description="test",
            input_schema={"type": "object"},
            output_schema={"type": "object"},
        )
        with pytest.raises(ValueError, match="Function URL"):
            build_workflow_node_registry_payload(manifest, invoke_type="lambda")

    def test_http_payload_unchanged_by_lambda_rejection(self) -> None:
        """#131 AC: no behavior change for HTTP nodes — byte-level pin."""
        from canvastekk_workflow_sdk.workflow_node_registry import build_workflow_node_registry_payload

        manifest = WorkflowNodeManifest(
            slug="http-node",
            version="1.0.0",
            name="HTTP Node",
            description="test",
            input_schema={"type": "object"},
            output_schema={"type": "object"},
        )
        payload = build_workflow_node_registry_payload(
            manifest,
            invoke_type="http",
            invoke_url="https://my-node.example.com",
        )
        assert payload["invoke_type"] == "http"
        assert payload["invoke_url"] == "https://my-node.example.com"
        assert "node_status" not in payload

    def test_accepts_valid_invoke_types(self) -> None:
        for invoke_type in ("http", "sagemaker", "in-process"):
            node = DummyNode()
            mock_response = MagicMock()
            mock_response.status_code = 200
            mock_response.json.return_value = {"id": "123"}
            mock_response.raise_for_status = MagicMock()

            with patch("canvastekk_workflow_sdk.workflow_node_registry.httpx.post", return_value=mock_response) as mock_post:
                register_workflow_node(
                    node,
                    "https://registry.example.com/api/nodes",
                    invoke_type=invoke_type,
                    service_token=CTK,
                )

            call_kwargs = mock_post.call_args[1]
            assert call_kwargs["json"]["invoke_type"] == invoke_type

    def test_tags_included_in_manifest(self) -> None:
        node = DummyNode()
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"id": "123"}
        mock_response.raise_for_status = MagicMock()

        with patch("canvastekk_workflow_sdk.workflow_node_registry.httpx.post", return_value=mock_response) as mock_post:
            register_workflow_node(
                node,
                "https://registry.example.com/api/nodes",
                tags=["ml", "point-cloud"],
                service_token=CTK,
            )

        call_kwargs = mock_post.call_args[1]
        assert call_kwargs["json"]["tags"] == ["ml", "point-cloud"]

    def test_invoke_config_included_in_manifest(self) -> None:
        node = DummyNode()
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"id": "123"}
        mock_response.raise_for_status = MagicMock()

        with patch("canvastekk_workflow_sdk.workflow_node_registry.httpx.post", return_value=mock_response) as mock_post:
            register_workflow_node(
                node,
                "https://registry.example.com/api/nodes",
                invoke_config={"region": "ap-southeast-1"},
                service_token=CTK,
            )

        call_kwargs = mock_post.call_args[1]
        assert call_kwargs["json"]["invoke_config"] == {"region": "ap-southeast-1"}

    def test_id_not_in_manifest(self) -> None:
        node = DummyNode()
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"id": "123"}
        mock_response.raise_for_status = MagicMock()

        with patch("canvastekk_workflow_sdk.workflow_node_registry.httpx.post", return_value=mock_response) as mock_post:
            register_workflow_node(node, "https://registry.example.com/api/nodes", service_token=CTK)

        call_kwargs = mock_post.call_args[1]
        assert "id" not in call_kwargs["json"]

    def test_default_retry_not_in_manifest(self) -> None:
        node = DummyNode()
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"id": "123"}
        mock_response.raise_for_status = MagicMock()

        with patch("canvastekk_workflow_sdk.workflow_node_registry.httpx.post", return_value=mock_response) as mock_post:
            register_workflow_node(node, "https://registry.example.com/api/nodes", service_token=CTK)

        call_kwargs = mock_post.call_args[1]
        assert "default_retry" not in call_kwargs["json"]
        assert "retry" not in call_kwargs["json"]

    def test_unwraps_new_node_response_format(self) -> None:
        node = DummyNode()
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "node": {"id": "uuid-123", "name": "test"},
            "action": "created",
            "revision_id": "rev-456",
            "previous_version": None,
            "changes": None,
        }
        mock_response.raise_for_status = MagicMock()

        with patch("canvastekk_workflow_sdk.workflow_node_registry.httpx.post", return_value=mock_response):
            result = register_workflow_node(node, "https://registry.example.com/api/nodes", service_token=CTK)

        assert isinstance(result, WorkflowNodeRegistrationResult)
        assert result.node == {"id": "uuid-123", "name": "test"}
        assert result.action == "created"
        assert result.revision_id == "rev-456"
        assert result["id"] == "uuid-123"
        assert "action" not in result.node
        assert "revision_id" not in result.node

    def test_logs_response_metadata(self) -> None:
        node = DummyNode()
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "node": {"id": "uuid-123"},
            "action": "updated",
            "revision_id": "rev-789",
            "previous_version": "1.0.0",
            "changes": ["version", "input_schema"],
        }
        mock_response.raise_for_status = MagicMock()

        with patch("canvastekk_workflow_sdk.workflow_node_registry.httpx.post", return_value=mock_response):
            with patch("canvastekk_workflow_sdk.workflow_node_registry.logger") as mock_logger:
                register_workflow_node(node, "https://registry.example.com/api/nodes", service_token=CTK)

        mock_logger.info.assert_any_call("Node registration action: %s", "updated")
        mock_logger.info.assert_any_call("Revision ID: %s", "rev-789")
        mock_logger.info.assert_any_call("Previous version: %s", "1.0.0")
        mock_logger.info.assert_any_call("Changed fields: %s", ["version", "input_schema"])


class TestRegisterNodeResult:
    """Tests for WorkflowNodeRegistrationResult model."""

    def test_minimal_result(self) -> None:
        result = WorkflowNodeRegistrationResult(node={"id": "123"})
        assert result.node == {"id": "123"}
        assert result.action is None
        assert result.revision_id is None

    def test_full_result(self) -> None:
        result = WorkflowNodeRegistrationResult(
            node={"id": "123", "name": "test"},
            action="created",
            revision_id="rev-456",
            previous_version="0.9.0",
            changes=["version", "input_schema"],
        )
        assert result.action == "created"
        assert result.revision_id == "rev-456"
        assert result.previous_version == "0.9.0"
        assert result.changes == ["version", "input_schema"]


class TestRegistrationErrorEnrichment:
    """Tests for typed error_code/guidance from engine envelopes (DA-1955)."""

    def _raise_via_register(self, node: DummyNode, mock_response: MagicMock) -> None:
        """Run register_workflow_node against a mocked failing response."""
        mock_response.raise_for_status = MagicMock(
            side_effect=httpx.HTTPStatusError(
                str(mock_response.status_code), request=MagicMock(), response=mock_response
            )
        )
        with patch("canvastekk_workflow_sdk.workflow_node_registry.httpx.post", return_value=mock_response):
            register_workflow_node(node, "https://registry.example.com/api/nodes", service_token=CTK)

    def test_immutable_error_extracts_changed_fields(self) -> None:
        """node_version_immutable 409 yields guidance naming changed fields."""
        import json as _json

        node = DummyNode()
        detail = {
            "name": "test-node",
            "version": "1.0.0",
            "changed_fields": [
                {"field": "input_schema", "expected": {}, "actual": {"type": "object"}},
                {"field": "invoke_url", "expected": "http://old", "actual": "http://new"},
            ],
        }
        mock_response = MagicMock()
        mock_response.status_code = 409
        mock_response.json.return_value = {"error": "node_version_immutable", "detail": _json.dumps(detail)}
        mock_response.text = '{"error": "node_version_immutable"}'

        with pytest.raises(WorkflowNodeRegistrationError) as exc_info:
            self._raise_via_register(node, mock_response)

        assert exc_info.value.error_code == "node_version_immutable"
        assert exc_info.value.status_code == 409
        assert "input_schema" in (exc_info.value.guidance or "")
        assert "invoke_url" in (exc_info.value.guidance or "")
        assert "Bump" in (exc_info.value.guidance or "")

    def test_other_409_gets_publish_higher_guidance(self) -> None:
        """Older-semver 409 (resource conflict) yields publish-higher guidance."""
        node = DummyNode()
        mock_response = MagicMock()
        mock_response.status_code = 409
        mock_response.json.return_value = {"error": "resource_conflict", "detail": "1.2.0 is newer"}
        mock_response.text = "{}"

        with pytest.raises(WorkflowNodeRegistrationError) as exc_info:
            self._raise_via_register(node, mock_response)

        assert exc_info.value.error_code == "resource_conflict"
        assert "higher" in (exc_info.value.guidance or "")

    def test_422_fastapi_detail_list_surfaced(self) -> None:
        """FastAPI default 422 detail list is surfaced as guidance."""
        node = DummyNode()
        mock_response = MagicMock()
        mock_response.status_code = 422
        mock_response.json.return_value = {
            "detail": [{"loc": ["body", "name"], "msg": "Field required", "type": "missing"}]
        }
        mock_response.text = "{}"

        with pytest.raises(WorkflowNodeRegistrationError) as exc_info:
            self._raise_via_register(node, mock_response)

        assert exc_info.value.status_code == 422
        assert "name" in (exc_info.value.guidance or "")
        assert "Field required" in (exc_info.value.guidance or "")

    def test_400_canonical_errors_key_surfaced(self) -> None:
        """Engine canonical 400 errors[] messages surface as guidance."""
        node = DummyNode()
        mock_response = MagicMock()
        mock_response.status_code = 400
        mock_response.json.return_value = {
            "error": "bad_request",
            "errors": [{"field": "version", "message": "invalid semver"}],
        }
        mock_response.text = "{}"

        with pytest.raises(WorkflowNodeRegistrationError) as exc_info:
            self._raise_via_register(node, mock_response)

        assert exc_info.value.error_code == "bad_request"
        assert "invalid semver" in (exc_info.value.guidance or "")

    def test_unmapped_envelope_attrs_none(self) -> None:
        """Unmapped codes leave error_code/guidance as None-like (code set, guidance None)."""
        node = DummyNode()
        mock_response = MagicMock()
        mock_response.status_code = 418
        mock_response.json.return_value = {"error": "teapot", "detail": "short and stout"}
        mock_response.text = "{}"

        with pytest.raises(WorkflowNodeRegistrationError) as exc_info:
            self._raise_via_register(node, mock_response)

        assert exc_info.value.error_code == "teapot"
        assert exc_info.value.guidance is None

    def test_unparseable_body_attrs_none(self) -> None:
        """Non-JSON bodies leave error_code/guidance None."""
        node = DummyNode()
        mock_response = MagicMock()
        mock_response.status_code = 500
        mock_response.json.side_effect = ValueError("not json")
        mock_response.text = "Internal Server Error"

        with pytest.raises(WorkflowNodeRegistrationError) as exc_info:
            self._raise_via_register(node, mock_response)

        assert exc_info.value.error_code is None
        assert exc_info.value.guidance is None
        assert exc_info.value.status_code == 500


class TestStampedDualWrite:
    """DA-3359: the register payload dual-writes sdk_version + legacy minimum."""

    @staticmethod
    def _definition(**overrides):
        defaults = dict(
            name="test",
            version="1.0.0",
            title="Test Node",
            description="A test node",
            input_schema={"type": "object"},
            output_schema={"type": "object"},
        )
        defaults.update(overrides)
        return WorkflowNodeManifest(**defaults)

    def test_payload_carries_stamp_only(self) -> None:
        """#123: the dual-write is dead — sdk_version only."""
        manifest = self._definition()
        payload = build_workflow_node_registry_payload(manifest)
        constraints = payload.get("constraints", {})
        assert constraints.get("sdk_version") == manifest.sdk_version
        assert "minimum_sdk_version" not in constraints

    def test_explicit_caller_constraints_win(self) -> None:
        manifest = self._definition()
        payload = build_workflow_node_registry_payload(manifest, constraints={"minimum_sdk_version": "0.23.1"})
        constraints = payload.get("constraints", {})
        assert constraints.get("minimum_sdk_version") == "0.23.1"
        assert constraints.get("sdk_version") == manifest.sdk_version


class TestRedirectAnswerIsRefused:
    """#424: a registration call never follows a redirect. ``follow_redirects`` is stated
    False, and httpx's ``raise_for_status`` turns the 3xx into an error that names the
    Location instead of resending the credential to it."""

    def test_a_307_answer_raises_naming_the_location_and_forwards_no_credential(self, redirect_servers) -> None:
        redirect_servers.redirect(307)

        with pytest.raises(WorkflowNodeRegistrationError) as exc:
            register_workflow_node(
                DummyNode(),
                redirect_servers.origin_base + "/api/workflows/nodes/",
                service_token=CTK,
            )

        assert [r.authorization for r in redirect_servers.target_requests] == []
        assert len(redirect_servers.origin_requests) == 1
        assert exc.value.status_code == 307
        assert redirect_servers.target_url("/api/workflows/nodes/") in str(exc.value)
        assert CTK not in str(exc.value)

    def test_the_call_states_that_redirects_are_not_followed(self) -> None:
        mock_response = MagicMock()
        mock_response.status_code = 201
        mock_response.json.return_value = {"id": "node-123", "status": "registered"}

        with patch("canvastekk_workflow_sdk.workflow_node_registry.httpx.post", return_value=mock_response) as mock_post:
            register_workflow_node(DummyNode(), "https://registry.example.com/api/nodes", service_token=CTK)

        assert mock_post.call_args.kwargs["follow_redirects"] is False
