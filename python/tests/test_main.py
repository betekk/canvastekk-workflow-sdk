"""Tests for canvastekk-workflow-sdk CLI.

Uses subprocess.run to invoke the CLI since it calls sys.exit().

IMPORTANT: Do NOT import canvastekk_workflow_sdk modules directly in the test
module scope — the model_validator will reject format:"binary". Only use
subprocess.run.
"""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

#: Well-formed registry credential for probe tests (DA-1948 shape).
CTK = "ctk_" + "x" * 43

PYTHON_BIN = Path(sys.executable)
REPO_PYTHON_DIR = Path(__file__).resolve().parents[1]


def _cli_env() -> dict[str, str]:
    """Env that forces the CLI subprocess to import THIS repo's SDK code."""
    env = dict(os.environ)
    existing = env.get("PYTHONPATH", "")
    repo_dir = str(REPO_PYTHON_DIR)
    env["PYTHONPATH"] = f"{repo_dir}{os.pathsep}{existing}" if existing else repo_dir
    return env


def test_validate_valid_definition():
    """Test validating a valid WorkflowNodeManifest."""
    with tempfile.TemporaryDirectory() as tmpdir:
        test_file = Path(tmpdir) / "test_node.py"
        test_file.write_text("""
from canvastekk_workflow_sdk import WorkflowNodeManifest

manifest = WorkflowNodeManifest(
    name="test-node",
    version="1.0.0",
    title="Test Node",
    description="A test node",
    input_schema={"type": "object", "properties": {"input": {"type": "string"}}},
    output_schema={"type": "object", "properties": {"output": {"type": "string"}}},
)
""")

        result = subprocess.run(
            [str(PYTHON_BIN), "-m", "canvastekk_workflow_sdk", "validate", "test_node:manifest"],
            cwd=tmpdir,
            capture_output=True,
            text=True,
        )

        assert result.returncode == 0, (
            f"Expected exit 0, got {result.returncode}. stdout: {result.stdout}, stderr: {result.stderr}"
        )
        assert "PASS: Manifest is valid" in result.stdout


def test_validate_with_json_flag():
    """Test validating with --json flag returns valid JSON with valid: true."""
    with tempfile.TemporaryDirectory() as tmpdir:
        test_file = Path(tmpdir) / "test_node.py"
        test_file.write_text("""
from canvastekk_workflow_sdk import WorkflowNodeManifest

manifest = WorkflowNodeManifest(
    name="test-node",
    version="1.0.0",
    title="Test Node",
    description="A test node",
    input_schema={"type": "object", "properties": {"input": {"type": "string"}}},
    output_schema={"type": "object", "properties": {"output": {"type": "string"}}},
)
""")

        result = subprocess.run(
            [str(PYTHON_BIN), "-m", "canvastekk_workflow_sdk", "validate", "test_node:manifest", "--json"],
            cwd=tmpdir,
            capture_output=True,
            text=True,
        )

        assert result.returncode == 0, (
            f"Expected exit 0, got {result.returncode}. stdout: {result.stdout}, stderr: {result.stderr}"
        )

        output = json.loads(result.stdout)
        assert output["valid"] is True, f"Expected valid: true, got {output}"


def test_validate_invalid_path_format():
    """Test validating with invalid path format (missing colon) fails with exit 1."""
    with tempfile.TemporaryDirectory() as tmpdir:
        test_file = Path(tmpdir) / "test_node.py"
        test_file.write_text("""
from canvastekk_workflow_sdk import WorkflowNodeManifest

manifest = WorkflowNodeManifest(
    name="test-node",
    version="1.0.0",
    title="Test Node",
    description="A test node",
    input_schema={"type": "object", "properties": {"input": {"type": "string"}}},
    output_schema={"type": "object", "properties": {"output": {"type": "string"}}},
)
""")

        result = subprocess.run(
            [str(PYTHON_BIN), "-m", "canvastekk_workflow_sdk", "validate", "test_node-definition"],
            cwd=tmpdir,
            capture_output=True,
            text=True,
        )

        assert result.returncode == 1, (
            f"Expected exit 1, got {result.returncode}. stdout: {result.stdout}, stderr: {result.stderr}"
        )
        assert "Invalid path" in result.stderr or "Invalid path" in result.stdout


