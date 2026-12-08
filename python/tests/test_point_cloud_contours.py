"""``point_cloud.contours`` result contract: shipped copies, examples, vectors and rules (#400)."""

from __future__ import annotations

import io
import json
from importlib import resources
from pathlib import Path
from typing import Any

import pytest
from jsonschema import Draft7Validator

import canvastekk_workflow_sdk.point_cloud_contours as point_cloud_contours
from canvastekk_workflow_sdk import read_result_file_header, validate_result_file_header
from canvastekk_workflow_sdk.point_cloud_contours import (
    POINT_CLOUD_CONTOURS_SCHEMA,
    POINT_CLOUD_CONTOURS_SCHEMA_VERSION,
    POINT_CLOUD_CONTOURS_SCHEMA_VERSION_1_0_0,
    POINT_CLOUD_CONTOURS_SCHEMA_VERSIONS,
    PointCloudContoursError,
    load_point_cloud_contours_schema,
    validate_point_cloud_contours_body,
    validate_point_cloud_contours_summary,
)

LABEL = "point_cloud.contours"
CANONICAL = Path(__file__).parents[2] / "schemas" / "result-body" / LABEL
WHEEL = Path(__file__).parents[1] / "canvastekk_workflow_sdk" / "data" / "schemas" / "result-body" / LABEL
TS_COPY = Path(__file__).parents[2] / "typescript" / "src" / "point-cloud-contours-1.0.0.json"
GEOREFERENCED = "georeferenced-1.0.0.json"
LOCAL = "local-1.0.0.json"
REQUIRED_REFUSALS = {
    "lines_inline_in_the_body",
    "coordinates_inline_in_the_file_entry",
    "verdict_in_the_body",
    "file_id_zero",
    "file_frame_disagrees_with_the_placement",
    "pattern_ending_in_a_newline",
}


def _canonical(*parts: str) -> Any:
    return json.loads(CANONICAL.joinpath(*parts).read_text(encoding="utf-8"))


def _packaged(*parts: str) -> bytes:
    """Read the copy that ships in the wheel."""
    packaged = resources.files("canvastekk_workflow_sdk").joinpath("data", "schemas", "result-body", LABEL, *parts)
    return packaged.read_bytes()  # type: ignore[union-attr]


def _example(name: str = GEOREFERENCED) -> dict[str, Any]:
    return _canonical("examples", name)


def _walk(node: Any, partial: bool = False):
    """Yield every schema node; ``partial`` marks nodes under if/then/else/not, which describe a fragment."""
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
    except PointCloudContoursError as error:
        return False, error.path
    return True, None


def test_shipped_schema_is_the_packaged_canonical_copy() -> None:
    schema = load_point_cloud_contours_schema()
    assert schema["$id"] == f"urn:canvastekk:result-body:{LABEL}:1.0.0"
    assert schema == _canonical("1.0.0.json") == json.loads(_packaged("1.0.0.json"))
    Draft7Validator.check_schema(schema)


def test_version_constants_name_the_published_version_and_the_unknown_is_refused() -> None:
    assert POINT_CLOUD_CONTOURS_SCHEMA == LABEL
    assert POINT_CLOUD_CONTOURS_SCHEMA_VERSIONS == (POINT_CLOUD_CONTOURS_SCHEMA_VERSION_1_0_0,) == ("1.0.0",)
    assert POINT_CLOUD_CONTOURS_SCHEMA_VERSION == POINT_CLOUD_CONTOURS_SCHEMA_VERSION_1_0_0
    with pytest.raises(PointCloudContoursError, match="Unsupported"):
        load_point_cloud_contours_schema("9.9.9")
    with pytest.raises(PointCloudContoursError, match="Unsupported"):
        validate_point_cloud_contours_body(_example()["body"], "9.9.9")
    with pytest.raises(PointCloudContoursError, match="Unsupported"):
        validate_point_cloud_contours_summary(_example()["summary"], "9.9.9")


@pytest.mark.parametrize("value", (float("nan"), float("inf")))
def test_nonfinite_local_bounds_are_refused(value: float) -> None:
    body = _example(LOCAL)["body"]
    body["spatial"]["bbox_local"][2] = value
    assert _outcome(lambda: validate_point_cloud_contours_body(body)) == (
        False, "spatial/bbox_local/2"
    )


def test_every_object_definition_closes_additional_properties() -> None:
    for node, partial in _walk(load_point_cloud_contours_schema()):
        if isinstance(node, dict) and node.get("type") == "object" and "properties" in node and not partial:
            assert node.get("additionalProperties") is False, node


