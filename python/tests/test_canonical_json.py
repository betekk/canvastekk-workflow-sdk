"""Canonical JSON writer: shared vectors, refusals and the O18 threshold runner (#372)."""

from __future__ import annotations

import ast
import copy
import json
import random
import sys
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any

import pytest

import canvastekk_workflow_sdk.canonical_json as canonical_json_module
from canvastekk_workflow_sdk.canonical_json import (
    UNIT_ROUNDING_STEPS,
    CanonicalJsonError,
    canonical_json,
    write_canonical_json,
)
from canvastekk_workflow_sdk.workflow_inputs import _number_text as workflow_inputs_number_text

CANONICAL = Path(__file__).resolve().parents[2] / "schemas" / "federation" / "vectors"
VECTORS = json.loads((CANONICAL / "canonical.json").read_text(encoding="utf-8"))
THRESHOLDS = json.loads((CANONICAL / "thresholds.json").read_text(encoding="utf-8"))
OPERATORS = {
    "GT": lambda value, threshold: value > threshold,
    "GTE": lambda value, threshold: value >= threshold,
    "LT": lambda value, threshold: value < threshold,
    "LTE": lambda value, threshold: value <= threshold,
}


def _written_mm(value: float) -> float:
    """The value as a reader of the canonical file sees it: rounded to 0.1 mm by the writer."""
    return json.loads(canonical_json({"value_mm": value}))["value_mm"]  # type: ignore[no-any-return]


@pytest.mark.parametrize("case", VECTORS["cases"], ids=lambda case: case["name"])
def test_shared_vectors_give_the_expected_bytes(case: dict[str, Any]) -> None:
    document = copy.deepcopy(case["document"])
    text = canonical_json(document)
    assert text == case["expected"]
    assert text.encode("utf-8") == case["expected"].encode("utf-8")
    assert document == case["document"], "the writer changed the document it was given"


def test_the_rules_stated_in_literals() -> None:
    assert canonical_json({"b": 1, "a": 2}) == '{"a":2,"b":1}'
    # A tie goes away from zero, on the shortest decimal digits rather than the exact binary value.
    assert canonical_json({"z_mm": 1.25, "y_mm": -1.25, "x_mm": 1.24}) == '{"x_mm":1.2,"y_mm":-1.3,"z_mm":1.3}'
    assert canonical_json({"a_mm": [0.049999, 0.05, 0.0500001], "b": [0.049999, 0.05]}) == '{"a_mm":[0,0.1,0.1],"b":[0.049999,0.05]}'
    assert canonical_json({"m": {"e": 1.00005, "d_m": 1.00005}}) == '{"m":{"d_m":1.0001,"e":1.00005}}'
    assert canonical_json({"whole": 5.0, "negative_zero": -0.0, "small": 1e-7, "large": 1e21}) == (
        '{"large":1e+21,"negative_zero":0,"small":1e-7,"whole":5}'
    )
    assert canonical_json({"k": "é😀", "s": "a\ud800", "c": "x\u2028y\u2029"}) == '{"c":"x\u2028y\u2029","k":"é😀","s":"a\\ud800"}'
    assert canonical_json({"😀": 1, "￿": 2}) == '{"😀":1,"￿":2}'  # by UTF-16 code unit, not by code point
    assert canonical_json({"units": [{"unit_id": "file:2"}, {"unit_id": "file:0"}], "kept": [2, 1]}) == (
        '{"kept":[2,1],"units":[{"unit_id":"file:0"},{"unit_id":"file:2"}]}'
    )
    assert canonical_json(("a", 1)) == '["a",1]'
    assert canonical_json({"n": None, "t": True, "f": False, "e": [], "o": {}}) == '{"e":[],"f":false,"n":null,"o":{},"t":true}'


def test_write_writes_exactly_the_canonical_bytes(tmp_path: Path) -> None:
    document = {"units": [{"unit_id": "file:1", "a_mm": 1.234567}, {"unit_id": "file:0"}], "b": 1, "a": 2}
    target = tmp_path / "out.json"
    assert write_canonical_json(target, document) is None
    assert target.read_bytes() == b'{"a":2,"b":1,"units":[{"unit_id":"file:0"},{"a_mm":1.2,"unit_id":"file:1"}]}'
    assert document["units"][0]["unit_id"] == "file:1"


def test_nothing_is_written_when_the_document_is_refused(tmp_path: Path) -> None:
    target = tmp_path / "out.json"
    with pytest.raises(CanonicalJsonError):
        write_canonical_json(target, {"a": float("nan")})
    assert not target.exists()


