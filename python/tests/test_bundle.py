"""File bundle 1.0.0: round trip, limits, tamper detection and cross-language golden bytes."""

from __future__ import annotations

import base64
import io
import json
import zipfile
from pathlib import Path
from typing import Any

import pytest
from jsonschema import Draft7Validator

from canvastekk_workflow_sdk import (
    BUNDLE_VERSION,
    BundleFormatError,
    BundleInput,
    read_bundle,
    workflow_definition_file_key,
    workflow_run_key,
    write_bundle,
)
from canvastekk_workflow_sdk.bundle import (
    BUNDLE_MANIFEST_MAX_BYTES,
    BUNDLE_MANIFEST_NAME,
    BUNDLE_MAX_ENTRIES,
    load_bundle_schema,
)

REPO = Path(__file__).resolve().parents[2]
CANONICAL = REPO / "schemas" / "bundle"
PACKAGED = Path(__file__).resolve().parents[1] / "canvastekk_workflow_sdk" / "data" / "schemas" / "bundle"
SCOPE = {"project_id": 7, "report_id": 42}


def _inputs() -> list[BundleInput]:
    return [
        BundleInput(workflow_run_key("run-1"), "result.json", "result_file", "application/json", b'{"ok":true}\n'),
        BundleInput(
            workflow_definition_file_key("def-1", "fig-1"),
            "Figure 1.PNG",
            "guideline_figure",
            "image/png",
            b"\x89PNG-bytes",
            extra={"label": "Basin plan", "page": 4},
        ),
    ]


def _write(tmp_path: Path, **kw: Any) -> Path:
    path = tmp_path / "bundle.zip"
    write_bundle(path, kw.pop("entries", _inputs()), scope=kw.pop("scope", SCOPE), **kw)
    return path


def _rewrite(path: Path, edit) -> Path:
    """Copy the ZIP through ``edit(members: dict[str, bytes]) -> dict[str, bytes]`` as stored members."""
    with zipfile.ZipFile(path) as archive:
        members = {info.filename: archive.read(info.filename) for info in archive.infolist()}
    out = path.with_name("edited.zip")
    with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as archive:
        for name, data in edit(members).items():
            archive.writestr(name, data)
    return out


# --- schema -----------------------------------------------------------------


@pytest.mark.skipif(not CANONICAL.is_dir(), reason="repo checkout only")
def test_packaged_schema_equals_canonical() -> None:
    assert (PACKAGED / "1.0.0.json").read_bytes() == (CANONICAL / "1.0.0.json").read_bytes()


def test_schema_is_valid_draft7() -> None:
    Draft7Validator.check_schema(load_bundle_schema())


# --- round trip -------------------------------------------------------------


def test_round_trip_reads_back_every_entry_verified(tmp_path: Path) -> None:
    path = _write(tmp_path, metadata={"workflow_runs": [{"workflow_run_id": "run-1"}]})
    with read_bundle(path) as bundle:
        assert bundle.manifest["bundle_version"] == BUNDLE_VERSION == "1.0.0"
        assert bundle.scope == SCOPE
        assert bundle.metadata == {"workflow_runs": [{"workflow_run_id": "run-1"}]}
        assert sorted(bundle.entries) == ["workflow_definition_file:def-1/fig-1", "workflow_run:run-1"]
        assert bundle.read_bytes("workflow_run:run-1") == b'{"ok":true}\n'
        figure = bundle.entry("workflow_definition_file:def-1/fig-1")
        assert figure["file"] == "m-1.png" and figure["label"] == "Basin plan" and figure["page"] == 4
        assert bundle.entry("workflow_run:run-1")["file"] == "m-2.json"
        bundle.verify()


def test_file_sources_stream_and_extract_to_the_display_name(tmp_path: Path) -> None:
    source = tmp_path / "big.bin"
    source.write_bytes(b"x" * 3_000_000)
    entry = BundleInput(workflow_run_key("big"), "Big file.bin", "result_file", "application/octet-stream", source)
    path = _write(tmp_path, entries=[entry])
    out = tmp_path / "out"
    with read_bundle(path) as bundle:
        extracted = bundle.extract("workflow_run:big", out)
    assert extracted == out / "Big file.bin"
    assert extracted.read_bytes() == source.read_bytes()