def test_published_copy_matches_the_wheel_copy_and_the_typescript_copy() -> None:
    """Schemas, examples and vectors alike: every JSON under the canonical folder ships unchanged."""
    published = sorted(p.relative_to(CANONICAL) for p in CANONICAL.rglob("*.json"))
    assert published == sorted(p.relative_to(WHEEL) for p in WHEEL.rglob("*.json"))
    assert {"1.0.0.json", "vectors/results.json", *(f"examples/{name}" for name in (GEOREFERENCED, LOCAL))} == {
        str(p) for p in published
    }
    for path in published:
        assert _packaged(*path.parts) == (CANONICAL / path).read_bytes(), path
    if TS_COPY.is_file():  # a wheel-only checkout has no TypeScript sources
        assert TS_COPY.read_bytes() == (CANONICAL / "1.0.0.json").read_bytes()


@pytest.mark.parametrize("name", (GEOREFERENCED, LOCAL))
def test_shipped_example_is_a_valid_result_file(name: str) -> None:
    """A layout 1.1.0 report: a valid header without a verdict or verdict inputs, a summary and a body."""
    example = _example(name)
    header = {key: value for key, value in example.items() if key != "body"}
    assert validate_result_file_header(header) == header
    read = read_result_file_header(io.BytesIO(CANONICAL.joinpath("examples", name).read_bytes()))
    assert read == header
    assert header["result_file_version"] == "1.1.0"
    assert header["result_schema"] == LABEL
    assert header["result_schema_version"] == "1.0.0"
    assert "verdict" not in header and "inputs" not in header and "verdict" not in example["body"]
    validate_point_cloud_contours_summary(example["summary"])
    validate_point_cloud_contours_body(example["body"])


def test_examples_show_a_verified_placement_and_a_local_scan() -> None:
    georeferenced = _example(GEOREFERENCED)
    assert georeferenced["body"]["spatial"]["placement"] == "wgs84"
    assert georeferenced["body"]["spatial"]["georef_source"] == "embedded"
    assert georeferenced["body"]["spatial"]["epsg_src"] == 3414
    assert georeferenced["body"]["files"] == [
        {"role": "contours", "format": "geojson", "crs_space": "wgs84", "file_id": 19007, "bytes": 6809879}
    ]
    assert georeferenced["summary"]["placement"] == "wgs84"
    local = _example(LOCAL)
    assert local["body"]["source"] == {"file_id": 18341, "format": "e57", "point_count": 11815443}
    assert local["body"]["spatial"] == {
        "length_unit": "m",
        "georef_source": "none",
        "placement": "local",
        "bbox_local": [-5.3, -4.65, 5.3, 4.65],
    }
    assert local["body"]["files"][0]["crs_space"] == "local"
    assert local["summary"]["placement"] == "local"


def test_shared_vectors_pass_or_are_refused_at_the_named_path() -> None:
    vectors = _canonical("vectors", "results.json")
    assert vectors["schema"] == "point-cloud-contours-results/v1"
    names = {case["name"] for case in vectors["cases"]}
    assert len(names) == len(vectors["cases"])
    assert REQUIRED_REFUSALS <= names
    examples = {name: _example(name) for name in vectors["examples"]}
    for case in vectors["cases"]:
        body = _apply(json.loads(json.dumps(examples[case["base"]]["body"])), case.get("set"), case.get("remove"))
        accepted, path = _outcome(lambda: validate_point_cloud_contours_body(body))  # noqa: B023 — run at once
        assert accepted is case["valid"], (case["name"], path)
        if not case["valid"]:
            assert path == case["path"], case["name"]
    for case in vectors["summary_cases"]:
        accepted, path = _outcome(lambda: validate_point_cloud_contours_summary(case["summary"]))  # noqa: B023
        assert accepted is case["valid"], (case["name"], path)
        if not case["valid"]:
            assert path == case["path"], case["name"]


def test_geometry_and_a_verdict_are_refused() -> None:
    """The headline rules, stated directly."""
    body = _example()["body"]
    body["features"] = [{"type": "Feature", "geometry": {"type": "LineString", "coordinates": [[1.0, 1.0]]}}]
    with pytest.raises(PointCloudContoursError, match=r"invalid at features: .*'features' was unexpected"):
        validate_point_cloud_contours_body(body)
    body = _example()["body"]
    body["files"][0]["coordinates"] = [[103.862092, 1.417391]]
    with pytest.raises(PointCloudContoursError, match=r"invalid at files/0/coordinates: .*'coordinates' was unexpected"):
        validate_point_cloud_contours_body(body)
    body = _example()["body"]
    body["verdict"] = "PASS"
    with pytest.raises(PointCloudContoursError, match=r"invalid at verdict: .*'verdict' was unexpected"):
        validate_point_cloud_contours_body(body)


def test_the_stored_file_follows_the_placement() -> None:
    body = _example()["body"]
    body["files"][0]["crs_space"] = "local"
    with pytest.raises(PointCloudContoursError, match="invalid at files/0/crs_space: the file is wgs84 exactly when"):
        validate_point_cloud_contours_body(body)
    body = _example(LOCAL)["body"]
    body["files"][0]["crs_space"] = "wgs84"
    with pytest.raises(PointCloudContoursError, match="invalid at files/0/crs_space: the file is wgs84 exactly when"):
        validate_point_cloud_contours_body(body)


