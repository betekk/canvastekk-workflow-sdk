"""Tests for output upload functionality (session-only targets since DA-3340)."""

import json
from pathlib import Path
from typing import Any
from unittest.mock import patch

import httpx
import pytest

from canvastekk_workflow_sdk.exceptions import NodeIOError
from canvastekk_workflow_sdk.node_execution_response import NodeExecutionResponse
from canvastekk_workflow_sdk.node_output_uploads import (
    NodeOutputS3PresignedUploader,
    NodeOutputUploader,
    NodeOutputUploadSession,
    get_default_node_output_uploader,
)

LEGACY_TARGET_MESSAGE = "engine sent deprecated presigned target — upgrade the engine"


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


class MockUploader(NodeOutputUploader):
    """Mock uploader for testing protocol compliance."""

    def __init__(self) -> None:
        self.uploaded: list[tuple[NodeExecutionResponse, dict[str, NodeOutputUploadSession], list[str]]] = []

    def upload_outputs(
        self,
        response: NodeExecutionResponse,
        upload_urls: dict[str, NodeOutputUploadSession],
        file_output_fields: list[str],
    ) -> None:
        self.uploaded.append((response, upload_urls, file_output_fields))


class TestOutputUploaderProtocol:
    """Tests for NodeOutputUploader protocol."""

    def test_protocol_is_runtime_checkable(self) -> None:
        """Test that NodeOutputUploader protocol is runtime checkable."""
        uploader = MockUploader()
        assert isinstance(uploader, NodeOutputUploader)

    def test_s3_uploader_implements_protocol(self) -> None:
        """Test that NodeOutputS3PresignedUploader implements NodeOutputUploader protocol."""
        uploader = NodeOutputS3PresignedUploader()
        assert isinstance(uploader, NodeOutputUploader)


class TestLegacyTargetRejection:
    """Fail-loud compliance: a legacy presigned-PUT string never uploads (DA-3340)."""

    def test_upload_file_rejects_legacy_string_target(self, tmp_path: Path) -> None:
        """A string target raises NodeIOError with the upgrade-the-engine message."""
        test_file = tmp_path / "out.bin"
        test_file.write_bytes(b"data")

        with pytest.raises(NodeIOError) as excinfo:
            NodeOutputS3PresignedUploader().upload_file(str(test_file), "https://example.com/presigned")

        assert str(excinfo.value) == LEGACY_TARGET_MESSAGE

    def test_upload_outputs_rejects_legacy_string_target(self, tmp_path: Path) -> None:
        """A legacy string in upload_urls fails upload_outputs before any upload."""
        test_file = tmp_path / "result.ply"
        test_file.write_bytes(b"ply data")
        response = NodeExecutionResponse.success(
            execution_id="exec-1",
            outputs={"result_path": str(test_file)},
            duration_ms=100,
        )

        with patch("canvastekk_workflow_sdk.cds_multipart_upload.upload_via_cds_multipart_session") as mock_session_upload:
            with pytest.raises(NodeIOError) as excinfo:
                NodeOutputS3PresignedUploader().upload_outputs(
                    response, {"result_path": "https://example.com/presigned"}, ["result_path"]
                )

        assert str(excinfo.value) == LEGACY_TARGET_MESSAGE
        mock_session_upload.assert_not_called()


