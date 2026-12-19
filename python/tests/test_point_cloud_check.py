"""``point_cloud_check.check`` body schemas: shipped copies, examples, vectors and rules."""

from __future__ import annotations

import json
from importlib import resources
from pathlib import Path
from typing import Any

import pytest
from jsonschema import Draft7Validator

import canvastekk_workflow_sdk.point_cloud_check as point_cloud_check
from canvastekk_workflow_sdk.point_cloud_check import (
    DEVIATION_HISTOGRAM_BIN_COUNT,
    DEVIATION_HISTOGRAM_BINS_MM,
    DEVIATION_HISTOGRAM_OVERFLOW_ABOVE_INDEX,
    DEVIATION_HISTOGRAM_OVERFLOW_BELOW_INDEX,
    DEVIATION_REPORT_KIND,
    DEVIATION_SCALAR_KIND,
    POINT_CLOUD_CHECK_SCHEMA,
    POINT_CLOUD_CHECK_SCHEMA_VERSION,
    POINT_CLOUD_CHECK_SCHEMA_VERSION_2_0_0,
    POINT_CLOUD_CHECK_SCHEMA_VERSIONS,
    PointCloudCheckError,
    deviation_histogram_bin_index,
    load_point_cloud_check_schema,
    validate_point_cloud_check_body,
    validate_point_cloud_check_summary,
)

LABEL = "point_cloud_check.check"
CANONICAL = Path(__file__).parents[2] / "schemas" / "result-body" / LABEL
WHEEL = Path(__file__).parents[1] / "canvastekk_workflow_sdk" / "data" / "schemas" / "result-body" / LABEL
EXAMPLES = (
    "scan-to-ifc-2.0.0.json",
    "absolute-deviation-surfaces-2.0.0.json",
    "absolute-deviation-old-path-2.0.0.json",
)
RULER_GAP_EXAMPLE = "ruler-gap-2.1.0.json"
EXAMPLES_3_0_0 = (
    "scan-to-ifc-3.0.0.json",
    "absolute-deviation-surfaces-3.0.0.json",
    "ruler-gap-3.0.0.json",
)
VECTOR_FILES = sorted(path.name for path in (CANONICAL / "vectors").glob("*.json"))
REQUIRED_REFUSALS = {
    "per_point_deviations_in_extra",
    "per_point_array_inside_a_surface_row",
    "scalar_scan_file_ids",
    "old_path_without_verdict",
}
REQUIRED_REFUSALS_3_0_0 = {
    "missing_files",
    "measurement_without_points",
    "measurement_without_max_abs_mm",
    "unknown_result_layer_format",
}
STATISTICS = frozenset(
    {
        "mean_mm",
        "std_mm",
        "rms_mm",
        "p50_mm",
        "p95_abs_mm",
        "histogram",
        "histogram_bins_mm",
        "face_points",
        "edge_points",
        "vertex_points",
        "p95_abs_deviation_mm",
        "max_abs_deviation_mm",
        "max_deviation_mm",
        "points_total",
        "points_measured",
        "points_checked",
        "points_failed",
        "pass_rate",
        "coverage_share",
        "surfaces_measured",
        "elements_measured",
        "elements_without_points",
        "elements_skipped",
        "duplicates_dropped",
    }
)
"""Keys 3.0.0 defines nowhere: the 2.x statistics, and the file-level counts and rates."""


def _canonical(*parts: str) -> Any:
    return json.loads(CANONICAL.joinpath(*parts).read_text(encoding="utf-8"))


def _packaged(*parts: str) -> Any:
    """Read the copy that ships in the wheel."""
    packaged = resources.files("canvastekk_workflow_sdk").joinpath("data", "schemas", "result-body", LABEL, *parts)
    return json.loads(packaged.read_text(encoding="utf-8"))


def _example(name: str = EXAMPLES[0]) -> dict[str, Any]:
    return _canonical("examples", name)


def _walk(node: Any, partial: bool = False):
    """Yield every schema node; ``partial`` marks nodes under if/then/not, which describe a fragment."""
    yield node, partial
    if isinstance(node, dict):
        for key, value in node.items():
            yield from _walk(value, partial or key in ("if", "then", "else", "not"))
    elif isinstance(node, list):
        for value in node:
            yield from _walk(value, partial)