@pytest.mark.parametrize(
    ("document", "path"),
    [
        ({"a": [float("nan")]}, "a/0"),
        ({"a": float("inf")}, "a"),
        ({"a": {"b": float("-inf")}}, "a/b"),
        ([float("nan")], "0"),
        (float("nan"), ""),
        ({1: "x"}, "1"),
        ({1.5: "x"}, "1.5"),
        ({"a": {None: "x"}}, "a/None"),
        ({"a": {"b"}}, "a"),
        ({"a": b"bytes"}, "a"),
        ({"a": object()}, "a"),
        ({"units": [{"step": 1}]}, "units/0/unit_id"),
        ({"units": [{"unit_id": "file:0"}, "x"]}, "units/1/unit_id"),
        ({"units": [{"unit_id": 3}]}, "units/0/unit_id"),
        ({"a": {"units": [[]]}}, "a/units/0/unit_id"),
    ],
    ids=[
        "nan", "infinity", "negative_infinity_nested", "nan_in_a_root_array", "nan_at_the_root", "int_key",
        "float_key", "none_key", "set", "bytes", "object", "unit_without_unit_id", "unit_that_is_not_an_object",
        "unit_id_not_a_string", "unit_nested",
    ],
)
def test_refusals_name_the_path(document: Any, path: str) -> None:
    with pytest.raises(CanonicalJsonError) as refused:
        canonical_json(document)
    assert refused.value.path == (path or None)
    assert str(refused.value).startswith(f"{path or '(root)'} ")


def test_every_value_that_is_not_json_is_refused_rather_than_coerced() -> None:
    for value in (float("nan"), float("inf"), {1: "x"}, {"a"}, b"a", object(), complex(1, 2)):
        with pytest.raises(CanonicalJsonError):
            canonical_json({"v": value})
    with pytest.raises(CanonicalJsonError, match="^v is not a finite number$") as refused:
        canonical_json({"v": float("nan")})
    assert refused.value.path == "v"
    assert issubclass(CanonicalJsonError, ValueError)
    assert CanonicalJsonError("x").path is None


def test_number_text_matches_the_workflow_inputs_copy() -> None:
    """Two copies of one routine (design D6, #357): pinned equal so they cannot drift."""
    rng = random.Random(372)
    edge_cases = next(case for case in VECTORS["cases"] if case["name"] == "number_text_edge_cases")
    values = [float(value) for value in edge_cases["document"].values()]
    for _ in range(2000):
        values.append(rng.uniform(-1, 1) * 10 ** rng.randint(-12, 22))
    for value in values:
        assert canonical_json_module._number_text(value) == workflow_inputs_number_text(value), value


def test_rounding_steps_are_powers_of_ten_and_read_only() -> None:
    assert dict(UNIT_ROUNDING_STEPS) == {"mm": 0.1, "m": 1e-4, "m2": 1e-8, "m3": 1e-12}
    assert dict(canonical_json_module._DECIMAL_PLACES) == {"mm": 1, "m": 4, "m2": 8, "m3": 12}
    with pytest.raises(TypeError):
        UNIT_ROUNDING_STEPS["cm"] = 0.1  # type: ignore[index]


def test_the_module_is_a_leaf_that_imports_only_the_standard_library() -> None:
    tree = ast.parse(Path(canonical_json_module.__file__).read_text(encoding="utf-8"))
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name.partition(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            imported.add((node.module or "").partition(".")[0])
    assert imported <= set(sys.stdlib_module_names), imported - set(sys.stdlib_module_names)


def test_the_surface_is_exported() -> None:
    assert set(canonical_json_module.__all__) == {
        "UNIT_ROUNDING_STEPS",
        "UNITS_KEY",
        "UNIT_ID_KEY",
        "CanonicalJsonError",
        "canonical_json",
        "write_canonical_json",
    }
    assert canonical_json_module.UNITS_KEY == "units"
    assert canonical_json_module.UNIT_ID_KEY == "unit_id"


@pytest.mark.parametrize("case", THRESHOLDS["cases"], ids=lambda case: case["name"])
def test_rounding_never_changes_a_threshold_comparison(case: dict[str, Any]) -> None:
    """O18: the verdict comes from the unrounded value, and the value as written gives the same verdict."""
    compare = OPERATORS[case["operator"]]
    assert compare(case["value_mm"], case["threshold_mm"]) == case["holds"]
    assert compare(_written_mm(case["value_mm"]), case["threshold_mm"]) == case["holds"]


def test_the_threshold_runner_is_not_vacuous() -> None:
    """The corpus would report a flipped verdict under a coarser step, so a wrong step cannot pass unnoticed."""
    changed = [case["name"] for case in THRESHOLDS["cases"] if _written_mm(case["value_mm"]) != case["value_mm"]]
    assert len(changed) == 8, changed

    def to_one_mm(value: float) -> float:
        return float(Decimal(repr(value)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))

    flipped = [
        case["name"]
        for case in THRESHOLDS["cases"]
        if OPERATORS[case["operator"]](to_one_mm(case["value_mm"]), case["threshold_mm"]) != case["holds"]
    ]
    assert flipped == [
        "smallest_tolerance_half_step_over_rounds_away",
        "smallest_tolerance_over",
        "smallest_tolerance_clearly_over",
        "strictly_under",
        "clearance_missed",
        "strictly_over",
    ]
