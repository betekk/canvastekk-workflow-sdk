#!/usr/bin/env python3
"""SDK release verification runner (#339).

Builds release-candidate artifacts from the source tree (Python wheel via
poetry, TypeScript tarball via npm), downloads the supported baseline
release assets (sha256-verified), installs each into isolated environments,
boots synthetic nodes from the INSTALLED artifacts over real loopback HTTP
(safe synthetic inputs and auth), runs the shared fixture suite
(``fixtures/http-contract-cases.json``) against all four legs
(2 languages x candidate/baseline), compares the results
(:mod:`compare`), and renders the release report (:mod:`report`).

Exit code 0 only when the comparison verdict is ``pass``.

The runner never cuts a release, publishes to existing releases, dispatches
workflows, deploys, or promotes anything — it is a verification harness
over loopback HTTP only.

Usage::

    python release-verify/runner.py [--baseline-tag v1.13.0]
        [--work-dir DIR] [--report-dir DIR] [--keep-work-dir]
        [--self-check-incompatibility]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import compare  # noqa: E402
import report  # noqa: E402
from compare import Finding  # noqa: E402
from contract_fixtures import (  # noqa: E402
    CaseOutcome,
    ReceiverHit,
    build_request,
    config_auth,
    evaluate_case,
    http_exchange,
    load_known_exceptions,
    load_suite,
    resolve_template,
)

REPO = HERE.parent
REPO_URL = "betekk/canvastekk-workflow-sdk"
DEFAULT_WORK_ROOT = Path(tempfile.gettempdir()) / "opencode" / "rv-339"

BOOT_TIMEOUT_S = 40
REQUEST_TIMEOUT_S = 20

_VERSION_RE = re.compile(r"-(\d+\.\d+\.\d+)(?:-py3-none-any)?\.(?:whl|tgz)$")


class LegError(RuntimeError):
    """A leg (language x asset) could not be prepared or served."""


def _run(cmd: list[str], *, cwd: Path | None, log_path: Path | None = None, timeout_s: int = 600) -> None:
    """Run a subprocess, capturing output to a log file; raise on failure."""
    completed = subprocess.run(
        cmd,
        cwd=str(cwd) if cwd else None,
        capture_output=True,
        text=True,
        timeout=timeout_s,
        check=False,
    )
    if log_path is not None:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        log_path.write_text(f"$ {' '.join(cmd)}\n{completed.stdout}\n{completed.stderr}")
    if completed.returncode != 0:
        tail = (completed.stdout + completed.stderr)[-2000:]
        raise LegError(f"command failed ({completed.returncode}): {' '.join(cmd)}\n{tail}")


def _sha256(path: Path) -> str:
    """Hex sha256 of a file."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _latest_release_tag(exclude_tag: str | None = None) -> str:
    """The latest published release tag (supported stable baseline).

    Args:
        exclude_tag: A tag to skip during resolution (the release lane passes
            the tag it is about to publish so the baseline resolves to the
            previously supported release, whose assets already exist).

    Returns:
        The resolved release tag.

    Raises:
        LegError: When no release resolves or gh is unavailable.
    """
    completed = subprocess.run(
        ["gh", "release", "list", "--repo", REPO_URL, "--limit", "10", "--json", "tagName"],
        capture_output=True,
        text=True,
        check=False,
    )
    if completed.returncode == 0:
        tags = [entry["tagName"] for entry in json.loads(completed.stdout)]
        if exclude_tag:
            tags = [tag for tag in tags if tag != exclude_tag]
        if tags:
            return tags[0]
    raise LegError("could not resolve the latest release tag via gh (is gh authenticated?)")


def _asset_version(filename: str) -> str:
    """Extract the version from an artifact filename."""
    match = _VERSION_RE.search(filename)
    if not match:
        raise LegError(f"cannot extract version from artifact filename: {filename}")
    return match.group(1)


