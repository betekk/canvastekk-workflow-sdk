"""Run-directory retention through the HTTP execution endpoint."""

import asyncio
import shutil
import threading
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient

from canvastekk_workflow_sdk import (
    NodeExecutionContext,
    NodeExecutionRequest,
    WorkflowNodeBase,
    WorkflowNodeManifest,
    create_workflow_node_app,
)
from canvastekk_workflow_sdk._output_storage import ServerOutput


class FilesNode(WorkflowNodeBase):
    manifest = WorkflowNodeManifest(
        slug="files",
        name="Files",
        version="1.0.0",
        description="Writes input and output files",
        input_schema={
            "type": "object",
            "properties": {"source": {"type": "string", "format": "file"}},
        },
        output_schema={
            "type": "object",
            "properties": {"result": {"type": "string", "format": "file"}},
        },
    )

    def _download_one(self, field_name, url, context):
        path = context.downloads_dir / "input"
        path.write_text("input")
        return path

    def execute(self, inputs, context: NodeExecutionContext):
        output = context.output_dir / "result"
        output.write_text("output")
        if inputs.get("fail"):
            raise RuntimeError("execution failed")
        return {"result": inputs["source"] if inputs.get("pass_through") else str(output)}


def payload(run_id="run", node_id="node", **inputs):
    return {
        "run_id": run_id,
        "node_id": node_id,
        "inputs": {"source": "https://example.com/input", **inputs},
    }


@pytest.mark.parametrize("base_mode", ["custom", "unset", "/tmp", "alias"])
@pytest.mark.parametrize("fail", [False, True])
def test_server_removes_downloads_and_keeps_custom_outputs(tmp_path, monkeypatch, base_mode, fail):
    custom = base_mode == "custom"
    base = tmp_path if custom else Path("/tmp")
    if base_mode == "alias":
        alias = tmp_path / "alias"
        alias.symlink_to(base, target_is_directory=True)
        monkeypatch.setenv("CANVASTEKK_OUTPUT_DIR", str(alias))
    elif base_mode != "unset":
        monkeypatch.setenv("CANVASTEKK_OUTPUT_DIR", str(base))
    else:
        monkeypatch.delenv("CANVASTEKK_OUTPUT_DIR", raising=False)
    run_id = f"sdk-cleanup-{uuid4()}"
    node_dir = base / run_id / "node"
    cache = tmp_path / "models" / "cache"
    cache.parent.mkdir()
    cache.write_text("shared")
    try:
        response = TestClient(create_workflow_node_app(FilesNode())).post(
            "/execute", json=payload(run_id, fail=fail)
        )
        assert response.json()["status"] == ("fail" if fail else "pass")
        assert not (node_dir / "downloads").exists()
        assert (node_dir / "result").exists() == custom
        assert cache.read_text() == "shared"
    finally:
        shutil.rmtree(base / run_id, ignore_errors=True)


@pytest.mark.parametrize("uploaded", [False, True])
def test_pass_through_and_upload_order(tmp_path, monkeypatch, uploaded):
    monkeypatch.setenv("CANVASTEKK_OUTPUT_DIR", str(tmp_path))
    seen = []

    def upload(response, _targets, fields):
        assert fields == ["result"]
        seen.append(Path(response.outputs["result"]).read_text())

    monkeypatch.setattr("canvastekk_workflow_sdk.workflow_node_app._upload_outputs_to_s3", upload)
    body = payload(pass_through=True)
    if uploaded:
        body["output_upload_url"] = {"result": "mocked upload target"}
    client = TestClient(create_workflow_node_app(FilesNode()))
    response = client.post("/execute", json=body)
    assert response.json()["status"] == "pass"
    assert seen == (["input"] if uploaded else [])
    result = Path(response.json()["outputs"]["result"])
    assert result.exists() == (not uploaded)
    assert result.parent.parent == tmp_path / "run/node/downloads"
    # A sequential retry can remove its own inputs without touching this attempt.
    assert client.post("/execute", json=payload()).json()["status"] == "pass"
    assert result.exists() == (not uploaded)
    assert (tmp_path / "run/node/result").read_text() == "output"


