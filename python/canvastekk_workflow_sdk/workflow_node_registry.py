"""
Registry Helper

Convenience function for registering nodes with the workflow engine
registry via its REST API. Intended for use in CI/CD pipelines.
"""

from __future__ import annotations

import json
import logging
from typing import TYPE_CHECKING, Any, Literal, get_args

import httpx
from pydantic import BaseModel

if TYPE_CHECKING:
    from canvastekk_workflow_sdk.workflow_node_base import WorkflowNodeBase
    from canvastekk_workflow_sdk.workflow_node_manifest import WorkflowNodeManifest

logger = logging.getLogger(__name__)

InvokeType = Literal["http", "lambda", "sagemaker", "in-process"]
VALID_INVOKE_TYPES: set[str] = set(get_args(InvokeType))
UNSUPPORTED_INVOKE_TYPES: dict[str, str] = {
    "lambda": (
        "invoke_type='lambda' (direct AWS Lambda API invoke) is not a "
        "supported platform surface — every node is HTTP-contract. For "
        "Lambda-hosted nodes, expose the function via Function URL / the "
        "gateway and register with invoke_type='http'."
    ),
}


class WorkflowNodeRegistrationError(Exception):
    """Raised when node registration fails.

    Attributes:
        status_code: HTTP status code from registry.
        body: Response body from registry.
        error_code: Engine error code from the response envelope
            (e.g. ``"node_version_immutable"``), or ``None`` when unmapped.
        guidance: Actionable fix suggestion derived from the engine
            envelope, or ``None`` when unmapped.
    """

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        body: str | None = None,
        error_code: str | None = None,
        guidance: str | None = None,
    ) -> None:
        """Initialize the registration exception.

        Args:
            message: Human-readable error message.
            status_code: HTTP status code from registry.
            body: Response body from registry.
            error_code: Engine error code from the response envelope.
            guidance: Actionable fix suggestion.
        """
        super().__init__(message)
        self.status_code = status_code
        self.body = body
        self.error_code = error_code
        self.guidance = guidance


def _parse_error_envelope(payload: object) -> dict[str, Any] | None:
    """Return the envelope dict when the payload looks like the engine error shape.

    Args:
        payload: Parsed JSON value from the error response.

    Returns:
        The envelope dict, or ``None`` when the payload is not a mapping.
    """
    return payload if isinstance(payload, dict) else None


def _parse_detail(detail: object) -> object:
    """Unwrap a JSON-encoded detail string (engine canonical errors).

    The engine serializes structured detail via ``json.dumps``; parsing it
    again recovers the structured dict. Non-string or unparsable values
    pass through unchanged.

    Args:
        detail: Raw ``detail`` value from the envelope.

    Returns:
        The parsed detail, or the original value.
    """
    if isinstance(detail, str):
        try:
            return json.loads(detail)
        except ValueError:
            return detail
    return detail


def _collect_field_messages(envelope: dict[str, Any], status_code: int) -> list[str]:
    """Collect human-readable validation messages across envelope shapes.

    Handles the engine canonical ``errors[]`` key (HTTP 400) and FastAPI's
    default ``detail`` list (HTTP 422).

    Args:
        envelope: Parsed response envelope.
        status_code: HTTP status code of the response.

    Returns:
        List of short validation messages.
    """
    messages: list[str] = []
    errors = envelope.get("errors")
    if isinstance(errors, list):
        for item in errors:
            if isinstance(item, dict) and item.get("message"):
                messages.append(str(item["message"]))
            elif isinstance(item, str):
                messages.append(item)
    if not messages and status_code == 422:
        detail = _parse_detail(envelope.get("detail"))
        if isinstance(detail, list):
            for item in detail:
                if isinstance(item, dict):
                    loc = ".".join(str(p) for p in item.get("loc", []) if p != "body")
                    msg = item.get("msg", "invalid value")
                    messages.append(f"{loc}: {msg}" if loc else str(msg))
                elif isinstance(item, str):
                    messages.append(item)
    return messages