def build_candidate_assets(work_dir: Path, repo: Path, logs: Path) -> tuple[Path, Path]:
    """Build the release-candidate wheel and tarball from source.

    Returns:
        (wheel_path, tarball_path) inside ``work_dir/assets/candidate``.
    """
    candidate_dir = work_dir / "assets" / "candidate"
    candidate_dir.mkdir(parents=True, exist_ok=True)
    shutil.rmtree(repo / "python" / "dist", ignore_errors=True)
    _run(["poetry", "build"], cwd=repo / "python", log_path=logs / "poetry-build.log")
    wheels = list((repo / "python" / "dist").glob("*.whl"))
    if len(wheels) != 1:
        raise LegError(f"expected exactly one built wheel, found {[w.name for w in wheels]}")
    wheel = candidate_dir / wheels[0].name
    shutil.copy2(wheels[0], wheel)

    typescript_dir = repo / "typescript"
    if not (typescript_dir / "node_modules" / ".bin" / "tsup").exists():
        _run(["npm", "ci", "--no-fund", "--no-audit"], cwd=typescript_dir, log_path=logs / "npm-ci.log", timeout_s=900)
    _run(["npm", "run", "build"], cwd=typescript_dir, log_path=logs / "npm-build.log", timeout_s=600)
    _run(
        ["npm", "pack", "--pack-destination", str(candidate_dir)],
        cwd=typescript_dir,
        log_path=logs / "npm-pack.log",
    )
    tarballs = list(candidate_dir.glob("*.tgz"))
    if len(tarballs) != 1:
        raise LegError(f"expected exactly one packed tarball, found {[t.name for t in tarballs]}")
    return wheel, tarballs[0]


def download_baseline_assets(tag: str, work_dir: Path, logs: Path) -> tuple[Path, Path]:
    """Download the baseline release assets and verify the wheel checksum.

    Returns:
        (wheel_path, tarball_path) inside ``work_dir/assets/baseline``.
    """
    baseline_dir = work_dir / "assets" / "baseline"
    baseline_dir.mkdir(parents=True, exist_ok=True)
    _run(
        [
            "gh",
            "release",
            "download",
            tag,
            "--repo",
            REPO_URL,
            "--dir",
            str(baseline_dir),
            "--pattern",
            "*.whl",
            "--pattern",
            "*.whl.sha256",
            "--pattern",
            "*.tgz",
            "--clobber",
        ],
        cwd=work_dir,
        log_path=logs / "gh-release-download.log",
        timeout_s=300,
    )
    wheels = list(baseline_dir.glob("*.whl"))
    tarballs = list(baseline_dir.glob("*.tgz"))
    if len(wheels) != 1 or len(tarballs) != 1:
        raise LegError(
            f"expected one wheel and one tarball for {tag}, found {[p.name for p in baseline_dir.iterdir()]}"
        )
    checksum_files = list(baseline_dir.glob("*.whl.sha256"))
    if checksum_files:
        expected = checksum_files[0].read_text().split()[0].strip()
        actual = _sha256(wheels[0])
        if expected != actual:
            raise LegError(f"baseline wheel sha256 mismatch: expected {expected}, got {actual}")
    return wheels[0], tarballs[0]


def prepare_python_venv(label: str, wheel: Path, work_dir: Path, logs: Path) -> Path:
    """Create an isolated venv with the wheel (fastapi extra) + uvicorn."""
    venv_dir = work_dir / f"venv-py-{label}"
    _run([sys.executable, "-m", "venv", str(venv_dir)], cwd=work_dir, log_path=logs / f"venv-{label}.log")
    pip = venv_dir / "bin" / "pip"
    _run(
        [str(pip), "install", "--quiet", f"{wheel}[fastapi]", "uvicorn>=0.54,<0.55"],
        cwd=work_dir,
        log_path=logs / f"pip-{label}.log",
        timeout_s=600,
    )
    return venv_dir


def prepare_ts_install(label: str, tarball: Path, work_dir: Path, logs: Path) -> Path:
    """Create an isolated npm install directory with the tarball + express."""
    install_dir = work_dir / f"ts-{label}"
    install_dir.mkdir(parents=True, exist_ok=True)
    (install_dir / "package.json").write_text(json.dumps({"name": "release-verify-leg", "private": True}))
    _run(
        ["npm", "install", "--no-fund", "--no-audit", str(tarball.resolve()), "express@^5.3"],
        cwd=install_dir,
        log_path=logs / f"npm-install-{label}.log",
        timeout_s=600,
    )
    shutil.copy2(HERE / "nodes" / "ts_handler.mjs", install_dir / "ts_handler.mjs")
    return install_dir