def test_raised_run_prunes_empty_directories(tmp_path, monkeypatch):
    class RaisingNode(FilesNode):
        def run(self, request):
            context = NodeExecutionContext(request)
            (context.downloads_dir / "input").write_text("input")
            raise RuntimeError("escaped run")

    monkeypatch.setenv("CANVASTEKK_OUTPUT_DIR", str(tmp_path))
    client = TestClient(create_workflow_node_app(RaisingNode()), raise_server_exceptions=False)
    assert client.post("/execute", json=payload()).status_code == 500
    assert not (tmp_path / "run").exists()
    assert tmp_path.is_dir()


def test_explicit_output_dir_is_not_cleaned(tmp_path, monkeypatch):
    class ExplicitNode(FilesNode):
        def run(self, request):
            context = NodeExecutionContext(request, output_dir=tmp_path / "run/node")
            (context.downloads_dir / "input").write_text("caller-owned")
            raise RuntimeError("escaped run")

    monkeypatch.setenv("CANVASTEKK_OUTPUT_DIR", str(tmp_path))
    client = TestClient(create_workflow_node_app(ExplicitNode()), raise_server_exceptions=False)
    assert client.post("/execute", json=payload()).status_code == 500
    assert (tmp_path / "run/node/downloads/input").read_text() == "caller-owned"


@pytest.mark.parametrize("bad_id", ["", ".", "..", "/tmp", "a/b", "a\\b"])
def test_request_ids_keep_existing_validation(tmp_path, monkeypatch, bad_id):
    monkeypatch.setenv("CANVASTEKK_OUTPUT_DIR", str(tmp_path))
    client = TestClient(create_workflow_node_app(FilesNode()))
    assert client.post("/execute", json=payload(run_id=bad_id)).status_code == 422
    assert client.post("/execute", json=payload(node_id=bad_id)).status_code == 422
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("link", ["run", "run/node", "run/node/downloads"])
def test_cleanup_never_traverses_directory_symlinks(tmp_path, monkeypatch, link):
    base, outside = tmp_path / "base", tmp_path / "outside"
    outside.mkdir()
    sentinel = outside / "keep"
    sentinel.write_text("outside")
    (base / link).parent.mkdir(parents=True)
    (base / link).symlink_to(outside, target_is_directory=True)
    monkeypatch.setenv("CANVASTEKK_OUTPUT_DIR", str(base))
    client = TestClient(create_workflow_node_app(FilesNode()), raise_server_exceptions=False)
    response = client.post("/execute", json=payload())
    assert response.status_code == 500 or response.json()["status"] == "fail"
    assert (base / link).is_symlink()
    assert list(outside.iterdir()) == [sentinel]


def test_cleanup_leaves_symlink_target_inside_attempt_alone(tmp_path, monkeypatch):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "keep").write_text("shared")

    class LinkedNode(FilesNode):
        def execute(self, inputs, context):
            (context.downloads_dir / "link").symlink_to(outside, target_is_directory=True)
            return super().execute(inputs, context)

    monkeypatch.setenv("CANVASTEKK_OUTPUT_DIR", str(tmp_path))
    response = TestClient(create_workflow_node_app(LinkedNode())).post("/execute", json=payload())
    assert response.json()["status"] == "pass"
    assert not (tmp_path / "run/node/downloads").exists()
    assert (outside / "keep").read_text() == "shared"


def test_attempt_cleanup_leaves_output_only_siblings_directory(tmp_path, monkeypatch):
    monkeypatch.setenv("CANVASTEKK_OUTPUT_DIR", str(tmp_path))
    first, second = (ServerOutput(NodeExecutionRequest(**payload())) for _ in range(2))
    first.prepare_node_dir()
    output_dir = second.prepare_node_dir()
    first.cleanup()
    assert output_dir.is_dir()
    second.cleanup()
    assert not output_dir.exists()


