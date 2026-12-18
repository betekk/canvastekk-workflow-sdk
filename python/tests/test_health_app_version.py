"""#380: the deployed application's version in the node health response.

``GET /health`` carries ``app_version`` only when the deployer supplied
``CANVASTEKK_APP_VERSION``. Without it the body is byte-identical to the
response that predates the field, and nothing else about health changes.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from canvastekk_workflow_sdk import (
    NodeExecutionContext,
    WorkflowNodeBase,
    WorkflowNodeManifest,
    create_authed_workflow_node_app,
    create_workflow_node_app,
    mount_workflow_node,
)
from canvastekk_workflow_sdk.auth.core import TekkCentralAuth
from canvastekk_workflow_sdk.multi_node_router import create_multi_workflow_node_app

ENV_VAR = "CANVASTEKK_APP_VERSION"
TYPESCRIPT_SRC = Path(__file__).resolve().parents[2] / "typescript" / "src"
UNCONFIGURED_KEYS = ["status", "node_id", "version", "checks"]
UNCONFIGURED_BODY = b'{"status":"healthy","node_id":"app-version-v1.0.0","version":"1.0.0","checks":{}}'
CONFIGURED_BODY = b'{"status":"healthy","node_id":"app-version-v1.0.0","version":"1.0.0","app_version":"1.19.0","checks":{}}'



class AppVersionNode(WorkflowNodeBase):
    """Plain node with no health checks."""

    manifest = WorkflowNodeManifest(
        slug="app-version",
        version="1.0.0",
        name="App version",
        description="Health response probe",
        input_schema={"type": "object"},
        output_schema={"type": "object"},
    )

    health_results: dict[str, bool] = {}

    def execute(self, inputs: dict[str, Any], context: NodeExecutionContext) -> dict[str, Any]:
        return {}

    def health_check(self) -> dict[str, Any]:
        return dict(self.health_results)


@pytest.fixture
def unsupplied(monkeypatch: pytest.MonkeyPatch) -> pytest.MonkeyPatch:
    """A process where no app version was supplied, whatever the developer's shell holds."""
    monkeypatch.delenv(ENV_VAR, raising=False)
    return monkeypatch


def _client() -> TestClient:
    return TestClient(create_workflow_node_app(AppVersionNode()))


def test_health_without_a_supplied_app_version_keeps_the_unconfigured_shape(unsupplied: pytest.MonkeyPatch) -> None:
    """No variable: the four keys in today's order and today's bytes, with no ``app_version``."""
    response = _client().get("/health")

    assert response.status_code == 200
    assert list(response.json()) == UNCONFIGURED_KEYS
    assert response.content == UNCONFIGURED_BODY


def test_health_reports_the_supplied_app_version_after_the_node_version(monkeypatch: pytest.MonkeyPatch) -> None:
    """A supplied version is served as ``app_version``, between ``version`` and ``checks``."""
    monkeypatch.setenv(ENV_VAR, "1.19.0")

    response = _client().get("/health")

    assert list(response.json()) == ["status", "node_id", "version", "app_version", "checks"]
    assert response.content == CONFIGURED_BODY


@pytest.mark.parametrize("value", ["", "   ", "\t\n"], ids=["empty", "spaces", "tab-newline"])
def test_a_blank_app_version_is_not_a_supplied_one(unsupplied: pytest.MonkeyPatch, value: str) -> None:
    """Deploy tooling often injects an empty string; that must not surface as a key."""
    unsupplied.setenv(ENV_VAR, value)

    response = _client().get("/health")

    assert response.content == UNCONFIGURED_BODY


def test_the_supplied_app_version_is_trimmed(monkeypatch: pytest.MonkeyPatch) -> None:
    """Surrounding whitespace is not part of the version."""
    monkeypatch.setenv(ENV_VAR, "  1.19.0 \n")

    response = _client().get("/health")

    assert response.json()["app_version"] == "1.19.0"


def test_the_app_version_is_read_on_each_request(unsupplied: pytest.MonkeyPatch) -> None:
    """One app answers with and without the key as the process environment changes."""
    client = _client()
    before = client.get("/health").content
    unsupplied.setenv(ENV_VAR, "1.19.0")
    supplied = client.get("/health").content
    unsupplied.delenv(ENV_VAR)
    after = client.get("/health").content

    assert before == after == UNCONFIGURED_BODY
    assert supplied == CONFIGURED_BODY