def _parent(body: Any, path: str) -> tuple[Any, str]:
    steps = path.split("/")
    node = body
    for step in steps[:-1]:
        node = node[int(step)] if isinstance(node, list) else node[step]
    return node, steps[-1]


def _apply(body: dict[str, Any], set_values: dict[str, Any] | None, remove: list[str] | None) -> dict[str, Any]:
    for path, value in (set_values or {}).items():
        container, key = _parent(body, path)
        if isinstance(container, list):
            index = int(key)
            if index == len(container):
                container.append(value)
            else:
                container[index] = value
        else:
            container[key] = value
    for path in remove or []:
        container, key = _parent(body, path)
        if isinstance(container, list):
            container.pop(int(key))
        else:
            del container[key]
    return body


def _outcome(run: Any) -> tuple[bool, str | None]:
    try:
        run()
    except PointCloudCheckError as error:
        return False, error.path
    return True, None


def test_shipped_schema_is_the_packaged_canonical_copy() -> None:
    schema = load_point_cloud_check_schema()
    assert schema["$id"] == f"urn:canvastekk:result-body:{LABEL}:2.0.0"
    assert schema == _canonical("2.0.0.json") == _packaged("2.0.0.json")
    Draft7Validator.check_schema(schema)


def test_2_1_0_schema_is_the_packaged_canonical_copy() -> None:
    schema = load_point_cloud_check_schema("2.1.0")
    assert schema["$id"] == f"urn:canvastekk:result-body:{LABEL}:2.1.0"
    assert schema == _canonical("2.1.0.json") == _packaged("2.1.0.json")
    Draft7Validator.check_schema(schema)


def test_3_0_0_schema_is_the_packaged_canonical_copy() -> None:
    schema = load_point_cloud_check_schema("3.0.0")
    assert schema["$id"] == f"urn:canvastekk:result-body:{LABEL}:3.0.0"
    assert schema == _canonical("3.0.0.json") == _packaged("3.0.0.json")
    Draft7Validator.check_schema(schema)


def test_3_0_0_requires_exactly_the_core_and_stays_open() -> None:
    """The required core, read off the schema: nothing else is required, and no object closes."""
    schema = load_point_cloud_check_schema("3.0.0")
    definitions = schema["definitions"]
    assert schema["required"] == ["check", "files"]
    assert definitions["check"]["required"] == ["id", "label", "short_label", "scalar_field", "unit"]
    assert definitions["measurement"]["required"] == ["check", "subject_id", "kind", "points", "max_abs_mm"]
    assert definitions["file"]["required"] == ["role", "check_id", "file_name", "format"]
    assert definitions["file"]["properties"]["format"]["enum"] == ["las", "laz", "copc"]
    assert definitions["summary"]["required"] == ["check_id", "label", "short_label", "scalar_field"]
    assert "measurements" in schema["properties"]
    assert set(definitions["check"]["properties"]) >= {"kind", "sign", "reference", "color"}
    for node, _ in _walk(schema):
        if isinstance(node, dict):
            assert node.get("additionalProperties") is not False, node


def test_3_0_0_defines_no_statistic_anywhere() -> None:
    schema = load_point_cloud_check_schema("3.0.0")
    assert not STATISTICS & set(schema["definitions"])
    for node, _ in _walk(schema):
        if isinstance(node, dict):
            assert not STATISTICS & set(node.get("properties", {})), node.get("properties")


def test_version_constants_name_the_published_version_and_the_unknown_is_refused() -> None:
    assert POINT_CLOUD_CHECK_SCHEMA == LABEL
    assert POINT_CLOUD_CHECK_SCHEMA_VERSIONS == ("2.0.0", "2.1.0", "3.0.0")
    assert point_cloud_check.POINT_CLOUD_CHECK_SCHEMA_VERSION_2_1_0 == "2.1.0"
    assert point_cloud_check.POINT_CLOUD_CHECK_SCHEMA_VERSION_3_0_0 == "3.0.0"
    assert POINT_CLOUD_CHECK_SCHEMA_VERSION == POINT_CLOUD_CHECK_SCHEMA_VERSION_2_0_0
    with pytest.raises(PointCloudCheckError, match="Unsupported"):
        load_point_cloud_check_schema("9.9.9")
    with pytest.raises(PointCloudCheckError, match="Unsupported"):
        validate_point_cloud_check_body(_example(), "9.9.9")
    summary = _canonical("vectors", "bodies.json")["summary_cases"][0]["summary"]
    with pytest.raises(PointCloudCheckError, match=r"Unsupported point_cloud_check\.check body version '9\.9\.9'"):
        validate_point_cloud_check_summary(summary, "9.9.9")