def _enrich_registration_error(e: httpx.HTTPStatusError) -> WorkflowNodeRegistrationError:
    """Build a WorkflowNodeRegistrationError with error_code and guidance from the envelope.

    Mappings (codes reachable from the register endpoint):

    - ``node_version_immutable`` (409): same version re-registered with
      changed data. Guidance lists the changed fields and the bump rule.
    - other 409 (e.g. older-semver resource conflict): publish a higher
      version than the current latest.
    - 400/422: validation failures; guidance lists field messages.

    Unparseable or unmapped bodies fall back to attrs ``None``.

    Args:
        e: The httpx status error raised by ``raise_for_status``.

    Returns:
        The enriched :class:`WorkflowNodeRegistrationError`.
    """
    status_code = e.response.status_code
    try:
        envelope = _parse_error_envelope(e.response.json())
    except ValueError:
        envelope = None

    error_code: str | None = None
    guidance: str | None = None

    if envelope is not None:
        raw_code = envelope.get("error")
        if isinstance(raw_code, str) and raw_code:
            error_code = raw_code

        if error_code == "node_version_immutable":
            detail = _parse_detail(envelope.get("detail"))
            changed: list[str] = []
            if isinstance(detail, dict) and isinstance(detail.get("changed_fields"), list):
                for item in detail["changed_fields"]:
                    if isinstance(item, dict) and item.get("field"):
                        changed.append(str(item["field"]))
            fields = ", ".join(changed) if changed else "unknown fields"
            guidance = (
                "This version is already published and immutable "
                f"(changed: {fields}). Bump 'version' to a higher semver and re-register."
            )
        elif status_code == 409:
            guidance = "The registry rejected this version conflict. Publish a version higher than the current latest."
        elif status_code in (400, 422):
            messages = _collect_field_messages(envelope, status_code)
            if messages:
                guidance = "Fix the validation errors and retry: " + "; ".join(messages)

    return WorkflowNodeRegistrationError(
        f"Registration failed: {e}",
        status_code=status_code,
        body=e.response.text,
        error_code=error_code,
        guidance=guidance,
    )


class WorkflowNodeRegistrationResult(BaseModel):
    """Structured result from node registration.

    Supports dict-like access (``result["name"]``) for backward compatibility
    by delegating to the ``node`` field.

    Attributes:
        node: Registered node definition dict from the engine.
        action: Registration outcome — ``"created"`` (new node),
            ``"updated"`` (new version of existing node), or ``"unchanged"``
            (same version, same data, idempotent no-op).
        revision_id: Engine revision identifier for this registration.
        previous_version: Previous version string if this was an update.
        changes: List of changed field names if this was an update.
    """

    node: dict[str, Any]
    action: str | None = None
    revision_id: str | None = None
    previous_version: str | None = None
    changes: list[str] | None = None

    def __getitem__(self, key: str) -> Any:
        return self.node[key]

    def __contains__(self, key: str) -> bool:
        return key in self.node

    def get(self, key: str, default: Any = None) -> Any:
        """Get a value from the registered node data.

        Args:
            key: Key to look up.
            default: Default value if key not found.

        Returns:
            Value from node data or default.
        """
        return self.node.get(key, default)


#: Registry credential shape, mirroring CDS ``ApiKeyUtil`` (DA-1948):
#: ``ctk_`` + 43 chars of base62 minus lookalikes (``0 O I l``) = 47 total.
#: A future CDS format change must touch this mirror and the TypeScript
#: ``registryAuthHeader`` together — ``tests/test_parity.py`` pins them equal.
CTK_PREFIX = "ctk_"
CTK_BODY_LENGTH = 43
CTK_BODY_ALPHABET = frozenset("ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz123456789")


def invalid_ctk_reason(token: str) -> str | None:
    """Return why ``token`` is not a usable registry credential, else ``None``.

    Local, offline validation (no network call): non-``ctk_`` credentials are
    rejected outright — the engine retired ``X-Service-Token``/``X-API-Key``
    registry auth (#3760), so sending one can only produce an unexplained 401;
    malformed ``ctk_`` keys (wrong length/alphabet) get a truncation hint.
    Mirror of the TypeScript ``invalidCtkReason`` and CDS ``isValidCtkFormat``
    (DA-1948).
    """
    if not token.startswith(CTK_PREFIX):
        return (
            "registry credentials must be ctk_ API keys — the engine retired "
            "X-Service-Token registry auth (#3760); ask ops to rotate"
        )
    body = token[len(CTK_PREFIX) :]
    if len(body) != CTK_BODY_LENGTH or any(c not in CTK_BODY_ALPHABET for c in body):
        return (
            f"malformed ctk_ key: expected {len(CTK_PREFIX) + CTK_BODY_LENGTH} chars "
            f"(ctk_ + {CTK_BODY_LENGTH}, DA-1948), got {len(token)} — looks truncated or mistyped"
        )
    return None


