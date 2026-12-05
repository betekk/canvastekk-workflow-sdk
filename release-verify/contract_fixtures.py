"""Shared HTTP contract fixtures for SDK release verification (#339).

Loads the language-neutral fixture suite
(``release-verify/fixtures/http-contract-cases.json``), templates request
values against a runner-provided variable context, evaluates observed HTTP
results against per-language expectations, and captures the pinned
observation used for candidate-vs-baseline and cross-language comparison.

Pure logic only: no network, no subprocesses. The runner
(``release-verify/runner.py``) drives the actual HTTP exchanges; the unit
tests exercise this module directly.

Expectation semantics (the comparison contract):

- ``status``: exact HTTP status equality.
- ``body``: recursive subset match — every pinned key must exist with an
  equal value. Lists match by exact equality. String values may be tokens:
  ``SEMVER`` (matches ``\\d+\\.\\d+\\.\\d+``) and ``PREFIX:<p>`` (value
  starts with ``<p>``). Token-pinned fields are recorded as wildcards and
  excluded from version comparison (e.g. ``sdk_version`` legitimately
  differs between baseline and candidate).
- ``body_keys``: flat keys that must be present in the JSON body.
- ``body_keys_exact``: the JSON body's key set must equal the listed set
  (order-free). Unlike the subset pins above, this sees an added key, so it
  proves "no key appeared" across releases (#380: ``/health`` without a
  supplied application version). The observed key set is recorded, so a
  later change of the set is a ``CONTRACT_CHANGE`` between releases.
- ``headers``: lower-cased header name/value match, same token support.
- ``receiver``: a side-channel POST (callback progress ping) that must
  arrive at ``path`` with a matching body subset.

Per-language expectations (``expect_by_language``) overlay the shared
expectation; cases carrying them (or a ``known_divergence`` marker) are
excluded from cross-language divergence detection and are reported as
intentional language differences.

Each config names its node authentication (``auth``: ``api-key`` or
``none``); the runner passes it to the synthetic node's app factory.
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

SEMVER_TOKEN = "SEMVER"
PREFIX_TOKEN = "PREFIX:"
SEMVER_RE = re.compile(r"^\d+\.\d+\.\d+")

HTTP_TIMEOUT_S = 20.0


@dataclass(frozen=True)
class HttpResult:
    """One observed HTTP exchange.

    Attributes:
        status: HTTP status code (0 when the request failed at transport level).
        headers: Response headers, names lower-cased.
        body: Parsed JSON body (None when the body is not JSON).
        body_text: Raw response body text (truncated evidence).
        error: Transport-level error message, or None on success.
    """

    status: int
    headers: dict[str, str]
    body: Any
    body_text: str
    error: str | None

    @classmethod
    def from_error(cls, message: str) -> HttpResult:
        """Build a transport-failure result (no status, no body)."""
        return cls(status=0, headers={}, body=None, body_text="", error=message)


@dataclass(frozen=True)
class ReceiverHit:
    """A side-channel POST observed by the runner's callback receiver.

    A present instance means the POST arrived (``path`` + parsed body);
    ``None`` means nothing arrived within the wait window.
    """

    path: str
    body: dict[str, Any] | None


@dataclass
class CaseOutcome:
    """Evaluation of one fixture case on one leg (language x asset x config).

    Attributes:
        case_id: Fixture case identifier.
        language: ``python`` or ``typescript``.
        asset: ``candidate`` or ``baseline``.
        config: Fixture config name (``guarded`` / ``devmode`` / ``appversion``).
        passed: Whether every expectation matched.
        reasons: Human-readable failure reasons (empty when passed).
        observed: Pinned observation: concrete values of pinned fields,
            wildcard markers for token pins, receiver summary. This is the
            comparison scope — unpinned fields (``duration_ms``,
            ``execution_id`` values, full bodies) are never compared.
        error: Transport error, or None.
    """

    case_id: str
    language: str
    asset: str
    config: str
    passed: bool
    reasons: list[str] = field(default_factory=list)
    observed: dict[str, Any] = field(default_factory=dict)
    error: str | None = None


def config_auth(configs: dict[str, Any], name: str) -> str:
    """A config's node authentication, ``api-key`` or ``none``.

    The default keeps the two original configs as they were: ``guarded`` enables
    the api key and any other config does not. ``load_suite`` validates the value.
    """
    return configs[name].get("auth", "api-key" if name == "guarded" else "none")


def load_suite(path: Path) -> dict[str, Any]:
    """Load and structurally validate the fixture suite JSON.

    Args:
        path: Path to ``http-contract-cases.json``.

    Returns:
        The parsed suite document.

    Raises:
        ValueError: When the document is malformed (missing keys, duplicate
            case ids, unknown config references).
    """
    suite = json.loads(path.read_text())
    if suite.get("suite") != "http-contract":
        raise ValueError("fixture suite: unexpected suite name")
    cases = suite.get("cases")
    if not isinstance(cases, list) or not cases:
        raise ValueError("fixture suite: cases must be a non-empty list")
    configs = suite.get("configs")
    if not isinstance(configs, dict) or not configs:
        raise ValueError("fixture suite: configs must be a non-empty mapping")
    for name, config in configs.items():
        auth = config_auth(configs, name)
        if auth not in ("api-key", "none"):
            raise ValueError(f"config {name!r}: auth must be 'api-key' or 'none', found {auth!r}")
    seen: set[str] = set()
    for case in cases:
        for key in ("id", "config", "node", "request", "expect"):
            if key not in case:
                raise ValueError(f"fixture case missing {key!r}: {case}")
        if case["id"] in seen:
            raise ValueError(f"duplicate fixture case id: {case['id']}")
        seen.add(case["id"])
        if case["config"] not in configs:
            raise ValueError(f"case {case['id']}: unknown config {case['config']!r}")
        request = case["request"]
        if not request.get("method") or not request.get("path"):
            raise ValueError(f"case {case['id']}: request needs method and path")
        exact = case["expect"].get("body_keys_exact")
        if exact is not None and (
            not isinstance(exact, list) or not exact or not all(isinstance(key, str) for key in exact)
            or len(set(exact)) != len(exact)
        ):
            raise ValueError(f"case {case['id']}: body_keys_exact must be a non-empty list of unique strings")
        for language in case.get("expect_by_language", {}):
            if language not in ("python", "typescript"):
                raise ValueError(f"case {case['id']}: unknown language {language!r}")
    return suite


def load_known_exceptions(path: Path) -> dict[str, Any]:
    """Load and validate ``known_exceptions.json``.

    Args:
        path: Path to ``known_exceptions.json``.

    Returns:
        The parsed document (``known_exceptions`` + ``python_only_authoring_features``).

    Raises:
        ValueError: When an exception entry lacks id/tracker/case_ids or the
            python-only feature list is missing.
    """
    doc = json.loads(path.read_text())
    entries = doc.get("known_exceptions")
    if not isinstance(entries, list):
        raise ValueError("known_exceptions.json: known_exceptions must be a list")
    for entry in entries:
        for key in ("id", "tracker", "case_ids", "languages"):
            if key not in entry:
                raise ValueError(f"known exception entry missing {key!r}")
        if not entry["case_ids"]:
            raise ValueError(f"known exception {entry['id']}: empty case_ids")
    if not isinstance(doc.get("python_only_authoring_features"), list):
        raise ValueError("known_exceptions.json: python_only_authoring_features must be a list")
    return doc


def resolve_template(value: str, variables: dict[str, str]) -> str:
    """Replace ``$VAR`` placeholders in a string with runner variable values.

    Args:
        value: Template string (e.g. ``"$SYNTH_API_KEY"``).
        variables: Runner variable context.

    Returns:
        The resolved string.

    Raises:
        ValueError: When a referenced variable is not defined.
    """

    def _sub(match: re.Match[str]) -> str:
        name = match.group(1)
        if name not in variables:
            raise ValueError(f"unresolved template variable ${name}")
        return variables[name]

    return re.sub(r"\$([A-Z][A-Z0-9_]+)", _sub, value)


def _resolve_deep(value: Any, variables: dict[str, str]) -> Any:
    """Recursively resolve ``$VAR`` placeholders in strings inside a structure."""
    if isinstance(value, str):
        return resolve_template(value, variables)
    if isinstance(value, dict):
        return {k: _resolve_deep(v, variables) for k, v in value.items()}
    if isinstance(value, list):
        return [_resolve_deep(v, variables) for v in value]
    return value


def build_request(case: dict[str, Any], variables: dict[str, str]) -> dict[str, Any]:
    """Resolve a case's request template into a concrete request spec.

    Args:
        case: Fixture case document.
        variables: Runner variable context ($SYNTH_API_KEY, $FILE_URL, ...).

    Returns:
        A copy of the request with all placeholders resolved.
    """
    request = _resolve_deep(dict(case["request"]), variables)
    return request


def merge_expectations(case: dict[str, Any], language: str) -> dict[str, Any]:
    """Merge the shared expectation with the language overlay.

    Args:
        case: Fixture case document.
        language: ``python`` or ``typescript``.

    Returns:
        Deep-merged expectation document (language overlay wins).
    """
    expect = dict(case["expect"])
    overlay = case.get("expect_by_language", {}).get(language)
    if overlay:
        for key, value in overlay.items():
            if key in expect and isinstance(expect[key], dict) and isinstance(value, dict):
                expect[key] = {**expect[key], **value}
            else:
                expect[key] = value
    return expect


def _is_token(value: Any) -> bool:
    """True when a pinned value is a wildcard token rather than a concrete value."""
    return isinstance(value, str) and (value == SEMVER_TOKEN or value.startswith(PREFIX_TOKEN))


def _token_matches(token: str, observed: Any) -> bool:
    """Evaluate a token pin against an observed value."""
    if not isinstance(observed, str):
        return False
    if token == SEMVER_TOKEN:
        return bool(SEMVER_RE.match(observed))
    prefix = token[len(PREFIX_TOKEN) :]
    return observed.startswith(prefix)


def _matches_pin(pin: Any, observed: Any) -> bool:
    """Structural subset match of one pinned value against one observed value."""
    if isinstance(pin, dict):
        if not isinstance(observed, dict):
            return False
        return all(key in observed and _matches_pin(value, observed[key]) for key, value in pin.items())
    if isinstance(pin, list):
        if not isinstance(observed, list):
            return False
        return len(pin) == len(observed) and all(_matches_pin(p, o) for p, o in zip(pin, observed))
    if _is_token(pin):
        return _token_matches(pin, observed)
    return pin == observed


def _capture_observed(pin: Any, observed: Any) -> Any:
    """Capture the observation for a pin: concrete values, wildcards marked.

    Token pins capture ``{"$wildcard": <token>, "value": <observed>}`` so the
    report can show the observed value while the comparator skips it.
    """
    if isinstance(pin, dict):
        if not isinstance(observed, dict):
            return None
        return {key: _capture_observed(value, observed.get(key)) for key, value in pin.items()}
    if _is_token(pin):
        return {"$wildcard": pin, "value": observed}
    return observed


def _mismatch_reason(path: str, pin: Any, observed: Any) -> str:
    """A one-line failure reason for a pin mismatch."""
    if _is_token(pin):
        return f"{path}: expected {pin}, got {observed!r}"
    return f"{path}: expected {pin!r}, got {observed!r}"


def _walk_pins(pin: dict[str, Any], observed: Any, path: str, reasons: list[str], captured: dict[str, Any]) -> None:
    """Evaluate and capture one dict-level pin against the observed body."""
    if not isinstance(observed, dict):
        reasons.append(f"{path or 'body'}: expected JSON object, got {type(observed).__name__}")
        return
    for key, value in pin.items():
        if key not in observed:
            reasons.append(f"{path}{key}: missing")
            captured[key] = None
            continue
        if not _matches_pin(value, observed[key]):
            reasons.append(_mismatch_reason(f"{path}{key}", value, observed[key]))
        captured[key] = _capture_observed(value, observed[key])


def evaluate_case(
    case: dict[str, Any],
    language: str,
    asset: str,
    http_result: HttpResult,
    receiver_hit: ReceiverHit | None = None,
) -> CaseOutcome:
    """Evaluate one fixture case against one observed HTTP result.

    Args:
        case: Fixture case document.
        language: ``python`` or ``typescript``.
        asset: ``candidate`` or ``baseline``.
        http_result: The observed exchange.
        receiver_hit: The side-channel POST observed for this case, when the
            case declares a receiver.

    Returns:
        The case outcome with pass/fail, reasons, and the pinned observation.
    """
    config = case["config"]
    expect = merge_expectations(case, language)
    reasons: list[str] = []
    observed: dict[str, Any] = {}

    if http_result.error is not None:
        return CaseOutcome(
            case_id=case["id"],
            language=language,
            asset=asset,
            config=config,
            passed=False,
            reasons=[f"transport error: {http_result.error}"],
            observed={},
            error=http_result.error,
        )

    if "status" in expect:
        observed["status"] = http_result.status
        if http_result.status != expect["status"]:
            reasons.append(f"status: expected {expect['status']}, got {http_result.status}")

    if "body" in expect:
        body_observed: dict[str, Any] = {}
        _walk_pins(expect["body"], http_result.body, "body.", reasons, body_observed)
        observed["body"] = body_observed

    if "body_keys_exact" in expect:
        expected_keys = sorted(expect["body_keys_exact"])
        actual_keys = sorted(http_result.body) if isinstance(http_result.body, dict) else None
        observed["body_keys_exact"] = actual_keys
        if actual_keys is None:
            reasons.append(
                f"body keys: expected a JSON object, got {type(http_result.body).__name__}"
            )
        elif actual_keys != expected_keys:
            reasons.append(f"body keys: expected exactly {expected_keys}, got {actual_keys}")

    for key in expect.get("body_keys", []):
        if not isinstance(http_result.body, dict) or key not in http_result.body:
            reasons.append(f"body key missing: {key}")
    if expect.get("body_keys"):
        observed["body_keys"] = {
            key: bool(isinstance(http_result.body, dict) and key in http_result.body) for key in expect["body_keys"]
        }

    if "headers" in expect:
        header_observed: dict[str, Any] = {}
        for name, pin in expect["headers"].items():
            value = http_result.headers.get(name.lower())
            if value is None:
                reasons.append(f"header missing: {name}")
                header_observed[name] = None
            elif not _matches_pin(pin, value):
                reasons.append(_mismatch_reason(f"header {name}", pin, value))
                header_observed[name] = value
            else:
                header_observed[name] = _capture_observed(pin, value)
        observed["headers"] = header_observed

    receiver_spec = case.get("receiver")
    if receiver_spec:
        observed["receiver"] = _evaluate_receiver(receiver_spec, receiver_hit, reasons)

    return CaseOutcome(
        case_id=case["id"],
        language=language,
        asset=asset,
        config=config,
        passed=not reasons,
        reasons=reasons,
        observed=observed,
    )


def _evaluate_receiver(
    receiver_spec: dict[str, Any],
    receiver_hit: ReceiverHit | None,
    reasons: list[str],
) -> dict[str, Any]:
    """Evaluate a case's receiver (side-channel POST) expectation.

    Args:
        receiver_spec: The case's ``receiver`` document (path, body subset).
        receiver_hit: The observed POST (None when nothing arrived).
        reasons: Failure reasons accumulator.

    Returns:
        The receiver observation summary for the evidence record.
    """
    expected_path = receiver_spec.get("path", "")
    if receiver_hit is None:
        reasons.append(f"receiver: no POST observed at {expected_path}")
        return {"received": False, "path": expected_path}
    if receiver_hit.path != expected_path:
        reasons.append(f"receiver: expected path {expected_path}, got {receiver_hit.path}")
    captured: dict[str, Any] = {"received": True, "path": receiver_hit.path}
    body_pin = receiver_spec.get("body")
    if body_pin:
        body_reasons: list[str] = []
        body_captured: dict[str, Any] = {}
        _walk_pins(body_pin, receiver_hit.body, "receiver.body.", body_reasons, body_captured)
        reasons.extend(body_reasons)
        captured["body"] = body_captured
    return captured


def http_exchange(base_url: str, request: dict[str, Any], timeout_s: float = HTTP_TIMEOUT_S) -> HttpResult:
    """Perform one HTTP exchange with the stdlib client (runner-side helper).

    Args:
        base_url: Server base URL (``http://127.0.0.1:<port>``).
        request: Concrete request spec (method, path, headers, body/raw_body).
        timeout_s: Request timeout.

    Returns:
        The observed result, or a transport-error result.
    """
    url = base_url.rstrip("/") + request["path"]
    headers = {str(k): str(v) for k, v in request.get("headers", {}).items()}
    data: bytes | None = None
    if "raw_body" in request:
        data = request["raw_body"].encode("utf-8")
    elif request.get("body") is not None:
        data = json.dumps(request["body"]).encode("utf-8")
        headers.setdefault("content-type", "application/json")
    req = urllib.request.Request(url, data=data, headers=headers, method=request["method"])
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as response:
            body_bytes = response.read()
            return _finish_exchange(response.status, dict(response.headers.items()), body_bytes)
    except urllib.error.HTTPError as exc:
        body_bytes = exc.read() if hasattr(exc, "read") else b""
        return _finish_exchange(exc.code, dict(exc.headers.items()) if exc.headers else {}, body_bytes)
    except urllib.error.URLError as exc:
        return HttpResult.from_error(f"{type(exc.reason).__name__}: {exc.reason}")
    except TimeoutError:
        return HttpResult.from_error("request timeout")


def _finish_exchange(status: int, headers: list[tuple[str, str]] | dict[str, str], body_bytes: bytes) -> HttpResult:
    """Normalize a completed exchange into an :class:`HttpResult`."""
    items = headers.items() if isinstance(headers, dict) else headers
    lowered = {str(k).lower(): str(v) for k, v in items}
    body_text = body_bytes.decode("utf-8", errors="replace")[:2048]
    body: Any = None
    if "application/json" in lowered.get("content-type", ""):
        try:
            body = json.loads(body_text)
        except json.JSONDecodeError:
            body = None
    return HttpResult(status=status, headers=lowered, body=body, body_text=body_text, error=None)