@pytest.mark.asyncio
@pytest.mark.parametrize(("custom", "timeout"), [(True, True), (False, True), (True, False)])
@pytest.mark.parametrize("old_first", [True, False])
async def test_overlapping_attempts_in_both_finish_orders(tmp_path, monkeypatch, custom, timeout, old_first):
    releases = {name: threading.Event() for name in ("old", "retry")}
    started = {name: threading.Event() for name in releases}
    cleaned = threading.Event()
    missing = threading.Event()
    paths = {}
    late_errors = []
    loop = asyncio.get_running_loop()
    previous_handler = loop.get_exception_handler()
    loop.set_exception_handler(lambda _loop, error: late_errors.append(error))
    cleanup = ServerOutput.cleanup

    def record_cleanup(output, **kwargs):
        cleanup(output, **kwargs)
        if output.request.inputs["attempt"] == "old":
            cleaned.set()

    class SlowNode(FilesNode):
        manifest = FilesNode.manifest.model_copy(update={"timeout_seconds": 1 if timeout else 30})

        def run(self, request):
            attempt = request.inputs["attempt"]
            context = NodeExecutionContext(request)
            path = context.downloads_dir / "input"
            path.write_text(attempt)
            paths[attempt] = path
            started[attempt].set()
            assert releases[attempt].wait(5)
            # The /tmp retry finishing first deletes the old input. Read it
            # here so the late FileNotFoundError escapes run() to the adapter.
            try:
                assert path.read_text() == attempt
            except FileNotFoundError:
                missing.set()
                raise
            return super().run(request)

    base = tmp_path if custom else Path("/tmp")
    run_id = f"sdk-cleanup-{uuid4()}"
    monkeypatch.setattr(ServerOutput, "cleanup", record_cleanup)
    monkeypatch.setenv("CANVASTEKK_OUTPUT_DIR", str(base))
    try:
        app = create_workflow_node_app(SlowNode())
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            old = asyncio.create_task(client.post("/execute", json=payload(run_id, attempt="old")))
            assert await asyncio.to_thread(started["old"].wait, 3)
            if timeout:
                assert (await old).status_code == 408
            assert paths["old"].read_text() == "old"
            retry = asyncio.create_task(client.post("/execute", json=payload(run_id, attempt="retry")))
            assert await asyncio.to_thread(started["retry"].wait, 3)
            assert paths["old"].parent != paths["retry"].parent
            if old_first:
                releases["old"].set()
                assert await asyncio.to_thread(cleaned.wait, 3)
                assert not paths["old"].exists()
                assert paths["retry"].read_text() == "retry"
            releases["retry"].set()
            assert (await retry).json()["status"] == "pass"
            if not old_first:
                assert paths["old"].exists() == custom
                releases["old"].set()
                assert await asyncio.to_thread(cleaned.wait, 3)
            if not timeout:
                assert (await old).json()["status"] == "pass"
            assert not paths["old"].exists()
            assert not paths["retry"].exists()
            assert missing.is_set() == (not custom and not old_first)
            assert not late_errors
    finally:
        for release in releases.values():
            release.set()
        loop.set_exception_handler(previous_handler)
        shutil.rmtree(base / run_id, ignore_errors=True)


@pytest.mark.asyncio
async def test_queued_node_does_not_start_after_timeout(tmp_path, monkeypatch):
    release = threading.Event()
    calls = []

    class QueuedNode(FilesNode):
        manifest = FilesNode.manifest.model_copy(update={"timeout_seconds": 1})

        def run(self, request):
            calls.append(request)
            return super().run(request)

    monkeypatch.setenv("CANVASTEKK_OUTPUT_DIR", str(tmp_path))
    loop = asyncio.get_running_loop()
    app = create_workflow_node_app(QueuedNode())
    with ThreadPoolExecutor(max_workers=1) as executor:
        with monkeypatch.context() as patch:
            patch.setattr(loop, "_default_executor", executor)
            blocker = loop.run_in_executor(None, release.wait)
            try:
                async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
                    assert (await client.post("/execute", json=payload())).status_code == 408
            finally:
                release.set()
            await blocker
            await asyncio.to_thread(lambda: None)  # Behind the expired node in the executor queue.
    assert not calls
    assert not (tmp_path / "run").exists()