def registry_auth_header(token: str) -> tuple[str, str]:
    """Wire form for a registry credential (#239) — ``ctk_`` API keys only.

    A valid ``ctk_`` key rides ``Authorization: Bearer <token>`` (the engine's
    DA-1949 ctk_ dispatch). Anything else — legacy service tokens included —
    raises before any network call: the engine retired those registry legs
    (#3760), so the only honest outcome is a local error naming the fix.

    Args:
        token: The registry credential (a ``ctk_`` API key).

    Returns:
        ``(header_name, header_value)`` for the request.

    Raises:
        ValueError: When the token is not a well-formed ``ctk_`` key
            (:func:`invalid_ctk_reason` carries the message — rotation
            guidance for foreign tokens, a truncation hint for malformed ones).
    """
    reason = invalid_ctk_reason(token)
    if reason:
        raise ValueError(reason)
    return "Authorization", f"Bearer {token}"


def build_workflow_node_registry_payload(
    definition: WorkflowNodeManifest,
    *,
    invoke_type: InvokeType = "http",
    invoke_url: str | None = None,
    invoke_config: dict[str, Any] | None = None,
    tags: list[str] | None = None,
    constraints: dict[str, Any] | None = None,
    node_status: str = "active",
) -> dict[str, Any]:
    """Build a registry-compatible payload dict from a WorkflowNodeManifest.

    Centralizes field mapping (title->label, omit id) so that ``register_workflow_node()``
    and ``export_workflow_node_manifest()`` share the same logic.

    The payload targets the engine's ``RegisterWorkflowNodeRequest`` schema,
    which registers a ``WorkflowNode`` (the registry-level node type). This is
    distinct from ``WorkflowDefinitionNode`` (a node instance in a workflow
    definition).

    DA-1955 payload alignment (amended by DA-2305):
        The engine request model is ``extra="forbid"`` and has no
        ``node_role`` / ``retry`` / ``node_status`` fields, so those keys are
        NOT emitted here (the engine derives defaults for them).
        ``deprecation`` is now an accepted engine field (DA-2305): it is
        emitted whenever the manifest sets it. ``export_workflow_node_manifest()``
        re-adds the rest for the full manifest shape consumed by the node's
        ``/manifest`` endpoint. A declared ``profile`` (#371) is not an engine
        request field yet, so it rides inside ``constraints`` like the declared
        ``contract``.

    Versioning note:
        The ``version`` field in the payload is the node's semantic version
        (e.g., ``"1.2.0"``). The engine stores and enforces this version —
        re-registering with the same version and changed data is rejected.
        Node authors must bump the version for any schema changes.

    Args:
        definition: The SDK WorkflowNodeManifest to convert.
        invoke_type: Invocation type (``"http"``, ``"sagemaker"``, or
            ``"in-process"``). ``"lambda"`` is REJECTED (#131 — not
            platform policy; Lambda nodes surface via Function URL /
            gateway as ``"http"``).
        invoke_url: URL/ARN for invoking the node.
        invoke_config: Extra invocation parameters.
        tags: Searchable tags for the registry.
        constraints: Resource/compatibility constraints. Manifest docs
        fields are merged in; caller-supplied keys win on collision.
        node_status: Ignored — kept for backward compatibility. The engine
        request schema has no ``node_status`` field.

    Returns:
        A dict matching the engine's RegisterWorkflowNodeRequest schema.

    Raises:
        ValueError: ``invoke_type`` is a rejected platform surface (#131:
            ``"lambda"`` — direct AWS invoke was never an intended surface;
            every node is HTTP-contract) or not a known invoke type.
    """
    if invoke_type in UNSUPPORTED_INVOKE_TYPES:
        raise ValueError(UNSUPPORTED_INVOKE_TYPES[invoke_type])
    resolved_styles = None
    if definition.styles is not None:
        resolved_styles = definition.styles.model_dump(mode="json")

    resolved_constraints = dict(constraints) if constraints else {}
    for key, value in (
        ("docs_url", definition.docs_url),
        ("changelog_url", definition.changelog_url),
    ):
        if value is not None and key not in resolved_constraints:
            resolved_constraints[key] = value
    if definition.contract is not None and "contract" not in resolved_constraints:
        resolved_constraints["contract"] = definition.contract.model_dump(mode="json")
    if definition.profile is not None and "profile" not in resolved_constraints:
        # #371: not an engine request field yet (its model is extra="forbid"; engine #1850 reads it
        # here), so a declared profile rides inside constraints, like the declared contract (#110).
        resolved_constraints["profile"] = definition.profile
    resolved_constraints.setdefault("sdk_version", definition.sdk_version)

    payload: dict[str, Any] = {
        "name": definition.slug,
        "label": definition.name,
        "version": definition.version,
        "description": definition.description,
        "input_schema": definition.input_schema,
        "output_schema": definition.output_schema,
        "invoke_type": invoke_type,
        "category": definition.category,
        "token_cost": definition.token_cost,
        "timeout_seconds": definition.timeout_seconds,
        "tags": tags or [],
        "styles": resolved_styles,
    }

    if invoke_url is not None:
        payload["invoke_url"] = invoke_url
    if invoke_config is not None:
        payload["invoke_config"] = invoke_config
    if resolved_constraints:
        payload["constraints"] = resolved_constraints
    if definition.deprecation is not None:
        payload["deprecation"] = definition.deprecation.model_dump(mode="json")
    if definition.checks:
        # #283: stored as node_registry.checks by the engine (accepted from CWE VS2 on).
        payload["checks"] = {key: spec.model_dump(mode="json", exclude_none=True) for key, spec in definition.checks.items()}

    return payload