def test_writes_are_byte_identical_and_ignore_input_order(tmp_path: Path) -> None:
    first = _write(tmp_path).read_bytes()
    (tmp_path / "bundle.zip").unlink()
    second = _write(tmp_path, entries=list(reversed(_inputs()))).read_bytes()
    assert first == second


def test_no_partial_file_when_the_manifest_is_invalid(tmp_path: Path) -> None:
    path = tmp_path / "bundle.zip"
    with pytest.raises(BundleFormatError):
        write_bundle(path, _inputs(), scope={"project_id": 0, "report_id": 1})
    assert not path.exists() and list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    ("key", "file_name"),
    [
        ("workflow_run:", "a"),
        ("run-1", "a"),
        ("workflow_run:ok", "../escape"),
        ("workflow_run:ok", "dir/name"),
        ("workflow_run:ok", ".."),
        ("workflow_run:ok", ""),
    ],
)
def test_invalid_keys_and_file_names_are_rejected(tmp_path: Path, key: str, file_name: str) -> None:
    entry = BundleInput(key, file_name, "result_file", "text/plain", b"x")
    with pytest.raises(BundleFormatError):
        _write(tmp_path, entries=[entry])


def test_duplicate_keys_are_rejected(tmp_path: Path) -> None:
    entry = BundleInput(workflow_run_key("a"), "a.json", "result_file", "application/json", b"{}")
    with pytest.raises(BundleFormatError, match="Duplicate"):
        _write(tmp_path, entries=[entry, entry])


def test_key_helpers_reject_ids_that_would_break_the_key_form() -> None:
    with pytest.raises(BundleFormatError):
        workflow_run_key("a/b")
    with pytest.raises(BundleFormatError):
        workflow_definition_file_key("def", "a b")


def test_entry_count_limit(tmp_path: Path) -> None:
    many = [
        BundleInput(workflow_run_key(f"r{i}"), "a", "result_file", "text/plain", b"")
        for i in range(BUNDLE_MAX_ENTRIES + 1)
    ]
    with pytest.raises(BundleFormatError, match="at most"):
        _write(tmp_path, entries=many)


def test_manifest_size_limit_on_write(tmp_path: Path) -> None:
    with pytest.raises(BundleFormatError, match="too large"):
        _write(tmp_path, metadata={"blob": "x" * (BUNDLE_MANIFEST_MAX_BYTES + 1)})


# --- reader rejects tampered or hostile bundles ------------------------------


def test_altered_entry_content_fails_its_sha256(tmp_path: Path) -> None:
    path = _write(tmp_path)
    same_size = b'{"ok":nope}\n'
    assert len(same_size) == len(b'{"ok":true}\n')
    edited = _rewrite(path, lambda m: {**m, "m-2.json": same_size})
    with read_bundle(edited) as bundle, pytest.raises(BundleFormatError, match="size or sha256"):
        bundle.read_bytes("workflow_run:run-1")


def test_a_changed_size_is_caught_when_opening(tmp_path: Path) -> None:
    path = _write(tmp_path)
    edited = _rewrite(path, lambda m: {**m, "m-2.json": b"short"})
    with pytest.raises(BundleFormatError, match="declared size"):
        read_bundle(edited)


def test_extract_removes_the_file_when_verification_fails(tmp_path: Path) -> None:
    path = _write(tmp_path)
    same_size = b'{"ok":nope}\n'
    assert len(same_size) == len(b'{"ok":true}\n')
    edited = _rewrite(path, lambda m: {**m, "m-2.json": same_size})
    out = tmp_path / "out"
    with read_bundle(edited) as bundle, pytest.raises(BundleFormatError):
        bundle.extract("workflow_run:run-1", out)
    assert not (out / "result.json").exists()


@pytest.mark.parametrize("name", ["../evil", "/abs", "dir/m-9", "m-9.TXT", "other.json", "m-.json"])
def test_hostile_member_names_are_rejected(tmp_path: Path, name: str) -> None:
    path = _write(tmp_path)
    edited = _rewrite(path, lambda m: {**m, name: b"x"})
    with pytest.raises(BundleFormatError, match="Unexpected bundle member name"):
        read_bundle(edited)


def test_unreferenced_member_is_rejected(tmp_path: Path) -> None:
    path = _write(tmp_path)
    edited = _rewrite(path, lambda m: {**m, "m-99.txt": b"x"})
    with pytest.raises(BundleFormatError, match="do not match"):
        read_bundle(edited)