class _FileServer:
    """Loopback static file server for the synthetic file input."""

    def __init__(self, directory: Path) -> None:
        """Serve ``directory`` on an ephemeral loopback port."""

        class _Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:  # noqa: N802
                # Confined to the synthetic-payload scratch directory: a
                # traversal attempt must 404, never serve outside the dir.
                target = (directory / self.path.lstrip("/")).resolve()
                if not target.is_file() or not target.is_relative_to(directory.resolve()):
                    self.send_error(404)
                    return
                payload = target.read_bytes()
                self.send_response(200)
                self.send_header("content-type", "application/octet-stream")
                self.send_header("content-length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, fmt: str, *args: Any) -> None:
                pass

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)

    @property
    def base_url(self) -> str:
        """Base URL of the running server."""
        return f"http://127.0.0.1:{self._server.server_address[1]}"

    def start(self) -> None:
        """Start serving."""
        self._thread.start()

    def stop(self) -> None:
        """Stop serving."""
        self._server.shutdown()
        self._server.server_close()


class _LegReceiver:
    """Loopback verifier and progress callback receiver for one leg."""

    def __init__(self, node_token: str) -> None:
        self.records: list[dict[str, Any]] = []
        lock = threading.Lock()
        receiver = self

        class _Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:  # noqa: N802
                length = int(self.headers.get("content-length", 0) or 0)
                raw = self.rfile.read(length) if length else b""
                try:
                    parsed = json.loads(raw) if raw else None
                except json.JSONDecodeError:
                    parsed = None
                if self.path == "/api/nodes/verify-token":
                    valid = isinstance(parsed, dict) and parsed.get("token") == node_token
                    verdict: dict[str, Any] = {"valid": valid}
                    if valid:
                        verdict.update(run_id="release-verify", node_id="synthetic-node", exp=int(time.time()) + 60)
                    body = json.dumps(verdict).encode()
                    content_type = "application/json"
                else:
                    with lock:
                        receiver.records.append({"path": self.path, "body": parsed, "ts": time.time()})
                    body = b"ok"
                    content_type = "text/plain"
                self.send_response(200)
                self.send_header("content-type", content_type)
                self.send_header("content-length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, fmt: str, *args: Any) -> None:
                pass

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)

    @property
    def base_url(self) -> str:
        """Base URL of the running receiver."""
        return f"http://127.0.0.1:{self._server.server_address[1]}"

    def start(self) -> None:
        """Start listening."""
        self._thread.start()

    def stop(self) -> None:
        """Stop listening."""
        self._server.shutdown()
        self._server.server_close()

    def wait_for(self, path: str, timeout_s: float) -> ReceiverHit | None:
        """Wait for a POST at ``path``; return the hit or None on timeout."""
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            for record in self.records:
                if record["path"] == path:
                    return ReceiverHit(path=record["path"], body=record["body"])
            time.sleep(0.1)
        return None


class _NodeServer:
    """One booted synthetic node process (any language)."""

    def __init__(self, process: subprocess.Popen[Any], port: int, base_url: str, module_origin: str) -> None:
        """Hold the process handle and its resolved endpoint/origin."""
        self.process = process
        self.port = port
        self.base_url = base_url
        self.module_origin = module_origin

    def stop(self) -> None:
        """Terminate the process (best effort)."""
        if self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait(timeout=10)


