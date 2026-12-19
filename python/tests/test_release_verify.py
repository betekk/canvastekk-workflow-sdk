"""Unit tests for the SDK release verification harness (#339).

Covers the pure logic of the harness: fixture-suite structure, the
expectation evaluator, the comparator (including the acceptance criterion
that a known incompatible change fails the check, that a known exception
cannot hide a new regression, and that the served default contract is
compared across languages for a hook-less and a hooked node, #427), the
runner's self-check, the known-exceptions contract, and the report
renderers.

No network, no subprocesses: the full four-leg loopback run lives in the
release-verify workflow and the runner itself.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import pytest

REPO = Path(__file__).resolve().parents[2]
RV = REPO / "release-verify"

pytestmark = pytest.mark.skipif(not RV.is_dir(), reason="release-verify/ absent (wheel-only checkout)")

if RV.is_dir():
    sys.path.insert(0, str(RV))
    import compare as compare_mod  # noqa: E402
    import contract_fixtures as cf  # noqa: E402
    import report as report_mod  # noqa: E402

SUITE_PATH = RV / "fixtures" / "http-contract-cases.json"
EXCEPTIONS_PATH = RV / "known_exceptions.json"

ROUTES_WITHOUT_HOOK = ["/execute", "/health", "/manifest", "/metrics", "/live", "/ready"]
ROUTES_WITH_HOOK = ["/execute", "/health", "/manifest", "/hook", "/metrics", "/live", "/ready"]

# The two default-contract cases (#427): a node without a hook() override and one with it.
DEFAULT_CONTRACT_CASES = ("manifest-plain-routes", "manifest-hooked-routes")

# A stand-in tracked issue. No exception ships since the /hook one retired with #427, and the
# comparator's exception mechanism is still covered against one.
SYNTHETIC_EXCEPTIONS: dict[str, Any] = {
    "known_exceptions": [
        {
            "id": "synthetic-ts-exception",
            "tracker": "example/tracker#1",
            "languages": ["typescript"],
            "case_ids": ["hook-no-override"],
            "description": "A stand-in for a tracked TypeScript issue.",
            "follow_up": "None: the entry exists to exercise the comparator.",
        }
    ],
    "python_only_authoring_features": [],
}


def _suite() -> dict[str, Any]:
    return cf.load_suite(SUITE_PATH)


def _exceptions() -> dict[str, Any]:
    return cf.load_known_exceptions(EXCEPTIONS_PATH)


def _case(suite: dict[str, Any], case_id: str) -> dict[str, Any]:
    return next(case for case in suite["cases"] if case["id"] == case_id)


def _legs(
    case_id: str,
    *,
    config: str = "guarded",
    observed: dict[str, Any] | None = None,
    passed: bool = True,
) -> dict[tuple[str, str, str], Any]:
    """Four green leg outcomes for one case, optionally overridden."""
    outcomes: dict[tuple[str, str, str], Any] = {}
    for language in ("python", "typescript"):
        for asset in ("baseline", "candidate"):
            outcomes[(language, asset, case_id)] = cf.CaseOutcome(
                case_id=case_id,
                language=language,
                asset=asset,
                config=config,
                passed=passed,
                observed=observed if observed is not None else {"status": 200},
            )
    return outcomes


def _green_suite_outcomes() -> dict[tuple[str, str, str], Any]:
    """A full green run: every case passes with identical observations."""
    outcomes: dict[tuple[str, str, str], Any] = {}
    for case in _suite()["cases"]:
        outcomes.update(_legs(case["id"], config=case["config"]))
    return outcomes


def _http(status: int, body: Any, headers: dict[str, str] | None = None) -> cf.HttpResult:
    return cf.HttpResult(status=status, headers=headers or {}, body=body, body_text=json.dumps(body), error=None)


def _manifest_body(slug: str, routes: list[str]) -> dict[str, Any]:
    """A served `/manifest` body for a synthetic node: its identity and its contract routes."""
    return {
        "id": f"{slug}-v1.0.0",
        "slug": slug,
        "version": "1.0.0",
        "mode": "production",
        "sdk_version": "1.27.1",
        "contract": {"routes": routes},
    }


# The body that passes each default-contract case's shipped pin.
PINNED_MANIFEST_BODIES = {
    "manifest-plain-routes": _manifest_body("release-verify-echo", ROUTES_WITHOUT_HOOK),
    "manifest-hooked-routes": _manifest_body("release-verify-hooked", ROUTES_WITH_HOOK),
}


# ---------------------------------------------------------------------------
# 4.1 Fixture-suite structure
# ---------------------------------------------------------------------------


class TestFixtureSuite:
    """The shipped fixture suite is structurally valid."""

    def test_loads_with_unique_case_ids(self) -> None:
        suite = _suite()
        ids = [case["id"] for case in suite["cases"]]
        assert len(ids) == len(set(ids))
        assert len(ids) >= 25

    def test_every_case_declares_config_node_and_expectation(self) -> None:
        suite = _suite()
        for case in suite["cases"]:
            assert case["config"] in suite["configs"]
            assert case["node"]
            assert isinstance(case["expect"], dict)

    def test_coverage_of_ticket_surface(self) -> None:
        """Routes, auth, protocols, dry-run, envelopes, file/callback, hooks."""
        suite = _suite()
        ids = {case["id"] for case in suite["cases"]}
        for required in (
            "live-probe",
            "ready-probe",
            "health-probe",
            "manifest-plain-routes",
            "manifest-explicit-contract-routes",
            "manifest-hooked-routes",
            "auth-missing-key",
            "auth-wrong-key",
            "execute-success",
            "execute-protocol2",
            "execute-dryrun-supported",
            "execute-dryrun-unsupported",
            "execute-node-failure",
            "execute-missing-run-id",
            "hook-no-override",
            "hook-override",
            "file-input-download",
            "callback-progress-ping",
            "health-app-version",
        ):
            assert required in ids, f"fixture case missing: {required}"

    @pytest.mark.parametrize("exact", ["[]", '"status"', '["status", "status"]', '[1]'], ids=["empty", "not-a-list", "duplicate", "not-strings"])
    def test_body_keys_exact_must_be_a_non_empty_list_of_unique_strings(self, tmp_path: Path, exact: str) -> None:
        suite = json.loads(SUITE_PATH.read_text())
        suite["cases"][2]["expect"]["body_keys_exact"] = json.loads(exact)  # health-probe
        path = tmp_path / "suite.json"
        path.write_text(json.dumps(suite))

        with pytest.raises(ValueError, match="body_keys_exact"):
            cf.load_suite(path)

    def test_a_config_with_an_unknown_auth_is_rejected(self, tmp_path: Path) -> None:
        suite = json.loads(SUITE_PATH.read_text())
        suite["configs"]["guarded"]["auth"] = "bearer"
        path = tmp_path / "suite.json"
        path.write_text(json.dumps(suite))

        with pytest.raises(ValueError, match="auth must be"):
            cf.load_suite(path)

    def test_hook_coverage_with_and_without_override(self) -> None:
        suite = _suite()
        hooked = {case["node"] for case in suite["cases"] if case["id"] == "hook-override"}
        plain = {case["node"] for case in suite["cases"] if case["id"] == "hook-no-override"}
        assert hooked != plain

    def test_malformed_case_rejected_missing_id(self, tmp_path: Path) -> None:
        bad = {"suite": "http-contract", "configs": {"guarded": {"env": {}}}, "cases": [{"config": "guarded"}]}
        path = tmp_path / "bad-suite.json"
        path.write_text(json.dumps(bad))
        with pytest.raises(ValueError, match="missing 'id'"):
            cf.load_suite(path)

    def test_duplicate_case_ids_rejected(self, tmp_path: Path) -> None:
        case = {"id": "x", "config": "guarded", "node": "echo", "request": {"method": "GET", "path": "/"}, "expect": {}}
        bad = {"suite": "http-contract", "configs": {"guarded": {"env": {}}}, "cases": [case, dict(case)]}
        path = tmp_path / "bad-suite.json"
        path.write_text(json.dumps(bad))
        with pytest.raises(ValueError, match="duplicate"):
            cf.load_suite(path)

    def test_unknown_language_overlay_rejected(self, tmp_path: Path) -> None:
        case = {
            "id": "x",
            "config": "guarded",
            "node": "echo",
            "request": {"method": "GET", "path": "/"},
            "expect": {},
            "expect_by_language": {"rust": {}},
        }
        bad = {"suite": "http-contract", "configs": {"guarded": {"env": {}}}, "cases": [case]}
        path = tmp_path / "bad-suite.json"
        path.write_text(json.dumps(bad))
        with pytest.raises(ValueError, match="unknown language"):
            cf.load_suite(path)


# ---------------------------------------------------------------------------
# 4.2 Expectation evaluator
# ---------------------------------------------------------------------------


class TestExpectationEvaluator:
    """evaluate_case applies status/body/keys/header/receiver pins."""

    def test_body_subset_pass_captures_observation(self) -> None:
        case = _case(_suite(), "execute-success")
        result = _http(
            200,
            {
                "execution_id": "e1",
                "status": "pass",
                "outputs": {"message": "synthetic-42"},
                "token_usage": 0,
                "duration_ms": 12,
                "dry_run": False,
            },
            headers={"x-sdk-version": "1.13.0"},
        )
        outcome = cf.evaluate_case(case, "python", "baseline", result)
        assert outcome.passed, outcome.reasons
        assert outcome.observed["body"]["status"] == "pass"

    def test_status_mismatch_reports_reason(self) -> None:
        case = _case(_suite(), "live-probe")
        outcome = cf.evaluate_case(case, "typescript", "candidate", _http(503, {"status": "alive"}))
        assert not outcome.passed
        assert any("status" in reason for reason in outcome.reasons)

    def test_semver_token_wildcard_capture(self) -> None:
        case = _case(_suite(), "sdk-version-header")
        result = _http(200, {"status": "alive"}, headers={"x-sdk-version": "1.13.0"})
        outcome = cf.evaluate_case(case, "python", "baseline", result)
        assert outcome.passed, outcome.reasons
        captured = outcome.observed["headers"]["x-sdk-version"]
        assert captured == {"$wildcard": "SEMVER", "value": "1.13.0"}

    def test_prefix_token(self) -> None:
        case = _case(_suite(), "execute-dryrun-supported")
        result = _http(200, {"execution_id": "dryrun-e1", "status": "pass", "dry_run": True, "token_usage": 0})
        outcome = cf.evaluate_case(case, "python", "candidate", result)
        assert outcome.passed, outcome.reasons

    def test_body_key_missing(self) -> None:
        case = _case(_suite(), "health-probe")
        result = _http(200, {"status": "healthy"})
        outcome = cf.evaluate_case(case, "python", "baseline", result)
        assert not outcome.passed
        assert any("node_id" in reason for reason in outcome.reasons)

    def test_body_keys_exact_passes_regardless_of_order_and_captures_the_sorted_set(self) -> None:
        case = _case(_suite(), "health-probe")
        outcome = cf.evaluate_case(case, "python", "candidate", _http(200, UNCONFIGURED_HEALTH_REVERSED))

        assert outcome.passed, outcome.reasons
        assert outcome.observed["body_keys_exact"] == ["checks", "node_id", "status", "version"]

    def test_body_keys_exact_fails_on_an_added_key(self) -> None:
        """A subset pin cannot see this: every pinned key is present, one more arrived."""
        case = _case(_suite(), "health-probe")
        outcome = cf.evaluate_case(case, "python", "candidate", _http(200, SUPPLIED_HEALTH))

        assert not outcome.passed
        assert any("app_version" in reason for reason in outcome.reasons), outcome.reasons

    def test_body_keys_exact_fails_on_a_missing_key(self) -> None:
        case = _case(_suite(), "health-probe")
        outcome = cf.evaluate_case(case, "python", "candidate", _http(200, {"status": "healthy", "node_id": "n", "version": "1"}))

        assert not outcome.passed
        assert any("expected exactly" in reason for reason in outcome.reasons), outcome.reasons

    @pytest.mark.parametrize("body", [["healthy"], None], ids=["array", "not-json"])
    def test_body_keys_exact_fails_on_a_non_object_body(self, body: Any) -> None:
        case = _case(_suite(), "health-probe")
        outcome = cf.evaluate_case(case, "python", "candidate", _http(200, body))

        assert not outcome.passed
        assert any("expected a JSON object" in reason for reason in outcome.reasons), outcome.reasons

    def test_the_supplied_app_version_case_needs_the_field(self) -> None:
        case = _case(_suite(), "health-app-version")
        supplied = cf.evaluate_case(case, "python", "candidate", _http(200, SUPPLIED_HEALTH))
        older = cf.evaluate_case(case, "python", "baseline", _http(200, UNCONFIGURED_HEALTH))

        assert supplied.passed, supplied.reasons
        assert not older.passed
        assert any("app_version: missing" in reason for reason in older.reasons), older.reasons

    def test_language_overlay_applies(self) -> None:
        case = _case(_suite(), "execute-missing-run-id")
        body = {"detail": "Request body failed validation"}
        py = cf.evaluate_case(case, "python", "baseline", _http(422, body))
        ts = cf.evaluate_case(case, "typescript", "baseline", _http(400, {"detail": "Invalid request body", "errors": []}))
        assert py.passed, py.reasons
        assert ts.passed, ts.reasons
        assert not cf.evaluate_case(case, "python", "baseline", _http(400, body)).passed

    def test_receiver_hit_and_miss(self) -> None:
        case = _case(_suite(), "callback-progress-ping")
        result = _http(200, {"status": "pass"})
        hit = cf.ReceiverHit(path="/progress", body={"execution_id": "rv-exec-1", "percent": 50, "message": "halfway"})
        outcome = cf.evaluate_case(case, "python", "baseline", result, hit)
        assert outcome.passed, outcome.reasons
        missed = cf.evaluate_case(case, "python", "baseline", result, None)
        assert not missed.passed
        assert any("receiver" in reason for reason in missed.reasons)

    def test_transport_error_outcome(self) -> None:
        case = _case(_suite(), "live-probe")
        outcome = cf.evaluate_case(case, "python", "baseline", cf.HttpResult.from_error("connection refused"))
        assert not outcome.passed
        assert outcome.error == "connection refused"

    def test_request_templating(self) -> None:
        case = _case(_suite(), "auth-wrong-key")
        request = cf.build_request(case, {"SYNTH_NODE_TOKEN": "node-token"})
        assert request["headers"]["x-api-key"] == "rv-wrong-key"
        guarded = cf.build_request(_case(_suite(), "auth-missing-key"), {"SYNTH_NODE_TOKEN": "node-token"})
        assert "x-api-key" not in guarded["headers"]


# ---------------------------------------------------------------------------
# 4.3 Comparator
# ---------------------------------------------------------------------------


HEALTH_KEYS = {"status": "healthy", "node_id": "release-verify-echo-v1.0.0", "version": "1.0.0", "checks": {}}
UNCONFIGURED_HEALTH = dict(HEALTH_KEYS)
UNCONFIGURED_HEALTH_REVERSED = dict(reversed(list(HEALTH_KEYS.items())))
SUPPLIED_HEALTH = {**HEALTH_KEYS, "app_version": "9.9.9"}


# ---------------------------------------------------------------------------
# 4.3 Comparator
# ---------------------------------------------------------------------------


class TestComparator:
    """The comparison gate: incompatible changes fail, exceptions stay honest."""

    def _compare(self, outcomes: dict[tuple[str, str, str], Any]) -> Any:
        return compare_mod.compare_suite(_suite()["cases"], outcomes, _exceptions())

    @staticmethod
    def _run_evaluated(bodies: dict[str, tuple[Any, Any]]) -> dict[tuple[str, str, str], Any]:
        """A full run built from real bodies: green everywhere except for the given (case: baseline, candidate) bodies."""
        outcomes: dict[tuple[str, str, str], Any] = {}
        for case in _suite()["cases"]:
            for language in ("python", "typescript"):
                for asset in ("baseline", "candidate"):
                    key = (language, asset, case["id"])
                    if case["id"] in bodies:
                        body = bodies[case["id"]][0 if asset == "baseline" else 1]
                        outcomes[key] = cf.evaluate_case(case, language, asset, _http(200, body))
                    else:
                        outcomes[key] = cf.CaseOutcome(
                            case_id=case["id"], language=language, asset=asset, config=case["config"],
                            passed=True, observed={"status": 200},
                        )
        return outcomes

    @staticmethod
    def _evaluated_legs(case_id: str, legs: dict[tuple[str, str], Any]) -> dict[tuple[str, str, str], Any]:
        """A full run where every leg of one case is evaluated against a real body.

        A leg named in ``legs`` gets that body; the other legs of that case get the body that passes
        the shipped pin, so all four of its observations are real and the cross-language comparison
        sees them. Every other case is green.
        """
        suite = _suite()
        case = _case(suite, case_id)
        outcomes: dict[tuple[str, str, str], Any] = {}
        for other in suite["cases"]:
            for language in ("python", "typescript"):
                for asset in ("baseline", "candidate"):
                    key = (language, asset, other["id"])
                    if other["id"] == case_id:
                        body = legs.get((language, asset), PINNED_MANIFEST_BODIES[case_id])
                        outcomes[key] = cf.evaluate_case(case, language, asset, _http(200, body))
                    else:
                        outcomes[key] = cf.CaseOutcome(
                            case_id=other["id"], language=language, asset=asset, config=other["config"],
                            passed=True, observed={"status": 200},
                        )
        return outcomes

    def _compare_with(self, outcomes: dict[tuple[str, str, str], Any], exceptions: dict[str, Any]) -> Any:
        return compare_mod.compare_suite(_suite()["cases"], outcomes, exceptions)

    def test_an_unconfigured_health_body_that_gains_a_key_is_a_regression(self) -> None:
        """The candidate leaks app_version into the unconfigured shape: fatal on both languages."""
        outcomes = self._run_evaluated({"health-probe": (UNCONFIGURED_HEALTH, SUPPLIED_HEALTH)})

        result = self._compare(outcomes)

        assert result.verdict == "fail"
        regressions = [f for f in result.findings if f.kind == "REGRESSION"]
        assert {f.language for f in regressions} == {"python", "typescript"}

    def test_an_unconfigured_health_body_that_loses_a_key_is_a_regression(self) -> None:
        outcomes = self._run_evaluated({"health-probe": (UNCONFIGURED_HEALTH, {"status": "healthy", "node_id": "n", "version": "1"})})

        assert self._compare(outcomes).verdict == "fail"

    def test_the_same_unconfigured_health_body_on_both_releases_passes(self) -> None:
        outcomes = self._run_evaluated({"health-probe": (UNCONFIGURED_HEALTH, UNCONFIGURED_HEALTH_REVERSED)})

        result = self._compare(outcomes)

        assert result.verdict == "pass", [f.message for f in result.findings if f.severity == compare_mod.FATAL]

    def test_the_supplied_app_version_against_the_older_release_is_an_improvement(self) -> None:
        """The baseline predates the field (its pin fails), the candidate serves it: info, never fatal."""
        outcomes = self._run_evaluated({"health-app-version": (UNCONFIGURED_HEALTH, SUPPLIED_HEALTH)})

        result = self._compare(outcomes)

        assert result.verdict == "pass", [f.message for f in result.findings if f.severity == compare_mod.FATAL]
        improvements = [f for f in result.findings if f.kind == "IMPROVEMENT"]
        assert {f.language for f in improvements} == {"python", "typescript"}
        assert {f.case_id for f in improvements} == {"health-app-version"}

    def test_a_hookless_node_advertising_hook_fails_on_typescript(self) -> None:
        """#427: a default contract that lists /hook on a node answering it with 501 is fatal, on both versions."""
        advertising = _manifest_body("release-verify-echo", ROUTES_WITH_HOOK)
        outcomes = self._evaluated_legs(
            "manifest-plain-routes", {("typescript", "baseline"): advertising, ("typescript", "candidate"): advertising}
        )

        result = self._compare(outcomes)

        assert result.verdict == "fail"
        fatal = [f for f in result.findings if f.severity == compare_mod.FATAL]
        assert [(f.kind, f.language, f.case_id) for f in fatal] == [
            ("EXPECTATION_UNMET", "typescript", "manifest-plain-routes")
        ]

    def test_the_fix_against_the_published_release_is_an_improvement_and_a_convergence(self) -> None:
        """The published TypeScript release still advertises /hook; the candidate no longer does: info only."""
        published = _manifest_body("release-verify-echo", ROUTES_WITH_HOOK)
        outcomes = self._evaluated_legs("manifest-plain-routes", {("typescript", "baseline"): published})

        result = self._compare(outcomes)

        assert result.verdict == "pass", [f.message for f in result.findings if f.severity == compare_mod.FATAL]
        assert sorted((f.kind, f.language) for f in result.findings if f.case_id == "manifest-plain-routes") == [
            ("CONVERGENCE", None),
            ("IMPROVEMENT", "typescript"),
        ]

    def test_a_hooked_node_that_drops_hook_is_a_regression(self) -> None:
        """The hooked node's default contract is compared too: a candidate that loses /hook is fatal."""
        dropped = _manifest_body("release-verify-hooked", ROUTES_WITHOUT_HOOK)
        outcomes = self._evaluated_legs("manifest-hooked-routes", {("typescript", "candidate"): dropped})

        result = self._compare(outcomes)

        assert result.verdict == "fail"
        regressions = [(f.language, f.case_id) for f in result.findings if f.kind == "REGRESSION"]
        assert ("typescript", "manifest-hooked-routes") in regressions

    def test_all_green_passes_with_no_open_exception(self) -> None:
        """No exception ships (#427 retired the /hook one), so a green run carries no exception finding."""
        result = self._compare(_green_suite_outcomes())
        assert result.verdict == "pass"
        assert not [f for f in result.findings if f.kind.startswith("KNOWN_EXCEPTION")]

    def test_known_incompatible_change_fails_the_check(self) -> None:
        """AC: a known incompatible change makes the check fail."""
        suite = _suite()
        outcomes: dict[tuple[str, str, str], Any] = {}
        for case in suite["cases"]:
            outcomes.update(_legs(case["id"], config=case["config"]))
        outcomes[("python", "candidate", "execute-success")] = cf.CaseOutcome(
            case_id="execute-success", language="python", asset="candidate", config="guarded",
            passed=False, reasons=["status: expected 200, got 500"], observed={"status": 500},
        )
        result = self._compare(outcomes)
        assert result.verdict == "fail"
        kinds = {f.kind for f in result.findings if f.severity == compare_mod.FATAL}
        assert "REGRESSION" in kinds

    def test_known_exception_drift_fails_with_tracker(self) -> None:
        """A case a tracked exception covers cannot drift: fatal, and the finding names the tracker."""
        outcomes = _green_suite_outcomes()
        outcomes[("typescript", "candidate", "hook-no-override")] = cf.CaseOutcome(
            case_id="hook-no-override", language="typescript", asset="candidate", config="guarded",
            passed=False, reasons=["status: expected 501, got 500"], observed={"status": 500},
        )
        result = self._compare_with(outcomes, SYNTHETIC_EXCEPTIONS)
        assert result.verdict == "fail"
        drift = [f for f in result.findings if f.kind == "KNOWN_EXCEPTION_DRIFT"]
        assert [f.tracker for f in drift] == ["example/tracker#1"]

    def test_exception_cannot_hide_new_regression(self) -> None:
        """A drift on a covered case plus an unrelated regression: both surface."""
        outcomes = _green_suite_outcomes()
        outcomes[("typescript", "candidate", "hook-no-override")] = cf.CaseOutcome(
            case_id="hook-no-override", language="typescript", asset="candidate", config="guarded",
            passed=False, reasons=["status: expected 501, got 500"], observed={"status": 500},
        )
        outcomes[("typescript", "candidate", "execute-success")] = cf.CaseOutcome(
            case_id="execute-success", language="typescript", asset="candidate", config="guarded",
            passed=False, reasons=["status: expected 200, got 500"], observed={"status": 500},
        )
        result = self._compare_with(outcomes, SYNTHETIC_EXCEPTIONS)
        assert result.verdict == "fail"
        kinds = {f.kind for f in result.findings if f.severity == compare_mod.FATAL}
        assert "KNOWN_EXCEPTION_DRIFT" in kinds and "REGRESSION" in kinds

    def test_a_holding_exception_is_listed_as_info(self) -> None:
        """While a tracked exception's pins hold, every report lists it: info, never fatal."""
        result = self._compare_with(_green_suite_outcomes(), SYNTHETIC_EXCEPTIONS)
        assert result.verdict == "pass"
        pinned = [f for f in result.findings if f.kind == "KNOWN_EXCEPTION_PINNED"]
        assert [f.tracker for f in pinned] == ["example/tracker#1"]

    def test_improvement_is_nonfatal(self) -> None:
        outcomes = _legs("execute-dryrun-unsupported")
        outcomes[("typescript", "candidate", "execute-dryrun-unsupported")] = cf.CaseOutcome(
            case_id="execute-dryrun-unsupported", language="typescript", asset="candidate", config="guarded",
            passed=True, observed={"status": 200},
        )
        outcomes[("typescript", "baseline", "execute-dryrun-unsupported")] = cf.CaseOutcome(
            case_id="execute-dryrun-unsupported", language="typescript", asset="baseline", config="guarded",
            passed=False, reasons=["status: expected 200, got 500"], observed={"status": 500},
        )
        result = self._compare(outcomes)
        assert result.verdict == "fail"  # baseline failing is itself fatal (EXPECTATION_UNMET)
        kinds = {f.kind for f in result.findings}
        assert "IMPROVEMENT" in kinds

    def test_expectation_unmet_on_both_versions_fails(self) -> None:
        outcomes = _legs("live-probe", passed=False)
        result = self._compare(outcomes)
        assert result.verdict == "fail"
        assert {f.kind for f in result.findings if f.severity == compare_mod.FATAL} >= {"EXPECTATION_UNMET"}

    def test_wildcard_pins_do_not_compare(self) -> None:
        """sdk_version (SEMVER) legitimately differs between versions."""
        outcomes = _green_suite_outcomes()
        observed_113 = {"status": 200, "body": {"sdk_version": {"$wildcard": "SEMVER", "value": "1.13.0"}}}
        observed_054 = {"status": 200, "body": {"sdk_version": {"$wildcard": "SEMVER", "value": "0.54.0"}}}
        for language in ("python", "typescript"):
            for asset in ("baseline", "candidate"):
                outcomes[(language, asset, "manifest-plain-routes")] = cf.CaseOutcome(
                    case_id="manifest-plain-routes", language=language, asset=asset, config="guarded",
                    passed=True, observed=observed_113,
                )
        outcomes[("python", "candidate", "manifest-plain-routes")] = cf.CaseOutcome(
            case_id="manifest-plain-routes", language="python", asset="candidate", config="guarded",
            passed=True, observed=observed_054,
        )
        result = self._compare(outcomes)
        assert result.verdict == "pass"

    def test_new_language_divergence_fails(self) -> None:
        outcomes = _green_suite_outcomes()
        outcomes[("typescript", "candidate", "execute-success")] = cf.CaseOutcome(
            case_id="execute-success", language="typescript", asset="candidate", config="guarded",
            passed=True, observed={"status": 200, "body": {"status": "SUCCEEDED"}},
        )
        result = self._compare(outcomes)
        assert result.verdict == "fail"
        assert "NEW_DIVERGENCE" in {f.kind for f in result.findings if f.severity == compare_mod.FATAL}

    def test_stable_language_divergence_warns(self) -> None:
        outcomes = _green_suite_outcomes()
        for asset in ("baseline", "candidate"):
            outcomes[("typescript", asset, "execute-success")] = cf.CaseOutcome(
                case_id="execute-success", language="typescript", asset=asset, config="guarded",
                passed=True, observed={"status": 200, "body": {"status": "SUCCEEDED"}},
            )
        result = self._compare(outcomes)
        assert result.verdict == "pass"
        assert "STABLE_DIVERGENCE" in {f.kind for f in result.findings}

    def test_convergence_is_info(self) -> None:
        outcomes = _legs("execute-success", observed={"status": 200, "body": {"status": "pass"}})
        outcomes[("typescript", "baseline", "execute-success")] = cf.CaseOutcome(
            case_id="execute-success", language="typescript", asset="baseline", config="guarded",
            passed=True, observed={"status": 200, "body": {"status": "SUCCEEDED"}},
        )
        result = self._compare(outcomes)
        assert "CONVERGENCE" in {f.kind for f in result.findings}

    def test_missing_leg_outcome_fails(self) -> None:
        outcomes = _legs("live-probe")
        del outcomes[("typescript", "candidate", "live-probe")]
        result = self._compare(outcomes)
        assert result.verdict == "fail"
        assert "LEG_UNAVAILABLE" in {f.kind for f in result.findings if f.severity == compare_mod.FATAL}


