"""Standard file bundle, format 1.0.0 (epic betekk/canvastekk-tracker#4378).

A bundle carries several files and their metadata between workflow nodes as ONE
input. It is a plain ZIP, **stored** (not compressed), holding:

- ``manifest.json``: validated against ``schemas/bundle/1.0.0.json``;
- one member per entry, named ``m-N.ext`` by the writer (``N`` counts entries in
  sorted-key order; ``ext`` is the lower-cased suffix of ``file_name`` when it is
  1-10 letters or digits). ``file_name`` is display metadata and never a path.

Entry keys are ``workflow_run:<workflow_run_id>`` or
``workflow_definition_file:<workflow_definition_id>/<file_slug>``; build them with
:func:`workflow_run_key` and :func:`workflow_definition_file_key`.

Rules the reader enforces: no duplicate or unreferenced members, no member name
outside ``m-N.ext``, only stored members, a manifest of at most
:data:`BUNDLE_MANIFEST_MAX_BYTES`, at most :data:`BUNDLE_MAX_ENTRIES` entries, and
for every entry the declared ``size_bytes`` and ``sha256`` (checked when the
entry is read). There is **no total-size limit**: memory and storage are the real
limits, so :meth:`Bundle.extract` streams.

The writer is deterministic: fixed timestamps, sorted keys, canonical manifest
JSON (sorted keys, compact, UTF-8), so the same inputs give identical bytes and
the TypeScript writer matches this one byte for byte (golden test).
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
import zipfile
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from functools import cache
from importlib import resources
from pathlib import Path
from typing import IO, Any

from jsonschema import Draft7Validator

from canvastekk_workflow_sdk.exceptions import NodeValidationError

BUNDLE_VERSION = "1.0.0"
"""Bundle format written by this SDK."""

BUNDLE_MANIFEST_NAME = "manifest.json"
BUNDLE_MAX_ENTRIES = 10_000
"""Most entries a bundle may hold."""

BUNDLE_MANIFEST_MAX_BYTES = 4 * 1024 * 1024
"""Largest manifest accepted, as compact UTF-8 JSON."""

_CHUNK = 1024 * 1024
_ZIP_TIME = (1980, 1, 1, 0, 0, 0)
_MEMBER = re.compile(r"^m-[0-9]{1,6}(\.[a-z0-9]{1,10})?$")
_EXTENSION = re.compile(r"\.([A-Za-z0-9]{1,10})$")
_ID = re.compile(r"^[A-Za-z0-9._~-]{1,128}$")


class BundleFormatError(NodeValidationError):
    """A bundle (or the data meant for one) breaks the bundle format."""

    def __init__(self, message: str) -> None:
        """Initialize with a human-readable message."""
        super().__init__(message)


def workflow_run_key(workflow_run_id: str) -> str:
    """Entry key for a workflow run's result file."""
    if not _ID.match(workflow_run_id):
        raise BundleFormatError(f"Invalid workflow_run_id for a bundle key: {workflow_run_id!r}")
    return f"workflow_run:{workflow_run_id}"


def workflow_definition_file_key(workflow_definition_id: str, file_slug: str) -> str:
    """Entry key for one file of a workflow definition."""
    if not _ID.match(workflow_definition_id) or not _ID.match(file_slug):
        raise BundleFormatError(
            f"Invalid workflow_definition_id or file_slug for a bundle key: {workflow_definition_id!r}, {file_slug!r}"
        )
    return f"workflow_definition_file:{workflow_definition_id}/{file_slug}"


@cache
def load_bundle_schema(version: str = BUNDLE_VERSION) -> dict[str, Any]:
    """Return the packaged manifest JSON Schema (draft-07). Callers must not mutate it."""
    if version != BUNDLE_VERSION:
        raise BundleFormatError(f"Unsupported bundle_version {version!r}")
    root = resources.files("canvastekk_workflow_sdk").joinpath("data", "schemas", "bundle", f"{version}.json")
    return json.loads(root.read_text(encoding="utf-8"))


@cache
def _validator() -> Draft7Validator:
    return Draft7Validator(load_bundle_schema())


def _canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")


@dataclass(frozen=True)
class BundleInput:
    """One file to put in a bundle: its key, labels and content (bytes or a file path)."""

    key: str
    file_name: str
    role: str
    content_type: str
    content: bytes | str | os.PathLike[str]
    extra: Mapping[str, Any] | None = None
    """Optional extra entry fields (scalars or lists of strings), e.g. ``label``, ``page``."""


def _digest(content: bytes | Path) -> tuple[str, int]:
    sha = hashlib.sha256()
    size = 0
    if isinstance(content, bytes):
        return hashlib.sha256(content).hexdigest(), len(content)
    with content.open("rb") as stream:
        while chunk := stream.read(_CHUNK):
            sha.update(chunk)
            size += len(chunk)
    return sha.hexdigest(), size


