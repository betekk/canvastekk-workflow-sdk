import json
from importlib import resources

import pytest

from canvastekk_workflow_sdk import workflow_definition_minimum_bump
from canvastekk_workflow_sdk.workflow_inputs import json_text

VECTORS = json.loads(resources.files("canvastekk_workflow_sdk").joinpath(
    "data", "schemas", "workflow-input-types", "vectors", "minimum-bump.json",
).read_text(encoding="utf-8"))


@pytest.mark.parametrize("case", VECTORS["cases"], ids=lambda case: case["name"])
def test_workflow_minimum_bump_vector(case: dict) -> None:
    if "fields" in case:
        previous, following = ({"properties": {"value": field}} for field in case["fields"])
    elif "requirements" in case:
        previous, following = ({"properties": VECTORS["properties"], **rules} for rules in case["requirements"])
    else:
        previous, following = case["schemas"]
    expected = {
        "bump": case["bump"],
        "reasons": [
            {"code": code, "input": name, "message": f"Input {json_text(name)} {detail}."}
            for code, name, detail in case.get("reasons", [])
        ],
    }
    result = workflow_definition_minimum_bump(previous, following)
    assert json_text(result) == json_text(expected)
    if result["bump"] != "none":
        assert result["reasons"] and all(reason["input"] for reason in result["reasons"])