def _boot_node(
    cmd: list[str],
    env: dict[str, str],
    work_dir: Path,
    port_file: Path,
    expected_origin_prefix: str,
    log_path: Path,
) -> _NodeServer:
    """Boot one node subprocess and wait for its handshake + readiness."""
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("wb") as log:
        process = subprocess.Popen(
            cmd,
            env=env,
            stdout=log,
            stderr=subprocess.STDOUT,
            cwd=str(work_dir),
        )
    deadline = time.monotonic() + BOOT_TIMEOUT_S
    handshake: dict[str, Any] | None = None
    while time.monotonic() < deadline:
        if port_file.is_file():
            try:
                handshake = json.loads(port_file.read_text())
            except json.JSONDecodeError:
                handshake = None
        if handshake or process.poll() is not None:
            break
        time.sleep(0.1)
    if handshake is None:
        process.terminate()
        tail = log_path.read_text(errors="replace")[-1500:]
        state = f"exited ({process.returncode})" if process.poll() is not None else "no handshake"
        raise LegError(f"node boot failed ({state}); log tail:\n{tail}")
    if handshake.get("error"):
        process.terminate()
        raise LegError(f"node boot failed: {handshake['error']}")
    port = int(handshake["port"])
    origin = str(handshake.get("module_origin", ""))
    if not handshake.get("module_origin_ok", False) or not origin.startswith(expected_origin_prefix):
        process.terminate()
        raise LegError(
            f"module origin outside the isolated install ({origin} not under {expected_origin_prefix}) — "
            "the leg would test the source tree, not the artifact (docs/decisions.md, #303)"
        )
    # Readiness: any HTTP answer (including 401) means the server is up.
    ready = False
    while time.monotonic() < deadline:
        result = http_exchange(f"http://127.0.0.1:{port}", {"method": "GET", "path": "/live"}, timeout_s=5)
        if result.error is None:
            ready = True
            break
        if process.poll() is not None:
            break
        time.sleep(0.2)
    if not ready:
        process.terminate()
        raise LegError(f"node on port {port} never answered /live within {BOOT_TIMEOUT_S}s")
    return _NodeServer(process, port, f"http://127.0.0.1:{port}", origin)


def _leg_env(config_env: dict[str, str], variables: dict[str, str], strip_python_path: bool) -> dict[str, str]:
    """Build the subprocess environment for one node boot."""
    env = dict(os.environ)
    if strip_python_path:
        env.pop("PYTHONPATH", None)
        env.pop("PYTHONHOME", None)
    for key, value in config_env.items():
        env[key] = resolve_template(value, variables)
    return env


def run_leg(
    language: str,
    asset_label: str,
    config_name: str,
    config_env: dict[str, str],
    auth_flag: str,
    cases: list[dict[str, Any]],
    boot_command: dict[str, Any],
    work_dir: Path,
    files_dir: Path,
    variables: dict[str, str],
    logs: Path,
) -> dict[str, CaseOutcome]:
    """Run every fixture case of one config for one leg.

    Args:
        language: ``python`` or ``typescript``.
        asset_label: ``candidate`` or ``baseline``.
        config_name: Fixture config name.
        config_env: Resolved-on-boot config environment variables.
        auth_flag: ``central`` or ``none``, the config's node authentication.
        cases: The config's fixture cases.
        boot_command: Language boot descriptor (see ``run_suite``).
        work_dir: Scratch directory for ports and logs (this leg run).
        files_dir: Directory holding ``synthetic-file.txt`` (served over HTTP).
        variables: Template variables for requests.
        logs: Log directory.

    Returns:
        Outcomes for this leg keyed by case id.
    """
    env = _leg_env(config_env, variables, strip_python_path=language == "python")
    kinds = sorted({case["node"] for case in cases})
    outcomes: dict[str, CaseOutcome] = {}

    file_server = _FileServer(files_dir)
    file_server.start()
    receiver = _LegReceiver(variables["SYNTH_NODE_TOKEN"])
    receiver.start()
    if auth_flag == "central":
        # Older baseline packages still accept a static key in central mode.
        env.pop("CANVASTEKK_API_KEY", None)
        env.pop("CANVASTEKK_API_KEY_NEXT", None)
        env["CWE_API_BASE_URL"] = receiver.base_url
    leg_vars = {
        **variables,
        "FILE_URL": f"{file_server.base_url}/synthetic-file.txt",
        "CALLBACK_BASE": receiver.base_url,
    }

    try:
        for kind in kinds:
            port_file = work_dir / "ports" / f"{language}-{asset_label}-{config_name}-{kind}.json"
            port_file.parent.mkdir(parents=True, exist_ok=True)
            port_file.unlink(missing_ok=True)
            log_path = logs / f"node-{language}-{asset_label}-{config_name}-{kind}.log"
            if language == "python":
                cmd = [
                    boot_command["python_bin"],
                    str(HERE / "nodes" / "python_handler.py"),
                    "--port-file",
                    str(port_file),
                    "--kind",
                    kind,
                    "--auth",
                    auth_flag,
                ]
                expected_prefix = boot_command["python_prefix"]
            else:
                cmd = [
                    boot_command["node_bin"],
                    str(boot_command["handler_path"]),
                    "--port-file",
                    str(port_file),
                    "--kind",
                    kind,
                    "--auth",
                    auth_flag,
                ]
                expected_prefix = Path(boot_command["ts_prefix"]).as_uri()
                env["RV_EXPECTED_NODE_MODULES_PREFIX"] = boot_command["ts_prefix"]
            try:
                server = _boot_node(cmd, env, work_dir, port_file, expected_prefix, log_path)
            except LegError as exc:
                message = str(exc)
                for case in cases:
                    if case["node"] == kind:
                        outcomes[case["id"]] = CaseOutcome(
                            case_id=case["id"],
                            language=language,
                            asset=asset_label,
                            config=config_name,
                            passed=False,
                            reasons=[f"leg boot failure: {message}"],
                            observed={},
                            error=message,
                        )
                continue
            boot_command.setdefault("module_origin", server.module_origin)
            try:
                for case in cases:
                    if case["node"] != kind:
                        continue
                    request = build_request(case, leg_vars)
                    result = http_exchange(server.base_url, request, timeout_s=REQUEST_TIMEOUT_S)
                    receiver_hit: ReceiverHit | None = None
                    receiver_spec = case.get("receiver")
                    if receiver_spec:
                        receiver_hit = receiver.wait_for(receiver_spec["path"], float(receiver_spec.get("timeout_s", 10)))
                    outcomes[case["id"]] = evaluate_case(case, language, asset_label, result, receiver_hit)
            finally:
                server.stop()
    finally:
        file_server.stop()
        receiver.stop()
    return outcomes