class TestS3PresignedUploader:
    """Tests for NodeOutputS3PresignedUploader session-path behavior."""

    def test_upload_file_routes_session_target_to_multipart(self, tmp_path: Path) -> None:
        """A session target takes the multipart client (upload_via_cds_multipart_session)."""
        test_file = tmp_path / "result.ply"
        test_file.write_bytes(b"ply data")
        sess = _session()

        with patch("canvastekk_workflow_sdk.cds_multipart_upload.upload_via_cds_multipart_session") as mock_session_upload:
            NodeOutputS3PresignedUploader().upload_file(str(test_file), sess)

        mock_session_upload.assert_called_once_with(sess, str(test_file))

    def test_upload_outputs_with_valid_file_and_session(self, tmp_path: Path) -> None:
        """Test upload_outputs with a valid file and session target."""
        uploader = NodeOutputS3PresignedUploader()
        test_file = tmp_path / "result.ply"
        test_file.write_bytes(b"ply data")

        response = NodeExecutionResponse.success(
            execution_id="exec-1",
            outputs={"result_path": str(test_file), "summary": "done"},
            duration_ms=100,
        )
        upload_urls = {"result_path": _session()}
        file_output_fields = ["result_path"]

        with patch("canvastekk_workflow_sdk.cds_multipart_upload.upload_via_cds_multipart_session") as mock_session_upload:
            uploader.upload_outputs(response, upload_urls, file_output_fields)

        mock_session_upload.assert_called_once()
        assert mock_session_upload.call_args[0][1] == str(test_file)

    def test_upload_outputs_array_uploads_each_element_indexed(self, tmp_path: Path) -> None:
        """tracker#3969: list value + array session → one indexed upload per element."""
        uploader = NodeOutputS3PresignedUploader()
        files = []
        for name in ("a.las", "b.las", "c.zip"):
            f = tmp_path / name
            f.write_bytes(name.encode())
            files.append(f)

        response = NodeExecutionResponse.success(
            execution_id="exec-1",
            outputs={"buffers": [str(f) for f in files]},
            duration_ms=100,
        )
        upload_urls = {"buffers": _session(array=True)}
        file_output_fields = ["buffers"]

        with patch("canvastekk_workflow_sdk.cds_multipart_upload.upload_via_cds_multipart_session") as mock_session_upload:
            uploader.upload_outputs(response, upload_urls, file_output_fields)

        assert mock_session_upload.call_count == 3
        indexes = [c.kwargs["element"]["index"] for c in mock_session_upload.call_args_list]
        suffixes = [c.kwargs["element"]["suffix"] for c in mock_session_upload.call_args_list]
        assert indexes == [0, 1, 2]
        assert suffixes == [".las", ".las", ".zip"]
        assert [c.args[1] for c in mock_session_upload.call_args_list] == [str(f) for f in files]

    def test_upload_outputs_array_element_not_a_file_raises_with_index(self, tmp_path: Path) -> None:
        uploader = NodeOutputS3PresignedUploader()
        response = NodeExecutionResponse.success(
            execution_id="exec-1",
            outputs={"buffers": [str(tmp_path / "missing.las")]},
            duration_ms=100,
        )
        with pytest.raises(NodeIOError, match="element 0"):
            uploader.upload_outputs(response, {"buffers": _session(array=True)}, ["buffers"])

    def test_upload_outputs_array_element_not_a_string_raises_with_index(self) -> None:
        uploader = NodeOutputS3PresignedUploader()
        response = NodeExecutionResponse.success(
            execution_id="exec-1",
            outputs={"buffers": [42]},
            duration_ms=100,
        )
        with pytest.raises(NodeIOError, match="element 0"):
            uploader.upload_outputs(response, {"buffers": _session(array=True)}, ["buffers"])

    def test_upload_outputs_empty_array_is_noop(self) -> None:
        uploader = NodeOutputS3PresignedUploader()
        response = NodeExecutionResponse.success(
            execution_id="exec-1",
            outputs={"buffers": []},
            duration_ms=100,
        )
        with patch("canvastekk_workflow_sdk.cds_multipart_upload.upload_via_cds_multipart_session") as mock_session_upload:
            uploader.upload_outputs(response, {"buffers": _session(array=True)}, ["buffers"])
        mock_session_upload.assert_not_called()

    def test_upload_outputs_list_on_non_array_target_raises(self, tmp_path: Path) -> None:
        uploader = NodeOutputS3PresignedUploader()
        f = tmp_path / "a.las"
        f.write_bytes(b"x")
        response = NodeExecutionResponse.success(
            execution_id="exec-1",
            outputs={"buffers": [str(f)]},
            duration_ms=100,
        )
        with pytest.raises(NodeIOError, match="not an array session"):
            uploader.upload_outputs(response, {"buffers": _session()}, ["buffers"])

    def test_upload_file_element_index_gated_on_array_flag(self, tmp_path: Path) -> None:
        """element_index rides upload_via_cds_multipart_session only for array targets."""
        uploader = NodeOutputS3PresignedUploader()
        f = tmp_path / "a.las"
        f.write_bytes(b"x")
        with patch("canvastekk_workflow_sdk.cds_multipart_upload.upload_via_cds_multipart_session") as mock_session_upload:
            uploader.upload_file(str(f), _session(array=True), element_index=4)
            mock_session_upload.assert_called_once()
            assert mock_session_upload.call_args.kwargs["element"] == {"index": 4, "suffix": ".las"}

            uploader.upload_file(str(f), _session(), element_index=4)
            second = mock_session_upload.call_args_list[1]
            assert "element" not in second.kwargs

    def test_upload_outputs_raises_on_non_string_value(self) -> None:
        """A present non-string file-output value fails the node (DA-2337)."""
        uploader = NodeOutputS3PresignedUploader()
        response = NodeExecutionResponse.success(
            execution_id="exec-1",
            outputs={"result": 123, "summary": "done"},
            duration_ms=100,
        )
        upload_urls = {"result": _session()}
        file_output_fields = ["result"]

        with pytest.raises(NodeIOError) as excinfo:
            uploader.upload_outputs(response, upload_urls, file_output_fields)

        assert "Output field 'result'" in str(excinfo.value)
        assert "not a string" in str(excinfo.value)
        assert excinfo.value.path is None

    def test_upload_outputs_raises_on_nonexistent_file(self) -> None:
        """A present path that does not exist fails the node with path detail (DA-2337)."""
        uploader = NodeOutputS3PresignedUploader()
        response = NodeExecutionResponse.success(
            execution_id="exec-1",
            outputs={"result_path": "/nonexistent/file.ply", "summary": "done"},
            duration_ms=100,
        )
        upload_urls = {"result_path": _session()}
        file_output_fields = ["result_path"]

        with pytest.raises(NodeIOError) as excinfo:
            uploader.upload_outputs(response, upload_urls, file_output_fields)

        assert "Output field 'result_path' value is not a local file" in str(excinfo.value)
        assert excinfo.value.path == "/nonexistent/file.ply"

    def test_upload_outputs_raises_on_directory_value(self, tmp_path: Path) -> None:
        """A directory path is not a file — fails like a missing path (DA-2337)."""
        uploader = NodeOutputS3PresignedUploader()
        response = NodeExecutionResponse.success(
            execution_id="exec-1",
            outputs={"result_path": str(tmp_path), "summary": "done"},
            duration_ms=100,
        )
        upload_urls = {"result_path": _session()}
        file_output_fields = ["result_path"]

        with pytest.raises(NodeIOError) as excinfo:
            uploader.upload_outputs(response, upload_urls, file_output_fields)

        assert "not a local file" in str(excinfo.value)
        assert excinfo.value.path == str(tmp_path)

    def test_upload_outputs_skips_absent_output_field(self) -> None:
        """An omitted file-output field is skipped, not failed (DA-2337)."""
        uploader = NodeOutputS3PresignedUploader()
        response = NodeExecutionResponse.success(
            execution_id="exec-1",
            outputs={"summary": "done"},
            duration_ms=100,
        )
        upload_urls = {"result_path": _session()}
        file_output_fields = ["result_path"]

        with patch("canvastekk_workflow_sdk.cds_multipart_upload.upload_via_cds_multipart_session") as mock_session_upload:
            uploader.upload_outputs(response, upload_urls, file_output_fields)

        mock_session_upload.assert_not_called()

    def test_upload_outputs_partial_failure_orphans_earlier_uploads(self, tmp_path: Path) -> None:
        """A bad later field raises AFTER earlier valid fields uploaded (DA-2337)."""
        uploader = NodeOutputS3PresignedUploader()
        test_file = tmp_path / "good.ply"
        test_file.write_bytes(b"ply data")

        response = NodeExecutionResponse.success(
            execution_id="exec-1",
            outputs={"good_path": str(test_file), "bad_path": "/nonexistent/bad.ply"},
            duration_ms=100,
        )
        upload_urls = {
            "good_path": _session(session_token="tok-good"),
            "bad_path": _session(session_token="tok-bad"),
        }
        file_output_fields = ["good_path", "bad_path"]

        with patch("canvastekk_workflow_sdk.cds_multipart_upload.upload_via_cds_multipart_session") as mock_session_upload:
            with pytest.raises(NodeIOError) as excinfo:
                uploader.upload_outputs(response, upload_urls, file_output_fields)

        assert mock_session_upload.call_count == 1
        assert mock_session_upload.call_args[0][0].session_token == "tok-good"
        assert "bad_path" in str(excinfo.value)

    def test_upload_outputs_skips_missing_urls(self, tmp_path: Path) -> None:
        """Test that upload_outputs skips fields without upload URLs."""
        uploader = NodeOutputS3PresignedUploader()
        test_file = tmp_path / "result.ply"
        test_file.write_bytes(b"ply data")

        response = NodeExecutionResponse.success(
            execution_id="exec-1",
            outputs={"result_path": str(test_file), "summary": "done"},
            duration_ms=100,
        )
        upload_urls: dict[str, NodeOutputUploadSession] = {}
        file_output_fields = ["result_path"]

        with patch("canvastekk_workflow_sdk.cds_multipart_upload.upload_via_cds_multipart_session") as mock_session_upload:
            uploader.upload_outputs(response, upload_urls, file_output_fields)

        mock_session_upload.assert_not_called()

    def test_upload_outputs_raises_on_upload_failure(self, tmp_path: Path) -> None:
        """Session-path failures raise so the execution fails (DA-1711 4.1)."""
        uploader = NodeOutputS3PresignedUploader()
        test_file = tmp_path / "result.ply"
        test_file.write_bytes(b"ply data")

        response = NodeExecutionResponse.success(
            execution_id="exec-1",
            outputs={"result_path": str(test_file), "summary": "done"},
            duration_ms=100,
        )
        upload_urls = {"result_path": _session()}
        file_output_fields = ["result_path"]

        with patch(
            "canvastekk_workflow_sdk.cds_multipart_upload.upload_via_cds_multipart_session",
            side_effect=NodeIOError("part PUT failed"),
        ):
            with pytest.raises(NodeIOError):
                uploader.upload_outputs(response, upload_urls, file_output_fields)

    def test_upload_outputs_with_no_outputs(self) -> None:
        """Test that upload_outputs returns early when outputs is None."""
        uploader = NodeOutputS3PresignedUploader()
        response = NodeExecutionResponse.failure(
            execution_id="exec-1",
            error="test error",
            error_type="ValueError",
            duration_ms=100,
        )
        upload_urls = {"result_path": _session()}
        file_output_fields = ["result_path"]

        with patch("canvastekk_workflow_sdk.cds_multipart_upload.upload_via_cds_multipart_session") as mock_session_upload:
            uploader.upload_outputs(response, upload_urls, file_output_fields)

        mock_session_upload.assert_not_called()