def test_every_object_definition_closes_additional_properties() -> None:
    for node, partial in _walk(load_point_cloud_check_schema()):
        if isinstance(node, dict) and node.get("type") == "object" and "properties" in node and not partial:
            assert node.get("additionalProperties") is False, node


def test_published_copy_matches_the_wheel_copy() -> None:
    """Schemas, examples and vectors alike: every JSON under the canonical folder ships unchanged."""
    published = sorted(p.relative_to(CANONICAL) for p in CANONICAL.rglob("*.json"))
    assert published == sorted(p.relative_to(WHEEL) for p in WHEEL.rglob("*.json"))
    required = {
        "2.0.0.json",
        "2.1.0.json",
        "vectors/bodies.json",
        "vectors/bodies-2.1.0.json",
        *(f"examples/{name}" for name in (*EXAMPLES, RULER_GAP_EXAMPLE)),
    }
    assert required <= {str(p) for p in published}
    for path in published:
        assert _canonical(str(path)) == _packaged(str(path)), path


def test_3_0_0_files_ship_in_the_wheel_copy() -> None:
    """The schema, the three examples and the vectors are in both folders; the test above proves them equal."""
    published = {str(path.relative_to(CANONICAL)) for path in CANONICAL.rglob("*.json")}
    assert {"3.0.0.json", "vectors/bodies-3.0.0.json", *(f"examples/{name}" for name in EXAMPLES_3_0_0)} <= published


@pytest.mark.parametrize("name", EXAMPLES)
@pytest.mark.parametrize("version", ["2.0.0", "2.1.0"])
def test_shipped_example_is_valid(name: str, version: str) -> None:
    validate_point_cloud_check_body(_example(name), version)


def test_2_1_0_keeps_the_header_summary_contract() -> None:
    summary = _canonical("vectors", "bodies.json")["summary_cases"][0]["summary"]
    validate_point_cloud_check_summary(summary, "2.1.0")


def test_ruler_gap_example_requires_2_1_0() -> None:
    body = _example(RULER_GAP_EXAMPLE)
    assert body["check"]["reference"] == "user-surface"
    layer = body["files"][0]
    assert (layer["check_id"], layer["format"]) == ("ruler-gap", "laz")
    validate_point_cloud_check_body(body, "2.1.0")
    with pytest.raises(PointCloudCheckError) as error:
        validate_point_cloud_check_body(body, "2.0.0")
    assert error.value.path == "files/0/format"


@pytest.mark.parametrize(
    ("version", "layer_format", "valid"),
    [
        ("2.0.0", "laz", False),
        ("2.1.0", "las", True),
        ("2.1.0", "laz", True),
        ("2.1.0", "copc", True),
        ("2.1.0", "ply", False),
    ],
)
def test_result_layer_format_is_versioned(version: str, layer_format: str, valid: bool) -> None:
    body = _example()
    body["files"][0]["format"] = layer_format
    accepted, path = _outcome(lambda: validate_point_cloud_check_body(body, version))
    assert (accepted, path) == (valid, None if valid else "files/0/format")


@pytest.mark.parametrize("name", EXAMPLES_3_0_0)
def test_3_0_0_example_is_valid(name: str) -> None:
    validate_point_cloud_check_body(_example(name), "3.0.0")


def test_3_0_0_examples_show_the_three_checks() -> None:
    report = _example(EXAMPLES_3_0_0[0])
    first = report["measurements"][0]
    assert (first["points"], first["max_abs_mm"], first["actual"]) == (12480, 12.7, 12.7)
    assert "extra" not in first and "histogram" not in report
    assert report["measurements"][2]["kind"] == "not_evaluable"
    assert (report["measurements"][2]["points"], report["measurements"][2]["max_abs_mm"]) == (0, None)
    surfaces = _example(EXAMPLES_3_0_0[1])
    assert all(row["check"] == "surface_deviation" and "area_m2" in row for row in surfaces["measurements"])
    core = _example(EXAMPLES_3_0_0[2])
    assert set(core["check"]) == {"id", "label", "short_label", "scalar_field", "unit"}
    assert set(core) == {"check", "measurements", "files"}
    assert set(core["files"][0]) == {"role", "check_id", "file_id", "file_name", "format"}
    assert (core["files"][0]["format"], core["measurements"][0]["max_abs_mm"]) == ("laz", 0)