def test_missing_member_is_rejected(tmp_path: Path) -> None:
    path = _write(tmp_path)
    edited = _rewrite(path, lambda m: {k: v for k, v in m.items() if k != "m-2.json"})
    with pytest.raises(BundleFormatError, match="do not match"):
        read_bundle(edited)


def test_duplicate_members_are_rejected(tmp_path: Path) -> None:
    path = _write(tmp_path)
    buffer = io.BytesIO()
    with zipfile.ZipFile(path) as source, zipfile.ZipFile(buffer, "w", zipfile.ZIP_STORED) as target:
        for info in source.infolist():
            target.writestr(info.filename, source.read(info.filename))
        with pytest.warns(UserWarning, match="Duplicate name"):
            target.writestr("m-2.json", b"again")
    path.write_bytes(buffer.getvalue())
    with pytest.raises(BundleFormatError, match="duplicate"):
        read_bundle(path)


def test_compressed_members_are_rejected(tmp_path: Path) -> None:
    path = _write(tmp_path)
    with zipfile.ZipFile(path) as source:
        members = {info.filename: source.read(info.filename) for info in source.infolist()}
    deflated = tmp_path / "deflated.zip"
    with zipfile.ZipFile(deflated, "w", zipfile.ZIP_DEFLATED) as target:
        for name, data in members.items():
            target.writestr(name, data)
    with pytest.raises(BundleFormatError, match="only stored"):
        read_bundle(deflated)


def test_missing_or_oversized_or_invalid_manifest(tmp_path: Path) -> None:
    path = _write(tmp_path)
    with pytest.raises(BundleFormatError, match="no manifest"):
        read_bundle(_rewrite(path, lambda m: {k: v for k, v in m.items() if k != BUNDLE_MANIFEST_NAME}))
    with pytest.raises(BundleFormatError, match="too large"):
        read_bundle(_rewrite(path, lambda m: {**m, BUNDLE_MANIFEST_NAME: b" " * (BUNDLE_MANIFEST_MAX_BYTES + 1)}))
    with pytest.raises(BundleFormatError, match="not valid JSON"):
        read_bundle(_rewrite(path, lambda m: {**m, BUNDLE_MANIFEST_NAME: b"{nope"}))
    with pytest.raises(BundleFormatError, match="Invalid bundle manifest"):
        read_bundle(_rewrite(path, lambda m: {**m, BUNDLE_MANIFEST_NAME: b'{"bundle_version":"9.9.9"}'}))


def test_not_a_zip(tmp_path: Path) -> None:
    bad = tmp_path / "bad.zip"
    bad.write_bytes(b"not a zip")
    with pytest.raises(BundleFormatError, match="not a readable ZIP"):
        read_bundle(bad)


def test_two_entries_naming_one_member_are_rejected(tmp_path: Path) -> None:
    path = _write(tmp_path)

    def edit(members: dict[str, bytes]) -> dict[str, bytes]:
        manifest = json.loads(members[BUNDLE_MANIFEST_NAME])
        first, second = manifest["entries"].values()
        second["file"] = first["file"]
        return {BUNDLE_MANIFEST_NAME: json.dumps(manifest).encode(), "m-1.png": members["m-1.png"]}

    with pytest.raises(BundleFormatError, match="same member"):
        read_bundle(_rewrite(path, edit))


# --- golden bytes (TypeScript asserts the same file) -------------------------


def _golden_inputs() -> tuple[list[BundleInput], dict[str, Any]]:
    spec = json.loads((CANONICAL / "golden" / "input.json").read_text(encoding="utf-8"))
    entries = [
        BundleInput(
            item["key"],
            item["file_name"],
            item["role"],
            item["content_type"],
            base64.b64decode(item["content_base64"]) if "content_base64" in item else item["content_utf8"].encode(),
            item.get("extra"),
        )
        for item in spec["entries"]
    ]
    return entries, spec


@pytest.mark.skipif(not CANONICAL.is_dir(), reason="repo checkout only")
def test_golden_bytes(tmp_path: Path) -> None:
    entries, spec = _golden_inputs()
    out = tmp_path / "golden.zip"
    write_bundle(out, entries, scope=spec["scope"], metadata=spec["metadata"])
    assert out.read_bytes() == (CANONICAL / "golden" / "expected.zip").read_bytes()
    with read_bundle(CANONICAL / "golden" / "expected.zip") as bundle:
        bundle.verify()