@pytest.mark.asyncio
async def test_cancelled_request_waits_for_upload_to_release_source(tmp_path, monkeypatch):
    monkeypatch.setenv("CANVASTEKK_OUTPUT_DIR", str(tmp_path))
    uploading, release, cleaned = (threading.Event() for _ in range(3))
    sources = []
    cleanup = ServerOutput.cleanup

    def upload(response, _targets, _fields):
        source = Path(response.outputs["result"])
        sources.append(source)
        uploading.set()
        assert release.wait(5)
        assert source.read_text() == "input"

    def record_cleanup(output, **kwargs):
        cleanup(output, **kwargs)
        cleaned.set()

    monkeypatch.setattr("canvastekk_workflow_sdk.workflow_node_app._upload_outputs_to_s3", upload)
    monkeypatch.setattr(ServerOutput, "cleanup", record_cleanup)
    app = create_workflow_node_app(FilesNode())
    body = {**payload(pass_through=True), "output_upload_url": {"result": "mocked upload target"}}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        request_task = asyncio.create_task(client.post("/execute", json=body))
        try:
            assert await asyncio.to_thread(uploading.wait, 3)
            request_task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await request_task
            assert sources[0].exists()
            assert not cleaned.is_set()
        finally:
            release.set()
        assert await asyncio.to_thread(cleaned.wait, 3)
        assert not sources[0].exists()


def _is_cleanup_job(fn):
    return isinstance(fn, partial) and bool(fn.args) and getattr(fn.args[0], "__func__", None) is ServerOutput.cleanup


@pytest.mark.asyncio
async def test_request_cancelled_while_cleanup_is_queued(tmp_path, monkeypatch):
    monkeypatch.setenv("CANVASTEKK_OUTPUT_DIR", str(tmp_path))
    queued, cleaned = asyncio.Event(), asyncio.Event()
    release = threading.Event()
    loop = asyncio.get_running_loop()
    run_in_executor = loop.run_in_executor
    app = create_workflow_node_app(FilesNode())
    transport = httpx.ASGITransport(app=app)

    with ThreadPoolExecutor(max_workers=1) as cleanup_executor:
        blocker = run_in_executor(cleanup_executor, release.wait)

        def queue_cleanup(executor, fn, *args):
            if _is_cleanup_job(fn):
                job = run_in_executor(cleanup_executor, fn, *args)
                job.add_done_callback(lambda _: cleaned.set())
                queued.set()
                return job
            return run_in_executor(executor, fn, *args)

        monkeypatch.setattr(loop, "run_in_executor", queue_cleanup)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            task = asyncio.create_task(client.post("/execute", json=payload()))
            try:
                await asyncio.wait_for(queued.wait(), 3)
                task.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await task
                assert (tmp_path / "run/node/downloads").is_dir()
            finally:
                release.set()
            await blocker
            await asyncio.wait_for(cleaned.wait(), 3)
    assert not (tmp_path / "run/node/downloads").exists()


@pytest.mark.asyncio
@pytest.mark.parametrize("fail", [False, True])
async def test_executor_refusal_does_not_replace_execution_outcome(tmp_path, monkeypatch, fail):
    monkeypatch.setenv("CANVASTEKK_OUTPUT_DIR", str(tmp_path))
    loop = asyncio.get_running_loop()
    run_in_executor = loop.run_in_executor
    original_error = ValueError("original execution error")
    refused = []

    class Node(FilesNode):
        def run(self, request):
            response = super().run(request)
            if fail:
                raise original_error
            return response

    def refuse_cleanup(executor, fn, *args):
        if _is_cleanup_job(fn):
            refused.append(True)
            raise RuntimeError("cannot schedule new futures after shutdown")
        return run_in_executor(executor, fn, *args)

    monkeypatch.setattr(loop, "run_in_executor", refuse_cleanup)
    transport = httpx.ASGITransport(app=create_workflow_node_app(Node()))
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        if fail:
            with pytest.raises(ValueError) as error:
                await client.post("/execute", json=payload())
            assert error.value is original_error
        else:
            assert (await client.post("/execute", json=payload())).json()["status"] == "pass"
    assert refused == [True]