def test_3_0_0_core_only_body_validates() -> None:
    """The required core alone: a check, one row and one stored layer, nothing else."""
    body = {
        "check": {
            "id": "ruler-gap",
            "label": "Ruler Gap",
            "short_label": "Ruler Gap",
            "scalar_field": "deviation_mm",
            "unit": "mm",
        },
        "measurements": [
            {
                "check": "surface_deviation",
                "subject_id": "Ruler strip",
                "kind": "observation",
                "points": 4,
                "max_abs_mm": 0,
            }
        ],
        "files": [{"role": "result-layer", "check_id": "ruler-gap", "file_name": "ruler-gap.laz", "format": "laz"}],
    }
    validate_point_cloud_check_body(body, "3.0.0")
    del body["measurements"]
    validate_point_cloud_check_body(body, "3.0.0")


def test_3_0_0_extra_keys_validate_at_every_level() -> None:
    body = _example(EXAMPLES_3_0_0[2])
    body["producer"] = {"node": "ruler-gap", "version": "2.0.0"}
    body["check"]["display_order"] = 3
    body["measurements"][0]["note"] = "measured along the ruler"
    body["files"][0]["storage"] = "standard"
    validate_point_cloud_check_body(body, "3.0.0")


@pytest.mark.parametrize(
    ("set_values", "remove", "path"),
    [
        (None, ["files"], "files"),
        (None, ["measurements/0/points"], "measurements/0/points"),
        (None, ["measurements/0/max_abs_mm"], "measurements/0/max_abs_mm"),
        ({"files/0/format": "ply"}, None, "files/0/format"),
    ],
    ids=["missing_files", "measurement_without_points", "measurement_without_max_abs_mm", "format_outside_the_enum"],
)
def test_3_0_0_refuses_what_the_owner_named(
    set_values: dict[str, Any] | None, remove: list[str] | None, path: str
) -> None:
    """The acceptance criteria, stated directly and apart from the shared vectors."""
    body = _apply(_example(EXAMPLES_3_0_0[2]), set_values, remove)
    accepted, refused_at = _outcome(lambda: validate_point_cloud_check_body(body, "3.0.0"))
    assert (accepted, refused_at) == (False, path)


def test_3_0_0_actual_equals_max_abs_mm() -> None:
    body = _example(EXAMPLES_3_0_0[2])
    body["measurements"][0]["actual"] = 0
    validate_point_cloud_check_body(body, "3.0.0")
    body["measurements"][0]["actual"] = 0.5
    with pytest.raises(
        PointCloudCheckError, match=r"invalid at measurements/0/actual: actual must equal max_abs_mm"
    ) as refused:
        validate_point_cloud_check_body(body, "3.0.0")
    assert refused.value.path == "measurements/0/actual"
    del body["measurements"][0]["actual"]
    validate_point_cloud_check_body(body, "3.0.0")


def test_3_0_0_is_not_additive_with_2_x() -> None:
    """A new major: a 2.x body does not validate at 3.0.0, and a 3.0.0 body does not validate at 2.x."""
    with pytest.raises(PointCloudCheckError) as two_x_body:
        validate_point_cloud_check_body(_example(), "3.0.0")
    # A 2.x row lacks both row-level keys. The two stacks name a different one of two missing
    # required keys first (jsonschema: schema order; Ajv with allErrors: sorted paths), so the
    # assertion names the pair.
    assert two_x_body.value.path in {"measurements/0/points", "measurements/0/max_abs_mm"}
    for version in ("2.0.0", "2.1.0"):
        with pytest.raises(PointCloudCheckError) as three_x_body:
            validate_point_cloud_check_body(_example(EXAMPLES_3_0_0[2]), version)
        assert three_x_body.value.path == "check/kind", version