def test_noise_removal_states() -> None:
    noise = "parameters/noise_removal"
    body = _example()["body"]
    body["parameters"]["noise_removal"] = {"method": "none"}
    validate_point_cloud_contours_body(body)
    body["parameters"]["noise_removal"] = {"method": "none", "parameters": {"k": 20}}
    with pytest.raises(PointCloudContoursError, match=f"invalid at {noise}/parameters: noise removal is off"):
        validate_point_cloud_contours_body(body)
    body["parameters"]["noise_removal"] = {"method": "none", "points_before": 10, "points_after": 9}
    with pytest.raises(PointCloudContoursError, match=f"invalid at {noise}/points_after: noise removal is off"):
        validate_point_cloud_contours_body(body)
    body["parameters"]["noise_removal"] = {"method": "sor", "parameters": {"k": 20}}
    with pytest.raises(PointCloudContoursError, match=f"invalid at {noise}/points_before: a noise-removal method records"):
        validate_point_cloud_contours_body(body)
    body["parameters"]["noise_removal"] = {"method": "sor", "points_before": 10, "points_after": 11}
    with pytest.raises(PointCloudContoursError, match=f"invalid at {noise}/points_after: noise removal cannot add points"):
        validate_point_cloud_contours_body(body)
    body["parameters"]["noise_removal"] = {"method": "sor", "parameters": {"k": 20}, "points_before": 10, "points_after": 9}
    validate_point_cloud_contours_body(body)


def test_validator_names_the_path_of_the_first_problem() -> None:
    body = _example()["body"]
    del body["files"]
    with pytest.raises(PointCloudContoursError, match=r"invalid at files: 'files' is a required property") as refused:
        validate_point_cloud_contours_body(body)
    assert refused.value.path == "files"
    body = _example()["body"]
    body["counts"]["index_features"] = 8000
    with pytest.raises(PointCloudContoursError, match="invalid at counts/index_features: index lines are contour lines"):
        validate_point_cloud_contours_body(body)
    body = _example()["body"]
    body["spatial"]["bbox_local"] = [31342.49, 35610.25, 31200.5, 35755.7]
    with pytest.raises(PointCloudContoursError, match="invalid at spatial/bbox_local: bounds are"):
        validate_point_cloud_contours_body(body)
    with pytest.raises(PointCloudContoursError, match="invalid at z_max_m: z_max_m is not below z_min_m"):
        validate_point_cloud_contours_summary({**_example()["summary"], "z_max_m": 1.0})


def test_a_declared_crs_that_is_not_verified_stays_local_and_reviewable() -> None:
    """Legitimate local scans and placements needing review both keep their geometry displayable."""
    vectors = {case["name"]: case for case in _canonical("vectors", "results.json")["cases"]}
    review = vectors["placement_needing_review_keeps_local_geometry"]
    body = _apply(_example()["body"], review["set"], review["remove"])
    assert body["spatial"]["placement"] == "needs_review" and body["files"][0]["crs_space"] == "local"
    validate_point_cloud_contours_body(body)


def test_patterns_are_read_as_ecma_262_reads_them() -> None:
    """A pattern ending in ``$`` does not match a string that ends in a newline: the same refusal as TypeScript."""
    body = _example()["body"]
    body["algorithm_version"] = "3.0.0\n"
    with pytest.raises(PointCloudContoursError, match="invalid at algorithm_version"):
        validate_point_cloud_contours_body(body)
    definitions = load_point_cloud_contours_schema()["definitions"]
    assert Draft7Validator({"definitions": definitions, "$ref": "#/definitions/semver"}).is_valid("3.0.0\n")


def test_not_an_object_is_refused() -> None:
    with pytest.raises(PointCloudContoursError, match=r"invalid at \(root\): .* is not of type 'object'") as refused:
        validate_point_cloud_contours_body([])
    assert refused.value.path == ""
    with pytest.raises(PointCloudContoursError, match=r"invalid at \(root\): .* is not of type 'object'") as refused:
        validate_point_cloud_contours_summary([])
    assert refused.value.path == ""


def test_error_is_a_value_error_with_a_path_and_the_surface_is_exported() -> None:
    assert issubclass(PointCloudContoursError, ValueError)
    assert PointCloudContoursError("x").path is None
    exported = {
        "POINT_CLOUD_CONTOURS_SCHEMA",
        "POINT_CLOUD_CONTOURS_SCHEMA_VERSION",
        "POINT_CLOUD_CONTOURS_SCHEMA_VERSIONS",
        "POINT_CLOUD_CONTOURS_SCHEMA_VERSION_1_0_0",
        "PointCloudContoursError",
        "load_point_cloud_contours_schema",
        "validate_point_cloud_contours_body",
        "validate_point_cloud_contours_summary",
    }
    assert exported == set(point_cloud_contours.__all__)