# ---------------------------------------------------------------------------
# 4.4 Default-contract parity (#427) and the known-exceptions contract
# ---------------------------------------------------------------------------


class TestDefaultContractParity:
    """The served default contract is compared across languages, for a hook-less and a hooked node.

    The comparator skips cross-language detection for any case that carries a per-language
    overlay or a divergence marker, and a known-exception entry reclassifies a failure on a
    covered case. Either one, on either case, would document this split instead of detecting it.
    """

    @pytest.mark.parametrize("case_id", DEFAULT_CONTRACT_CASES)
    def test_the_default_contract_is_compared_across_languages(self, case_id: str) -> None:
        case = _case(_suite(), case_id)
        assert not case.get("expect_by_language"), f"{case_id} carries a per-language pin"
        assert not case.get("known_divergence"), f"{case_id} is marked as a known divergence"
        assert not case.get("known_issue"), f"{case_id} is marked as a known issue"

    def test_the_hookless_default_omits_hook_and_the_hooked_default_keeps_it(self) -> None:
        suite = _suite()
        plain = _case(suite, "manifest-plain-routes")
        hooked = _case(suite, "manifest-hooked-routes")
        assert plain["expect"]["body"]["contract"]["routes"] == ROUTES_WITHOUT_HOOK
        assert hooked["expect"]["body"]["contract"]["routes"] == ROUTES_WITH_HOOK
        assert plain["node"] != hooked["node"]

    def test_no_shipped_exception_covers_the_default_contract(self) -> None:
        """The /hook exception retired with #427: a covered case would fail under it, silently."""
        covered = {case_id for entry in _exceptions()["known_exceptions"] for case_id in entry["case_ids"]}
        assert not covered & {*DEFAULT_CONTRACT_CASES, "hook-no-override"}


