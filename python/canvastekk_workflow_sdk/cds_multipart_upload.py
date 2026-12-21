"""Multipart upload machinery for engine upload sessions (DA-2886).

Ported from canvastekk-workflow-nodes ``_shared/cds_multipart.py``
(925-test-pinned patterns DA-2881/2882/2884) with one adaptation: the
control plane is the ENGINE's session endpoints described by an
:class:`~canvastekk_workflow_sdk.node_output_uploads.NodeOutputUploadSession` descriptor,
not a CDS client. This module owns the byte-level concerns:

- ETag parsing (S3 returns quoted hex; some S3-compatible stores don't)
- Per-part chunking (seek + read within a single open file handle)
- Per-part retry with backoff (multipart is designed for per-part retry)
- Resume reconciliation (post-retry part failure queries server-side
  upload status and re-attempts only unconfirmed parts — DA-2881)
- Abort-on-failure contract (aborts only when resume is exhausted or
  impossible; NEVER on complete failure)

The orchestrator (:func:`upload_via_cds_multipart_session`) opens ONE file handle and
ONE bare httpx client for the duration, pre-reads part chunks
sequentially on the orchestrator thread (``fh.seek()`` on a shared
handle races), and dispatches part PUTs to bounded worker threads in
batches (DA-2882).
"""

from __future__ import annotations

import logging
import os
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any, BinaryIO

import httpx

from canvastekk_workflow_sdk.exceptions import NodeExecutionError, NodeIOError
from canvastekk_workflow_sdk.node_output_uploads import NodeOutputUploadSession

logger = logging.getLogger(__name__)

_S3_PUT_TIMEOUT = httpx.Timeout(connect=10.0, read=600.0, write=600.0, pool=10.0)
_CONTROL_TIMEOUT = httpx.Timeout(connect=10.0, read=30.0, write=10.0, pool=10.0)

_DEFAULT_RETRY_ATTEMPTS = 3
_DEFAULT_RETRY_BACKOFFS: tuple[float, ...] = (1.0, 2.0)
_DEFAULT_RESUME_ATTEMPTS = 1
_DEFAULT_MAX_PARALLEL_PARTS = 4


def _parse_etag(raw: str | None) -> str:
    """Extract a clean ETag from an S3 part-PUT response header.

    S3 returns ETags double-quoted; some S3-compatible stores (MinIO, R2)
    return unquoted; weak ETags (``W/"abc"``) are accepted with the
    prefix stripped.

    Args:
        raw: Raw ETag header value (may be ``None``).

    Returns:
        Cleaned ETag string (no quotes, no weak prefix).

    Raises:
        NodeExecutionError: If ``raw`` is ``None`` or empty after cleaning.
    """
    if not raw:
        raise NodeExecutionError("S3 part PUT returned no ETag — cannot confirm multipart upload")
    cleaned = raw.strip()
    if cleaned.startswith("W/"):
        cleaned = cleaned[2:]
    if len(cleaned) >= 2 and cleaned[0] == '"' and cleaned[-1] == '"':
        cleaned = cleaned[1:-1]
    if not cleaned:
        raise NodeExecutionError("S3 part PUT returned empty ETag after cleaning")
    return cleaned


def _read_part_chunk(
    fh: BinaryIO,
    part_number: int,
    part_size: int,
    file_path: str,
) -> bytes:
    """Read one part's bytes from the open file handle (orchestrator only).

    MUST run on the single orchestrator thread — ``fh.seek()`` on a shared
    handle races under concurrency (DA-2882).

    Args:
        fh: Open binary file handle (caller owns lifecycle).
        part_number: 1-based part number.
        part_size: Bytes per part (server-determined).
        file_path: Filesystem path (for error messages only).

    Returns:
        The part's bytes (shorter than ``part_size`` only for the last part).

    Raises:
        NodeIOError: If the file shrank during read (0 bytes at offset).
    """
    offset = (part_number - 1) * part_size
    fh.seek(offset)
    chunk = fh.read(part_size)
    if not chunk:
        raise NodeIOError(
            f"file shrank during upload: part {part_number} read 0 bytes from {file_path} at offset {offset}",
            path=file_path,
        )
    return chunk