def run_suite(
    suite: dict[str, Any],
    known_exceptions: dict[str, Any],
    legs: dict[str, dict[str, Any]],
    repo_commit: str,
    baseline_tag: str,
    candidate_source: str,
    work_dir: Path,
    logs: Path,
) -> tuple[dict[tuple[str, str, str], CaseOutcome], dict[str, str], dict[str, Any]]:
    """Run every fixture case across all legs.

    Args:
        suite: Loaded fixture suite.
        known_exceptions: Loaded known-exceptions document.
        legs: Boot descriptors per language: ``{python: {python_bin,
            python_prefix}, typescript: {node_bin, ts_prefix}}`` — plus
            per-asset install roots in ``assets``.
        repo_commit: Current repository commit.
        baseline_tag: The baseline release tag.
        candidate_source: Description of the candidate provenance (built from
            source, or exact release artifacts provided).
        work_dir: Scratch directory.
        logs: Log directory.

    Returns:
        (outcomes keyed by (language, asset, case_id), module-origin map,
        run metadata).
    """
    cases_by_config: dict[str, list[dict[str, Any]]] = {}
    for case in suite["cases"]:
        cases_by_config.setdefault(case["config"], []).append(case)

    variables = {"SYNTH_NODE_TOKEN": suite["context"]["synthetic_node_token"]}
    outcomes: dict[tuple[str, str, str], CaseOutcome] = {}
    origins: dict[str, str] = {}
    for language in ("python", "typescript"):
        for asset_label in ("candidate", "baseline"):
            boot = legs[language][asset_label]
            leg_config_names = {case["config"] for case in suite["cases"]}
            for config_name in sorted(leg_config_names):
                config = suite["configs"][config_name]
                config_env = config.get("env", {})
                auth_flag = config_auth(suite["configs"], config_name)
                leg_outcomes = run_leg(
                    language,
                    asset_label,
                    config_name,
                    config_env,
                    auth_flag,
                    cases_by_config.get(config_name, []),
                    boot,
                    work_dir / "run" / f"{language}-{asset_label}-{config_name}",
                    work_dir,
                    variables,
                    logs,
                )
                for case_id, outcome in leg_outcomes.items():
                    outcomes[(language, asset_label, case_id)] = outcome
            origins[f"{language}/{asset_label}"] = boot.get("module_origin", "unresolved")
    meta = {
        "repo_commit": repo_commit,
        "baseline_tag": baseline_tag,
        "known_exceptions": known_exceptions,
        "candidate_source": candidate_source,
    }
    return outcomes, origins, meta


