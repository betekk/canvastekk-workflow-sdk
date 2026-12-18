"""Tests for the canonical node-service bootstrap (sdk#220).

create_authed_workflow_node_app / mount_workflow_node / create_workflow_node_lambda_handler — see
docs/NODE-SERVICE-LAYOUT.md for the standard these pin.
"""

from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from canvastekk_workflow_sdk import (
    NodeExecutionContext,
    WorkflowNodeBase,
    WorkflowNodeManifest,
    create_authed_workflow_node_app,
    create_workflow_node_lambda_handler,
    mount_workflow_node,
)
from canvastekk_workflow_sdk.auth.core import TekkCentralAuth

NODE_TOKEN = "cwnt_v1.test.signature"


@pytest.fixture
def central_verifier(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CWE_API_BASE_URL", "http://engine.example")
    monkeypatch.setenv("CANVASTEKK_DEV_MODE", "false")

    def verify(_auth: TekkCentralAuth, token: str, _url: str) -> tuple[bool, dict[str, Any] | None]:
        if token == NODE_TOKEN:
            return True, {"run_id": "r1", "node_id": "n1", "exp": 9_999_999_999}
        return False, None

    monkeypatch.setattr(TekkCentralAuth, "_remote_verify", verify)


class EchoNode(WorkflowNodeBase):
    """Simple echo node for testing."""

    manifest = WorkflowNodeManifest(
        slug="echo",
        version="1.0.0",
        name="Echo",
        description="Returns input unchanged",
        input_schema={"type": "object", "properties": {"message": {"type": "string"}}},
        output_schema={"type": "object", "properties": {"message": {"type": "string"}}},
        token_cost=0.0,
    )

    def execute(self, inputs: dict[str, Any], context: NodeExecutionContext) -> dict[str, Any]:
        return {"message": inputs.get("message", "")}


class StartupFlagNode(EchoNode):
    """Node whose on_startup hook records it ran (lifespan-chaining proof)."""

    manifest = WorkflowNodeManifest(
        slug="startup-flag",
        version="1.0.0",
        name="StartupFlag",
        description="Echo that records on_startup invocation",
        input_schema={"type": "object"},
        output_schema={"type": "object"},
        token_cost=0.0,
    )

    startup_ran: bool = False

    async def on_startup(self) -> None:
        type(self).startup_ran = True


def _execute_body() -> dict[str, Any]:
    return {"run_id": "r1", "node_id": "n1", "inputs": {"message": "hi"}}


class TestCreateAuthedApp:
    def test_central_only_default_fail_closed(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """With no verify base URL, a static key cannot authenticate."""
        monkeypatch.delenv("CWE_API_BASE_URL", raising=False)
        monkeypatch.setenv("CANVASTEKK_API_KEY", "legacy-value")
        app = create_authed_workflow_node_app(EchoNode())
        client = TestClient(app)
        resp = client.post("/execute", json=_execute_body(), headers={"X-API-Key": "legacy-value"})
        assert resp.status_code == 401

    def test_explicit_legacy_env_var_does_not_reenable_static_key(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.delenv("CWE_API_BASE_URL", raising=False)
        monkeypatch.setenv("CANVASTEKK_DEV_MODE", "false")
        monkeypatch.setenv("BOOTSTRAP_TEST_KEY", "static-key-1")
        with pytest.warns(DeprecationWarning, match="legacy_key_env_var is deprecated and ignored"):
            app = create_authed_workflow_node_app(EchoNode(), legacy_key_env_var="BOOTSTRAP_TEST_KEY")
        client = TestClient(app)
        denied = client.post("/execute", json=_execute_body(), headers={"X-API-Key": "static-key-1"})
        assert denied.status_code == 401

    def test_extra_routes_rejected(self) -> None:
        """extra_routes bypass the auth dependency in create_workflow_node_app — refused."""
        from fastapi import APIRouter

        with pytest.raises(ValueError, match="extra_routes"):
            create_authed_workflow_node_app(EchoNode(), extra_routes=[APIRouter()])


class TestMountNode:
    @pytest.mark.usefixtures("central_verifier")
    def test_dual_purpose_auth_boundary(self) -> None:
        """Root routes stay open; node sub-app routes carry central auth."""
        root = FastAPI()

        @root.get("/ping")
        async def ping() -> dict[str, str]:
            return {"ping": "pong"}

        mount_workflow_node(root, EchoNode())
        client = TestClient(root)

        assert client.get("/ping").status_code == 200  # root face: no node auth
        assert client.get("/node/manifest").status_code == 401  # node face: auth required
        ok = client.post("/node/execute", json=_execute_body(), headers={"X-API-Key": NODE_TOKEN})
        assert ok.status_code == 200  # node face: authed succeeds
        denied = client.post("/node/execute", json=_execute_body())
        assert denied.status_code == 401  # node face: anonymous denied

    def test_node_routes_fail_closed_without_token(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.delenv("CWE_API_BASE_URL", raising=False)
        monkeypatch.setenv("CANVASTEKK_API_KEY", "legacy-inert-by-default")
        root = FastAPI()
        mount_workflow_node(root, EchoNode())
        client = TestClient(root)

        denied = client.post("/node/execute", json=_execute_body(), headers={"X-API-Key": "legacy-inert-by-default"})
        assert denied.status_code == 401

    def test_mounted_node_lifespan_runs(self) -> None:
        """Starlette skips mounted sub-app lifespans — mount_workflow_node chains them."""
        StartupFlagNode.startup_ran = False
        root = FastAPI()
        mount_workflow_node(root, StartupFlagNode())
        with TestClient(root):
            pass  # entering the client runs the root lifespan
        assert StartupFlagNode.startup_ran is True

    @pytest.mark.usefixtures("central_verifier")
    def test_custom_prefix(self) -> None:
        root = FastAPI()
        mount_workflow_node(root, EchoNode(), prefix="/cw")
        client = TestClient(root)
        ok = client.post("/cw/execute", json=_execute_body(), headers={"X-API-Key": NODE_TOKEN})
        assert ok.status_code == 200
        missing = client.post("/node/execute", json=_execute_body())
        assert missing.status_code == 404


class TestCreateLambdaHandler:
    def test_plain_event_dispatch(self) -> None:
        """Non-HTTP events route to the caller's dispatcher."""

        def plain(event: dict[str, Any], context: Any) -> dict[str, Any]:
            return {"ok": True, "echo": event["prompt"]}

        handler = create_workflow_node_lambda_handler(FastAPI(), plain_event=plain)
        assert handler({"prompt": "run-it"}, None) == {"ok": True, "echo": "run-it"}

    def test_http_event_dispatch(self) -> None:
        """API-Gateway-v2-shaped events dispatch through Mangum onto the app."""
        mangum = pytest.importorskip("mangum")  # [lambda] extra
        root = FastAPI()

        @root.get("/ping")
        async def ping() -> dict[str, str]:
            return {"ping": "pong"}

        handler = create_workflow_node_lambda_handler(root, plain_event=lambda e, c: {"ok": False})
        event = {
            "version": "2.0",
            "routeKey": "$default",
            "rawPath": "/ping",
            "rawQueryString": "",
            "headers": {"host": "lambda.amazonaws.com"},
            "requestContext": {
                "http": {"method": "GET", "path": "/ping", "protocol": "HTTP/1.1", "sourceIp": "127.0.0.1", "userAgent": "pytest"},
                "routeKey": "$default",
                "requestId": "test",
                "stage": "$default",
            },
            "isBase64Encoded": False,
        }
        result = handler(event, None)
        assert result["statusCode"] == 200
        assert mangum is not None  # silence linters on the importerskip alias