class TestKnownExceptionsContract:
    """The shipped known-exceptions document stays honest."""

    def test_exception_case_ids_exist_in_suite(self) -> None:
        suite = _suite()
        ids = {case["id"] for case in suite["cases"]}
        for entry in _exceptions()["known_exceptions"]:
            for case_id in entry["case_ids"]:
                assert case_id in ids

    def test_python_only_authoring_features_listed(self) -> None:
        features = {f["feature"] for f in _exceptions()["python_only_authoring_features"]}
        assert "CheckNodeBase" in features
        assert "streaming check-result reader" in features
        assert "deployment cleanup command" in features

    def test_deployment_cleanup_explicitly_not_ported(self) -> None:
        entry = next(
            f for f in _exceptions()["python_only_authoring_features"] if f["feature"] == "deployment cleanup command"
        )
        assert "not ported to TypeScript" in entry["reason"]

    def test_output_limit_parity_left_to_dedicated_lane(self) -> None:
        """No output-limit case: TS output-limit parity is #340's lane, and the
        comparison must not rely on that language split."""
        ids = {case["id"] for case in _suite()["cases"]}
        assert not any("output" in case_id for case_id in ids), (
            "output-limit parity fixtures belong to #340 (feat/340); this suite must not pin them"
        )
        for case in _suite()["cases"]:
            body = json.dumps(case.get("request", {}).get("body", {}))
            assert "node_output_max_bytes" not in body and "output_limit" not in body