@pytest.mark.parametrize(
    ("checks", "expected"),
    [
        ({"primary": True, "secondary": False}, "degraded"),
        ({"primary": False}, "unhealthy"),
        ({"primary": True}, "healthy"),
    ],
)
def test_a_supplied_app_version_does_not_change_the_health_status(
    unsupplied: pytest.MonkeyPatch, checks: dict[str, bool], expected: str
) -> None:
    """The status rule over ``health_check()`` reads the same with and without the version."""
    AppVersionNode.health_results = checks
    try:
        client = _client()
        without = client.get("/health").json()
        unsupplied.setenv(ENV_VAR, "1.19.0")
        with_version = client.get("/health").json()
    finally:
        AppVersionNode.health_results = {}  # class-level state: leave nothing for the next case

    assert without["status"] == with_version["status"] == expected
    assert with_version["checks"] == without["checks"] == checks
    assert {key: value for key, value in with_version.items() if key != "app_version"} == without


def test_live_ready_and_manifest_are_unchanged_by_a_supplied_app_version(unsupplied: pytest.MonkeyPatch) -> None:
    """Only ``/health`` carries the field; the other GET routes answer the same bytes."""
    client = _client()
    routes = ["/live", "/ready", "/manifest"]
    before = {route: client.get(route).content for route in routes}
    unsupplied.setenv(ENV_VAR, "1.19.0")

    for route, content in before.items():
        assert client.get(route).content == content, route


def test_the_served_openapi_keeps_every_property_and_gains_an_optional_app_version() -> None:
    """The response schema documents the field as optional and keeps the properties it had.

    A wrap model serializer on the response model made FastAPI serve a free-form
    object here, with no properties at all; this pins the schema back.
    """
    document = create_workflow_node_app(AppVersionNode()).openapi()
    schema = document["components"]["schemas"]["WorkflowNodeHealthResponse"]

    assert list(schema["properties"]) == ["status", "node_id", "version", "app_version", "checks"]
    assert schema["required"] == ["status", "node_id", "version"]
    assert schema["properties"]["app_version"]["anyOf"] == [{"type": "string"}, {"type": "null"}]
    assert [sorted(example) for example in schema["examples"]] == [
        sorted(UNCONFIGURED_KEYS),
        sorted(UNCONFIGURED_KEYS[:3] + ["app_version", "checks"]),
    ], "one example per shape: unconfigured, then with the supplied version"


def test_a_mounted_node_reports_it_while_the_multi_node_root_health_does_not(
    unsupplied: pytest.MonkeyPatch,
) -> None:
    """Each mounted node's ``/health`` carries the field; the root aggregate keeps its two keys."""
    client = TestClient(create_multi_workflow_node_app({"echo": AppVersionNode()}))
    unsupplied.setenv(ENV_VAR, "1.19.0")

    assert client.get("/echo/health").json()["app_version"] == "1.19.0"
    assert client.get("/health").content == b'{"status":"healthy","nodes":["echo"]}'


def test_the_bootstrap_factories_serve_the_supplied_app_version(unsupplied: pytest.MonkeyPatch) -> None:
    """Apps built through the canonical bootstrap compose the same ``/health`` route."""
    unsupplied.setenv("CWE_API_BASE_URL", "http://engine.example")
    unsupplied.setattr(
        TekkCentralAuth,
        "_remote_verify",
        lambda _auth, _token, _url: (True, {"run_id": "r1", "node_id": "n1", "exp": 9_999_999_999}),
    )
    unsupplied.setenv(ENV_VAR, "1.19.0")
    headers = {"X-API-Key": "cwnt_v1.test.signature"}

    authed = TestClient(create_authed_workflow_node_app(AppVersionNode()))
    root = mount_workflow_node(FastAPI(), AppVersionNode(), prefix="/node")

    assert authed.get("/health", headers=headers).json()["app_version"] == "1.19.0"
    assert TestClient(root).get("/node/health", headers=headers).json()["app_version"] == "1.19.0"


@pytest.mark.skipif(not TYPESCRIPT_SRC.is_dir(), reason="typescript/src absent (e.g. wheel-only checkout)")
def test_the_typescript_sdk_declares_the_same_optional_key_and_variable() -> None:
    """One contract in two languages: the key is optional there and reads the same variable name."""
    schema = (TYPESCRIPT_SRC / "node-execution-response.ts").read_text(encoding="utf-8")
    app = (TYPESCRIPT_SRC / "workflow-node-app.ts").read_text(encoding="utf-8")

    assert re.search(r"^\s*app_version: z\.string\(\)\.optional\(\),$", schema, re.MULTILINE)
    assert f'"{ENV_VAR}"' in app
