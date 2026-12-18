"""Node conformance verification — probes a deployed node's HTTP contract.

Framework-free (httpx + pydantic only): the verifier must be able to check
nodes that do NOT use the SDK's server, which is its whole purpose (#104).

The probe set is DERIVED from the node's own served manifest (#113): the
verifier fetches GET /manifest, validates the body, and probes every route
the manifest's effective contract declares (author-declared routes, or the
SDK-served default — D8/#110). No route list is hardcoded here; a broken or
missing manifest fails the verification under its own route name.

Probe expectations by family (the contract route vocabulary is closed, D8):
  GET  /health, /live, /ready, /metrics → must answer: 404 or 5xx FAIL
  GET  /manifest                        → 200 + body validates as WorkflowNodeManifest
  POST /execute                         → malformed payload must be rejected (4xx)
  POST other (e.g. /hook)               → must answer: 404 or 5xx FAIL

An auth-guarded route (401/403) counts as present: mounted and routing, just
protected. The X-API-Key header is sent on every probe when provided.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from uuid import uuid4

import httpx
from pydantic import ValidationError

from canvastekk_workflow_sdk.node_call_protocol import NODE_CALL_PROTOCOL_HEADER, node_call_outcome_for_protocol
from canvastekk_workflow_sdk.node_execution_response import NodeExecutionResponse
from canvastekk_workflow_sdk.workflow_node_manifest import WorkflowNodeManifest

__all__ = ["RouteCheck", "VerifyReport", "verify_node"]

_POST_ROUTES = frozenset({"/execute", "/hook"})
_DRY_RUN_ROUTE = "POST /execute (dry-run)"


def _presence_ok(status: int) -> bool:
    """Mounted-and-routing: not 404 (absent) and not 5xx (broken)."""
    return status < 500 and status != 404


@dataclass(frozen=True)
class RouteCheck:
    """Outcome of one probed route."""

    route: str
    ok: bool
    detail: str


@dataclass(frozen=True)
class VerifyReport:
    """Aggregated conformance results for one node deployment."""

    base_url: str
    checks: list[RouteCheck] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        """True when every probed route conformed."""
        return all(c.ok for c in self.checks)

    def summary(self) -> str:
        """One line per check, PASS/FAIL prefixed."""
        lines = [f"{'PASS' if c.ok else 'FAIL'}  {c.route}  — {c.detail}" for c in self.checks]
        verdict = "CONFORMING" if self.ok else "NON-CONFORMING"
        return "\n".join([f"{self.base_url}: {verdict}"] + lines)


def verify_node(
    base_url: str,
    *,
    timeout: float = 10.0,
    api_key: str | None = None,
    dry_run: bool = False,
    node_protocol: int = 1,
) -> VerifyReport:
    """Probe a deployed node's HTTP contract and report conformance.

    Args:
        base_url: Node base URL (e.g. ``http://localhost:8001``). Trailing
            slashes are stripped.
        timeout: Per-request timeout in seconds.
        api_key: Optional credential sent as ``X-API-Key`` on every probe.
        dry_run: Opt in to the positive ``POST /execute`` probe. It fires
            only when the manifest ALSO declares
            ``contract.capabilities.dry_run``; otherwise it is recorded as
            skipped (never a failure). Registration-time verification keeps
            the default (``False``) so unattended verifies stay passive
            against production nodes.
        node_protocol: Node call protocol to request for the dry-run probe.
            Defaults to protocol 1 (no protocol header).

    Returns:
        A :class:`VerifyReport` with one :class:`RouteCheck` per probed
        route; ``report.ok`` is True only when all routes conformed.
    """
    base = base_url.rstrip("/")
    headers = {"X-API-Key": api_key} if api_key else {}
    checks: list[RouteCheck] = []

    with httpx.Client(base_url=base, timeout=timeout, headers=headers) as client:
        manifest: WorkflowNodeManifest | None = None
        try:
            r = client.get("/manifest")
            if r.status_code != 200:
                checks.append(RouteCheck("GET /manifest", False, f"status {r.status_code}"))
            else:
                try:
                    manifest = WorkflowNodeManifest.model_validate(r.json())
                    checks.append(RouteCheck("GET /manifest", True, "valid WorkflowNodeManifest"))
                except Exception as e:
                    checks.append(RouteCheck("GET /manifest", False, f"invalid manifest: {e}"))
        except httpx.HTTPError as e:
            checks.append(RouteCheck("GET /manifest", False, f"unreachable: {e}"))

        if manifest is None:
            return VerifyReport(base_url=base, checks=checks)

        for route in manifest.effective_contract.routes:
            if route == "/manifest":
                continue

            if route == "/execute":
                try:
                    r = client.post("/execute", json={"unexpected": "probe"})
                    ok = 400 <= r.status_code < 500
                    detail = f"status {r.status_code} for malformed payload"
                    checks.append(RouteCheck("POST /execute", ok, detail))
                except httpx.HTTPError as e:
                    checks.append(RouteCheck("POST /execute", False, f"unreachable: {e}"))

                capability = manifest.effective_contract.capabilities.dry_run
                if not dry_run or not capability:
                    why = "capability not declared" if not capability else "--dry-run not passed"
                    checks.append(RouteCheck(_DRY_RUN_ROUTE, True, f"skipped: {why}"))
                else:
                    checks.append(_verify_dry_run(client, manifest, node_protocol))
                continue

            method = "POST" if route in _POST_ROUTES else "GET"
            try:
                if method == "POST":
                    r = client.post(route, json={})
                else:
                    r = client.get(route)
                ok = _presence_ok(r.status_code)
                checks.append(RouteCheck(f"{method} {route}", ok, f"status {r.status_code}"))
            except httpx.HTTPError as e:
                checks.append(RouteCheck(f"{method} {route}", False, f"unreachable: {e}"))

    return VerifyReport(base_url=base, checks=checks)


def _verify_dry_run(
    client: httpx.Client, manifest: WorkflowNodeManifest, protocol: int
) -> RouteCheck:
    payload = {
        "run_id": f"verify-{uuid4().hex}",
        "node_id": "verify",
        "dry_run": True,
        "inputs": _seed_inputs(manifest),
    }
    headers = {NODE_CALL_PROTOCOL_HEADER: str(protocol)} if protocol != 1 else None
    try:
        reply = client.post("/execute", json=payload, headers=headers)
    except httpx.HTTPError as e:
        return RouteCheck(_DRY_RUN_ROUTE, False, f"unreachable: {e}")

    if not reply.is_success:
        return RouteCheck(_DRY_RUN_ROUTE, False, f"status {reply.status_code} for dry-run payload")
    try:
        result = NodeExecutionResponse.model_validate_json(reply.content, strict=True)
    except ValidationError:
        return RouteCheck(_DRY_RUN_ROUTE, False, "invalid execution response")

    expected = node_call_outcome_for_protocol("pass", protocol)
    if result.status != expected:
        return RouteCheck(_DRY_RUN_ROUTE, False, f"execution status {result.status}; expected {expected}")
    if not result.dry_run or not result.execution_id.startswith("dryrun-") or result.execution_id == "dryrun-":
        return RouteCheck(_DRY_RUN_ROUTE, False, "missing dry-run marker or execution ID")
    if "token_usage" not in result.model_fields_set or result.token_usage != 0:
        return RouteCheck(_DRY_RUN_ROUTE, False, "dry-run must report zero token usage")
    if any(error is not None for error in (result.error, result.error_type, result.error_code)):
        return RouteCheck(_DRY_RUN_ROUTE, False, "dry-run success contains error fields")
    return RouteCheck(_DRY_RUN_ROUTE, True, f"{result.status}; dry-run confirmed with zero token usage")


def _seed_inputs(manifest: WorkflowNodeManifest) -> dict:
    """Type-seeded dummy values for the manifest's required input fields.

    The positive dry-run probe needs a payload that passes input validation;
    cross-field or semantic validation that rejects dummies surfaces as a
    documented FAIL with the node's own 4xx detail.
    """
    schema = manifest.input_schema if isinstance(manifest.input_schema, dict) else {}
    properties = schema.get("properties", {})
    required = schema.get("required", properties.keys())
    seeds: dict = {"string": "", "number": 0, "integer": 0, "boolean": False, "array": [], "object": {}}
    return {name: seeds.get((properties.get(name) or {}).get("type", "object"), "") for name in required}
