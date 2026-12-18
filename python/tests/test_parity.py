"""Parity guard (#239): the python/typescript mirror must not drift apart.

The two runtimes are one SDK in two languages: registry auth, the diff
engine, and the CLI are maintained as name-mirrored twins (snake_case ↔
camelCase). This test pins that convention so forgetting it is a red test,
not a support ticket.

Scoped to the MIRROR MODULES (registry/diff/cli) on purpose: the packages
carry ~70 legitimate idiom asymmetries elsewhere (zod ``*Schema`` twins,
type aliases, helpers) — full-package-set equality would be a
blanket-approval noise machine, not a guard.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
PY = REPO / "python" / "canvastekk_workflow_sdk"
TS = REPO / "typescript" / "src"
PY_MAIN = PY / "__main__.py"

pytestmark = pytest.mark.skipif(not TS.is_dir(), reason="typescript/src absent (e.g. wheel-only checkout)")


def _ts_exports(path: Path) -> set[str]:
    """Runtime-value exports (function/const/class) of a TS module."""
    return set(re.findall(r"export\s+(?:async\s+)?(?:function|const|class)\s+(\w+)", path.read_text()))


def _py_public(path: Path) -> set[str]:
    """Public module-level names (def/class/UPPER constants, annotated too)."""
    src = path.read_text()
    names = set(re.findall(r"^(?:def|class) (\w+)", src, re.M))
    names |= set(re.findall(r"^([A-Z][A-Z0-9_]*)(?::[^=\n]+)?\s*=", src, re.M))
    return {n for n in names if not n.startswith("_")}


# ---------------------------------------------------------------------------
# (a) The mirror cluster: explicit pairs. Every pair must exist on BOTH sides.
# ---------------------------------------------------------------------------
MIRROR_PAIRS: dict[tuple[str, str], dict[str, str]] = {
    ("workflow_node_registry.py", "workflow-node-registry.ts"): {
        "registry_auth_header": "registryAuthHeader",
        "invalid_ctk_reason": "invalidCtkReason",
        "register_workflow_node": "registerWorkflowNode",
        "fetch_published_workflow_node_manifest": "fetchPublishedWorkflowNodeManifest",
        "diff_against_published_workflow_node_manifest": "diffAgainstPublishedWorkflowNodeManifest",
        "build_workflow_node_registry_payload": "buildWorkflowNodeRegistryPayload",
        "ENGINE_NON_COMPARISON_FIELDS": "ENGINE_NON_COMPARISON_FIELDS",
        "CTK_PREFIX": "CTK_PREFIX",
        "CTK_BODY_LENGTH": "CTK_BODY_LENGTH",
    },
    ("workflow_node_manifest_diff.py", "workflow-node-manifest-diff.ts"): {
        "diff_workflow_node_manifests": "diffWorkflowNodeManifests",
    },
    ("__main__.py", "cli.ts"): {
        "main": "cliMain",
    },
    # Surface deviation (#353): the splitter must give the same triangles in both
    # runtimes, and the result-body and bundle validators must judge alike.
    ("surface_triangles.py", "surface-triangles.ts"): {
        "split_into_triangles": "splitIntoTriangles",
        "SurfaceSplitError": "SurfaceSplitError",
        "MIN_SURFACE_VERTICES": "MIN_SURFACE_VERTICES",
        "SURFACE_MAX_VERTICES": "SURFACE_MAX_VERTICES",
        "SURFACE_SPLIT_ERROR_CODES": "SURFACE_SPLIT_ERROR_CODES",
        "SURFACE_TRIANGLE_SPLIT_SCHEMA": "SURFACE_TRIANGLE_SPLIT_SCHEMA",
    },
    ("point_cloud_check.py", "point-cloud-check.ts"): {
        "validate_point_cloud_check_body": "validatePointCloudCheckBody",
        "validate_point_cloud_check_summary": "validatePointCloudCheckSummary",
        "deviation_histogram_bin_index": "deviationHistogramBinIndex",
        "PointCloudCheckError": "PointCloudCheckError",
        "POINT_CLOUD_CHECK_SCHEMA": "POINT_CLOUD_CHECK_SCHEMA",
        "POINT_CLOUD_CHECK_SCHEMA_VERSION": "POINT_CLOUD_CHECK_SCHEMA_VERSION",
        "POINT_CLOUD_CHECK_SCHEMA_VERSIONS": "POINT_CLOUD_CHECK_SCHEMA_VERSIONS",
        "POINT_CLOUD_CHECK_SCHEMA_VERSION_2_0_0": "POINT_CLOUD_CHECK_SCHEMA_VERSION_2_0_0",
        "POINT_CLOUD_CHECK_SCHEMA_VERSION_2_1_0": "POINT_CLOUD_CHECK_SCHEMA_VERSION_2_1_0",
        "POINT_CLOUD_CHECK_SCHEMA_VERSION_3_0_0": "POINT_CLOUD_CHECK_SCHEMA_VERSION_3_0_0",
        "DEVIATION_REPORT_KIND": "DEVIATION_REPORT_KIND",
        "DEVIATION_SCALAR_KIND": "DEVIATION_SCALAR_KIND",
        "DEVIATION_HISTOGRAM_BINS_MM": "DEVIATION_HISTOGRAM_BINS_MM",
        "DEVIATION_HISTOGRAM_BIN_COUNT": "DEVIATION_HISTOGRAM_BIN_COUNT",
        "DEVIATION_HISTOGRAM_OVERFLOW_BELOW_INDEX": "DEVIATION_HISTOGRAM_OVERFLOW_BELOW_INDEX",
        "DEVIATION_HISTOGRAM_OVERFLOW_ABOVE_INDEX": "DEVIATION_HISTOGRAM_OVERFLOW_ABOVE_INDEX",
    },
    # Contour result (#400): the two validators must judge the shared body and
    # summary vectors alike.
    ("point_cloud_contours.py", "point-cloud-contours.ts"): {
        "validate_point_cloud_contours_body": "validatePointCloudContoursBody",
        "validate_point_cloud_contours_summary": "validatePointCloudContoursSummary",
        "PointCloudContoursError": "PointCloudContoursError",
        "POINT_CLOUD_CONTOURS_SCHEMA": "POINT_CLOUD_CONTOURS_SCHEMA",
        "POINT_CLOUD_CONTOURS_SCHEMA_VERSION": "POINT_CLOUD_CONTOURS_SCHEMA_VERSION",
        "POINT_CLOUD_CONTOURS_SCHEMA_VERSIONS": "POINT_CLOUD_CONTOURS_SCHEMA_VERSIONS",
        "POINT_CLOUD_CONTOURS_SCHEMA_VERSION_1_0_0": "POINT_CLOUD_CONTOURS_SCHEMA_VERSION_1_0_0",
    },
    ("surface_bundle.py", "surface-bundle.ts"): {
        "validate_surface_bundle_metadata": "validateSurfaceBundleMetadata",
        "SurfaceBundleError": "SurfaceBundleError",
        "SURFACE_BUNDLE_SCHEMA": "SURFACE_BUNDLE_SCHEMA",
        "SURFACE_BUNDLE_SCHEMA_VERSION": "SURFACE_BUNDLE_SCHEMA_VERSION",
        "SURFACE_BUNDLE_SCHEMA_VERSIONS": "SURFACE_BUNDLE_SCHEMA_VERSIONS",
        "SURFACE_BUNDLE_SOURCE_IFC": "SURFACE_BUNDLE_SOURCE_IFC",
        "SURFACE_BUNDLE_SOURCE_USER": "SURFACE_BUNDLE_SOURCE_USER",
    },
    # #357 workflow input contract: one data file (byte-identical TS copy), mirrored names,
    # and identical input types, warnings and messages for the shared vectors.
    ("workflow_inputs.py", "workflow-inputs.ts"): {
        "INPUT_TYPE_MARK": "INPUT_TYPE_MARK",
        "ALLOWED_MARK": "ALLOWED_MARK",
        "ENGINE_INJECTED_MARK": "ENGINE_INJECTED_MARK",
        "FILE_FORMAT": "FILE_FORMAT",
        "PLATFORM_FILLED_INPUTS": "PLATFORM_FILLED_INPUTS",
        "WORKFLOW_INPUT_TYPES": "WORKFLOW_INPUT_TYPES",
        "WORKFLOW_INPUT_OPERATORS": "WORKFLOW_INPUT_OPERATORS",
        "WORKFLOW_INPUT_TYPES_VERSION": "WORKFLOW_INPUT_TYPES_VERSION",
        "WORKFLOW_INPUT_VERDICT_OPERATORS": "WORKFLOW_INPUT_VERDICT_OPERATORS",
        "WORKFLOW_INPUT_WARNING_CODES": "WORKFLOW_INPUT_WARNING_CODES",
        "TekkWorkflowInputTypeEnum": "TekkWorkflowInputTypeEnum",
        "WorkflowInputBuilder": "WorkflowInputBuilder",
        "json_text": "jsonText",
        "json_equal": "jsonEqual",
        "read_workflow_input_requirements": "readWorkflowInputRequirements",
        "validate_workflow_input_requirements": "validateWorkflowInputRequirements",
        "workflow_definition_minimum_bump": "workflowDefinitionMinimumBump",
        "workflow_input_contract_differences": "workflowInputContractDifferences",
        "workflow_input_contract_to_copy": "workflowInputContractToCopy",
        "workflow_input_type_of": "workflowInputTypeOf",
        "workflow_input_verdict_type_of": "workflowInputVerdictTypeOf",
        "workflow_input_warnings": "workflowInputWarnings",
        # #386 definition-level input warnings: one check for the engine and the editor.
        "workflow_definition_input_warnings": "workflowDefinitionInputWarnings",
    },
    # #372 canonical JSON: the two writers must give identical bytes for the same document.
    ("canonical_json.py", "canonical-json.ts"): {
        "UNIT_ROUNDING_STEPS": "UNIT_ROUNDING_STEPS",
        "UNITS_KEY": "UNITS_KEY",
        "UNIT_ID_KEY": "UNIT_ID_KEY",
        "CanonicalJsonError": "CanonicalJsonError",
        "canonical_json": "canonicalJson",
        "write_canonical_json": "writeCanonicalJson",
    },
    # #372 federation artifacts: the two validators must refuse the same files at the same paths.
    ("federation.py", "federation.ts"): {
        "EXCLUDED_ALIGNMENT_REASON": "EXCLUDED_ALIGNMENT_REASON",
        "FEDERATION_HEADER_VERSION": "FEDERATION_HEADER_VERSION",
        "FEDERATION_HEADER_VERSIONS": "FEDERATION_HEADER_VERSIONS",
        "FEDERATION_SCHEMAS": "FEDERATION_SCHEMAS",
        "FEDERATION_SCHEMA_VERSION": "FEDERATION_SCHEMA_VERSION",
        "IFC_CLASH_SCHEMA": "IFC_CLASH_SCHEMA",
        "IFC_ELEMENT_INDEX_SCHEMA": "IFC_ELEMENT_INDEX_SCHEMA",
        "IFC_GEOMETRY_DIFF_SCHEMA": "IFC_GEOMETRY_DIFF_SCHEMA",
        "IFC_IDENTITY_MATCHES_SCHEMA": "IFC_IDENTITY_MATCHES_SCHEMA",
        "IFC_MERGE_PLAN_SCHEMA": "IFC_MERGE_PLAN_SCHEMA",
        "IFC_PREFLIGHT_SCHEMA": "IFC_PREFLIGHT_SCHEMA",
        "IFC_PROPERTY_DIFF_SCHEMA": "IFC_PROPERTY_DIFF_SCHEMA",
        "IFC_RECONCILIATION_SCHEMA": "IFC_RECONCILIATION_SCHEMA",
        "RENAME_ACTION": "RENAME_ACTION",
        "FederationSchemaError": "FederationSchemaError",
        "read_federation_document": "readFederationDocument",
        "validate_federation_document": "validateFederationDocument",
        "validate_federation_header": "validateFederationHeader",
    },
}

# Documented asymmetries inside the mirror modules. Adding an entry here
# without a comment naming the reason should fail review.
PY_ONLY = {
    # py exposes the validator's alphabet; ts keeps its Set private.
    "CTK_BODY_ALPHABET",
    # py result/error are classes; ts shapes are types/interfaces (not runtime exports).
    "WorkflowNodeRegistrationResult",
    "WorkflowNodeRegistrationError",
    # py diff internals are data/typedefs; ts inlines them.
    "WorkflowNodeManifestDiff",
    "VERSION_BUMPS",
    # invoke-type gates: py uses module constants; ts uses a private Set in workflow-node-registry.ts.
    "VALID_INVOKE_TYPES",
    "UNSUPPORTED_INVOKE_TYPES",
    # #353 splitter type aliases; ts exports them with `export type` (not a runtime export).
    "SurfacePoint",
    "SurfaceTriangle",
    # #353 loaders: py reads the packaged schema file; ts embeds it as a constant (TS_ONLY below).
    "load_point_cloud_check_schema",
    "load_surface_bundle_schema",
    # #400 loader: py reads the packaged schema file; ts imports the byte-identical JSON copy.
    "load_point_cloud_contours_schema",
    # #357: py reads the packaged contract file on demand; ts imports the byte-identical JSON copy.
    "load_workflow_input_types",
    # #357: py warning entries are a frozen dataclass; the ts shape is an interface (type-only export).
    "WorkflowInputWarning",
    # #366: Python dataclasses mirror TypeScript's type-only requirement interfaces.
    "WorkflowInputRequirementField",
    "WorkflowInputRequirementGroup",
    "WorkflowInputRequirementRead",
    "WorkflowInputRequirementRule",
    "WorkflowInputRequirementValidation",
    # #387: Python TypedDict shapes mirror TypeScript's type-only interfaces.
    "WorkflowInputBumpReason",
    "WorkflowInputMinimumBump",
    # #372: py reads the packaged schema files on demand; ts imports byte-identical JSON copies
    # (the embedded constants are in TS_ONLY below).
    "load_federation_header",
    "load_federation_schema",
}
TS_ONLY = {
    # exported by #237 for the probe wiring; py keeps _version_tuple private (visibility asymmetry, accepted).
    "versionTuple",
    "compareVersionTuples",
    # ts registry module re-exports the manifest exporter for the CLI probe;
    # py keeps export_workflow_node_manifest in workflow_node_manifest.py (ADR 0001).
    "exportWorkflowNodeManifest",
    # ts result accessors; py's WorkflowNodeRegistrationResult is dict-like instead.
    "registerNodeResultGet",
    "registerNodeResultHas",
    "extractNodeData",
    # ts-only convenience (writes the payload to a file); py does this in scripts/.
    "exportDefinition",
    # exported on ts for tests/API; py keeps the _-prefixed twins private (accepted visibility asymmetry).
    "applyRegistryDiff",
    "buildEngineRequest",
    "probeManifest",
    # Embedded schema constants (py keeps the JSON file as the source and loads it).
    "POINT_CLOUD_CHECK_BODY_SCHEMA_2_0_0",
    "POINT_CLOUD_CHECK_BODY_SCHEMA_2_1_0",
    "POINT_CLOUD_CHECK_BODY_SCHEMA_3_0_0",
    "SURFACE_BUNDLE_SCHEMA_1_0_0",
    # #400 embedded schema constant (py keeps the JSON file as the source and loads it).
    "POINT_CLOUD_CONTOURS_BODY_SCHEMA_1_0_0",
    # #353 shared split vectors as a runtime export for frontend preview tests (py reads the packaged file).
    "SURFACE_TRIANGLE_TEST_VECTORS",
    # #372 embedded federation schema constants (py keeps the JSON files as the source and loads them).
    "FEDERATION_HEADER_SCHEMA_1_0_0",
    "IFC_CLASH_SCHEMA_1_0_0",
    "IFC_ELEMENT_INDEX_SCHEMA_1_0_0",
    "IFC_GEOMETRY_DIFF_SCHEMA_1_0_0",
    "IFC_PREFLIGHT_SCHEMA_1_0_0",
    "IFC_IDENTITY_MATCHES_SCHEMA_1_0_0",
    "IFC_MERGE_PLAN_SCHEMA_1_0_0",
    "IFC_PROPERTY_DIFF_SCHEMA_1_0_0",
    "IFC_RECONCILIATION_SCHEMA_1_0_0",
}


@pytest.mark.parametrize("module_pair", MIRROR_PAIRS.items(), ids=lambda p: p[0][0])
def test_mirror_pairs_exist_on_both_sides(module_pair: tuple[tuple[str, str], dict[str, str]]) -> None:
    (py_mod, ts_mod), pairs = module_pair
    py_names = _py_public(PY / py_mod)
    ts_names = _ts_exports(TS / ts_mod)
    missing_py = sorted(set(pairs) - py_names)
    missing_ts = sorted(set(pairs.values()) - ts_names)
    assert not missing_py, f"{py_mod} lost mirror names: {missing_py} (pairs: {pairs})"
    assert not missing_ts, f"{ts_mod} lost mirror names: {missing_ts} (pairs: {pairs})"


def test_no_unlisted_names_in_mirror_modules() -> None:
    """Drift alarm: a NEW public name in a mirror module must join the pairs
    table (or the documented allowlist) — never appear silently."""
    for (py_mod, ts_mod), pairs in MIRROR_PAIRS.items():
        leftover_py = _py_public(PY / py_mod) - set(pairs) - PY_ONLY
        leftover_ts = _ts_exports(TS / ts_mod) - set(pairs.values()) - TS_ONLY
        assert not leftover_py, f"{py_mod} has unlisted public names: {sorted(leftover_py)}"
        assert not leftover_ts, f"{ts_mod} has unlisted exports: {sorted(leftover_ts)}"


# ---------------------------------------------------------------------------
# (b) CLI surface: shared commands carry the same flags in both usage texts.
# ---------------------------------------------------------------------------
CLI_SURFACE: dict[str, list[str]] = {
    "register": ["--manifest", "--engine-url", "--invoke-url", "--name-suffix", "--json"],
    "probe": ["--manifest", "--engine-url", "--json"],
}


def _usage_lines(source: str, command: str) -> list[str]:
    """Quoted string literals that document `command`'s usage line."""
    return [lit for lit in re.findall(r'"([^"]*)"', source) if lit.lstrip().startswith(f"{command} ")]