def test_validate_unknown_command():
    """Test unknown command fails with exit 1."""
    result = subprocess.run(
        [str(PYTHON_BIN), "-m", "canvastekk_workflow_sdk", "foo"],
        capture_output=True,
        text=True,
    )

    assert result.returncode == 1, (
        f"Expected exit 1, got {result.returncode}. stdout: {result.stdout}, stderr: {result.stderr}"
    )
    assert "Unknown command" in result.stderr


def test_validate_missing_module_path():
    """Test validate command without module path fails with exit 1."""
    result = subprocess.run(
        [str(PYTHON_BIN), "-m", "canvastekk_workflow_sdk", "validate"],
        capture_output=True,
        text=True,
    )

    assert result.returncode == 1, (
        f"Expected exit 1, got {result.returncode}. stdout: {result.stdout}, stderr: {result.stderr}"
    )
    assert "module path or --manifest required" in result.stderr


def test_version_flag():
    """Test --version flag shows SDK version."""
    result = subprocess.run(
        [str(PYTHON_BIN), "-m", "canvastekk_workflow_sdk", "--version"],
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, (
        f"Expected exit 0, got {result.returncode}. stdout: {result.stdout}, stderr: {result.stderr}"
    )
    assert "canvastekk-workflow-sdk" in result.stdout


def test_help_flag():
    """Test --help flag shows usage and exits with 0."""
    result = subprocess.run(
        [str(PYTHON_BIN), "-m", "canvastekk_workflow_sdk", "--help"],
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, (
        f"Expected exit 0, got {result.returncode}. stdout: {result.stdout}, stderr: {result.stderr}"
    )
    assert "Usage:" in result.stdout
    assert "validate" in result.stdout
    assert "--json" in result.stdout
    assert "--version" in result.stdout
    assert "--help" in result.stdout


def _write_manifest(directory: str, filename: str, manifest: dict) -> Path:
    """Write a manifest dict to a JSON file and return its path."""
    path = Path(directory) / filename
    path.write_text(json.dumps(manifest))
    return path


_BASE_MANIFEST = {
    "name": "test-node",
    "version": "1.0.0",
    "input_schema": {"type": "object", "properties": {}, "required": []},
    "output_schema": {"type": "object", "properties": {"result": {"type": "string"}}},
}


def test_diff_clean_change_exit_0():
    """Test diff with a non-breaking change exits 0."""
    with tempfile.TemporaryDirectory() as tmpdir:
        old_file = _write_manifest(tmpdir, "old.json", _BASE_MANIFEST)
        new_file = _write_manifest(
            tmpdir,
            "new.json",
            {
                **_BASE_MANIFEST,
                "version": "1.1.0",
                "title": "New Title",
            },
        )

        result = subprocess.run(
            [str(PYTHON_BIN), "-m", "canvastekk_workflow_sdk", "diff", str(old_file), str(new_file)],
            capture_output=True,
            text=True,
        )

        assert result.returncode == 0, (
            f"Expected exit 0, got {result.returncode}. stdout: {result.stdout}, stderr: {result.stderr}"
        )
        assert "BREAKING" not in result.stdout


def test_diff_breaking_change_exit_1():
    """Test diff with a breaking change exits 1 and reports it."""
    with tempfile.TemporaryDirectory() as tmpdir:
        old_file = _write_manifest(tmpdir, "old.json", _BASE_MANIFEST)
        new_file = _write_manifest(
            tmpdir,
            "new.json",
            {**_BASE_MANIFEST, "version": "2.0.0", "output_schema": {"type": "object", "properties": {}}},
        )

        result = subprocess.run(
            [str(PYTHON_BIN), "-m", "canvastekk_workflow_sdk", "diff", str(old_file), str(new_file)],
            capture_output=True,
            text=True,
        )

        assert result.returncode == 1, (
            f"Expected exit 1, got {result.returncode}. stdout: {result.stdout}, stderr: {result.stderr}"
        )
        assert "BREAKING" in result.stdout
        assert "removed output" in result.stdout


def test_diff_malformed_json_exit_2():
    """Test diff with malformed JSON exits 2."""
    with tempfile.TemporaryDirectory() as tmpdir:
        old_file = Path(tmpdir) / "old.json"
        old_file.write_text('{"name": "test-node"')
        new_file = _write_manifest(tmpdir, "new.json", _BASE_MANIFEST)

        result = subprocess.run(
            [str(PYTHON_BIN), "-m", "canvastekk_workflow_sdk", "diff", str(old_file), str(new_file)],
            capture_output=True,
            text=True,
        )

        assert result.returncode == 2, (
            f"Expected exit 2, got {result.returncode}. stdout: {result.stdout}, stderr: {result.stderr}"
        )


def test_diff_missing_file_exit_2():
    """Test diff with a missing file exits 2."""
    with tempfile.TemporaryDirectory() as tmpdir:
        old_file = Path(tmpdir) / "does-not-exist.json"
        new_file = _write_manifest(tmpdir, "new.json", _BASE_MANIFEST)

        result = subprocess.run(
            [str(PYTHON_BIN), "-m", "canvastekk_workflow_sdk", "diff", str(old_file), str(new_file)],
            capture_output=True,
            text=True,
        )

        assert result.returncode == 2, (
            f"Expected exit 2, got {result.returncode}. stdout: {result.stdout}, stderr: {result.stderr}"
        )


def test_diff_wrong_arg_count_exit_2():
    """Test diff without exactly two paths exits 2."""
    with tempfile.TemporaryDirectory() as tmpdir:
        only_file = _write_manifest(tmpdir, "only.json", _BASE_MANIFEST)

        result = subprocess.run(
            [str(PYTHON_BIN), "-m", "canvastekk_workflow_sdk", "diff", str(only_file)],
            capture_output=True,
            text=True,
        )

        assert result.returncode == 2, (
            f"Expected exit 2, got {result.returncode}. stdout: {result.stdout}, stderr: {result.stderr}"
        )


def test_diff_json_flag_outputs_valid_json():
    """Test diff --json outputs machine-readable JSON with contract keys."""
    with tempfile.TemporaryDirectory() as tmpdir:
        old_file = _write_manifest(tmpdir, "old.json", _BASE_MANIFEST)
        new_file = _write_manifest(
            tmpdir,
            "new.json",
            {**_BASE_MANIFEST, "version": "1.1.0", "title": "New Title"},
        )

        result = subprocess.run(
            [str(PYTHON_BIN), "-m", "canvastekk_workflow_sdk", "diff", str(old_file), str(new_file), "--json"],
            capture_output=True,
            text=True,
        )

        assert result.returncode == 0, (
            f"Expected exit 0, got {result.returncode}. stdout: {result.stdout}, stderr: {result.stderr}"
        )
        payload = json.loads(result.stdout)
        assert payload["breaking"] is False
        assert "breaking_changes" in payload
        assert "non_breaking_changes" in payload
        assert payload["old_version"] == "1.0.0"
        assert payload["new_version"] == "1.1.0"


def test_validate_invalid_draft7_schema_exit_1():
    """Test that a structurally-invalid input_schema fails validation (DA-1955)."""
    with tempfile.TemporaryDirectory() as tmpdir:
        test_file = Path(tmpdir) / "test_node.py"
        test_file.write_text("""
from canvastekk_workflow_sdk import WorkflowNodeManifest

manifest = WorkflowNodeManifest(
    name="test-node",
    version="1.0.0",
    title="Test Node",
    description="A test node",
    input_schema={"type": "strng", "properties": {"input": {"type": "string"}}},
    output_schema={"type": "object"},
)
""")

        result = subprocess.run(
            [str(PYTHON_BIN), "-m", "canvastekk_workflow_sdk", "validate", "test_node:manifest"],
            cwd=tmpdir,
            capture_output=True,
            text=True,
            env=_cli_env(),
        )

        assert result.returncode == 1, (
            f"Expected exit 1, got {result.returncode}. stdout: {result.stdout}, stderr: {result.stderr}"
        )
        assert "input_schema" in result.stdout
        assert "draft-7" in result.stdout


def test_validate_valid_draft7_schema_exit_0():
    """Test that well-formed schemas still pass (regression guard)."""
    with tempfile.TemporaryDirectory() as tmpdir:
        test_file = Path(tmpdir) / "test_node.py"
        test_file.write_text("""
from canvastekk_workflow_sdk import WorkflowNodeManifest

manifest = WorkflowNodeManifest(
    name="test-node",
    version="1.0.0",
    title="Test Node",
    description="A test node",
    input_schema={"type": "object", "properties": {"input": {"type": "string"}}, "required": []},
    output_schema={"type": "object", "properties": {"output": {"type": "string"}}},
)
""")

        result = subprocess.run(
            [str(PYTHON_BIN), "-m", "canvastekk_workflow_sdk", "validate", "test_node:manifest"],
            cwd=tmpdir,
            capture_output=True,
            text=True,
            env=_cli_env(),
        )

        assert result.returncode == 0, (
            f"Expected exit 0, got {result.returncode}. stdout: {result.stdout}, stderr: {result.stderr}"
        )


class TestProbeHostCeiling:
    """#3499: the host-ceiling probe rejects budgets above the node's own
    hard_max_runtime_seconds while the engine-mirror 86400 check is retained."""

    def _manifest(self, *, timeout_seconds: int, hard_max: int | None = None):
        from canvastekk_workflow_sdk import WorkflowNodeManifest

        kwargs: dict = dict(
            slug="echo",
            version="1.0.0",
            name="Echo",
            description="Test",
            input_schema={"type": "object"},
            output_schema={"type": "object"},
            timeout_seconds=timeout_seconds,
        )
        if hard_max is not None:
            kwargs["hard_max_runtime_seconds"] = hard_max
        return WorkflowNodeManifest(**kwargs)

    def _probe(self, manifest):
        from canvastekk_workflow_sdk.__main__ import _probe_definition

        return _probe_definition(manifest)

    def test_default_ceiling_applied_when_field_absent(self) -> None:
        report = self._probe(self._manifest(timeout_seconds=7200))
        assert report["valid"] is True
        assert "host-ceiling" in report["probes"]

    def test_7200_accepted_against_default_ceiling(self) -> None:
        assert self._probe(self._manifest(timeout_seconds=7200))["valid"] is True

    def test_7201_rejected_against_default_ceiling(self) -> None:
        report = self._probe(self._manifest(timeout_seconds=7201))
        assert report["valid"] is False
        assert any("hard_max_runtime_seconds" in e for e in report["errors"])

    def test_explicit_override_raises_the_gate(self) -> None:
        report = self._probe(self._manifest(timeout_seconds=9000, hard_max=9000))
        assert report["valid"] is True

    def test_override_below_budget_still_rejected(self) -> None:
        report = self._probe(self._manifest(timeout_seconds=9000, hard_max=8000))
        assert report["valid"] is False

    def test_engine_mirror_86400_still_enforced(self) -> None:
        report = self._probe(self._manifest(timeout_seconds=86401, hard_max=100000))
        assert report["valid"] is False
        assert any("86400" in e for e in report["errors"])


class TestProbeRegistryDiff:
    """#233: the probe's registry diff mirrors the engine's registration gate.

    Matrix: new-node / unchanged / same-version-changed / newer-version /
    bumped-but-identical / older-version — plus the three skip paths (no
    flag, no credential, unreachable engine) that must never fail a probe.
    """

    def _manifest(self, *, version: str = "1.9.1", timeout_seconds: int = 7200):
        from canvastekk_workflow_sdk import WorkflowNodeManifest

        return WorkflowNodeManifest(
            slug="echo",
            version=version,
            name="Echo",
            description="Test",
            input_schema={"type": "object"},
            output_schema={"type": "object"},
            timeout_seconds=timeout_seconds,
        )

    def _probe(self, manifest, *, engine_url=None, token=None):
        from canvastekk_workflow_sdk.__main__ import _probe_definition

        return _probe_definition(manifest, engine_url=engine_url, token=token)

    @staticmethod
    def _published(version: str, timeout_seconds: int = 3600) -> dict:
        return {
            "name": "echo",
            "version": version,
            "timeout_seconds": timeout_seconds,
            "description": "Test",
            "input_schema": {"type": "object"},
            "output_schema": {"type": "object"},
        }

    @staticmethod
    def _engine(published: dict | None):
        from unittest.mock import patch

        class _Resp:
            def __init__(self, payload):
                self.status_code = 404 if payload is None else 200
                self._payload = payload

            def raise_for_status(self):
                return None

            def json(self):
                return self._payload or {}

        return patch(
            "canvastekk_workflow_sdk.workflow_node_registry.httpx.get",
            return_value=_Resp(published),
        )

    def test_no_engine_url_skips_with_warning(self) -> None:
        report = self._probe(self._manifest())
        assert report["valid"] is True
        assert report["registry_diff"]["status"] == "skipped"
        assert any("no --engine-url" in w for w in report["warnings"])

    def test_missing_token_skips_with_warning(self) -> None:
        report = self._probe(self._manifest(), engine_url="https://cwe.example.com")
        assert report["valid"] is True
        assert report["registry_diff"]["status"] == "skipped"
        assert any("CANVASTEKK_NODE_REGISTRATION_KEY" in w for w in report["warnings"])

    def test_new_node_passes(self) -> None:
        with self._engine(None):
            report = self._probe(self._manifest(), engine_url="https://cwe.example.com", token=CTK)
        assert report["valid"] is True
        assert report["registry_diff"]["status"] == "new-node"

    def test_same_version_identical_data_passes_unchanged(self) -> None:
        with self._engine(self._published("1.9.1", timeout_seconds=7200)):
            report = self._probe(self._manifest(), engine_url="https://cwe.example.com", token=CTK)
        assert report["valid"] is True
        assert report["registry_diff"]["status"] == "unchanged"

    def test_same_version_changed_data_fails_naming_fields(self) -> None:
        with self._engine(self._published("1.9.1", timeout_seconds=3600)):
            report = self._probe(self._manifest(), engine_url="https://cwe.example.com", token=CTK)
        assert report["valid"] is False
        assert report["registry_diff"]["status"] == "changed"
        assert report["registry_diff"]["changed_fields"] == ["timeout_seconds"]
        assert any("timeout_seconds" in e and "bump the version" in e for e in report["errors"])

    def test_newer_version_changed_data_passes(self) -> None:
        with self._engine(self._published("1.9.0", timeout_seconds=3600)):
            report = self._probe(self._manifest(), engine_url="https://cwe.example.com", token=CTK)
        assert report["valid"] is True
        assert report["registry_diff"]["status"] == "newer-version"

    def test_newer_version_identical_data_warns_but_passes(self) -> None:
        with self._engine(self._published("1.9.0", timeout_seconds=7200)):
            report = self._probe(self._manifest(), engine_url="https://cwe.example.com", token=CTK)
        assert report["valid"] is True
        assert report["registry_diff"]["status"] == "newer-version"
        assert any("identical — intentional?" in w for w in report["warnings"])

    def test_older_version_fails(self) -> None:
        with self._engine(self._published("2.0.0")):
            report = self._probe(self._manifest(), engine_url="https://cwe.example.com", token=CTK)
        assert report["valid"] is False
        assert report["registry_diff"]["status"] == "older-version"
        assert any("older than published" in e for e in report["errors"])

    def test_unreachable_engine_skips_without_failing(self) -> None:
        from unittest.mock import patch

        import httpx as _httpx

        with patch(
            "canvastekk_workflow_sdk.workflow_node_registry.httpx.get",
            side_effect=_httpx.ConnectError("engine unreachable"),
        ):
            report = self._probe(self._manifest(), engine_url="https://cwe.example.com", token=CTK)
        assert report["valid"] is True
        assert report["registry_diff"]["status"] == "skipped"
        assert any("engine error" in w for w in report["warnings"])

    def test_bump_level_is_never_asserted(self) -> None:
        """A breaking schema change under a patch bump stays the author's call."""
        manifest = self._manifest(version="1.9.2")
        manifest.input_schema = {
            "type": "object",
            "required": ["new_mandatory"],
            "properties": {"new_mandatory": {"type": "string"}},
        }
        with self._engine(self._published("1.9.1")):
            report = self._probe(manifest, engine_url="https://cwe.example.com", token=CTK)
        assert report["valid"] is True
        assert report["registry_diff"]["status"] == "newer-version"


class TestProbeRegistryDiffCredentialGate:
    """#239: a present-but-invalid credential fails the probe report — never
    a skip (the engine retired the legacy legs, #3760)."""

    def _probe_with_token(self, token: str) -> dict:
        from canvastekk_workflow_sdk.__main__ import _probe_definition

        manifest = TestProbeRegistryDiff()._manifest()
        return _probe_definition(manifest, engine_url="https://cwe.example.com", token=token)

    def test_legacy_token_fails_with_rotation_error(self) -> None:
        report = self._probe_with_token("svs_legacy")
        assert report["valid"] is False
        assert report["registry_diff"]["status"] == "invalid-credential"
        assert any("rotate" in e for e in report["errors"])

    def test_truncated_ctk_token_fails_with_shape_hint(self) -> None:
        report = self._probe_with_token("ctk_short")
        assert report["valid"] is False
        assert report["registry_diff"]["status"] == "invalid-credential"
        assert any("truncated" in e for e in report["errors"])


def test_probe_accepts_manifest_file():
    """#239: probe --manifest runs the same probes without an import path."""
    import json as _json

    with tempfile.TemporaryDirectory() as tmpdir:
        manifest_file = Path(tmpdir) / "manifest.json"
        manifest_file.write_text(
            _json.dumps(
                {
                    "slug": "echo",
                    "version": "1.0.0",
                    "name": "Echo",
                    "description": "Test",
                    "input_schema": {"type": "object"},
                    "output_schema": {"type": "object"},
                }
            )
        )
        result = subprocess.run(
            [str(PYTHON_BIN), "-m", "canvastekk_workflow_sdk", "probe", "--manifest", str(manifest_file), "--json"],
            cwd=tmpdir,
            capture_output=True,
            text=True,
            env=_cli_env(),
        )
        assert result.returncode == 0, (
            f"Expected exit 0, got {result.returncode}. stdout: {result.stdout}, stderr: {result.stderr}"
        )
        report = _json.loads(result.stdout)
        assert report["valid"] is True
        assert report["registry_diff"]["status"] == "skipped"


def test_probe_manifest_roundtrips_exported_wire_manifest():
    """probe --manifest accepts the full wire shape written by export_workflow_node_manifest."""
    from canvastekk_workflow_sdk.workflow_node_manifest import (
        WorkflowNodeManifest,
        export_workflow_node_manifest,
    )

    with tempfile.TemporaryDirectory() as tmpdir:
        manifest_file = export_workflow_node_manifest(
            WorkflowNodeManifest(
                slug="calculator",
                version="1.1.7",
                name="Calculator",
                description="Test node",
                input_schema={"type": "object"},
                output_schema={"type": "object"},
                hard_max_runtime_seconds=3600,
            ),
            Path(tmpdir) / "calculator.json",
        )
        result = subprocess.run(
            [str(PYTHON_BIN), "-m", "canvastekk_workflow_sdk", "probe", "--manifest", str(manifest_file), "--json"],
            cwd=tmpdir,
            capture_output=True,
            text=True,
            env=_cli_env(),
        )
        assert result.returncode == 0, (
            f"Expected exit 0, got {result.returncode}. stdout: {result.stdout}, stderr: {result.stderr}"
        )
        report = json.loads(result.stdout)
        assert report["valid"] is True
        assert report["errors"] == []


def test_probe_manifest_load_failure_exits_nonzero(tmp_path):
    """A manifest that cannot be loaded must exit non-zero."""
    result = subprocess.run(
        [str(PYTHON_BIN), "-m", "canvastekk_workflow_sdk", "probe", "--manifest", str(tmp_path / "missing.json")],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        env=_cli_env(),
    )
    assert result.returncode == 2
    assert "Error loading manifest" in result.stderr


def test_probe_manifest_with_legacy_token_fails():
    """#239: CLI probe with a legacy env credential exits 1 naming rotation."""
    import json as _json

    with tempfile.TemporaryDirectory() as tmpdir:
        manifest_file = Path(tmpdir) / "manifest.json"
        manifest_file.write_text(
            _json.dumps(
                {
                    "slug": "echo",
                    "version": "1.0.0",
                    "name": "Echo",
                    "description": "Test",
                    "input_schema": {"type": "object"},
                    "output_schema": {"type": "object"},
                }
            )
        )
        env = _cli_env()
        env["CANVASTEKK_NODE_REGISTRATION_KEY"] = "svs_legacy"
        result = subprocess.run(
            [
                str(PYTHON_BIN),
                "-m",
                "canvastekk_workflow_sdk",
                "probe",
                "--manifest",
                str(manifest_file),
                "--engine-url",
                "https://cwe.example.com",
                "--json",
            ],
            cwd=tmpdir,
            capture_output=True,
            text=True,
            env=env,
        )
        assert result.returncode == 1
        report = _json.loads(result.stdout)
        assert report["valid"] is False
        assert report["registry_diff"]["status"] == "invalid-credential"
        assert any("rotate" in e for e in report["errors"])