def test_3_0_0_summary_is_the_check_identity_and_an_optional_verdict() -> None:
    summary = {
        "check_id": "ruler-gap",
        "label": "Ruler Gap",
        "short_label": "Ruler Gap",
        "scalar_field": "deviation_mm",
    }
    validate_point_cloud_check_summary(summary, "3.0.0")
    validate_point_cloud_check_summary({**summary, "verdict": "PASS", "run_label": "S3-EL-01"}, "3.0.0")
    del summary["scalar_field"]
    with pytest.raises(PointCloudCheckError) as refused:
        validate_point_cloud_check_summary(summary, "3.0.0")
    assert refused.value.path == "scalar_field"


def test_examples_show_the_three_shapes() -> None:
    report = _example(EXAMPLES[0])
    assert report["check"]["kind"] == DEVIATION_REPORT_KIND
    assert "verdict" not in report
    assert isinstance(report["parameters"]["scan_file_ids"], list)
    assert {row["check"] for row in report["measurements"]} == {
        "element_deviation",
        "duplicate_dropped",
    }
    surfaces = _example(EXAMPLES[1])
    assert all(row["check"] == "surface_deviation" for row in surfaces["measurements"])
    assert all("triangles" in row["extra"] and "vertices" in row["extra"] for row in surfaces["measurements"])
    old_path = _example(EXAMPLES[2])
    assert old_path["check"]["kind"] == DEVIATION_SCALAR_KIND
    assert old_path["verdict"] == "PASS" and old_path["overall_pass"] is True
    assert old_path["measurements"][0]["kind"] == "value"
    assert old_path["measurements"][0]["extra"] == {"points_checked": 250000, "points_failed": 120, "pass_rate": 0.9995}


@pytest.mark.parametrize("name", VECTOR_FILES)
def test_shared_vectors_pass_or_are_refused_at_the_named_path(name: str) -> None:
    vectors = _canonical("vectors", name)
    version = vectors.get("body_version", POINT_CLOUD_CHECK_SCHEMA_VERSION_2_0_0)
    assert vectors["schema"] == "point-cloud-check-bodies/v1"
    names = {case["name"] for case in vectors["cases"]}
    assert len(names) == len(vectors["cases"])
    if name == "bodies.json":
        assert REQUIRED_REFUSALS <= names
    elif name == "bodies-2.1.0.json":
        assert version == "2.1.0"
    elif name == "bodies-3.0.0.json":
        assert version == "3.0.0"
        assert REQUIRED_REFUSALS_3_0_0 <= names
        for case in vectors["cases"]:
            touched = [*case.get("set", {}), *case.get("remove", [])]
            assert not [path for path in touched if path.rsplit("/", 1)[-1] in STATISTICS], case["name"]
    examples = {name: _example(name) for name in vectors["examples"]}
    for case in vectors["cases"]:
        body = _apply(json.loads(json.dumps(examples[case["base"]])), case.get("set"), case.get("remove"))
        accepted, path = _outcome(lambda: validate_point_cloud_check_body(body, version))  # noqa: B023 — run at once
        assert accepted is case["valid"], (case["name"], path)
        if not case["valid"]:
            assert path == case["path"], case["name"]
    for case in vectors["summary_cases"]:
        accepted, path = _outcome(lambda: validate_point_cloud_check_summary(case["summary"], version))  # noqa: B023
        assert accepted is case["valid"], (case["name"], path)
        if not case["valid"]:
            assert path == case["path"], case["name"]


def test_per_point_arrays_are_rejected_and_the_old_path_validates() -> None:
    """The two acceptance criteria, stated directly."""
    body = _example()
    body["measurements"][0]["extra"]["deviation_mm"] = [0.1, 0.2, 0.3]
    with pytest.raises(PointCloudCheckError, match=r"invalid at measurements/0/extra/deviation_mm: .*'deviation_mm' was unexpected"):
        validate_point_cloud_check_body(body)
    old_path = _example(EXAMPLES[2])
    first = old_path["measurements"][0]
    assert first["kind"] == "value"
    assert set(first["extra"]) == {"points_checked", "points_failed", "pass_rate"}
    assert old_path["verdict"]
    validate_point_cloud_check_body(old_path)


def test_validator_names_the_path_of_the_first_problem() -> None:
    body = _example()
    body["measurements"][0]["extra"]["histogram"] = [[260, 5], [250, 7]]
    with pytest.raises(PointCloudCheckError, match="invalid at measurements/0/extra/histogram: histogram pairs must rise"):
        validate_point_cloud_check_body(body)
    body = _example()
    del body["files"]
    with pytest.raises(PointCloudCheckError, match=r"invalid at files: 'files' is a required property") as refused:
        validate_point_cloud_check_body(body)
    assert refused.value.path == "files"