# ---------------------------------------------------------------------------
# 4.5 Runner self-check
# ---------------------------------------------------------------------------


class TestRunnerSelfCheck:
    """The runner's self-check proves the gate bites: one doctored outcome per injection."""

    def test_every_injection_fails_a_green_run(self) -> None:
        import runner

        failures = runner.self_check_incompatibilities(_suite()["cases"], _green_suite_outcomes(), _exceptions())

        assert failures == []

    def test_an_injection_the_comparator_cannot_catch_is_reported(self) -> None:
        """Negative fixture: a suite without the injected case gives the comparator nothing to fail."""
        import runner

        cases = [case for case in _suite()["cases"] if case["id"] != "manifest-plain-routes"]
        failures = runner.self_check_incompatibilities(cases, _green_suite_outcomes(), _exceptions())

        label = next(label for _, _, case_id, label in runner.SELF_CHECK_INJECTIONS if case_id == "manifest-plain-routes")
        assert failures == [label]


# ---------------------------------------------------------------------------
# 4.6 Report renderers
# ---------------------------------------------------------------------------


class TestReportRenderers:
    """The report ties assets to evidence and carries the scope sections."""

    def _assets(self) -> list[Any]:
        return [
            report_mod.AssetRecord(
                "candidate", "python", "canvastekk_workflow_sdk-0.54.0-py3-none-any.whl", "a" * 64, "0.54.0",
                "built-from-source (dev worktree)", "/venv-py/lib/site-packages/canvastekk_workflow_sdk/__init__.py",
            ),
            report_mod.AssetRecord(
                "baseline", "python", "canvastekk_workflow_sdk-1.13.0-py3-none-any.whl", "b" * 64, "1.13.0",
                "release v1.13.0", None,
            ),
        ]

    def test_markdown_carries_the_asset_sha_and_no_retired_exception(self) -> None:
        """No exception ships, so the report says so and the default contract is no listed divergence."""
        suite = _suite()
        outcomes: dict[tuple[str, str, str], Any] = {}
        for case in suite["cases"]:
            outcomes.update(_legs(case["id"], config=case["config"]))
        result = compare_mod.compare_suite(suite["cases"], outcomes, _exceptions())
        markdown = report_mod.render_markdown(
            result, self._assets(), outcomes, {"repo_commit": "abc1234", "baseline_tag": "v1.27.1",
            "known_exceptions": _exceptions()}, suite["cases"],
        )
        assert "# SDK release verification report" in markdown
        assert "canvastekk_workflow_sdk-1.13.0-py3-none-any.whl" in markdown
        assert "bbbbbbbbbbbbbbbb" in markdown  # sha256 prefix in the asset table
        assert "CheckNodeBase" in markdown
        assert "Python-only" in markdown
        assert "| Case |" in markdown
        known = markdown.split("## Known baseline exceptions")[1].split("## Intentional language differences")[0]
        assert "None." in known
        differences = markdown.split("## Intentional language differences")[1].split("## Shared wire")[0]
        assert "manifest-plain-routes" not in differences
        assert "3745" not in markdown

    def test_markdown_names_a_listed_exception_with_its_tracker(self) -> None:
        suite = _suite()
        outcomes: dict[tuple[str, str, str], Any] = {}
        for case in suite["cases"]:
            outcomes.update(_legs(case["id"], config=case["config"]))
        result = compare_mod.compare_suite(suite["cases"], outcomes, SYNTHETIC_EXCEPTIONS)
        markdown = report_mod.render_markdown(
            result, self._assets(), outcomes, {"baseline_tag": "v1.27.1", "known_exceptions": SYNTHETIC_EXCEPTIONS},
            suite["cases"],
        )
        assert "example/tracker#1" in markdown

    def test_markdown_scope_compliance_lines(self) -> None:
        suite = _suite()
        outcomes: dict[tuple[str, str, str], Any] = {}
        for case in suite["cases"]:
            outcomes.update(_legs(case["id"], config=case["config"]))
        result = compare_mod.compare_suite(suite["cases"], outcomes, _exceptions())
        markdown = report_mod.render_markdown(
            result, self._assets(), outcomes, {"baseline_tag": "v1.13.0", "known_exceptions": _exceptions()},
            suite["cases"],
        )
        assert "cuts no release" in markdown
        assert "Point Cloud" in markdown

    def test_json_round_trips(self) -> None:
        suite = _suite()
        outcomes: dict[tuple[str, str, str], Any] = {}
        for case in suite["cases"]:
            outcomes.update(_legs(case["id"], config=case["config"]))
        result = compare_mod.compare_suite(suite["cases"], outcomes, _exceptions())
        text = report_mod.render_json(result, self._assets(), outcomes, {"baseline_tag": "v1.13.0"})
        document = json.loads(text)
        assert document["verdict"] == result.verdict
        assert len(document["assets"]) == 2
        assert document["findings"] or result.verdict == "pass"