def _put_one_part(
    s3_client: httpx.Client,
    presigned_url: str,
    part_number: int,
    chunk: bytes,
    file_path: str,
    content_type: str,
    total_parts: int,
    retry_attempts: int = _DEFAULT_RETRY_ATTEMPTS,
    retry_backoffs: tuple[float, ...] = _DEFAULT_RETRY_BACKOFFS,
) -> dict[str, Any]:
    """PUT one pre-read part chunk to S3 with retry. Pure worker (DA-2882).

    Args:
        s3_client: Bare httpx client (no Authorization — presigned URLs).
        presigned_url: The part's presigned PUT URL.
        part_number: 1-based part number.
        chunk: The part's bytes, pre-read by the orchestrator.
        file_path: Filesystem path (for error messages only).
        content_type: MIME type for the part PUT.
        total_parts: Total part count (progress logging only).
        retry_attempts: Max attempts per part (including the first).
        retry_backoffs: Seconds between retries.

    Returns:
        ``{"part_number": ..., "etag": ...}``.

    Raises:
        NodeIOError: If all attempts fail (S3 error body surfaced).
        NodeExecutionError: If the response carries no usable ETag.
    """

    last_exc: Exception | None = None
    for attempt in range(1, retry_attempts + 1):
        headers = {
            "Content-Type": content_type,
            "Content-Length": str(len(chunk)),
        }
        try:
            res = s3_client.put(presigned_url, content=chunk, headers=headers)
            res.raise_for_status()
        except httpx.HTTPError as exc:
            last_exc = exc
            if attempt < retry_attempts:
                backoff = retry_backoffs[attempt - 1] if attempt - 1 < len(retry_backoffs) else retry_backoffs[-1]
                logger.warning(
                    "S3 part %d/%d PUT attempt %d failed: %s — retrying in %.1fs",
                    part_number,
                    total_parts,
                    attempt,
                    exc,
                    backoff,
                )
                time.sleep(backoff)
                continue
            detail = ""
            if isinstance(exc, httpx.HTTPStatusError):
                body = exc.response.text[:200].strip()
                if body:
                    detail = f" — {body}"
            raise NodeIOError(
                f"S3 PUT failed for part {part_number}/{total_parts} after {retry_attempts} attempts: {exc}{detail}",
                path=file_path,
            ) from exc

        etag = _parse_etag(res.headers.get("ETag"))
        logger.info(
            "S3 part %d/%d uploaded (etag=%s, bytes=%d)",
            part_number,
            total_parts,
            etag,
            len(chunk),
        )
        return {"part_number": part_number, "etag": etag}

    raise NodeIOError(
        f"S3 part {part_number} upload exhausted retries without raising",
        path=file_path,
    ) from last_exc


def _reconcile_resume(
    status_url: str,
    upload_id: str,
    part_numbers: set[int],
    failure: Exception,
    status_params: dict[str, object] | None = None,
) -> tuple[list[dict[str, Any]], list[int]]:
    """Reconcile in-flight progress against server-side upload status.

    Called after a post-retry part failure: the failed PUT may have landed
    (S3 stored it but the response was lost), and earlier parts are
    certainly stored. Queries ``status_url`` and splits the session's part
    numbers into server-confirmed (authoritative etags) and remaining.

    Args:
        status_url: Session status endpoint (GET).
        upload_id: The in-flight multipart upload ID.
        part_numbers: Our part-number bundle (status rows naming unknown
            parts are ignored, not trusted).
        failure: The original part failure; re-raised whenever
            reconciliation is impossible.
        status_params: Capability status query (``upload_id`` plus array
            element coordinates). ``None`` preserves the legacy bare GET.

    Returns:
        ``(confirmed, remaining)`` — confirmed part descriptors (sorted by
        part number) and the part numbers still to upload.

    Raises:
        Exception: Re-raises ``failure`` if the status query fails, the
            server's ``upload_id`` does not match, or the response is
            malformed.
    """
    try:
        with httpx.Client(timeout=_CONTROL_TIMEOUT) as client:
            res = client.get(status_url, params=status_params)
            res.raise_for_status()
            status = res.json()
    except Exception as exc:
        logger.warning(
            "upload-status query failed during resume: %s — cannot resume, failing the upload",
            exc,
        )
        raise failure from exc
    if status.get("upload_id") != upload_id:
        logger.warning(
            "upload-status upload_id mismatch (expected %s, got %s) — cannot resume, failing the upload",
            upload_id,
            status.get("upload_id"),
        )
        raise failure
    confirmed_by_number: dict[int, dict[str, Any]] = {}
    for part in status.get("uploaded_parts", []):
        number = part.get("part_number")
        if number in part_numbers:
            confirmed_by_number[number] = part
    confirmed = sorted(confirmed_by_number.values(), key=lambda part: part["part_number"])
    remaining = sorted(part_numbers - confirmed_by_number.keys())
    return confirmed, remaining


def _abort_session(
    abort_url: str,
    upload_id: str,
    element: dict[str, object] | None = None,
    suffix: str | None = None,
) -> None:
    """Best-effort abort — documented as never-raising.

    A failure here is logged, never propagated: the caller is already on
    an error path and the original exception must survive. Capability
    arrays include their element ref and a capability scalar upload the
    suffix it initiated with (engine#2100); legacy calls keep the original body.
    """
    body: dict[str, object] = {"upload_id": upload_id}
    if element is not None:
        body["element"] = element
    if suffix is not None:
        body["suffix"] = suffix
    try:
        with httpx.Client(timeout=_CONTROL_TIMEOUT) as client:
            res = client.post(abort_url, json=body)
            res.raise_for_status()
    except Exception:
        logger.exception(
            "abort_url call failed for upload_id=%s — original error preserved",
            upload_id,
        )