def _extract_node_data(payload: dict[str, Any]) -> dict[str, Any]:
    """Extract node definition from registry response, handling multiple formats.

    The ``"node"`` key takes precedence over ``"data"`` when both are present,
    matching the engine's current ``RegisterNodeResponse`` schema.

    Args:
        payload: Parsed JSON response from the registry.

    Returns:
        The node definition dict.
    """
    if "node" in payload and isinstance(payload["node"], dict):
        return payload["node"]
    if "data" in payload and isinstance(payload["data"], dict):
        return payload["data"]
    return payload


_ENGINE_BY_NAME_PATH = "/api/workflows/nodes/by-name/"

#: Fields the engine assigns itself and excludes from its registration
#: immutability diff (``workflow_node_service.NON_COMPARISON_FIELDS`` in
#: canvastekk-workflow-engine). The probe diff mirrors this set so
#: "passes locally ⇔ passes registration" holds field-for-field.
ENGINE_NON_COMPARISON_FIELDS: frozenset[str] = frozenset(
    {
        "id",
        "name",
        "owner",
        "source",
        "registered_at",
        "node_status",
        "last_registered_by",
    }
)


def fetch_published_workflow_node_manifest(
    engine_url: str,
    name: str,
    *,
    token: str = "",
    timeout: float = 10.0,
) -> dict[str, Any] | None:
    """Fetch the published node definition from the engine registry by name.

    GETs ``{engine_url}/api/workflows/nodes/by-name/{name}`` — the same
    route the deploy pipeline's verify-by-name step resolves. Intended for
    pre-registration checks (``ctk probe --engine-url``) so node authors
    can diff against registry truth before a deploy burns a CI cycle on a
    409 ``node_version_immutable``.

    Args:
        engine_url: Engine base URL (e.g. ``"https://cwe-dev.canvastekk.com"``).
            A trailing registry path is tolerated and stripped.
        name: Node slug to look up.
        token: Optional credential — a ``ctk_`` API key riding
            ``Authorization: Bearer`` (engine DA-1949) via
            :func:`registry_auth_header`; a non-``ctk_`` token raises
            :exc:`ValueError` locally (rotation message, no network call).
        timeout: Request timeout in seconds.

    Returns:
        The published node definition dict, or ``None`` when the engine
        answers 404 (name never published — the new-node case).

    Raises:
        ValueError: When ``token`` is present but not a well-formed
            ``ctk_`` key (see :func:`invalid_ctk_reason`).
        httpx.HTTPError: Transport failure (unreachable engine) — callers
            degrade to a skip note, never a hard failure.
        httpx.HTTPStatusError: Any non-404 HTTP error status. A redirect
            answer is one of them and is never followed (``follow_redirects``
            is ``False``): the credential stays on the URL that was called,
            and the error names the Location (#424).
    """
    headers: dict[str, str] = {"Accept": "application/json"}
    if token:
        auth_name, auth_value = registry_auth_header(token)
        headers[auth_name] = auth_value
    base = engine_url.rstrip("/")
    # Tolerate register-style full-endpoint URLs (``.../api/workflows/nodes``)
    # so authors can paste the same URL both commands take.
    for suffix in ("/api/workflows/nodes", "/api/workflows/nodes/"):
        if base.endswith(suffix.rstrip("/")):
            base = base[: -len(suffix.rstrip("/"))]
            break
    url = base + _ENGINE_BY_NAME_PATH + name
    resp = httpx.get(url, headers=headers, timeout=timeout, follow_redirects=False)
    if resp.status_code == 404:
        return None
    resp.raise_for_status()
    return _extract_node_data(resp.json())


