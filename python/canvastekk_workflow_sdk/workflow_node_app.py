"""
FastAPI App Factory

Creates a FastAPI application with standard node endpoints:
- POST /execute - Run the node
- GET /health - Health check
- GET /manifest - Node self-description
- POST /hook - Webhook/callback handler (stub, 501 by default)
"""

from __future__ import annotations

import asyncio
import gc
import hashlib
import inspect
import logging
import os
import re
import sys
import threading
import warnings
from collections.abc import Sequence
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING, Any, Literal

from pydantic import ValidationError

from canvastekk_workflow_sdk._output_storage import ServerOutput, server_output
from canvastekk_workflow_sdk._url import is_dev_mode as _is_dev_mode
from canvastekk_workflow_sdk.auth import _ApiKeyAuth, _AuthBackend
from canvastekk_workflow_sdk.exceptions import NodeExecutionError, NodeTimeoutError, get_http_status_for_error
from canvastekk_workflow_sdk.logging import configure_logging
from canvastekk_workflow_sdk.node_call_protocol import (
    NODE_CALL_PROTOCOL_HEADER,
    node_call_outcome_for_protocol,
    requested_node_call_protocol,
)
from canvastekk_workflow_sdk.node_execution_request import NodeExecutionRequest
from canvastekk_workflow_sdk.node_execution_response import (
    NodeExecutionResponse,
    WorkflowNodeHealthResponse,
    WorkflowNodeLivenessResponse,
    WorkflowNodeMetricsSummaryResponse,
    WorkflowNodeReadinessResponse,
)
from canvastekk_workflow_sdk.node_output_uploads import NodeOutputUploadTarget, get_default_node_output_uploader

if TYPE_CHECKING:  # pragma: no cover - import-time only
    from fastapi import APIRouter, Depends, FastAPI, Request  # noqa: F401
    from fastapi.responses import JSONResponse  # noqa: F401


_ACTIVE_CANCELS: dict[str, threading.Event] = {}

_ACCOUNT_ID_RE = re.compile(r"^[0-9]+$")

_ACCOUNT_ID_MAX_DIGITS = 19

_APP_VERSION_ENV_VAR = "CANVASTEKK_APP_VERSION"

DEFAULT_MAX_BODY_BYTES = 50 * 1024 * 1024

_LIBC_HANDLE: Any = None
_LIBC_RESOLVED = False


def _release_freed_heap() -> None:
    """Return freed glibc heap to the OS after each execution (DA-3009).

    Python frees objects but glibc keeps the heap mapped, so a warm Lambda
    sandbox's RSS stays at the high-water mark of its heaviest invocation.
    Subsequent invocations in that sandbox then run under kernel reclaim
    pressure (observed in dev: ~100x slower I/O, ~15x slower compute, and a
    900s activity timeout on work that takes ~40s on a healthy sandbox).
    ``gc.collect()`` + ``malloc_trim(0)`` returns the freed heap once per
    execution. Silent no-op off glibc;
    ``CANVASTEKK_SDK_MEMORY_TRIM=0`` opts out.

    The unlocked module-global memoization below is deliberately race-tolerant:
    worst case under concurrent first executions is one redundant dlopen or
    one invocation skipping its trim — both self-heal on the next call.
    """
    global _LIBC_HANDLE, _LIBC_RESOLVED
    if os.environ.get("CANVASTEKK_SDK_MEMORY_TRIM", "1").strip().lower() in {"0", "false", "no"}:
        return
    if sys.platform != "linux":
        return
    if not _LIBC_RESOLVED:
        _LIBC_RESOLVED = True
        try:
            import ctypes
            import ctypes.util

            name = ctypes.util.find_library("c") or "libc.so.6"
            handle: Any = ctypes.CDLL(name)
            if not hasattr(handle, "malloc_trim"):
                handle = None
        except Exception:
            handle = None
        _LIBC_HANDLE = handle
    if _LIBC_HANDLE is None:
        return
    try:
        gc.collect()
        _LIBC_HANDLE.malloc_trim(0)
    except Exception:
        logging.getLogger(__name__).debug("Post-execution heap trim skipped", exc_info=True)