def upload_via_cds_multipart_session(
    session: NodeOutputUploadSession,
    file_path: str,
    content_type: str = "application/octet-stream",
    *,
    element: dict[str, object] | None = None,
    suffix: str | None = None,
    retry_attempts: int = _DEFAULT_RETRY_ATTEMPTS,
    retry_backoffs: tuple[float, ...] = _DEFAULT_RETRY_BACKOFFS,
    resume_attempts: int = _DEFAULT_RESUME_ATTEMPTS,
    max_parallel_parts: int = _DEFAULT_MAX_PARALLEL_PARTS,
) -> str | None:
    """Orchestrate a complete session-based multipart upload (DA-2886).

    Flow:

        1. Lazy initiate: POST ``initiate_url`` with the file size → the
           engine creates the S3 multipart upload and mints exactly
           ``ceil(size / part_size)`` presigned part URLs
        2. ONE file handle, ONE bare httpx S3 client, ONE bounded worker
           pool for the whole upload
        3. Per batch of ``max_parallel_parts``: pre-read chunks
           sequentially on the orchestrator thread, then PUT them in
           parallel (DA-2882)
        4. On a post-retry part failure: reconcile against server-side
           status and re-attempt only unconfirmed parts, up to
           ``resume_attempts`` rounds (DA-2881). Capability status carries
           ``upload_id`` and any array element coordinates in the query.
        5. POST ``complete_url`` with all etags sorted by part number;
           capability arrays also carry their element ref, and a
           capability scalar upload the suffix it initiated with
        6. On exhausted/impossible resume or local I/O failure: abort via
           ``abort_url`` (best-effort, same element and suffix rule), re-raise the original error
        7. On complete failure: do NOT abort (parts are already valid in
           S3; complete is idempotent)

    Args:
        session: Engine-provided upload-session descriptor.
        file_path: Local filesystem path to the file.
        content_type: MIME type for the object and every part PUT.
        element: tracker#3969 — ``{"index", "suffix"}`` element ref for
            array-session redemption (one MPU per element; the engine
            derives the element key server-side). ``None`` for
            single-file sessions.
        suffix: engine#2100 — the dot-prefixed extension of a multi-format
            scalar output, sent when the descriptor advertises it in
            ``scalar_suffixes``. Rides the initiate body on both contracts;
            a capability repeats it on complete, abort and status because
            the engine holds no session binding for it. ``None`` keeps the
            wire shape of every earlier upload.
        retry_attempts: Max attempts per part PUT.
        retry_backoffs: Seconds between part retries.
        resume_attempts: Extra resume rounds after a post-retry part
            failure (default 1).
        max_parallel_parts: Concurrent part PUTs per batch (default 4;
            the memory ceiling is ``max_parallel_parts × part_size``
            buffered bytes).

    Returns:
        The ``s3_uri`` of the completion response when the engine sends
        one, else ``None``. For a negotiated suffix it is the key the
        engine stored the file under.

    Raises:
        NodeIOError: On part-PUT failure (after retries and resume) or
            local I/O failure — after the abort attempt.
        NodeExecutionError: On a malformed initiate bundle or part-count
            mismatch. Raw ``httpx.HTTPStatusError`` on control-plane
            non-2xx (the router converts any exception into
            ``fail``/``UPLOAD_FAILED``, DA-1711).
    """
    size = _file_size(file_path)
    bundle = _initiate(session, size, content_type, element=element, suffix=suffix)
    upload_id: str = bundle["upload_id"]
    is_capability = session.kind == "multipart-upload-capability"
    control_element = element if is_capability else None
    # A capability has no session binding, so the suffix chosen at initiation
    # travels with every control call; a session bound it at initiate.
    control_suffix = suffix if is_capability and element is None else None
    status_params: dict[str, object] | None = None
    if is_capability:
        status_params = {"upload_id": upload_id}
        if control_element is not None:
            status_params["index"] = control_element["index"]
            status_params["suffix"] = control_element["suffix"]
        elif control_suffix is not None:
            status_params["suffix"] = control_suffix
    part_size: int = bundle["part_size"]
    part_urls: list[str] = bundle["part_urls"]
    part_numbers = list(range(1, len(part_urls) + 1))
    total_parts = len(part_numbers)
    if total_parts == 0:
        raise NodeExecutionError(f"engine returned 0 part URLs for {file_path} ({size} bytes) — cannot upload")
    url_by_number = dict(zip(part_numbers, part_urls, strict=True))

    logger.info(
        "Starting multipart session upload file=%s size=%d parts=%d part_size=%d",
        file_path,
        size,
        total_parts,
        part_size,
    )

    etags: list[dict[str, Any]] = []
    remaining = list(part_numbers)
    resume_rounds_left = max(0, resume_attempts)
    batch_size = max(1, max_parallel_parts)
    try:
        with (
            httpx.Client(timeout=_S3_PUT_TIMEOUT) as s3_client,
            open(file_path, "rb") as fh,
            ThreadPoolExecutor(max_workers=batch_size) as pool,
        ):

            def _put(part_number: int, chunk: bytes) -> dict[str, Any]:
                return _put_one_part(
                    s3_client=s3_client,
                    presigned_url=url_by_number[part_number],
                    part_number=part_number,
                    chunk=chunk,
                    file_path=file_path,
                    content_type=content_type,
                    total_parts=total_parts,
                    retry_attempts=retry_attempts,
                    retry_backoffs=retry_backoffs,
                )

            while True:
                part_failure: Exception | None = None
                for start in range(0, len(remaining), batch_size):
                    batch = remaining[start : start + batch_size]
                    chunks = [_read_part_chunk(fh, n, part_size, file_path) for n in batch]
                    try:
                        etags.extend(pool.map(_put, batch, chunks))
                    except (NodeIOError, NodeExecutionError) as exc:
                        part_failure = exc
                        break
                if part_failure is None:
                    break
                if resume_rounds_left <= 0:
                    raise part_failure
                resume_rounds_left -= 1
                logger.warning(
                    "multipart session part failure (upload_id=%s) — "
                    "reconciling against server upload status (resume "
                    "rounds left: %d)",
                    upload_id,
                    resume_rounds_left,
                )
                confirmed, remaining = _reconcile_resume(
                    status_url=session.status_url,
                    upload_id=upload_id,
                    part_numbers=set(part_numbers),
                    failure=part_failure,
                    status_params=status_params,
                )
                etags = confirmed
                if not remaining:
                    break
    except Exception:
        logger.exception(
            "multipart session upload failed (upload_id=%s) — aborting",
            upload_id,
        )
        _abort_session(session.abort_url, upload_id, element=control_element, suffix=control_suffix)
        raise

    etags = sorted(
        ({part["part_number"]: part for part in etags}).values(),
        key=lambda part: part["part_number"],
    )
    logger.info(
        "All %d parts uploaded — completing multipart session upload (upload_id=%s)",
        total_parts,
        upload_id,
    )
    complete_body: dict[str, Any] = {"upload_id": upload_id, "parts": etags}
    if control_element is not None:
        complete_body["element"] = control_element
    if control_suffix is not None:
        complete_body["suffix"] = control_suffix
    with httpx.Client(timeout=_CONTROL_TIMEOUT) as client:
        res = client.post(session.complete_url, json=complete_body)
        res.raise_for_status()
        try:
            ack = res.json()
        except ValueError:
            return None
    s3_uri = ack.get("s3_uri") if isinstance(ack, dict) else None
    return s3_uri if isinstance(s3_uri, str) and s3_uri else None