def diff_against_published_workflow_node_manifest(
    local_payload: dict[str, Any],
    published: dict[str, Any],
) -> list[str]:
    """Mirror the engine's registration-immutability diff, field for field.

    Compares the fields a registration would carry against the published
    definition using the engine's own rule: every shared field except
    :data:`ENGINE_NON_COMPARISON_FIELDS` must be identical for a same-version
    re-registration to succeed. Keys absent from either side are skipped —
    the engine drops unknown incoming fields at validation and computed
    response fields never reach its diff, so they cannot reach ours either.

    Args:
        local_payload: The registration payload (``build_workflow_node_registry_payload``
            shape) the probe would send.
        published: The published definition as served by
            :func:`fetch_published_workflow_node_manifest`.

    Returns:
        Sorted list of changed field names (empty when a same-version
        re-registration would be accepted as ``unchanged``).
    """
    return sorted(
        key
        for key in local_payload
        if key not in ENGINE_NON_COMPARISON_FIELDS and key in published and local_payload[key] != published[key]
    )


def register_workflow_node(
    node: WorkflowNodeBase,
    registry_url: str,
    *,
    invoke_url: str | None = None,
    invoke_type: InvokeType = "http",
    api_key: str | None = None,
    service_token: str | None = None,
    tags: list[str] | None = None,
    invoke_config: dict[str, Any] | None = None,
    timeout: int = 30,
    verify: bool = False,
    verify_timeout: float = 10.0,
) -> WorkflowNodeRegistrationResult:
    """Register a node with the workflow engine registry.

    POSTs the node manifest to the registry endpoint. Intended for
    use in CI/CD pipelines after deployment.

    The engine's registry stores the node as a ``WorkflowNode`` (registry-level
    node type). This is distinct from ``WorkflowDefinitionNode``, which
    represents a node instance within a specific workflow definition.

    Versioning:
        The engine uses the semantic version string from ``WorkflowNodeManifest.version``
        directly. Versions are immutable: re-registering with the same version
        and changed data is rejected (HTTP 409). Node authors must bump the
        version for any schema or metadata changes.

    Args:
        node: The WorkflowNodeBase instance to register.
        registry_url: Full URL of the registry endpoint
            (e.g., ``"https://engine.example.com/api/workflows/nodes/"``).
        invoke_url: URL where the node is reachable.
        invoke_type: Invocation type (``"http"``, ``"sagemaker"``, or
            ``"in-process"``). ``"lambda"`` is REJECTED (#131 — not
            platform policy; Lambda nodes surface via Function URL /
            gateway as ``"http"``).
        api_key: Optional API key for the node's OWN invoke auth — used only
            by the optional ``verify`` probe (``verify_node``); it never
            authenticates the registry call (the engine retired the
            ``X-API-Key`` registry leg, #3760).
        service_token: Registry credential — a ``ctk_`` API key (required).
            Rides ``Authorization: Bearer`` (engine DA-1949); validated
            locally by :func:`registry_auth_header` before any network call.
        tags: Optional searchable tags for the registry.
        invoke_config: Optional extra invocation parameters.
        timeout: Request timeout in seconds.
        verify: When True (and ``invoke_type == "http"``), probe the node's
            HTTP contract (``verify_node``) before registering; raises
            :class:`WorkflowNodeRegistrationError` if any route fails. Opt-in — the
            default registers without probing.
        verify_timeout: Per-probe timeout in seconds when ``verify`` is True.

    Returns:
        A :class:`WorkflowNodeRegistrationResult` containing the registered node data,
        the action taken (``"created"``, ``"updated"``, ``"unchanged"``),
        and metadata such as ``revision_id``, ``previous_version``, and
        ``changes``. For backward compatibility, the result supports dict-like
        access (``result["name"]``) by delegating to the ``node`` field.

    Raises:
        WorkflowNodeRegistrationError: If the registration request fails. A
            redirect answer fails it too: ``follow_redirects`` is ``False``,
            so the credential is never resent to the Location (#424).
        ValueError: If ``service_token`` is missing or not a well-formed
            ``ctk_`` key, or if ``invoke_type`` is invalid.

    Example::

        from canvastekk_workflow_sdk.workflow_node_registry import register_workflow_node

        node = MyNode()
        result = register_workflow_node(
            node,
            registry_url="https://engine.example.com/api/workflows/nodes/",
            invoke_url="https://my-node.example.com",
            service_token="ctk_…",
        )
        print(result.action)         # "created"
        print(result.revision_id)    # "rev-abc123"
        print(result["name"])        # dict-like access for backward compat
    """
    if not service_token:
        raise ValueError(
            "service_token (a ctk_ API key) is required for registration — "
            "the engine retired X-API-Key/X-Service-Token registry auth (#3760)"
        )

    if invoke_type not in VALID_INVOKE_TYPES:
        raise ValueError(
            f"Invalid invoke_type '{invoke_type}'. Must be one of: {', '.join(sorted(VALID_INVOKE_TYPES))}"
        )

    if verify:
        from canvastekk_workflow_sdk.workflow_node_conformance import (
            verify_node,  # noqa: PLC0415 — lazy keeps httpx probing out of the default flow
        )

        if invoke_type != "http":
            raise ValueError("verify=True requires invoke_type='http' (nothing to probe).")
        if not invoke_url:
            raise ValueError("verify=True requires invoke_url (no probe target).")
        report = verify_node(invoke_url, timeout=verify_timeout, api_key=api_key)
        if not report.ok:
            raise WorkflowNodeRegistrationError("Node failed conformance verification; refusing to register.\n" + report.summary())

    manifest = build_workflow_node_registry_payload(
        node.manifest,
        invoke_type=invoke_type,
        invoke_url=invoke_url,
        tags=tags,
        invoke_config=invoke_config,
    )

    headers: dict[str, str] = {
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    auth_name, auth_value = registry_auth_header(service_token)
    headers[auth_name] = auth_value

    try:
        resp = httpx.post(
            registry_url, json=manifest, headers=headers, timeout=timeout, follow_redirects=False
        )
        resp.raise_for_status()
        response_data = resp.json()

        action = response_data.get("action")
        revision_id = response_data.get("revision_id")
        previous_version = response_data.get("previous_version")
        changes = response_data.get("changes")

        if action:
            logger.info("Node registration action: %s", action)
        if revision_id:
            logger.info("Revision ID: %s", revision_id)
        if previous_version:
            logger.info("Previous version: %s", previous_version)
        if changes:
            logger.info("Changed fields: %s", changes)

        node_data = _extract_node_data(response_data)
        return WorkflowNodeRegistrationResult(
            node=node_data,
            action=action,
            revision_id=revision_id,
            previous_version=previous_version,
            changes=changes,
        )
    except httpx.HTTPStatusError as e:
        raise _enrich_registration_error(e) from e
    except httpx.HTTPError as e:
        raise WorkflowNodeRegistrationError(f"Registration failed: {e}") from e