@pytest.mark.parametrize("command", CLI_SURFACE, ids=str)
def test_cli_surface_matches(command: str) -> None:
    py_src = PY_MAIN.read_text()
    ts_src = (TS / "cli.ts").read_text()
    for src, runtime in ((py_src, "python"), (ts_src, "typescript")):
        lines = _usage_lines(src, command)
        assert lines, f"{runtime} usage text lost the `{command}` command line"
        joined = " ".join(lines)
        for flag in CLI_SURFACE[command]:
            assert flag in joined, f"{runtime} `{command}` usage lost flag {flag}"


# ---------------------------------------------------------------------------
# (c) Both packages expose a `ctk` bin (#239).
# ---------------------------------------------------------------------------
def test_ctk_bin_on_both_packages() -> None:
    pyproject = (REPO / "python" / "pyproject.toml").read_text()
    scripts = re.search(r"\[tool\.poetry\.scripts\](.*?)(?:\n\[|\Z)", pyproject, re.S)
    assert scripts and re.search(r'^ctk\s*=\s*"canvastekk_workflow_sdk\.__main__:main"', scripts.group(1), re.M), (
        "python package lost the ctk console script"
    )
    pkg = json.loads((REPO / "typescript" / "package.json").read_text())
    assert pkg.get("bin", {}).get("ctk") == "./dist/cli.js", "typescript package lost the ctk bin"


