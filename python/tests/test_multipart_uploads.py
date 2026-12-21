"""Multipart session uploads — DA-2886.

Covers the AC paths: session handshake (request model), both target
shapes at the parse boundary, the legacy-target fail-loud contract
(DA-3340), and the multipart machinery ported from
canvastekk-workflow-nodes (happy / failure / resume).
"""

from __future__ import annotations

from typing import Any

import httpx
import pytest

from canvastekk_workflow_sdk import NodeOutputUploadSession
from canvastekk_workflow_sdk.cds_multipart_upload import upload_via_cds_multipart_session
from canvastekk_workflow_sdk.exceptions import NodeIOError
from canvastekk_workflow_sdk.node_execution_request import NodeExecutionRequest
from canvastekk_workflow_sdk.node_output_uploads import NodeOutputS3PresignedUploader


def _session(**overrides: Any) -> NodeOutputUploadSession:
    fields = {
        "session_token": "tok-1",
        "initiate_url": "https://engine/sessions/tok-1/initiate",
        "complete_url": "https://engine/sessions/tok-1/complete",
        "abort_url": "https://engine/sessions/tok-1/abort",
        "status_url": "https://engine/sessions/tok-1/status",
    }
    fields.update(overrides)
    return NodeOutputUploadSession(**fields)


class TestSessionHandshake:
    def test_mixed_targets_validate(self):
        sess = _session()
        req = NodeExecutionRequest(
            run_id="r1",
            node_id="n1",
            node_inputs={},
            output_upload_url={"legacy": "https://presigned", "modern": sess.model_dump()},
        )
        assert req.output_upload_url["legacy"] == "https://presigned"
        assert isinstance(req.output_upload_url["modern"], NodeOutputUploadSession)
        assert sess.kind == "multipart-upload-session"

    def test_capability_descriptor_validates(self):
        sess = _session(kind="multipart-upload-capability")
        req = NodeExecutionRequest(
            run_id="r1",
            node_id="n1",
            node_inputs={},
            output_upload_url={"modern": sess.model_dump()},
        )
        target = req.output_upload_url["modern"]
        assert isinstance(target, NodeOutputUploadSession)
        assert target.kind == "multipart-upload-capability"

    def test_scalar_suffixes_descriptor_validates(self):
        """engine#2100: a multi-format scalar descriptor carries its advertised extensions."""
        sess = _session(scalar_suffixes=[".las", ".laz"])
        assert sess.scalar_suffixes == [".las", ".laz"]
        assert _session().scalar_suffixes is None

    def test_unknown_descriptor_kind_rejects(self):
        with pytest.raises(Exception):
            _session(kind="multipart-upload-unknown")

    def test_plain_string_only_still_validates(self):
        req = NodeExecutionRequest(
            run_id="r1",
            node_id="n1",
            node_inputs={},
            output_upload_url={"out": "https://presigned"},
        )
        assert req.output_upload_url == {"out": "https://presigned"}

    def test_malformed_session_dict_rejects(self):
        with pytest.raises(Exception):
            NodeExecutionRequest(
                run_id="r1",
                node_id="n1",
                node_inputs={},
                output_upload_url={"out": {"kind": "multipart-upload-session"}},
            )


class TestDegradation:
    def test_string_target_raises_node_io_error(self, tmp_path, monkeypatch):
        """Legacy string target → NodeIOError; the multipart client is never
        invoked (fail-loud, no silent fallback — DA-3340)."""
        f = tmp_path / "out.bin"
        f.write_bytes(b"data")

        def _fail(*args: Any, **kwargs: Any) -> None:
            raise AssertionError("multipart client must not run for a legacy target")

        monkeypatch.setattr("canvastekk_workflow_sdk.cds_multipart_upload.upload_via_cds_multipart_session", _fail)
        with pytest.raises(NodeIOError) as excinfo:
            NodeOutputS3PresignedUploader().upload_file(str(f), "https://presigned")
        assert str(excinfo.value) == "engine sent deprecated presigned target — upgrade the engine"

    def test_session_target_takes_multipart_path(self, tmp_path, monkeypatch):
        """New SDK + new engine: initiate → part PUTs → complete."""
        f = tmp_path / "out.bin"
        f.write_bytes(b"x" * 10)
        sess = _session()
        seen: dict[str, Any] = {}

        def handler(request: httpx.Request) -> httpx.Response:
            if request.url.host == "s3":
                seen["part-put"] = request
                return httpx.Response(200, headers={"ETag": '"e"'})
            seen[request.url.path] = request
            if request.url.path.endswith("/initiate"):
                return httpx.Response(
                    200,
                    json={
                        "upload_id": "uid-1",
                        "part_size": 4,
                        "part_urls": [
                            "https://s3/part1",
                            "https://s3/part2",
                            "https://s3/part3",
                        ],
                    },
                )
            if request.url.path.endswith("/complete"):
                return httpx.Response(200)
            raise AssertionError(f"unexpected control call: {request.url}")

        real_client = httpx.Client

        def _client_factory(**kwargs: Any) -> httpx.Client:
            return real_client(transport=httpx.MockTransport(handler), **kwargs)

        monkeypatch.setattr(httpx, "Client", _client_factory)
        upload_via_cds_multipart_session(sess, str(f))
        assert any(p.endswith("/initiate") for p in seen)
        assert any(p.endswith("/complete") for p in seen)
        assert seen["part-put"]