def _file_size(file_path: str) -> int:
    """Return the file's size, wrapping OS errors as :class:`NodeIOError`."""
    try:
        return os.path.getsize(file_path)
    except OSError as exc:
        raise NodeIOError(f"cannot stat upload source: {exc}", path=file_path) from exc


def _initiate(
    session: NodeOutputUploadSession,
    size: int,
    content_type: str,
    element: dict[str, object] | None = None,
    suffix: str | None = None,
) -> dict[str, Any]:
    """Redeem the session token lazily (POST initiate_url).

    tracker#3969: array sessions carry the element ref
    (``{"index", "suffix"}``) on the initiate body — the engine derives
    the element key server-side. engine#2100: a multi-format scalar output
    carries its own ``suffix`` the same way, and the engine mints the key
    for it.

    Raises:
        NodeExecutionError: On non-2xx or a malformed response bundle.
    """
    body: dict[str, object] = {"size": size, "content_type": content_type}
    if element is not None:
        body["element"] = element
    if suffix is not None:
        body["suffix"] = suffix
    with httpx.Client(timeout=_CONTROL_TIMEOUT) as client:
        res = client.post(
            session.initiate_url,
            json=body,
        )
        res.raise_for_status()
        try:
            bundle = res.json()
        except ValueError as exc:
            raise NodeExecutionError(f"initiate response is not JSON: {exc}") from exc
    missing = [k for k in ("upload_id", "part_size", "part_urls") if not bundle.get(k)]
    if missing:
        raise NodeExecutionError(f"initiate response missing fields: {', '.join(missing)}")
    return bundle
