"""Release report rendering for the SDK release verification harness.

Renders the comparison result and run metadata into a machine-readable JSON
document and a human-readable Markdown report. The report ties the exact
assets under comparison (filename, sha256, source, version, and the module
origin each leg actually served from) to the per-case evidence, the
findings, the known baseline exceptions (tracker #3745), and the
intentional-vs-unclassified language differences.

Pure rendering: no I/O — the runner writes the strings.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from compare import FATAL, INFO, WARNING, ComparisonResult

_VERDICT_BADGE = {"pass": "PASS", "fail": "FAIL"}


@dataclass
class AssetRecord:
    """One artifact under comparison.

    Attributes:
        label: ``candidate`` or ``baseline``.
        language: ``python`` or ``typescript``.
        filename: Artifact file name.
        sha256: Hex sha256 of the artifact bytes.
        version: Version the artifact reports.
        source: ``built-from-source`` (release candidate) or the release tag.
        module_origin: Resolved SDK module path the leg actually served
            from (proves the leg ran the installed artifact, not a checkout).
    """

    label: str
    language: str
    filename: str
    sha256: str
    version: str
    source: str
    module_origin: str | None = None


def _json_default(value: Any) -> str:
    """JSON serializer for dataclasses passed inside run metadata."""
    if hasattr(value, "__dict__"):
        return str(value.__dict__)
    return str(value)


def render_json(
    comparison: ComparisonResult,
    assets: list[AssetRecord],
    outcomes: dict[tuple[str, str, str], Any],
    meta: dict[str, Any],
) -> str:
    """Render the machine-readable release report.

    Args:
        comparison: Suite comparison result.
        assets: Asset records for the report header.
        outcomes: Case outcomes keyed by (language, asset, case_id).
        meta: Run metadata (repo commit, baseline tag, suite stats).

    Returns:
        Pretty-printed JSON document text.
    """
    document = {
        "generated_at": datetime.now(UTC).isoformat(),
        "verdict": comparison.verdict,
        "meta": meta,
        "assets": [asset.__dict__ for asset in assets],
        "findings": [finding.__dict__ for finding in comparison.findings],
        "evidence": {
            case_id: {
                f"{language}/{asset}": outcomes[(language, asset, case_id)].__dict__
                for language in ("python", "typescript")
                for asset in ("candidate", "baseline")
                if (language, asset, case_id) in outcomes
            }
            for case_id in comparison.case_ids
        },
        "known_exceptions": meta.get("known_exceptions", {}),
    }
    return json.dumps(document, indent=2, default=_json_default, sort_keys=True)


def render_markdown(
    comparison: ComparisonResult,
    assets: list[AssetRecord],
    outcomes: dict[tuple[str, str, str], Any],
    meta: dict[str, Any],
    cases: list[dict[str, Any]],
) -> str:
    """Render the human-readable Markdown release report.

    Args:
        comparison: Suite comparison result.
        assets: Asset records for the asset table.
        outcomes: Case outcomes keyed by (language, asset, case_id).
        meta: Run metadata (repo commit, baseline tag, cases dict).
        cases: Fixture case documents (for descriptions and divergence notes).

    Returns:
        Markdown document text.
    """
    cases_by_id = {case["id"]: case for case in cases}
    exceptions = meta.get("known_exceptions", {})
    lines: list[str] = []
    badge = _VERDICT_BADGE.get(comparison.verdict, comparison.verdict.upper())
    lines.append(f"# SDK release verification report — {badge}")
    lines.append("")
    lines.append(f"- Verdict: **{badge}**")
    lines.append(f"- Candidate: `{meta.get('candidate_source', 'dev worktree')}` @ `{meta.get('repo_commit', 'unknown')}`")
    lines.append(f"- Baseline: release `{meta.get('baseline_tag', 'unknown')}` (supported stable assets)")
    lines.append(f"- Fixture cases: {len(comparison.case_ids)} x 2 languages x 2 versions over real loopback HTTP")
    lines.append("")

    lines.append("## Assets under comparison")
    lines.append("")
    lines.append("| Asset | File | sha256 | Version | Source | Module origin (served from) |")
    lines.append("|---|---|---|---|---|---|")
    for asset in assets:
        origin = asset.module_origin or "unresolved"
        lines.append(
            f"| {asset.label}/{asset.language} | `{asset.filename}` | `{asset.sha256[:16]}…` "
            f"| {asset.version} | {asset.source} | `{origin}` |"
        )
    lines.append("")

    fatal = [f for f in comparison.findings if f.severity == FATAL]
    warnings = [f for f in comparison.findings if f.severity == WARNING]
    infos = [f for f in comparison.findings if f.severity == INFO]
    lines.append("## Findings")
    lines.append("")
    lines.append(f"- Fatal: **{len(fatal)}** (break the release check)")
    lines.append(f"- Warnings: {len(warnings)}")
    lines.append(f"- Info: {len(infos)}")
    lines.append("")
    for title, bucket in (("Fatal", fatal), ("Warnings", warnings), ("Info", infos)):
        if not bucket:
            continue
        lines.append(f"### {title}")
        lines.append("")
        for finding in bucket:
            tracker = f" (tracked: {finding.tracker})" if finding.tracker else ""
            language = f" [{finding.language}]" if finding.language else ""
            lines.append(f"- **{finding.kind}**{language} — case `{finding.case_id}`{tracker}: {finding.message}")
        lines.append("")

    lines.append("## Known baseline exceptions")
    lines.append("")
    entries = exceptions.get("known_exceptions", [])
    if not entries:
        lines.append("None.")
    for entry in entries:
        lines.append(f"- **{entry['id']}** — tracked: {entry['tracker']}")
        lines.append(f"  - {entry['description']}")
        lines.append(f"  - Follow-up: {entry['follow_up']}")
    lines.append("")

    lines.append("## Intentional language differences")
    lines.append("")
    divergent = [case for case in cases if case.get("known_divergence") or case.get("expect_by_language")]
    if not divergent:
        lines.append("None.")
    for case in divergent:
        divergence = case.get("known_divergence") or {}
        tracker = divergence.get("tracker")
        tracker_note = f" (tracked: {tracker})" if tracker else ""
        lines.append(f"- `{case['id']}`{tracker_note}: {divergence.get('description', 'per-language expectation pins')}")
    lines.append("")
    stable = [f for f in comparison.findings if f.kind == "STABLE_DIVERGENCE"]
    if stable:
        lines.append("Unclassified stable divergences (identical in baseline and candidate, awaiting triage):")
        for finding in stable:
            lines.append(f"- `{finding.case_id}`: {finding.message}")
        lines.append("")

    lines.append("## Shared wire contracts vs Python-only authoring features")
    lines.append("")
    lines.append(
        "The fixture suite compares the **shared wire contracts** — the HTTP behavior both SDKs serve. "
        "The following are Python-only authoring surfaces, deliberately not part of the wire comparison "
        "and not ported to TypeScript for parity:"
    )
    for feature in exceptions.get("python_only_authoring_features", []):
        lines.append(f"- **{feature['feature']}** — {feature['reason']}")
    lines.append("")

    lines.append("## Evidence matrix")
    lines.append("")
    lines.append("Per-case pinned observation per leg (`PASS` = pinned expectation met).")
    lines.append("")
    lines.append("| Case | Config | Node | py/candidate | py/baseline | ts/candidate | ts/baseline |")
    lines.append("|---|---|---|---|---|---|---|")
    for case_id in comparison.case_ids:
        case = cases_by_id.get(case_id, {})
        cells = []
        for language in ("python", "typescript"):
            for asset in ("candidate", "baseline"):
                outcome = outcomes.get((language, asset, case_id))
                cells.append(_cell(outcome))
        lines.append(f"| `{case_id}` | {case.get('config', '')} | {case.get('node', '')} | " + " | ".join(cells) + " |")
    lines.append("")

    lines.append("## Scope and compliance")
    lines.append("")
    lines.append(
        "- This check builds release-candidate artifacts from source, downloads the supported baseline release "
        "assets, installs each into isolated environments, and compares them over loopback HTTP only."
    )
    lines.append("- It cuts no release, publishes nothing to existing releases, dispatches no workflows, "
        "deploys and promotes nothing, and touches no production system or Point Cloud.")
    lines.append(
        "- Report regeneration: `python release-verify/runner.py --baseline-tag <tag> "
        "--report-dir <dir>` (see release-verify/README.md)."
    )
    return "\n".join(lines) + "\n"


def _cell(outcome: Any) -> str:
    """One evidence-matrix cell: pass marker plus compact failure reasons."""
    if outcome is None:
        return "—"
    if outcome.error:
        return f"ERR: {outcome.error}"
    if outcome.passed:
        return "PASS"
    reasons = "; ".join(outcome.reasons)
    return f"**FAIL**: {reasons}"


def severity_counts(comparison: ComparisonResult) -> dict[str, int]:
    """Count findings by severity for the run summary."""
    return {
        "fail": sum(1 for f in comparison.findings if f.severity == FATAL),
        "warn": sum(1 for f in comparison.findings if f.severity == WARNING),
        "info": sum(1 for f in comparison.findings if f.severity == INFO),
    }