class _BodySizeLimitMiddleware:
    """Reject request bodies larger than CANVASTEKK_MAX_BODY_BYTES (413).

    Applies to every JSON endpoint (``/execute``, ``/hook``) — mirrors the
    TS SDK's global ``express.json({ limit: "50mb" })`` behavior.
    """

    def __init__(self, app: Any) -> None:
        self.app = app

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        try:
            max_bytes = int(os.environ.get("CANVASTEKK_MAX_BODY_BYTES", DEFAULT_MAX_BODY_BYTES))
        except ValueError:
            max_bytes = DEFAULT_MAX_BODY_BYTES

        from starlette.responses import JSONResponse as JsonResponseBody

        content_length = 0
        for header_name, header_value in scope.get("headers", []):
            if header_name == b"content-length":
                try:
                    content_length = int(header_value)
                except ValueError:
                    content_length = 0
                break

        if content_length > max_bytes:
            response = JsonResponseBody(
                status_code=413,
                content={"detail": f"Request body exceeds limit ({max_bytes} bytes)"},
            )
            await response(scope, receive, send)
            return

        await self.app(scope, receive, send)


if TYPE_CHECKING:
    from canvastekk_workflow_sdk.workflow_node_base import WorkflowNodeBase

logger = logging.getLogger(__name__)
_output_cleanup_tasks: set[asyncio.Task[None]] = set()


def _schedule_output_cleanup(
    output: ServerOutput, *, whole_node: bool = False, keep_downloads: bool = False
) -> asyncio.Task[None]:
    async def cleanup() -> None:
        try:
            await asyncio.to_thread(output.cleanup, whole_node=whole_node, keep_downloads=keep_downloads)
        except Exception:
            logger.debug("Post-execution output cleanup skipped", exc_info=True)

    task = asyncio.create_task(cleanup())
    _output_cleanup_tasks.add(task)
    task.add_done_callback(_output_cleanup_tasks.discard)
    return task


def _upload_outputs_to_s3(
    response: NodeExecutionResponse,
    upload_urls: dict[str, NodeOutputUploadTarget],
    file_output_fields: list[str],
) -> None:
    """Upload file outputs via engine upload targets (DA-2886).

    Delegates to the default ``NodeOutputS3PresignedUploader`` instance.

    Args:
        response: The node execution response containing output values.
        upload_urls: Mapping of output field name to upload target
            (multipart session descriptor; a legacy string target
            raises :class:`NodeIOError`).
        file_output_fields: Output field names that produce files.
    """
    get_default_node_output_uploader().upload_outputs(response, upload_urls, file_output_fields)


_NODE_OPENAPI_TAGS: list[dict[str, str]] = [
    {"name": "Execution", "description": "Run a node with given inputs and receive structured output."},
    {"name": "Health", "description": "Check node health and readiness."},
    {"name": "Discovery", "description": "Retrieve node metadata, schemas, and self-description."},
    {"name": "Callbacks", "description": "Webhook and async callback endpoints."},
    {"name": "Observability", "description": "Execution metrics and telemetry."},
]


def _supplied_app_version() -> str | None:
    """Return the deployed application's version when the deployer supplied one, else ``None``.

    Read on each ``/health`` request, as the manifest route reads
    ``CANVASTEKK_NODE_ENV`` for ``mode``. A blank or whitespace-only value
    counts as not supplied, so the response keeps its unconfigured shape (#380).
    """
    return os.environ.get(_APP_VERSION_ENV_VAR, "").strip() or None