class TestScalarSuffixOnTheWire:
    """engine#2100: a multi-format scalar output names the suffix of the file the node wrote."""

    @pytest.mark.parametrize("kind", ["multipart-upload-session", "multipart-upload-capability"])
    def test_laz_output_for_a_multi_format_target_names_its_suffix(self, tmp_path, monkeypatch, kind):
        """The ticket's case end to end: `.laz` for an output declared [".las", ".laz"]."""
        f = tmp_path / "actual.laz"
        f.write_bytes(b"l" * 8)
        target = _session(kind=kind, scalar_suffixes=[".las", ".laz"])
        seen: dict[str, Any] = {}

        def handler(request: httpx.Request) -> httpx.Response:
            path = request.url.path
            if path.endswith("/initiate"):
                seen["initiate"] = json.loads(request.read())
                return httpx.Response(
                    200,
                    json={"upload_id": "uid-1", "part_size": 4, "part_urls": ["https://s3/p1", "https://s3/p2"]},
                )
            if request.url.host == "s3":
                return httpx.Response(200, headers={"ETag": '"e1"'})
            if path.endswith("/complete"):
                seen["complete"] = json.loads(request.read())
                return httpx.Response(200, json={"s3_uri": "s3://bkt/runs/r1/u2/outputs/n1/d1/scan.laz"})
            raise AssertionError(f"unexpected call: {request.url}")

        real_client = httpx.Client

        def _client_factory(**kwargs: Any) -> httpx.Client:
            return real_client(transport=httpx.MockTransport(handler), **kwargs)

        monkeypatch.setattr(httpx, "Client", _client_factory)
        response = NodeExecutionResponse.success(execution_id="exec-1", outputs={"scan": str(f)}, duration_ms=1)
        NodeOutputS3PresignedUploader().upload_outputs(response, {"scan": target}, ["scan"])

        assert seen["initiate"] == {"size": 8, "content_type": "application/octet-stream", "suffix": ".laz"}
        # The engine bound a session to the suffix at initiate; only a capability repeats it.
        assert ("suffix" in seen["complete"]) is kind.endswith("capability")

    def test_upload_outputs_sends_an_advertised_suffix(self, tmp_path: Path) -> None:
        """A `.laz` file for an output accepting [".las", ".laz"] names `.laz` at initiation."""
        uploader = NodeOutputS3PresignedUploader()
        f = tmp_path / "scan.laz"
        f.write_bytes(b"laz data")
        response = NodeExecutionResponse.success(execution_id="exec-1", outputs={"scan": str(f)}, duration_ms=100)
        target = _session(scalar_suffixes=[".las", ".laz"])

        with patch("canvastekk_workflow_sdk.cds_multipart_upload.upload_via_cds_multipart_session") as mock_upload:
            uploader.upload_outputs(response, {"scan": target}, ["scan"])

        mock_upload.assert_called_once_with(target, str(f), suffix=".laz")

    def test_upload_outputs_omits_a_suffix_that_is_not_advertised(self, tmp_path: Path) -> None:
        """Controls: an older engine's descriptor, or an unlisted extension, keeps today's call."""
        uploader = NodeOutputS3PresignedUploader()
        laz = tmp_path / "scan.laz"
        laz.write_bytes(b"laz data")
        odd = tmp_path / "scan.xyz"
        odd.write_bytes(b"xyz data")
        response = NodeExecutionResponse.success(
            execution_id="exec-1", outputs={"older_engine": str(laz), "unlisted": str(odd)}, duration_ms=100
        )
        upload_urls = {"older_engine": _session(), "unlisted": _session(scalar_suffixes=[".las", ".laz"])}

        with patch("canvastekk_workflow_sdk.cds_multipart_upload.upload_via_cds_multipart_session") as mock_upload:
            uploader.upload_outputs(response, upload_urls, ["older_engine", "unlisted"])

        assert [c.kwargs for c in mock_upload.call_args_list] == [{}, {}]

    def test_upload_file_suffix_gated_on_a_scalar_target(self, tmp_path: Path) -> None:
        """suffix rides the client for a scalar target that advertises it, and for nothing else."""
        uploader = NodeOutputS3PresignedUploader()
        f = tmp_path / "a.laz"
        f.write_bytes(b"x")
        advertised = [".las", ".laz"]

        with patch("canvastekk_workflow_sdk.cds_multipart_upload.upload_via_cds_multipart_session") as mock_upload:
            uploader.upload_file(str(f), _session(scalar_suffixes=advertised))
            assert mock_upload.call_args.kwargs["suffix"] == ".laz"

            uploader.upload_file(str(f), _session(array=True, scalar_suffixes=advertised), element_index=0)
            array_call = mock_upload.call_args_list[1]
            assert array_call.kwargs["element"] == {"index": 0, "suffix": ".laz"}
            assert "suffix" not in array_call.kwargs

            uploader.upload_file(str(f), _session())
            assert "suffix" not in mock_upload.call_args_list[2].kwargs


class TestDefaultUploaderSingleton:
    """Tests for get_default_node_output_uploader singleton."""

    def test_get_default_uploader_returns_singleton(self) -> None:
        """Test that get_default_node_output_uploader returns the same instance."""
        uploader1 = get_default_node_output_uploader()
        uploader2 = get_default_node_output_uploader()
        assert uploader1 is uploader2

    def test_default_uploader_is_s3_presigned_uploader(self) -> None:
        """Test that default uploader is NodeOutputS3PresignedUploader instance."""
        uploader = get_default_node_output_uploader()
        assert isinstance(uploader, NodeOutputS3PresignedUploader)

    def test_default_uploader_implements_protocol(self) -> None:
        """Test that default uploader implements NodeOutputUploader protocol."""
        uploader = get_default_node_output_uploader()
        assert isinstance(uploader, NodeOutputUploader)