def _member_name(index: int, file_name: str) -> str:
    match = _EXTENSION.search(file_name)
    return f"m-{index}.{match.group(1).lower()}" if match else f"m-{index}"


def _zip_info(name: str, size: int) -> zipfile.ZipInfo:
    info = zipfile.ZipInfo(name, date_time=_ZIP_TIME)
    info.compress_type = zipfile.ZIP_STORED
    info.create_system = 3
    info.external_attr = 0o600 << 16
    info.file_size = size
    return info


def write_bundle(
    destination: str | os.PathLike[str],
    entries: Iterable[BundleInput],
    *,
    scope: Mapping[str, int],
    metadata: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Write a bundle atomically and return its manifest.

    Args:
        destination: Path of the ZIP to create (replaced if present).
        entries: Files to include; keys must be unique.
        scope: ``{"project_id": int, "report_id": int}``.
        metadata: Optional JSON object stored in the manifest.

    Raises:
        BundleFormatError: Invalid entries or manifest; nothing is written.
    """
    items = sorted(entries, key=lambda item: item.key)
    if len(items) > BUNDLE_MAX_ENTRIES:
        raise BundleFormatError(f"A bundle holds at most {BUNDLE_MAX_ENTRIES} entries")
    if len({item.key for item in items}) != len(items):
        raise BundleFormatError("Duplicate bundle entry key")
    manifest_entries: dict[str, dict[str, Any]] = {}
    sources: list[tuple[str, bytes | Path, int]] = []
    for index, item in enumerate(items, start=1):
        content: bytes | Path = item.content if isinstance(item.content, bytes) else Path(item.content)
        sha256, size = _digest(content)
        member = _member_name(index, item.file_name)
        record: dict[str, Any] = dict(item.extra or {})
        record.update(
            {
                "file": member,
                "role": item.role,
                "file_name": item.file_name,
                "sha256": sha256,
                "size_bytes": size,
                "content_type": item.content_type,
            }
        )
        manifest_entries[item.key] = record
        sources.append((member, content, size))
    manifest: dict[str, Any] = {"bundle_version": BUNDLE_VERSION, "scope": dict(scope), "entries": manifest_entries}
    if metadata is not None:
        manifest["metadata"] = dict(metadata)
    _check_manifest(manifest)
    manifest_bytes = _canonical(manifest)
    if len(manifest_bytes) > BUNDLE_MANIFEST_MAX_BYTES:
        raise BundleFormatError("The bundle manifest is too large")

    target = Path(destination)
    target.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(prefix=f".{target.name}.", suffix=".tmp", dir=target.parent)
    try:
        with os.fdopen(handle, "wb") as stream, zipfile.ZipFile(stream, "w", zipfile.ZIP_STORED) as archive:
            archive.writestr(_zip_info(BUNDLE_MANIFEST_NAME, len(manifest_bytes)), manifest_bytes)
            for member, content, size in sources:
                info = _zip_info(member, size)
                if isinstance(content, bytes):
                    archive.writestr(info, content)
                    continue
                with content.open("rb") as source, archive.open(info, "w") as out:
                    while chunk := source.read(_CHUNK):
                        out.write(chunk)
        os.replace(temporary, target)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise
    return manifest


def _check_manifest(manifest: Any) -> None:
    errors = sorted(_validator().iter_errors(manifest), key=lambda error: list(error.absolute_path))
    if errors:
        first = errors[0]
        where = "/".join(str(part) for part in first.absolute_path) or "(manifest)"
        raise BundleFormatError(f"Invalid bundle manifest at {where}: {first.message[:200]}")


class Bundle:
    """An opened bundle: validated manifest plus verified access to each entry."""

    def __init__(self, archive: zipfile.ZipFile, manifest: dict[str, Any]) -> None:
        """Wrap an opened archive and its validated manifest (use :func:`read_bundle`)."""
        self._archive = archive
        self.manifest = manifest

    def __enter__(self) -> Bundle:
        """Return self for ``with read_bundle(...) as bundle``."""
        return self

    def __exit__(self, *_exc: object) -> None:
        """Close the archive."""
        self.close()

    def close(self) -> None:
        """Close the underlying archive."""
        self._archive.close()

    @property
    def scope(self) -> dict[str, int]:
        """The ``{project_id, report_id}`` the bundle was written for."""
        return dict(self.manifest["scope"])

    @property
    def metadata(self) -> dict[str, Any]:
        """The manifest ``metadata`` object (empty when absent)."""
        return dict(self.manifest.get("metadata") or {})

    @property
    def entries(self) -> dict[str, dict[str, Any]]:
        """Entry records by key (do not mutate)."""
        return self.manifest["entries"]

    def entry(self, key: str) -> dict[str, Any]:
        """Return one entry record or raise :class:`BundleFormatError`."""
        try:
            return self.manifest["entries"][key]
        except KeyError:
            raise BundleFormatError(f"The bundle has no entry {key!r}") from None

    def read_bytes(self, key: str) -> bytes:
        """Read one entry fully into memory, verifying its size and sha256."""
        record = self.entry(key)
        sha = hashlib.sha256()
        parts: list[bytes] = []
        with self._archive.open(record["file"]) as stream:
            while chunk := stream.read(_CHUNK):
                sha.update(chunk)
                parts.append(chunk)
        data = b"".join(parts)
        self._verify(key, record, sha.hexdigest(), len(data))
        return data

    def extract(self, key: str, directory: str | os.PathLike[str]) -> Path:
        """Stream one entry to ``directory/<file_name>``, verifying it; return the path.

        The file is removed again when verification fails.
        """
        record = self.entry(key)
        target = Path(directory) / record["file_name"]
        target.parent.mkdir(parents=True, exist_ok=True)
        sha = hashlib.sha256()
        size = 0
        try:
            with self._archive.open(record["file"]) as source, target.open("wb") as out:
                while chunk := source.read(_CHUNK):
                    sha.update(chunk)
                    size += len(chunk)
                    out.write(chunk)
            self._verify(key, record, sha.hexdigest(), size)
        except BaseException:
            target.unlink(missing_ok=True)
            raise
        return target

    def open(self, key: str) -> IO[bytes]:
        """Open one entry for streaming WITHOUT verification; prefer :meth:`read_bytes` or :meth:`extract`."""
        return self._archive.open(self.entry(key)["file"])

    def verify(self) -> None:
        """Read every entry once and check its size and sha256."""
        for key, record in self.entries.items():
            sha = hashlib.sha256()
            size = 0
            with self._archive.open(record["file"]) as stream:
                while chunk := stream.read(_CHUNK):
                    sha.update(chunk)
                    size += len(chunk)
            self._verify(key, record, sha.hexdigest(), size)

    @staticmethod
    def _verify(key: str, record: Mapping[str, Any], sha256: str, size: int) -> None:
        if size != record["size_bytes"] or sha256 != record["sha256"]:
            raise BundleFormatError(f"Bundle entry {key!r} does not match its declared size or sha256")


def read_bundle(source: str | os.PathLike[str]) -> Bundle:
    """Open and validate a bundle; entry content is verified when read.

    Raises:
        BundleFormatError: Not a ZIP, or the structure, manifest or limits are broken.
    """
    try:
        archive = zipfile.ZipFile(source)
    except (zipfile.BadZipFile, OSError) as error:
        raise BundleFormatError(f"The bundle is not a readable ZIP: {error}") from None
    try:
        infos = archive.infolist()
        names = [info.filename for info in infos]
        if len(set(names)) != len(names):
            raise BundleFormatError("The bundle has duplicate members")
        by_name = {info.filename: info for info in infos}
        if BUNDLE_MANIFEST_NAME not in by_name:
            raise BundleFormatError("The bundle has no manifest.json")
        for info in infos:
            if info.compress_type != zipfile.ZIP_STORED:
                raise BundleFormatError(
                    f"Bundle member {info.filename!r} is compressed; only stored members are allowed"
                )
            if info.filename != BUNDLE_MANIFEST_NAME and not _MEMBER.match(info.filename):
                raise BundleFormatError(f"Unexpected bundle member name {info.filename!r}")
        manifest_info = by_name[BUNDLE_MANIFEST_NAME]
        if manifest_info.file_size > BUNDLE_MANIFEST_MAX_BYTES:
            raise BundleFormatError("The bundle manifest is too large")
        try:
            manifest = json.loads(archive.read(BUNDLE_MANIFEST_NAME).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise BundleFormatError(f"The bundle manifest is not valid JSON: {error}") from None
        _check_manifest(manifest)
        entries: dict[str, dict[str, Any]] = manifest["entries"]
        if len(entries) > BUNDLE_MAX_ENTRIES:
            raise BundleFormatError(f"A bundle holds at most {BUNDLE_MAX_ENTRIES} entries")
        files = [record["file"] for record in entries.values()]
        if len(set(files)) != len(files):
            raise BundleFormatError("Two bundle entries name the same member")
        if set(files) != set(names) - {BUNDLE_MANIFEST_NAME}:
            raise BundleFormatError("The bundle members do not match its manifest entries")
        for key, record in entries.items():
            if by_name[record["file"]].file_size != record["size_bytes"]:
                raise BundleFormatError(f"Bundle entry {key!r} does not match its declared size")
        return Bundle(archive, manifest)
    except BaseException:
        archive.close()
        raise