def create_workflow_node_app(
    node: WorkflowNodeBase,
    *,
    dependencies: Sequence[Any] | None = None,
    extra_routes: list[APIRouter] | None = None,
    auth: _AuthBackend | Literal["api-key"] | None = None,
    **fastapi_kwargs: Any,
) -> FastAPI:
    """
    Create a FastAPI application with standard node endpoints.

    DA-3359: raises once the SDK's support horizon has passed (break-glass:
    ``CANVASTEKK_SDK_ALLOW_UNSUPPORTED=1``).

    This function creates an HTTP server that implements the node contract:
    - POST /execute - Execute the node with given inputs
    - GET /health - Return node health status
    - GET /manifest - Return node's self-description (WorkflowNodeManifest)
    - POST /hook - Webhook/callback handler

    Args:
        node: The WorkflowNodeBase instance to wrap
        dependencies: Optional FastAPI dependencies applied to all endpoints
            (e.g., ``[Depends(custom_dep)]`` for custom request-scoped logic).
        extra_routes: Optional list of FastAPI APIRouter instances to mount
            on the application.
        auth: Optional authentication for all endpoints. Use ``NodeAuth.central()``
            or ``create_authed_workflow_node_app`` for engine-dispatched nodes.
            ``None`` (default) leaves authentication unconfigured.
            The string shorthand ``"api-key"`` is deprecated.
            When ``dependencies`` already contains an auth backend, the
            ``auth`` argument is skipped with a warning.
        **fastapi_kwargs: Additional arguments passed to FastAPI constructor
            (e.g., title, version, docs_url)

    Returns:
        FastAPI application instance

    Example:
        from canvastekk_workflow_sdk.auth import NodeAuth

        node = EchoNode()
        app = create_workflow_node_app(node, auth=NodeAuth.central())

        # Run with: uvicorn handler:app --port 8001
    """
    from canvastekk_workflow_sdk._horizon import enforce_support_horizon

    enforce_support_horizon()

    from fastapi import APIRouter, Depends, FastAPI, Request
    from fastapi.responses import JSONResponse

    from canvastekk_workflow_sdk._server_middleware import SDKVersionMiddleware

    globals().update(
        APIRouter=APIRouter,
        Depends=Depends,
        FastAPI=FastAPI,
        Request=Request,
        JSONResponse=JSONResponse,
    )

    resolved_auth: _AuthBackend | None
    if auth is None or isinstance(auth, _AuthBackend):
        resolved_auth = auth
    elif auth == "api-key":
        warnings.warn(
            'auth="api-key" is deprecated; use create_authed_workflow_node_app or NodeAuth.central().',
            DeprecationWarning,
            stacklevel=2,
        )
        resolved_auth = _ApiKeyAuth()
    else:
        raise ValueError(f"Unknown auth shorthand {auth!r}. Use a NodeAuth backend or None; 'api-key' is deprecated.")

    router_dependencies = list(dependencies) if dependencies else []
    has_auth_dependency = any(isinstance(getattr(dep, "dependency", dep), _AuthBackend) for dep in router_dependencies)
    if resolved_auth is not None:
        if has_auth_dependency:
            logging.getLogger(__name__).warning(
                "create_workflow_node_app: 'dependencies' already contains an auth backend; "
                "ignoring the 'auth' argument to avoid double authentication."
            )
        else:
            router_dependencies.append(Depends(resolved_auth))
            has_auth_dependency = True

    default_kwargs: dict[str, Any] = {
        "title": node.manifest.name,
        "version": node.manifest.version,
        "description": node.manifest.description,
        "openapi_tags": _NODE_OPENAPI_TAGS,
    }
    default_kwargs.update(fastapi_kwargs)

    base_lifespan = default_kwargs.pop("lifespan", None)

    @asynccontextmanager
    async def _node_lifespan(app: Any) -> Any:
        configure_logging()
        if _is_dev_mode():
            logging.getLogger(__name__).warning(
                "CANVASTEKK_DEV_MODE is active: ALL authentication is bypassed "
                "and URL policy restrictions are lifted. Never enable in production."
            )
        elif not has_auth_dependency:
            logging.getLogger(__name__).warning(
                "Node server starting with NO authentication configured. "
                "Every endpoint (incl. /execute, /metrics) is unauthenticated. "
                "Use create_authed_workflow_node_app or pass auth=NodeAuth.central(), "
                "or ensure the node is network-isolated."
            )
        async with node._lifespan():
            if base_lifespan:
                async with base_lifespan(app):
                    yield
            else:
                yield

    app = FastAPI(lifespan=_node_lifespan, **default_kwargs)
    app.add_middleware(SDKVersionMiddleware, node_slug=getattr(getattr(node, "manifest", None), "slug", None))
    app.add_middleware(_BodySizeLimitMiddleware)

    handler_module = inspect.getmodule(type(node))
    handler_source = inspect.getsourcefile(handler_module) if handler_module is not None else None
    try:
        with open(handler_source, "rb") as f:  # type: ignore[arg-type]
            code_digest = hashlib.sha256(f.read()).hexdigest()
    except (OSError, TypeError):
        code_digest = None
        logging.getLogger(__name__).warning(
            "Could not resolve handler source for code_digest (%r); /manifest will serve without it",
            handler_source,
        )

    router = APIRouter(dependencies=router_dependencies)

    @router.post(
        "/execute",
        response_model=NodeExecutionResponse,
        summary="Execute node",
        description="Execute the node with given inputs via JSON body.",
        tags=["Execution"],
        responses={
            200: {"description": "Node executed successfully"},
            400: {
                "description": "Bad request — invalid or missing inputs, or malformed X-Account-Id header",
                "content": {"application/json": {"example": {"detail": "Missing required input: file_path"}}},
            },
            422: {
                "description": "Validation error — request body does not match schema",
                "content": {
                    "application/json": {"example": {"detail": [{"loc": ["body", "run_id"], "msg": "field required"}]}}
                },
            },
            500: {
                "description": "Internal server error — unexpected failure during execution",
                "content": {
                    "application/json": {"example": {"detail": "Unexpected error", "error_type": "RuntimeError"}}
                },
            },
        },
    )
    async def execute(request: Request) -> NodeExecutionResponse:
        """
        Execute the node with given inputs via JSON body.

        The engine sends presigned GET URLs for file input fields.
        Outputs are uploaded via multipart upload-session descriptors
        after successful execution (a legacy presigned-PUT string target
        fails the execution with NodeIOError — DA-3340).
        """
        try:
            body = await request.json()
        except Exception:
            return JSONResponse(
                status_code=400,
                content={"detail": "Invalid JSON body"},
            )
        if not isinstance(body, dict):
            return JSONResponse(
                status_code=422,
                content={"detail": "Request body must be a JSON object"},
            )

        body.pop("account_id", None)
        body.pop("capability", None)
        protocol = requested_node_call_protocol(request.headers.get(NODE_CALL_PROTOCOL_HEADER))
        capability: str | None = None
        capability_header = request.headers.get("x-node-capability")
        if capability_header is not None and capability_header.strip():
            capability = capability_header.strip()
        account_id: int | None = None
        account_header = request.headers.get("x-account-id")
        if account_header is not None and account_header.strip():
            candidate = account_header.strip()
            if not _ACCOUNT_ID_RE.match(candidate):
                return JSONResponse(
                    status_code=400,
                    content={"detail": "Malformed X-Account-Id header"},
                )
            if len(candidate) > _ACCOUNT_ID_MAX_DIGITS:
                return JSONResponse(
                    status_code=400,
                    content={"detail": "X-Account-Id header out of range"},
                )
            parsed = int(candidate)
            if not (1 <= parsed <= 2**63 - 1):
                return JSONResponse(
                    status_code=400,
                    content={"detail": "X-Account-Id header out of range"},
                )
            account_id = parsed

        try:
            exec_request = NodeExecutionRequest(**body, account_id=account_id, capability=capability)
        except ValidationError:
            return JSONResponse(
                status_code=422,
                content={"detail": "Request body failed validation"},
            )

        output = ServerOutput(exec_request)
        timeout = node.manifest.effective_runtime_seconds
        cancel_event = threading.Event()
        cancel_key = id(exec_request)

        def run_node() -> NodeExecutionResponse:
            if cancel_event.is_set():
                # The executor may only have picked this job up after the 408.
                raise asyncio.CancelledError
            token = server_output.set(output)
            try:
                _ACTIVE_CANCELS[cancel_key] = cancel_event
                node._set_cancel_event(cancel_event)
                return node.run(exec_request)
            finally:
                _ACTIVE_CANCELS.pop(cancel_key, None)
                node._set_cancel_event(None)
                server_output.reset(token)

        def clean_late(waiter: asyncio.Task) -> None:
            # A cancelled worker task (e.g. loop shutdown) does not prove the
            # underlying thread stopped. A shielded request never cancels it.
            if not waiter.cancelled():
                waiter.exception()  # A late failure cannot change the HTTP response.
                _schedule_output_cleanup(output)

        worker = asyncio.create_task(asyncio.to_thread(run_node))
        pending: asyncio.Task = worker
        clean_whole_node = True
        keep_downloads = False
        try:
            try:
                response = await asyncio.wait_for(asyncio.shield(worker), timeout=timeout or None)
            except TimeoutError:
                clean_whole_node = False
                cancel_event.set()
                raise NodeTimeoutError(
                    timeout,
                    details={
                        "slug": node.manifest.slug,
                        "execution_id": exec_request.execution_id,
                        "run_id": exec_request.run_id,
                        "declared_budget_s": node.manifest.timeout_seconds,
                        "hard_ceiling_s": node.manifest.hard_max_runtime_seconds,
                        "enforced_at_s": timeout,
                        "host": "inline-lambda",
                    },
                )
            finally:
                _ACTIVE_CANCELS.pop(cancel_key, None)

            file_output_fields = node.manifest.file_output_fields
            uploaded_fields: set[str] = set()
            if exec_request.output_upload_url and response.status == "pass" and not response.dry_run:
                if file_output_fields:
                    try:
                        pending = asyncio.create_task(
                            asyncio.to_thread(
                                _upload_outputs_to_s3,
                                response,
                                exec_request.output_upload_url,
                                file_output_fields,
                            )
                        )
                        await asyncio.shield(pending)
                        uploaded_fields.update(exec_request.output_upload_url)
                    except Exception as exc:
                        logging.getLogger(__name__).error("Output upload failed: %s", exc)
                        response = response.model_copy(
                            update={
                                "status": "fail",
                                "error": f"Output upload failed: {exc}",
                                "error_code": "UPLOAD_FAILED",
                            }
                        )

            keep_downloads = output.keeps_downloads(response, file_output_fields, uploaded_fields)

            if protocol >= 2:
                response = response.model_copy(update={"status": node_call_outcome_for_protocol(response.status, protocol)})
            return response

        except asyncio.CancelledError:
            clean_whole_node = False
            cancel_event.set()
            raise
        finally:
            try:
                if not pending.done():
                    pending.add_done_callback(clean_late)
                elif not pending.cancelled():
                    pending.exception()
                    original_error = sys.exception()
                    cleanup = _schedule_output_cleanup(
                        output, whole_node=clean_whole_node, keep_downloads=keep_downloads
                    )
                    try:
                        await asyncio.shield(cleanup)
                    except asyncio.CancelledError:
                        request_task = asyncio.current_task()
                        if original_error is None and request_task is not None and request_task.cancelling():
                            raise
            finally:
                _release_freed_heap()

    # response_model_exclude_none drops an unsupplied app_version from the body.
    # It is set here and not through a model serializer on purpose: with a wrap
    # model_serializer FastAPI derives the response schema from the
    # serializer's return type, and the served OpenAPI lost every property of
    # this model (seen in #380). Any other nullable field on this model would be
    # dropped the same way, which is the model's convention: unset means absent.
    @router.get(
        "/health",
        response_model=WorkflowNodeHealthResponse,
        response_model_exclude_none=True,
        summary="Health check",
        description="Returns healthy/unhealthy/degraded status along with individual check results.",
        tags=["Health"],
    )
    async def health() -> WorkflowNodeHealthResponse:
        """
        Check node health.

        Returns healthy/unhealthy/degraded status along with
        individual check results. The deployed application's version
        (``app_version``) is included when the deployer supplied
        ``CANVASTEKK_APP_VERSION``.
        """
        checks = node.health_check()

        if not checks:
            status: Literal["healthy", "unhealthy", "degraded"] = "healthy"
        elif all(checks.values()):
            status = "healthy"
        elif any(checks.values()):
            status = "degraded"
        else:
            status = "unhealthy"

        return WorkflowNodeHealthResponse(
            status=status,
            node_id=node.manifest.id,
            version=node.manifest.version,
            app_version=_supplied_app_version(),
            checks=checks,
        )

    @router.get(
        "/manifest",
        summary="Node manifest",
        description="Returns the full WorkflowNodeManifest including identity, schemas, cost, retry policy, and metadata. "
        "Used by the registry for auto-discovery.",
        tags=["Discovery"],
    )
    async def manifest() -> JSONResponse:
        """
        Get node's self-description (manifest).

        Returns the WorkflowNodeManifest which includes:
        - Identity (id, slug, name, version, description)
        - Schema (input_schema, output_schema)
        - Cost (token_cost)
        - Retry defaults
        - Metadata (category, timeout, role)
        - SDK version (sdk_version — auto-injected)
        - Node environment (mode — "dev" or "production", from CANVASTEKK_NODE_ENV)
        - Code digest (code_digest — sha256 of the handler module source,
          computed at startup, auto-injected; never author-settable)

        Used by registry for auto-discovery and manifest cross-checking.
        The engine reads ``mode`` to decide routing and test behaviour.
        """
        import canvastekk_workflow_sdk

        content = node.manifest.to_dict()
        content["sdk_version"] = canvastekk_workflow_sdk.__version__
        if code_digest is not None:
            content["code_digest"] = code_digest
        raw_env = os.environ.get("CANVASTEKK_NODE_ENV", "dev").lower()
        if raw_env in ("dev", "development", "test"):
            mode = "dev"
        elif raw_env in ("uat", "staging"):
            mode = "uat"
        else:
            mode = "production"
        content["mode"] = mode
        effective = node.manifest.effective_contract
        from canvastekk_workflow_sdk.workflow_node_base import WorkflowNodeBase as _BaseNode

        if node.manifest.contract is None and type(node).hook is _BaseNode.hook:
            effective = effective.model_copy(update={"routes": [r for r in effective.routes if r != "/hook"]})
        content["contract"] = effective.model_dump(mode="json")
        return JSONResponse(content=content)

    @router.post(
        "/hook",
        summary="Webhook callback",
        description="Receives external triggers, progress updates, or async completion notifications. "
        "Returns 501 if the node has not overridden hook().",
        tags=["Callbacks"],
    )
    async def hook(request: Request) -> JSONResponse:
        """
        Webhook/callback endpoint for async operations.

        Receives external triggers, progress updates, or async completion
        notifications. Subclasses can override WorkflowNodeBase.hook() to handle
        these payloads.

        Returns 501 Not Implemented if the node has not overridden hook().
        """
        try:
            body = await request.json()
        except Exception:
            return JSONResponse(
                status_code=400,
                content={"detail": "Invalid JSON body"},
            )
        if not isinstance(body, dict):
            return JSONResponse(
                status_code=422,
                content={"detail": "Request body must be a JSON object"},
            )
        result = node.hook(body)
        if result is None:
            return JSONResponse(
                status_code=501,
                content={"detail": "Hook not implemented for this node"},
            )
        return JSONResponse(content=result)

    @router.get(
        "/metrics",
        summary="Execution metrics",
        description="Aggregated execution statistics including success rate, average duration, and token usage.",
        tags=["Observability"],
        responses={200: {"model": WorkflowNodeMetricsSummaryResponse}},
    )
    async def metrics() -> JSONResponse:
        """
        Get node execution metrics.

        Returns aggregated execution statistics including success rate,
        average duration, and token usage.
        """
        return JSONResponse(content=node._metrics_collector.get_summary())

    @router.get(
        "/live",
        summary="Liveness probe",
        description="Returns 200 if the process is alive. Used by Kubernetes to decide whether to restart the pod.",
        tags=["Health"],
        responses={200: {"model": WorkflowNodeLivenessResponse}},
    )
    async def liveness() -> JSONResponse:
        """Liveness probe — always returns 200 if the process is running."""
        return JSONResponse(content={"status": "alive"})

    @router.get(
        "/ready",
        summary="Readiness probe",
        description="Returns 200 when the node is ready to accept traffic. "
        "Calls node.health_check(); returns 503 if any check fails.",
        tags=["Health"],
        response_model=WorkflowNodeReadinessResponse,
        responses={503: {"model": WorkflowNodeReadinessResponse, "description": "Not ready — at least one health check fails"}},
    )
    async def readiness() -> JSONResponse:
        """Readiness probe — returns 200 when the node can accept traffic."""
        checks = node.health_check()
        if not checks or all(checks.values()):
            return JSONResponse(content={"status": "ready", "node_id": node.manifest.id, "checks": checks})
        return JSONResponse(
            status_code=503,
            content={"status": "not_ready", "node_id": node.manifest.id, "checks": checks},
        )

    app.include_router(router)

    if extra_routes:
        for extra_router in extra_routes:
            app.include_router(extra_router)

    @app.exception_handler(NodeExecutionError)
    async def node_error_handler(request: object, exc: NodeExecutionError) -> JSONResponse:
        """Handle structured node execution errors."""
        status_code = get_http_status_for_error(exc)
        return JSONResponse(
            status_code=status_code,
            content={
                "detail": exc.message,
                "error_type": type(exc).__name__,
                "error_code": exc.error_code,
                **exc.details,
            },
        )

    @app.exception_handler(Exception)
    async def exception_handler(request: object, exc: Exception) -> JSONResponse:
        """Handle unexpected exceptions.

        The exception detail is logged server-side; the client receives a
        generic message (no internals/paths/URLs leak to callers).
        """
        logging.getLogger(__name__).exception("Unhandled exception on %s", request)
        return JSONResponse(
            status_code=500,
            content={
                "detail": "Internal server error",
                "error_type": type(exc).__name__,
            },
        )

    return app