class TestMachinery:
    def _wire(self, monkeypatch, handler):
        real_client = httpx.Client

        def _client_factory(**kwargs: Any) -> httpx.Client:
            return real_client(transport=httpx.MockTransport(handler), **kwargs)

        monkeypatch.setattr(httpx, "Client", _client_factory)

    def test_happy_path_no_unsigned_headers_and_sorted_complete(self, tmp_path, monkeypatch):
        f = tmp_path / "big.bin"
        payload = bytes(range(256)) * 2
        f.write_bytes(payload)
        part_puts: list[tuple[str, dict[str, str]]] = []
        complete_bodies: list[dict] = []

        def handler(request: httpx.Request) -> httpx.Response:
            path = request.url.path
            if path.endswith("/initiate"):
                return httpx.Response(
                    200,
                    json={
                        "upload_id": "uid-h",
                        "part_size": 256,
                        "part_urls": ["https://s3/p1", "https://s3/p2"],
                    },
                )
            if request.url.host == "s3":
                body = request.read()
                part_puts.append((str(request.url), dict(request.headers)))
                assert request.headers["Content-Length"] == str(len(body))
                assert "Content-MD5" not in request.headers
                return httpx.Response(200, headers={"ETag": f'"etag-{len(body)}"'})
            if path.endswith("/complete"):
                import json as _json

                complete_bodies.append(_json.loads(request.read()))
                return httpx.Response(200)
            raise AssertionError(f"unexpected call: {request.url}")

        self._wire(monkeypatch, handler)
        upload_via_cds_multipart_session(_session(), str(f), max_parallel_parts=1)

        assert len(part_puts) == 2
        assert [b["part_number"] for b in complete_bodies[0]["parts"]] == [1, 2]
        assert complete_bodies[0]["upload_id"] == "uid-h"

    def test_part_failure_after_retries_aborts_and_reraises(self, tmp_path, monkeypatch):
        f = tmp_path / "big.bin"
        f.write_bytes(b"z" * 8)
        aborted: list[dict] = []

        def handler(request: httpx.Request) -> httpx.Response:
            path = request.url.path
            if path.endswith("/initiate"):
                return httpx.Response(
                    200,
                    json={
                        "upload_id": "uid-f",
                        "part_size": 4,
                        "part_urls": ["https://s3/ok", "https://s3/bad"],
                    },
                )
            if str(request.url) == "https://s3/ok":
                return httpx.Response(200, headers={"ETag": '"e1"'})
            if str(request.url) == "https://s3/bad":
                return httpx.Response(500, text="boom")
            if path.endswith("/status"):
                return httpx.Response(
                    200,
                    json={
                        "upload_id": "uid-f",
                        "uploaded_parts": [{"part_number": 1, "etag": "e1"}],
                    },
                )
            if path.endswith("/abort"):
                aborted.append("called")
                return httpx.Response(200)
            if path.endswith("/complete"):
                raise AssertionError("complete must not be reached")
            raise AssertionError(f"unexpected call: {request.url}")

        self._wire(monkeypatch, handler)
        with pytest.raises(Exception):
            upload_via_cds_multipart_session(
                _session(),
                str(f),
                max_parallel_parts=1,
                retry_attempts=1,
                resume_attempts=1,
            )
        assert aborted == ["called"]

    def test_resume_adopt_server_truth_then_complete(self, tmp_path, monkeypatch):
        f = tmp_path / "big.bin"
        f.write_bytes(b"q" * 8)
        complete_bodies: list[dict] = []
        bad_part_attempts = {"n": 0}

        def handler(request: httpx.Request) -> httpx.Response:
            path = request.url.path
            if path.endswith("/initiate"):
                return httpx.Response(
                    200,
                    json={
                        "upload_id": "uid-r",
                        "part_size": 4,
                        "part_urls": ["https://s3/r1", "https://s3/r2"],
                    },
                )
            if str(request.url) == "https://s3/r1":
                bad_part_attempts["n"] += 1
                if bad_part_attempts["n"] <= 1:
                    return httpx.Response(500, text="transient")
                raise AssertionError("part 1 re-uploaded despite server truth")
            if str(request.url) == "https://s3/r2":
                return httpx.Response(200, headers={"ETag": '"e2"'})
            if path.endswith("/status"):
                return httpx.Response(
                    200,
                    json={
                        "upload_id": "uid-r",
                        "uploaded_parts": [{"part_number": 1, "etag": "server-e1"}],
                    },
                )
            if path.endswith("/complete"):
                import json as _json

                complete_bodies.append(_json.loads(request.read()))
                return httpx.Response(200)
            raise AssertionError(f"unexpected call: {request.url}")

        self._wire(monkeypatch, handler)
        upload_via_cds_multipart_session(
            _session(),
            str(f),
            max_parallel_parts=1,
            retry_attempts=1,
            resume_attempts=1,
        )
        parts = complete_bodies[0]["parts"]
        assert parts == [
            {"part_number": 1, "etag": "server-e1"},
            {"part_number": 2, "etag": "e2"},
        ]

    def test_capability_single_status_complete_and_replay(self, tmp_path, monkeypatch):
        """Capability status carries upload_id; replay initiates again without a legacy 409."""
        f = tmp_path / "big.bin"
        f.write_bytes(b"c" * 8)
        sess = _session(kind="multipart-upload-capability")
        status_urls: list[str] = []
        complete_bodies: list[dict] = []
        initiate_calls = 0
        part_one_attempts = 0

        def handler(request: httpx.Request) -> httpx.Response:
            nonlocal initiate_calls, part_one_attempts
            path = request.url.path
            if path.endswith("/initiate"):
                initiate_calls += 1
                return httpx.Response(
                    200,
                    json={
                        "upload_id": "uid-c",
                        "part_size": 4,
                        "part_urls": ["https://s3/c1", "https://s3/c2"],
                    },
                )
            if str(request.url) == "https://s3/c1":
                part_one_attempts += 1
                if part_one_attempts == 1:
                    return httpx.Response(500, text="response lost")
                return httpx.Response(200, headers={"ETag": '"e1"'})
            if str(request.url) == "https://s3/c2":
                return httpx.Response(200, headers={"ETag": '"e2"'})
            if path.endswith("/status"):
                status_urls.append(str(request.url))
                return httpx.Response(
                    200,
                    json={"upload_id": "uid-c", "uploaded_parts": [{"part_number": 1, "etag": "server-e1"}]},
                )
            if path.endswith("/complete"):
                import json as _json

                complete_bodies.append(_json.loads(request.read()))
                return httpx.Response(200)
            raise AssertionError(f"unexpected call: {request.url}")

        self._wire(monkeypatch, handler)
        for _ in range(2):
            upload_via_cds_multipart_session(
                sess,
                str(f),
                max_parallel_parts=1,
                retry_attempts=1,
                resume_attempts=1,
            )

        assert initiate_calls == 2
        assert status_urls == ["https://engine/sessions/tok-1/status?upload_id=uid-c"]
        assert len(complete_bodies) == 2
        assert all("element" not in body for body in complete_bodies)
        assert complete_bodies[0]["parts"] == [
            {"part_number": 1, "etag": "server-e1"},
            {"part_number": 2, "etag": "e2"},
        ]

    @pytest.mark.parametrize("kind", ["multipart-upload-session", "multipart-upload-capability"])
    def test_array_complete_contract_by_kind(self, tmp_path, monkeypatch, kind):
        """Only capability arrays add element to complete; initiation stays shared."""
        f = tmp_path / "big.bin"
        f.write_bytes(b"a" * 8)
        sess = _session(kind=kind, array=True)
        element = {"index": 3, "suffix": ".frag"}
        initiate_bodies: list[dict] = []
        complete_bodies: list[dict] = []

        def handler(request: httpx.Request) -> httpx.Response:
            path = request.url.path
            if path.endswith("/initiate"):
                import json as _json

                initiate_bodies.append(_json.loads(request.read()))
                return httpx.Response(
                    200,
                    json={
                        "upload_id": "uid-array",
                        "part_size": 4,
                        "part_urls": ["https://s3/p1", "https://s3/p2"],
                    },
                )
            if request.url.host == "s3":
                etag = request.url.path.rsplit("/", 1)[-1]
                return httpx.Response(200, headers={"ETag": f'"{etag}"'})
            if path.endswith("/complete"):
                import json as _json

                complete_bodies.append(_json.loads(request.read()))
                return httpx.Response(200)
            raise AssertionError(f"unexpected call: {request.url}")

        self._wire(monkeypatch, handler)
        upload_via_cds_multipart_session(sess, str(f), element=element, max_parallel_parts=1)

        assert initiate_bodies == [{"size": 8, "content_type": "application/octet-stream", "element": element}]
        expected = {
            "upload_id": "uid-array",
            "parts": [
                {"part_number": 1, "etag": "p1"},
                {"part_number": 2, "etag": "p2"},
            ],
        }
        if kind == "multipart-upload-capability":
            expected["element"] = element
        assert complete_bodies == [expected]

    @pytest.mark.parametrize("kind", ["multipart-upload-session", "multipart-upload-capability"])
    def test_array_status_and_abort_contract_by_kind(self, tmp_path, monkeypatch, kind):
        """Capability arrays carry element + upload_id; legacy arrays keep bare status/abort."""
        f = tmp_path / "big.bin"
        f.write_bytes(b"x" * 8)
        sess = _session(kind=kind, array=True)
        element = {"index": 3, "suffix": ".frag"}
        status_queries: list[str] = []
        abort_bodies: list[dict] = []

        def handler(request: httpx.Request) -> httpx.Response:
            path = request.url.path
            if path.endswith("/initiate"):
                return httpx.Response(
                    200,
                    json={
                        "upload_id": "uid-abort",
                        "part_size": 4,
                        "part_urls": ["https://s3/bad", "https://s3/ok"],
                    },
                )
            if str(request.url) == "https://s3/bad":
                return httpx.Response(500, text="part boom")
            if str(request.url) == "https://s3/ok":
                return httpx.Response(200, headers={"ETag": '"e2"'})
            if path.endswith("/status"):
                status_queries.append(request.url.query.decode())
                return httpx.Response(200, json={"upload_id": "uid-abort", "uploaded_parts": []})
            if path.endswith("/abort"):
                import json as _json

                abort_bodies.append(_json.loads(request.read()))
                return httpx.Response(200)
            if path.endswith("/complete"):
                raise AssertionError("complete must not be reached")
            raise AssertionError(f"unexpected call: {request.url}")

        self._wire(monkeypatch, handler)
        with pytest.raises(NodeIOError, match="S3 PUT failed"):
            upload_via_cds_multipart_session(
                sess,
                str(f),
                element=element,
                max_parallel_parts=1,
                retry_attempts=1,
                resume_attempts=1,
            )

        expected_query = "upload_id=uid-abort&index=3&suffix=.frag" if kind.endswith("capability") else ""
        assert status_queries == [expected_query]
        expected_abort = {"upload_id": "uid-abort"}
        if kind == "multipart-upload-capability":
            expected_abort["element"] = element
        assert abort_bodies == [expected_abort]

    @pytest.mark.parametrize("kind", ["multipart-upload-session", "multipart-upload-capability"])
    def test_scalar_suffix_status_and_abort_contract_by_kind(self, tmp_path, monkeypatch, kind):
        """A capability repeats the scalar suffix on status and abort; a session does not."""
        f = tmp_path / "big.bin"
        f.write_bytes(b"x" * 8)
        sess = _session(kind=kind, scalar_suffixes=[".las", ".laz"])
        initiate_bodies: list[dict] = []
        status_queries: list[str] = []
        abort_bodies: list[dict] = []

        def handler(request: httpx.Request) -> httpx.Response:
            path = request.url.path
            if path.endswith("/initiate"):
                import json as _json

                initiate_bodies.append(_json.loads(request.read()))
                return httpx.Response(
                    200,
                    json={"upload_id": "uid-suffix", "part_size": 4, "part_urls": ["https://s3/bad", "https://s3/ok"]},
                )
            if str(request.url) == "https://s3/bad":
                return httpx.Response(500, text="part boom")
            if str(request.url) == "https://s3/ok":
                return httpx.Response(200, headers={"ETag": '"e2"'})
            if path.endswith("/status"):
                status_queries.append(request.url.query.decode())
                return httpx.Response(200, json={"upload_id": "uid-suffix", "uploaded_parts": []})
            if path.endswith("/abort"):
                import json as _json

                abort_bodies.append(_json.loads(request.read()))
                return httpx.Response(200)
            raise AssertionError(f"unexpected call: {request.url}")

        self._wire(monkeypatch, handler)
        with pytest.raises(NodeIOError, match="S3 PUT failed"):
            upload_via_cds_multipart_session(
                sess, str(f), suffix=".laz", max_parallel_parts=1, retry_attempts=1, resume_attempts=1
            )

        assert initiate_bodies == [{"size": 8, "content_type": "application/octet-stream", "suffix": ".laz"}]
        capability = kind.endswith("capability")
        expected_query = "upload_id=uid-suffix&suffix=.laz" if capability else ""
        assert status_queries == [expected_query]
        expected_abort: dict = {"upload_id": "uid-suffix"}
        if capability:
            expected_abort["suffix"] = ".laz"
        assert abort_bodies == [expected_abort]

    def test_completion_returns_the_engine_s3_uri(self, tmp_path, monkeypatch):
        """The helper reports the key the engine answered with, and nothing for a body-less 200."""
        f = tmp_path / "a.laz"
        f.write_bytes(b"l" * 4)
        answer = {"s3_uri": "s3://bkt/runs/r1/u2/outputs/n1/d1/scan.laz"}
        replies = iter([httpx.Response(200, json=answer), httpx.Response(200)])

        def handler(request: httpx.Request) -> httpx.Response:
            path = request.url.path
            if path.endswith("/initiate"):
                return httpx.Response(200, json={"upload_id": "uid-1", "part_size": 4, "part_urls": ["https://s3/p1"]})
            if request.url.host == "s3":
                return httpx.Response(200, headers={"ETag": '"e1"'})
            if path.endswith("/complete"):
                return next(replies)
            raise AssertionError(f"unexpected call: {request.url}")

        self._wire(monkeypatch, handler)
        sess = _session(scalar_suffixes=[".las", ".laz"])
        assert upload_via_cds_multipart_session(sess, str(f), suffix=".laz") == answer["s3_uri"]
        assert upload_via_cds_multipart_session(sess, str(f), suffix=".laz") is None

    def test_status_upload_id_mismatch_aborts_and_reraises_original(self, tmp_path, monkeypatch):
        f = tmp_path / "big.bin"
        f.write_bytes(b"m" * 8)
        aborted: list[str] = []

        def handler(request: httpx.Request) -> httpx.Response:
            path = request.url.path
            if path.endswith("/initiate"):
                return httpx.Response(
                    200,
                    json={
                        "upload_id": "uid-real",
                        "part_size": 4,
                        "part_urls": ["https://s3/m1", "https://s3/m2"],
                    },
                )
            if request.url.host == "s3":
                return httpx.Response(500, text="part boom")
            if path.endswith("/status"):
                return httpx.Response(200, json={"upload_id": "uid-OTHER", "uploaded_parts": []})
            if path.endswith("/abort"):
                aborted.append("called")
                return httpx.Response(200)
            raise AssertionError(f"unexpected call: {request.url}")

        self._wire(monkeypatch, handler)
        with pytest.raises(NodeIOError) as exc_info:
            upload_via_cds_multipart_session(
                _session(),
                str(f),
                max_parallel_parts=1,
                retry_attempts=1,
                resume_attempts=1,
            )
        assert "S3 PUT failed for part 1" in str(exc_info.value)
        assert "upload_id mismatch" not in str(exc_info.value)
        assert aborted == ["called"]