def _version_stamp_findings(
    outcomes: dict[tuple[str, str, str], CaseOutcome],
    assets: list[report.AssetRecord],
) -> list[Finding]:
    """Verify each leg's served sdk_version equals its artifact version.

    Ties the exact asset under comparison to the bytes that actually served
    the traffic (DA-1302 stale-artifact class guard).
    """
    findings: list[Finding] = []
    by_label = {(asset.language, asset.label): asset for asset in assets}
    for (language, asset_label, case_id), outcome in outcomes.items():
        if case_id != "manifest-plain-routes":
            continue
        asset = by_label.get((language, asset_label))
        observed = (outcome.observed.get("body") or {}).get("sdk_version")
        observed_value = observed.get("value") if isinstance(observed, dict) else observed
        if asset is None or observed_value is None:
            findings.append(
                Finding(
                    severity=compare.FATAL,
                    kind="VERSION_STAMP_MISSING",
                    case_id=case_id,
                    message=f"{language}/{asset_label}: manifest sdk_version not observed",
                    language=language,
                )
            )
            continue
        if observed_value != asset.version:
            findings.append(
                Finding(
                    severity=compare.FATAL,
                    kind="VERSION_STAMP_MISMATCH",
                    case_id=case_id,
                    message=(
                        f"{language}/{asset_label}: served sdk_version {observed_value} does not match "
                        f"artifact version {asset.version} — stale artifact or broken stamp"
                    ),
                    language=language,
                )
            )
    return findings


def _repo_commit(repo: Path) -> str:
    """Current short commit of the repository."""
    completed = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"], cwd=str(repo), capture_output=True, text=True, check=False
    )
    return completed.stdout.strip() or "unknown"


# Each self-check fails one candidate outcome on purpose and requires a failing verdict: a general
# execution failure, and a drift of each default contract (#427). The injections are named so a
# check that has stopped biting is reported, never silently skipped.
SELF_CHECK_INJECTIONS: tuple[tuple[str, str, str, str], ...] = (
    ("python", "candidate", "execute-success", "execution failure"),
    ("typescript", "candidate", "manifest-plain-routes", "hook-less default-contract drift"),
    ("typescript", "candidate", "manifest-hooked-routes", "hooked default-contract drift"),
)


def self_check_incompatibilities(
    cases: list[dict[str, Any]],
    outcomes: dict[tuple[str, str, str], CaseOutcome],
    known_exceptions: dict[str, Any],
) -> list[str]:
    """Fail each injected outcome in turn and name the injections that did not fail the check.

    Args:
        cases: Fixture case documents.
        outcomes: Real outcomes keyed by (language, asset, case_id).
        known_exceptions: Parsed ``known_exceptions.json`` document.

    Returns:
        The label of every injection whose doctored run still passed; empty when the check bites.
    """
    survived: list[str] = []
    for language, asset, case_id, label in SELF_CHECK_INJECTIONS:
        key = (language, asset, case_id)
        if key not in outcomes:
            survived.append(label)
            continue
        doctored = dict(outcomes)
        doctored[key] = CaseOutcome(
            case_id=case_id,
            language=language,
            asset=asset,
            config=outcomes[key].config,
            passed=False,
            reasons=[f"self-check injected: {label}"],
            observed={"status": 500},
        )
        if compare.compare_suite(cases, doctored, known_exceptions).verdict != compare.FATAL:
            survived.append(label)
    return survived


