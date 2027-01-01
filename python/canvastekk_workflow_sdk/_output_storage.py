"""Attempt-owned downloads for the HTTP server."""

from __future__ import annotations

import os
import re
import shutil
from contextlib import suppress
from contextvars import ContextVar
from pathlib import Path
from tempfile import mkdtemp
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from canvastekk_workflow_sdk.node_execution_request import NodeExecutionRequest
    from canvastekk_workflow_sdk.node_execution_response import NodeExecutionResponse

DOWNLOADS = "downloads"


def resolve_output_location(run_id: str, node_id: str, *, server: bool = False) -> tuple[Path, Path]:
    base = Path(os.environ.get("CANVASTEKK_OUTPUT_DIR") or "/tmp")
    if server:
        for value in (run_id, node_id):
            if not re.fullmatch(r"[A-Za-z0-9._-]+", value) or ".." in value or value.strip(".") != value:
                raise ValueError("Unsafe execution directory identifier")
    return base, base / run_id / node_id


class ServerOutput:
    def __init__(self, request: NodeExecutionRequest) -> None:
        self.request = request
        base, self.output_dir = resolve_output_location(request.run_id, request.node_id, server=True)
        self.base = base.resolve()
        self.node_dir = self.base / self.output_dir.relative_to(base)
        self.custom = self.base != Path("/tmp").resolve()
        self.attempt_dir: Path | None = None

    def _check(self, path: Path) -> None:
        if path == self.base or not path.is_relative_to(self.base) or path.resolve() != path:
            raise ValueError("Unsafe execution directory")

    def prepare_node_dir(self) -> Path:
        # Even an output-only node keeps its parent occupied until it finishes.
        self.downloads_dir()
        return self.output_dir

    def downloads_dir(self) -> Path:
        if self.attempt_dir is None:
            parent = self.node_dir / DOWNLOADS
            # Another attempt may prune the empty parent just before mkdtemp.
            for retry in range(3):
                self._check(parent)
                try:
                    parent.mkdir(parents=True, exist_ok=True)
                    self.attempt_dir = Path(mkdtemp(dir=parent))
                    break
                except FileNotFoundError:
                    if retry == 2:
                        raise
        assert self.attempt_dir is not None
        return self.attempt_dir

    def keeps_downloads(
        self, response: NodeExecutionResponse, file_fields: list[str], uploaded_fields: set[str]
    ) -> bool:
        if not self.custom or self.attempt_dir is None or response.status != "pass":
            return False
        for name in file_fields:
            if name in uploaded_fields:
                continue
            value = (response.outputs or {}).get(name)
            for path in value if isinstance(value, list) else [value]:
                if isinstance(path, str):
                    with suppress(OSError, RuntimeError, ValueError):
                        if (Path(os.path.abspath(path)).is_relative_to(self.attempt_dir)
                                or Path(path).resolve().is_relative_to(self.attempt_dir)):
                            return True
        return False

    def cleanup(self, *, whole_node: bool = False, keep_downloads: bool = False) -> None:
        if self.attempt_dir is None or keep_downloads:
            return
        with suppress(OSError, RuntimeError, ValueError):
            if whole_node and not self.custom:
                self._check(self.node_dir)
                shutil.rmtree(self.node_dir)
            else:
                self._check(self.attempt_dir)
                shutil.rmtree(self.attempt_dir)

        for parent in (self.node_dir / DOWNLOADS, self.node_dir, self.node_dir.parent):
            with suppress(OSError, RuntimeError, ValueError):
                self._check(parent)
                parent.rmdir()


server_output: ContextVar[ServerOutput | None] = ContextVar("canvastekk_server_output", default=None)