def test_a_report_takes_no_tolerance_parameter() -> None:
    body = _example()
    body["parameters"]["absolute_tolerance_mm"] = 15
    with pytest.raises(PointCloudCheckError, match="invalid at parameters/absolute_tolerance_mm: a deviation-report takes no tolerance"):
        validate_point_cloud_check_body(body)
    del body["parameters"]["absolute_tolerance_mm"]
    body["parameters"]["deviation_tolerance_mm"] = 5
    with pytest.raises(PointCloudCheckError, match=r"invalid at parameters/deviation_tolerance_mm: .*'deviation_tolerance_mm' was unexpected"):
        validate_point_cloud_check_body(body)


def test_user_surface_rows_record_the_sdk_split() -> None:
    body = _example(EXAMPLES[1])
    row = body["measurements"][0]
    assert row["extra"]["triangles"] == [[0, 1, 2], [0, 2, 3]]
    row["extra"]["triangles"] = [[0, 2, 1], [0, 1, 3]]
    with pytest.raises(PointCloudCheckError, match="triangles must be the SDK split"):
        validate_point_cloud_check_body(body)


def test_not_an_object_is_refused() -> None:
    with pytest.raises(PointCloudCheckError, match=r"invalid at \(root\): .* is not of type 'object'"):
        validate_point_cloud_check_body([])


def test_histogram_edges_are_the_schema_constant_and_the_bin_index_follows_them() -> None:
    edges = load_point_cloud_check_schema()["definitions"]["histogram_bins_mm"]["const"]
    assert list(DEVIATION_HISTOGRAM_BINS_MM) == edges
    assert len(edges) == 501 and DEVIATION_HISTOGRAM_BIN_COUNT == 500
    assert (DEVIATION_HISTOGRAM_OVERFLOW_BELOW_INDEX, DEVIATION_HISTOGRAM_OVERFLOW_ABOVE_INDEX) == (500, 501)
    assert edges[230] == -10 and edges[250] == 0 and edges[270] == 10 and edges[310] == 50 and edges[500] == 1000
    widths = [round(b - a, 6) for a, b in zip(edges[230:270], edges[231:271], strict=True)]
    assert set(widths) == {0.5}


@pytest.mark.parametrize(
    ("value", "index"),
    [
        (-1000.5, 500),
        (-1000, 0),
        (-10, 230),
        (-0.5, 249),
        (0, 250),
        (0.49, 250),
        (0.5, 251),
        (3, 256),
        (9.999, 269),
        (10, 270),
        (999.9, 499),
        (1000, 501),
        (2500, 501),
    ],
)
def test_bin_index(value: float, index: int) -> None:
    assert deviation_histogram_bin_index(value) == index


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf"), None, "3"])
def test_bin_index_is_none_without_a_finite_number(value: Any) -> None:
    assert deviation_histogram_bin_index(value) is None


def test_error_is_a_value_error_with_a_path_and_the_surface_is_exported() -> None:
    assert issubclass(PointCloudCheckError, ValueError)
    assert PointCloudCheckError("x").path is None
    exported = {
        "POINT_CLOUD_CHECK_SCHEMA",
        "POINT_CLOUD_CHECK_SCHEMA_VERSION",
        "POINT_CLOUD_CHECK_SCHEMA_VERSIONS",
        "POINT_CLOUD_CHECK_SCHEMA_VERSION_2_0_0",
        "POINT_CLOUD_CHECK_SCHEMA_VERSION_2_1_0",
        "POINT_CLOUD_CHECK_SCHEMA_VERSION_3_0_0",
        "DEVIATION_REPORT_KIND",
        "DEVIATION_SCALAR_KIND",
        "DEVIATION_HISTOGRAM_BINS_MM",
        "DEVIATION_HISTOGRAM_BIN_COUNT",
        "DEVIATION_HISTOGRAM_OVERFLOW_BELOW_INDEX",
        "DEVIATION_HISTOGRAM_OVERFLOW_ABOVE_INDEX",
        "PointCloudCheckError",
        "load_point_cloud_check_schema",
        "validate_point_cloud_check_body",
        "validate_point_cloud_check_summary",
        "deviation_histogram_bin_index",
    }
    assert exported == set(point_cloud_check.__all__)
