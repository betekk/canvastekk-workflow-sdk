"""Synthetic Python node for SDK release verification (#339).

Runs INSIDE a throwaway verification venv that has the candidate or
baseline wheel installed — it imports only the installed
``canvastekk_workflow_sdk`` (never a source checkout) and serves one
synthetic node kind over loopback HTTP on an ephemeral port.

The boot handshake writes ``{port, kind, module_origin}`` to the port file;
the runner asserts ``module_origin`` resolves inside the verification venv
(docs/decisions.md, "A release-verification leg proves it imported the installed
artifact, not the source tree"; #303).

Node kinds mirror ``release-verify/nodes/ts_handler.mjs`` exactly:
``echo`` (plain, no hook override, default contract), ``dryrun`` (explicit
contract with the dry_run capability), ``failing`` (raises during execute),
``hooked`` (hook() override), ``filecat`` (file input consumed as a local
path), ``progress`` (reports progress mid-execute).

All inputs, keys, and payloads are safe synthetic values.
"""

from __future__ import annotations

import argparse
import json
import sys
import threading
import time
from pathlib import Path
from typing import Any

import canvastekk_workflow_sdk
from canvastekk_workflow_sdk import NodeExecutionContext, WorkflowNodeBase, WorkflowNodeManifest
from canvastekk_workflow_sdk.bootstrap import create_authed_workflow_node_app
from canvastekk_workflow_sdk.workflow_node_app import create_workflow_node_app
from canvastekk_workflow_sdk.workflow_node_manifest import (
    WorkflowNodeContractCapabilities,
    WorkflowNodeManifestContract,
)

KINDS = ("echo", "dryrun", "failing", "hooked", "filecat", "progress")

ROUTES_WITHOUT_HOOK = ["/execute", "/health", "/manifest", "/metrics", "/live", "/ready"]

_ECHO_INPUT = {"type": "object", "properties": {"message": {"type": "string"}}}
_ECHO_OUTPUT = {"type": "object", "properties": {"message": {"type": "string"}}}
_FILECAT_INPUT = {"type": "object", "properties": {"file": {"type": "string", "format": "file"}}}
_FILECAT_OUTPUT = {"type": "object", "properties": {"content": {"type": "string"}, "bytes": {"type": "integer"}}}


def _manifest(slug: str, input_schema: dict[str, Any], output_schema: dict[str, Any]) -> WorkflowNodeManifest:
    """A minimal synthetic manifest with an identity the fixtures pin."""
    return WorkflowNodeManifest(
        slug=slug,
        version="1.0.0",
        name=slug,
        description="release-verify synthetic node",
        input_schema=input_schema,
        output_schema=output_schema,
    )


_DRYRUN_CONTRACT = WorkflowNodeManifestContract(
    routes=ROUTES_WITHOUT_HOOK,
    capabilities=WorkflowNodeContractCapabilities(dry_run=True),
)


class EchoNode(WorkflowNodeBase):
    """Plain node: no hook override, default (unstamped) contract."""

    manifest = _manifest("release-verify-echo", _ECHO_INPUT, _ECHO_OUTPUT)

    def execute(self, inputs: dict[str, Any], context: NodeExecutionContext) -> dict[str, Any]:
        """Echo the synthetic message input."""
        return {"message": inputs.get("message")}


class DryrunNode(WorkflowNodeBase):
    """Node declaring an explicit contract with the dry_run capability."""

    manifest = WorkflowNodeManifest(
        slug="release-verify-dryrun",
        version="1.0.0",
        name="release-verify-dryrun",
        description="release-verify synthetic dry-run node",
        input_schema=_ECHO_INPUT,
        output_schema=_ECHO_OUTPUT,
        contract=_DRYRUN_CONTRACT,
    )

    def execute(self, inputs: dict[str, Any], context: NodeExecutionContext) -> dict[str, Any]:
        """Echo the synthetic message input."""
        return {"message": inputs.get("message")}


class FailingNode(WorkflowNodeBase):
    """Node whose execution raises a synthetic error."""

    manifest = _manifest("release-verify-failing", _ECHO_INPUT, _ECHO_OUTPUT)

    def execute(self, inputs: dict[str, Any], context: NodeExecutionContext) -> dict[str, Any]:
        """Raise the synthetic failure the failure-envelope fixture pins."""
        raise RuntimeError("synthetic node failure")


class HookedNode(WorkflowNodeBase):
    """Node WITH a hook() override (declares and serves /hook)."""

    manifest = _manifest("release-verify-hooked", _ECHO_INPUT, _ECHO_OUTPUT)

    def execute(self, inputs: dict[str, Any], context: NodeExecutionContext) -> dict[str, Any]:
        """Echo the synthetic message input."""
        return {"message": inputs.get("message")}

    def hook(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Acknowledge the synthetic webhook payload."""
        return {"received": True, "handled": True}


class FilecatNode(WorkflowNodeBase):
    """Node with a file input field, echoing the downloaded file's content."""

    manifest = _manifest("release-verify-filecat", _FILECAT_INPUT, _FILECAT_OUTPUT)

    def execute(self, inputs: dict[str, Any], context: NodeExecutionContext) -> dict[str, Any]:
        """Read the local path the SDK's download pipeline produced."""
        path = Path(inputs["file"])
        content = path.read_text(encoding="utf-8")
        return {"content": content, "bytes": path.stat().st_size}


class ProgressNode(WorkflowNodeBase):
    """Node that reports progress mid-execute (callback ping fixture)."""

    manifest = _manifest(
        "release-verify-progress", {"type": "object", "properties": {}}, {"type": "object", "properties": {}}
    )

    def execute(self, inputs: dict[str, Any], context: NodeExecutionContext) -> dict[str, Any]:
        """Report the halfway progress ping the receiver fixture pins."""
        context.report_progress(0.5, "halfway")
        return {}


def build_node(kind: str) -> WorkflowNodeBase:
    """Build the synthetic node for a kind."""
    builders = {
        "echo": EchoNode,
        "dryrun": DryrunNode,
        "failing": FailingNode,
        "hooked": HookedNode,
        "filecat": FilecatNode,
        "progress": ProgressNode,
    }
    return builders[kind]()


def main() -> int:
    """Boot the synthetic node server on an ephemeral loopback port."""
    parser = argparse.ArgumentParser(description="release-verify synthetic Python node")
    parser.add_argument("--port-file", required=True)
    parser.add_argument("--kind", required=True, choices=KINDS)
    parser.add_argument("--auth", choices=["central", "none"], default="none")
    args = parser.parse_args()

    node = build_node(args.kind)
    app = create_authed_workflow_node_app(node) if args.auth == "central" else create_workflow_node_app(node)

    import uvicorn

    config = uvicorn.Config(app, host="127.0.0.1", port=0, log_level="warning")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True, name=f"rv-{args.kind}")
    thread.start()

    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if server.started and server.servers:
            break
        time.sleep(0.05)
    if not (server.started and server.servers):
        Path(args.port_file).write_text(json.dumps({"error": "server did not start within 30s"}))
        return 2

    port = server.servers[0].sockets[0].getsockname()[1]
    module_origin = str(Path(canvastekk_workflow_sdk.__file__).resolve())
    origin_ok = module_origin.startswith(sys.prefix)
    Path(args.port_file).write_text(
        json.dumps({"port": port, "kind": args.kind, "module_origin": module_origin, "module_origin_ok": origin_ok})
    )
    if not origin_ok:
        print(
            f"module origin outside venv ({module_origin} not under {sys.prefix}) — "
            "the leg would test the source tree, not the artifact",
            file=sys.stderr,
        )
        return 3

    thread.join()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