def main() -> int:
    """Run the release verification; exit 0 only on a passing verdict."""
    parser = argparse.ArgumentParser(description="SDK release verification runner (#339)")
    parser.add_argument("--baseline-tag", default=None, help="baseline release tag (default: latest)")
    parser.add_argument(
        "--exclude-tag",
        default=None,
        help="skip this tag during latest-baseline resolution (the release lane passes the tag it is publishing)",
    )
    parser.add_argument(
        "--candidate-wheel",
        default=None,
        help="path to a pre-built candidate wheel — verify these EXACT artifacts instead of building from source",
    )
    parser.add_argument(
        "--candidate-tarball",
        default=None,
        help="path to a pre-built candidate tarball — verify these EXACT artifacts instead of building from source",
    )
    parser.add_argument("--repo-root", default=str(REPO), help="repository root")
    parser.add_argument("--work-dir", default=None, help="scratch directory (default: temp)")
    parser.add_argument("--report-dir", default=str(REPO / "release-verify" / "reports"), help="report output directory")
    parser.add_argument("--keep-work-dir", action="store_true", help="keep the scratch directory")
    parser.add_argument(
        "--self-check-incompatibility",
        action="store_true",
        help="after the real run, fail one candidate outcome per injection (an execution, each default contract) "
        "and require the comparator to fail",
    )
    args = parser.parse_args()

    repo = Path(args.repo_root).resolve()
    work_dir = Path(args.work_dir).resolve() if args.work_dir else Path(tempfile.mkdtemp(prefix="rv-339-", dir=str(DEFAULT_WORK_ROOT.parent)))
    work_dir.mkdir(parents=True, exist_ok=True)
    logs = work_dir / "logs"
    report_dir = Path(args.report_dir).resolve()
    report_dir.mkdir(parents=True, exist_ok=True)

    candidate_source = "dev worktree (built from source)"
    baseline_tag = args.baseline_tag or _latest_release_tag(exclude_tag=args.exclude_tag)
    print(f"[rv] baseline tag: {baseline_tag}")
    print(f"[rv] work dir: {work_dir}")

    try:
        suite = load_suite(HERE / "fixtures" / "http-contract-cases.json")
        known_exceptions = load_known_exceptions(HERE / "known_exceptions.json")

        if args.candidate_wheel or args.candidate_tarball:
            if not (args.candidate_wheel and args.candidate_tarball):
                raise LegError("--candidate-wheel and --candidate-tarball must be provided together")
            candidate_dir = work_dir / "assets" / "candidate"
            candidate_dir.mkdir(parents=True, exist_ok=True)
            candidate_wheel = candidate_dir / Path(args.candidate_wheel).name
            candidate_tgz = candidate_dir / Path(args.candidate_tarball).name
            shutil.copy2(Path(args.candidate_wheel).resolve(), candidate_wheel)
            shutil.copy2(Path(args.candidate_tarball).resolve(), candidate_tgz)
            print("[rv] candidate artifacts provided (exact release artifacts; no source build)")
            print(f"[rv] candidate wheel: {candidate_wheel.name}")
            print(f"[rv] candidate tarball: {candidate_tgz.name}")
            candidate_source = "release candidate artifacts (provided; not rebuilt from source)"
        else:
            print("[rv] building candidate artifacts (poetry build, npm build + pack)...")
            candidate_wheel, candidate_tgz = build_candidate_assets(work_dir, repo, logs)
            print(f"[rv] candidate wheel: {candidate_wheel.name}")
            print(f"[rv] candidate tarball: {candidate_tgz.name}")

        print(f"[rv] downloading baseline assets for {baseline_tag}...")
        baseline_wheel, baseline_tgz = download_baseline_assets(baseline_tag, work_dir, logs)
        print(f"[rv] baseline wheel: {baseline_wheel.name} (sha256 verified)")
        print(f"[rv] baseline tarball: {baseline_tgz.name}")

        print("[rv] preparing isolated python venvs...")
        py_candidate = prepare_python_venv("candidate", candidate_wheel, work_dir, logs)
        py_baseline = prepare_python_venv("baseline", baseline_wheel, work_dir, logs)
        print("[rv] preparing isolated npm installs...")
        ts_candidate = prepare_ts_install("candidate", candidate_tgz, work_dir, logs)
        ts_baseline = prepare_ts_install("baseline", baseline_tgz, work_dir, logs)

        (work_dir / "synthetic-file.txt").write_text(suite["context"]["file_payload"])
        node_bin = shutil.which("node") or "node"
        legs = {
            "python": {
                "candidate": {
                    "python_bin": str(py_candidate / "bin" / "python"),
                    "python_prefix": str(py_candidate),
                },
                "baseline": {
                    "python_bin": str(py_baseline / "bin" / "python"),
                    "python_prefix": str(py_baseline),
                },
            },
            "typescript": {
                "candidate": {
                    "node_bin": node_bin,
                    "ts_prefix": str(ts_candidate / "node_modules"),
                    "handler_path": str(ts_candidate / "ts_handler.mjs"),
                },
                "baseline": {
                    "node_bin": node_bin,
                    "ts_prefix": str(ts_baseline / "node_modules"),
                    "handler_path": str(ts_baseline / "ts_handler.mjs"),
                },
            },
        }

        print(f"[rv] running fixture suite across 4 legs x {len(suite['configs'])} configs...")
        outcomes, origins, meta = run_suite(
            suite, known_exceptions, legs, _repo_commit(repo), baseline_tag, candidate_source, work_dir, logs
        )
        ran = sum(1 for o in outcomes.values() if o.error is None)
        passed = sum(1 for o in outcomes.values() if o.passed)
        print(f"[rv] case runs: {ran}/{len(suite['cases']) * 4} executed, {passed} passed pins")

        # Record the module origin each leg actually served from.
        for language in ("python", "typescript"):
            for asset_label in ("candidate", "baseline"):
                origin = origins.get(f"{language}/{asset_label}", "")
                legs[language][asset_label]["module_origin"] = origin

        assets = [
            report.AssetRecord(
                "candidate",
                "python",
                candidate_wheel.name,
                _sha256(candidate_wheel),
                _asset_version(candidate_wheel.name),
                candidate_source,
                origins.get("python/candidate"),
            ),
            report.AssetRecord(
                "baseline",
                "python",
                baseline_wheel.name,
                _sha256(baseline_wheel),
                _asset_version(baseline_wheel.name),
                f"release {baseline_tag}",
                origins.get("python/baseline"),
            ),
            report.AssetRecord(
                "candidate",
                "typescript",
                candidate_tgz.name,
                _sha256(candidate_tgz),
                _asset_version(candidate_tgz.name),
                candidate_source,
                origins.get("typescript/candidate"),
            ),
            report.AssetRecord(
                "baseline",
                "typescript",
                baseline_tgz.name,
                _sha256(baseline_tgz),
                _asset_version(baseline_tgz.name),
                f"release {baseline_tag}",
                origins.get("typescript/baseline"),
            ),
        ]

        comparison = compare.compare_suite(suite["cases"], outcomes, known_exceptions)
        stamp_findings = _version_stamp_findings(outcomes, assets)
        comparison.findings.extend(stamp_findings)
        comparison.findings.sort(key=lambda f: (f.case_id, f.severity != compare.FATAL, f.kind))
        if stamp_findings and comparison.verdict != compare.FATAL:
            comparison.verdict = "fail"

        json_text = report.render_json(comparison, assets, outcomes, meta)
        markdown_text = report.render_markdown(comparison, assets, outcomes, meta, suite["cases"])
        (report_dir / "release-report.json").write_text(json_text)
        (report_dir / "release-report.md").write_text(markdown_text)
        print(f"[rv] report written: {report_dir / 'release-report.md'}")

        counts = report.severity_counts(comparison)
        print(f"[rv] verdict: {comparison.verdict.upper()} (fail={counts['fail']} warn={counts['warn']} info={counts['info']})")

        if args.self_check_incompatibility:
            survived = self_check_incompatibilities(suite["cases"], outcomes, known_exceptions)
            for _language, _asset, _case_id, label in SELF_CHECK_INJECTIONS:
                if label in survived:
                    print(f"[rv] SELF-CHECK FAILED: an injected {label} did NOT fail the check")
                else:
                    print(f"[rv] SELF-CHECK OK: an injected {label} fails the check")
            if survived:
                return 1

        return 0 if comparison.verdict == "pass" else 1
    except LegError as exc:
        print(f"[rv] FATAL: {exc}", file=sys.stderr)
        return 2
    finally:
        if not args.keep_work_dir:
            shutil.rmtree(work_dir, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