# ---------------------------------------------------------------------------
# (d) The ctk_ shape rule is identical across runtimes (DA-1948 mirror).
#     Arch-review finding: three copies of the constants (CDS + both SDK
#     runtimes) with no guard — this pins the SDK two equal.
# ---------------------------------------------------------------------------
def test_ctk_shape_literals_identical_across_runtimes() -> None:
    py_src = (PY / "workflow_node_registry.py").read_text()
    ts_src = (TS / "workflow-node-registry.ts").read_text()

    def const(src: str, name: str) -> str:
        m = re.search(rf'{name}(?::[^=\n]+)?\s*=\s*(\d+|"[^"]*")', src)
        assert m, f"constant {name} vanished from a runtime's registry module"
        return m.group(1)

    assert const(py_src, "CTK_PREFIX") == const(ts_src, "CTK_PREFIX")
    assert const(py_src, "CTK_BODY_LENGTH") == const(ts_src, "CTK_BODY_LENGTH") == "43"

    py_alpha = re.search(r'CTK_BODY_ALPHABET(?::[^=\n]+)?\s*=\s*frozenset\(\s*"([^"]+)"', py_src)
    ts_alpha = re.search(r"new Set\(\s*\n?\s*\"([^\"]+)\"", ts_src)
    assert py_alpha and ts_alpha, "alphabet literal vanished from a runtime's registry module"
    assert set(py_alpha.group(1)) == set(ts_alpha.group(1)), "ctk_ alphabets drifted between runtimes"
