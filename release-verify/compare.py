"""Candidate-vs-baseline and cross-language comparison for release verification.

Consumes :class:`CaseOutcome` records (one per case per leg: language x
asset) produced by :mod:`contract_fixtures`, plus the known-exceptions
document, and produces findings and a verdict.

Comparison contract (what fails the release check):

- ``REGRESSION``: the baseline leg passed a case's pinned expectation and
  the candidate leg failed it — an incompatible change (AC: a known
  incompatible change makes the check fail).
- ``EXPECTATION_UNMET``: both versions fail the pin — the fixture pin or the
  baseline assumption is wrong; the suite must be green on the supported
  baseline.
- ``KNOWN_EXCEPTION_DRIFT``: a case referenced by a known-exception entry
  failed on a language the entry covers (fail, with the tracker and the
  instruction to update ``known_exceptions.json`` in the same change). The
  pinned values of a tracked issue therefore cannot silently drift, and
  they cannot hide an unrelated regression — every other case still
  compares independently.
- ``CONTRACT_CHANGE``: both versions pass but a concretely pinned
  observation changed between baseline and candidate.
- ``NEW_DIVERGENCE`` / ``CHANGED_DIVERGENCE``: the candidate introduced (or
  altered) a Python-vs-TypeScript split on a case with no per-language pins.
- ``LEG_UNAVAILABLE``: a leg did not produce an outcome (boot failure) —
  fail, never silently skipped.

Non-fatal findings: ``IMPROVEMENT`` (baseline failed, candidate passes),
``CONVERGENCE`` (a baseline language split resolved in the candidate),
``STABLE_DIVERGENCE`` (warning: a split present identically in both
versions on a case without per-language pins — reported for triage),
``KNOWN_EXCEPTION_PINNED`` (info: the cases a known-exception entry covers
all pass their pins; listed so the exception stays visible in every report).

Comparison scope: only concretely pinned observations participate
(:mod:`contract_fixtures` records token pins as wildcards, so fields such as
``sdk_version`` compare as evidence, never as drift).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from contract_fixtures import CaseOutcome

LANGUAGES = ("python", "typescript")
ASSETS = ("baseline", "candidate")

FATAL = "fail"
WARNING = "warn"
INFO = "info"


@dataclass
class Finding:
    """One comparison finding.

    Attributes:
        severity: ``fail`` (breaks the release check), ``warn``, ``info``.
        kind: Finding class (REGRESSION, KNOWN_EXCEPTION_DRIFT, ...).
        case_id: Fixture case the finding belongs to.
        message: Human-readable explanation with observed values.
        tracker: Tracker reference when the finding relates to a known issue.
        language: Language leg involved (None for cross-language findings).
    """

    severity: str
    kind: str
    case_id: str
    message: str
    tracker: str | None = None
    language: str | None = None


@dataclass
class ComparisonResult:
    """The suite-level comparison outcome.

    Attributes:
        verdict: ``pass`` or ``fail``.
        findings: All findings, ordered by case then severity.
        case_ids: Compared case ids (the report's evidence matrix rows).
        exceptions_index: case_id -> exception entries referencing it.
    """

    verdict: str
    findings: list[Finding] = field(default_factory=list)
    case_ids: list[str] = field(default_factory=list)
    exceptions_index: dict[str, list[dict[str, Any]]] = field(default_factory=dict)


def _strip_wildcards(observed: Any) -> Any:
    """Drop wildcard-captured fields so only concrete pins are compared."""
    if isinstance(observed, dict):
        cleaned: dict[str, Any] = {}
        for key, value in observed.items():
            if isinstance(value, dict) and "$wildcard" in value:
                continue
            cleaned[key] = _strip_wildcards(value)
        return cleaned
    if isinstance(observed, list):
        return [_strip_wildcards(v) for v in observed]
    return observed


def _exception_for(exceptions_index: dict[str, list[dict[str, Any]]], case_id: str, language: str) -> dict[str, Any] | None:
    """The known-exception entry covering this case for this language, if any."""
    for entry in exceptions_index.get(case_id, []):
        if language in entry.get("languages", []):
            return entry
    return None


def _outcomes_for(
    outcomes: dict[tuple[str, str, str], CaseOutcome],
    case_id: str,
) -> dict[tuple[str, str], CaseOutcome]:
    """Index a case's outcomes by (language, asset)."""
    indexed: dict[tuple[str, str], CaseOutcome] = {}
    for (language, asset, case_key), outcome in outcomes.items():
        if case_key == case_id:
            indexed[(language, asset)] = outcome
    return indexed


def compare_suite(
    cases: list[dict[str, Any]],
    outcomes: dict[tuple[str, str, str], CaseOutcome],
    known_exceptions: dict[str, Any],
) -> ComparisonResult:
    """Compare all fixture cases across the four legs.

    Args:
        cases: Fixture case documents.
        outcomes: Outcomes keyed by (language, asset, case_id).
        known_exceptions: Parsed ``known_exceptions.json`` document.

    Returns:
        The suite comparison result with verdict and findings.
    """
    exceptions_index: dict[str, list[dict[str, Any]]] = {}
    for entry in known_exceptions.get("known_exceptions", []):
        for case_id in entry["case_ids"]:
            exceptions_index.setdefault(case_id, []).append(entry)

    findings: list[Finding] = []
    case_ids: list[str] = []
    for case in cases:
        case_id = case["id"]
        case_ids.append(case_id)
        findings.extend(compare_case(case, outcomes, exceptions_index))

    findings.sort(key=lambda f: (f.case_id, f.severity != FATAL, f.kind))
    verdict = FATAL if any(f.severity == FATAL for f in findings) else "pass"
    return ComparisonResult(verdict=verdict, findings=findings, case_ids=case_ids, exceptions_index=exceptions_index)


def compare_case(
    case: dict[str, Any],
    outcomes: dict[tuple[str, str, str], CaseOutcome],
    exceptions_index: dict[str, list[dict[str, Any]]],
) -> list[Finding]:
    """Compare one fixture case across the four legs.

    Args:
        case: Fixture case document.
        outcomes: Outcomes keyed by (language, asset, case_id).
        exceptions_index: case_id -> known-exception entries.

    Returns:
        Findings for this case (possibly empty when everything matches).
    """
    case_id = case["id"]
    case_outcomes = _outcomes_for(outcomes, case_id)
    findings: list[Finding] = []

    for language in LANGUAGES:
        baseline = case_outcomes.get((language, "baseline"))
        candidate = case_outcomes.get((language, "candidate"))
        missing = [asset for asset, outcome in (("baseline", baseline), ("candidate", candidate)) if outcome is None]
        if missing:
            findings.append(
                Finding(
                    severity=FATAL,
                    kind="LEG_UNAVAILABLE",
                    case_id=case_id,
                    message=f"{language} leg produced no outcome for {missing} (boot or run failure)",
                    language=language,
                )
            )
            continue
        assert baseline is not None and candidate is not None  # for type checkers
        findings.extend(_compare_language_legs(case, case_id, language, baseline, candidate, exceptions_index))

    if not case.get("expect_by_language") and not case.get("known_divergence"):
        findings.extend(_compare_cross_language(case_id, case_outcomes))

    entry = _exception_for(exceptions_index, case_id, "typescript") or _exception_for(exceptions_index, case_id, "python")
    if entry and not any(f.case_id == case_id and f.severity == FATAL for f in findings):
        findings.append(
            Finding(
                severity=INFO,
                kind="KNOWN_EXCEPTION_PINNED",
                case_id=case_id,
                message=f"known exception '{entry['id']}' holds: pinned behavior unchanged ({', '.join(entry['case_ids'])})",
                tracker=entry["tracker"],
            )
        )
    return findings


def _compare_language_legs(
    case: dict[str, Any],
    case_id: str,
    language: str,
    baseline: CaseOutcome,
    candidate: CaseOutcome,
    exceptions_index: dict[str, list[dict[str, Any]]],
) -> list[Finding]:
    """Compare the baseline and candidate outcomes of one language."""
    entry = _exception_for(exceptions_index, case_id, language)

    if baseline.error or candidate.error:
        detail = baseline.error or candidate.error
        return [
            Finding(
                severity=FATAL,
                kind="LEG_UNAVAILABLE",
                case_id=case_id,
                message=f"{language} leg transport error: {detail}",
                language=language,
            )
        ]

    if baseline.passed and not candidate.passed:
        message = (
            f"{language}: baseline passed, candidate failed — incompatible change. "
            f"Reasons: {'; '.join(candidate.reasons)}"
        )
        if entry:
            return [
                Finding(
                    severity=FATAL,
                    kind="KNOWN_EXCEPTION_DRIFT",
                    case_id=case_id,
                    message=(
                        message
                        + f" — known exception '{entry['id']}' drifted; update the fixture pins and "
                        f"known_exceptions.json in the same change."
                    ),
                    tracker=entry["tracker"],
                    language=language,
                )
            ]
        return [Finding(severity=FATAL, kind="REGRESSION", case_id=case_id, message=message, language=language)]

    if not baseline.passed and candidate.passed:
        return [
            Finding(
                severity=INFO,
                kind="IMPROVEMENT",
                case_id=case_id,
                message=f"{language}: baseline failed, candidate passes — behavior fixed or extended",
                language=language,
            )
        ]

    if not baseline.passed and not candidate.passed:
        detail = f"baseline: {'; '.join(baseline.reasons)} | candidate: {'; '.join(candidate.reasons)}"
        finding = Finding(
            severity=FATAL,
            kind="EXPECTATION_UNMET",
            case_id=case_id,
            message=f"{language}: pinned expectation unmet on BOTH versions — fixture pin or baseline assumption is wrong. {detail}",
            language=language,
        )
        if entry:
            finding.kind = "KNOWN_EXCEPTION_DRIFT"
            finding.tracker = entry["tracker"]
            finding.message += f" — known exception '{entry['id']}' drifted; update fixture pins and known_exceptions.json together."
        return [finding]

    both_passed_change = _strip_wildcards(candidate.observed) != _strip_wildcards(baseline.observed)
    if both_passed_change:
        return [
            Finding(
                severity=FATAL,
                kind="CONTRACT_CHANGE",
                case_id=case_id,
                message=(
                    f"{language}: both versions pass but the pinned observation changed between "
                    f"baseline and candidate (baseline {baseline.observed} vs candidate {candidate.observed}) — "
                    "intentional changes must update the fixture pins in the same change"
                ),
                language=language,
            )
        ]
    return []


def _compare_cross_language(
    case_id: str,
    case_outcomes: dict[tuple[str, str], CaseOutcome],
) -> list[Finding]:
    """Detect new, changed, stable or resolved Python-vs-TypeScript splits.

    Cases with per-language pins or known_divergence markers are skipped by
    the caller: their split is documented, not detected.
    """
    observations: dict[tuple[str, str], Any] = {}
    for language in LANGUAGES:
        for asset in ASSETS:
            outcome = case_outcomes.get((language, asset))
            if outcome is None or outcome.error:
                return []
            observations[(language, asset)] = _strip_wildcards(outcome.observed)

    candidate_split = observations[("python", "candidate")] != observations[("typescript", "candidate")]
    baseline_split = observations[("python", "baseline")] != observations[("typescript", "baseline")]

    if candidate_split and not baseline_split:
        return [
            Finding(
                severity=FATAL,
                kind="NEW_DIVERGENCE",
                case_id=case_id,
                message=(
                    "candidate introduced a Python/TypeScript split on a shared case "
                    f"(python {observations[('python', 'candidate')]} vs "
                    f"typescript {observations[('typescript', 'candidate')]})"
                ),
            )
        ]
    if candidate_split and baseline_split:
        same_split = observations[("python", "candidate")] == observations[("python", "baseline")] and observations[
            ("typescript", "candidate")
        ] == observations[("typescript", "baseline")]
        if same_split:
            return [
                Finding(
                    severity=WARNING,
                    kind="STABLE_DIVERGENCE",
                    case_id=case_id,
                    message=(
                        "unclassified language divergence, stable across baseline and candidate — "
                        "triage into expect_by_language pins or a tracker entry"
                    ),
                )
            ]
        return [
            Finding(
                severity=FATAL,
                kind="CHANGED_DIVERGENCE",
                case_id=case_id,
                message=(
                    "the Python/TypeScript split changed in the candidate — the language contract moved "
                    "(baseline split differs from candidate split)"
                ),
            )
        ]
    if baseline_split and not candidate_split:
        return [
            Finding(
                severity=INFO,
                kind="CONVERGENCE",
                case_id=case_id,
                message="baseline language split resolved in the candidate — languages now agree",
            )
        ]
    return []
