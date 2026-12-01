"""Tests for node manifest compatibility and version enforcement."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from canvastekk_workflow_sdk.workflow_node_manifest_diff import WorkflowNodeManifestDiff, diff_workflow_node_manifests

_VECTORS = Path(__file__).resolve().parents[2] / "schemas/node-manifest/vectors/compatibility.json"
_CASES = json.loads(_VECTORS.read_text(encoding="utf-8"))


def _manifest(**overrides: object) -> dict:
    """Build a minimal manifest dict with optional overrides."""
    base: dict = {
        "slug": "test-node",
        "version": "1.0.0",
        "input_schema": {"type": "object", "properties": {}, "required": []},
        "output_schema": {"type": "object", "properties": {}},
    }
    base.update(overrides)
    return base


@pytest.mark.parametrize("case", _CASES, ids=[case["name"] for case in _CASES])
def test_shared_compatibility_cases(case: dict) -> None:
    diff = diff_workflow_node_manifests(_manifest(**case["old"]), _manifest(**case["new"]))

    assert diff.breaking is case["breaking"]
    assert bool(diff.errors) is case["version_error"]
    if "path" in case:
        changes = diff.breaking_changes if diff.breaking else diff.non_breaking_changes
        assert any(case["path"] in change for change in changes)
    else:
        assert diff.non_breaking_changes == []


class TestBreakingClassification:
    """Removed outputs and new required inputs are breaking."""

    def test_removed_output_is_breaking(self) -> None:
        old = _manifest(output_schema={"type": "object", "properties": {"result": {"type": "string"}}})
        new = _manifest(version="2.0.0", output_schema={"type": "object", "properties": {}})

        diff = diff_workflow_node_manifests(old, new)

        assert diff.breaking is True
        assert any("removed output" in entry and "result" in entry for entry in diff.breaking_changes)

    def test_new_required_input_is_breaking(self) -> None:
        old = _manifest(input_schema={"type": "object", "properties": {"msg": {"type": "string"}}, "required": []})
        new = _manifest(
            version="2.0.0",
            input_schema={
                "type": "object",
                "properties": {"msg": {"type": "string"}, "data": {"type": "string"}},
                "required": ["data"],
            },
        )

        diff = diff_workflow_node_manifests(old, new)

        assert diff.breaking is True
        assert any("new required input" in entry and "data" in entry for entry in diff.breaking_changes)

    def test_breaking_with_major_bump_has_no_version_error(self) -> None:
        old = _manifest(output_schema={"type": "object", "properties": {"result": {"type": "string"}}})
        new = _manifest(version="2.0.0", output_schema={"type": "object", "properties": {}})

        diff = diff_workflow_node_manifests(old, new)

        assert diff.breaking is True
        assert not any("MAJOR" in entry for entry in diff.errors)


class TestNonBreakingClassification:
    """Additive input/output and metadata changes are non-breaking."""

    def test_new_optional_input_is_not_breaking(self) -> None:
        old = _manifest(input_schema={"type": "object", "properties": {}, "required": []})
        new = _manifest(
            version="1.1.0",
            input_schema={"type": "object", "properties": {"opt": {"type": "string"}}, "required": []},
        )

        diff = diff_workflow_node_manifests(old, new)

        assert diff.breaking is False
        assert any("new optional input" in entry and "opt" in entry for entry in diff.non_breaking_changes)
        assert diff.breaking_changes == []

    def test_new_output_is_not_breaking(self) -> None:
        old = _manifest(output_schema={"type": "object", "properties": {}})
        new = _manifest(version="1.1.0", output_schema={"type": "object", "properties": {"extra": {"type": "string"}}})

        diff = diff_workflow_node_manifests(old, new)

        assert diff.breaking is False
        assert any("new output" in entry and "extra" in entry for entry in diff.non_breaking_changes)

    def test_metadata_only_change_is_not_breaking(self) -> None:
        old = _manifest(name="Old Title")
        new = _manifest(version="1.0.1", name="New Title")

        diff = diff_workflow_node_manifests(old, new)

        assert diff.breaking is False
        assert any("metadata" in entry and "name" in entry for entry in diff.non_breaking_changes)


class TestVersionRules:
    """Same-version drift and breaking-without-MAJOR are errors."""

    def test_same_version_with_change_is_error(self) -> None:
        old = _manifest(name="Old")
        new = _manifest(name="New")

        diff = diff_workflow_node_manifests(old, new)

        assert diff.breaking is False
        assert any("same version" in entry for entry in diff.errors)

    def test_same_version_identical_is_clean(self) -> None:
        old = _manifest()
        new = _manifest()

        diff = diff_workflow_node_manifests(old, new)

        assert diff.breaking is False
        assert diff.breaking_changes == []
        assert diff.non_breaking_changes == []
        assert diff.errors == []

    def test_breaking_with_minor_bump_is_error(self) -> None:
        old = _manifest(output_schema={"type": "object", "properties": {"result": {"type": "string"}}})
        new = _manifest(version="1.1.0", output_schema={"type": "object", "properties": {}})

        diff = diff_workflow_node_manifests(old, new)

        assert diff.breaking is True
        assert any("MAJOR version bump" in entry for entry in diff.errors)

    def test_version_bump_classification(self) -> None:
        assert diff_workflow_node_manifests(_manifest(), _manifest(version="2.0.0")).version_bump == "major"
        assert diff_workflow_node_manifests(_manifest(), _manifest(version="1.1.0")).version_bump == "minor"
        assert diff_workflow_node_manifests(_manifest(), _manifest(version="1.0.1")).version_bump == "patch"
        assert diff_workflow_node_manifests(_manifest(), _manifest()).version_bump is None

    def test_versions_recorded_on_result(self) -> None:
        diff = diff_workflow_node_manifests(_manifest(), _manifest(version="1.1.0"))

        assert diff.old_version == "1.0.0"
        assert diff.new_version == "1.1.0"


class TestErrorCases:
    """Malformed inputs surface as errors, not exceptions (where reasonable)."""

    def test_slug_mismatch_detected_from_registry_shaped_manifests(self) -> None:
        """Registry-shaped inputs (export_workflow_node_manifest output) carry identity under "name"."""
        old = {"name": "old-node", "version": "1.0.0", "input_schema": {}, "output_schema": {}}
        new = {"name": "new-node", "version": "2.0.0", "input_schema": {}, "output_schema": {}}

        diff = diff_workflow_node_manifests(old, new)

        assert any("slug mismatch" in entry for entry in diff.errors)

    def test_name_mismatch_is_error(self) -> None:
        old = _manifest(slug="old-node")
        new = _manifest(slug="new-node", version="2.0.0")

        diff = diff_workflow_node_manifests(old, new)

        assert any("slug mismatch" in entry for entry in diff.errors)

    def test_missing_version_is_error(self) -> None:
        old = {"slug": "test-node", "input_schema": {}}
        new = _manifest(version="1.1.0")

        diff = diff_workflow_node_manifests(old, new)

        assert any("version" in entry for entry in diff.errors)

    def test_non_strict_version_is_error(self) -> None:
        old = _manifest(version="1.0")
        new = _manifest(version="1.1")

        diff = diff_workflow_node_manifests(old, new)

        assert any("MAJOR.MINOR.PATCH" in entry for entry in diff.errors)

    def test_non_dict_input_raises_type_error(self) -> None:
        with pytest.raises(TypeError):
            diff_workflow_node_manifests("not a dict", _manifest())  # type: ignore[arg-type]

    def test_non_dict_second_input_raises_type_error(self) -> None:
        with pytest.raises(TypeError):
            diff_workflow_node_manifests(_manifest(), ["not", "a", "dict"])  # type: ignore[arg-type]


class TestManifestDiffDefaults:
    """The result dataclass defaults support falsy construction."""

    def test_defaults(self) -> None:
        diff = WorkflowNodeManifestDiff()

        assert diff.breaking is False
        assert diff.breaking_changes == []
        assert diff.non_breaking_changes == []
        assert diff.errors == []
        assert diff.old_version is None
        assert diff.new_version is None
        assert diff.version_bump is None


class TestVersionDowngradeAndParseGating:
    """DA-1955 review fixes: downgrade detection + parsed-version error gating."""

    def test_version_downgrade_is_error(self) -> None:
        old = {"slug": "n", "version": "2.0.0", "input_schema": {}}
        new = {"slug": "n", "version": "1.0.0", "input_schema": {}}
        diff = diff_workflow_node_manifests(old, new)

        assert diff.errors == ["version downgrade: '2.0.0' -> '1.0.0' (publish a higher semver)"]

    def test_unparsable_version_no_same_version_error(self) -> None:
        old = {"slug": "n", "version": "1.0", "input_schema": {}}
        new = {"slug": "n", "version": "1.0", "input_schema": {}, "name": "T"}
        diff = diff_workflow_node_manifests(old, new)

        assert len(diff.errors) == 1
        assert "MAJOR.MINOR.PATCH" in diff.errors[0]
        assert "same version" not in diff.errors[0]

    def test_missing_version_no_same_version_error(self) -> None:
        old = {"slug": "n", "input_schema": {}}
        new = {"slug": "n", "input_schema": {}, "name": "T"}
        diff = diff_workflow_node_manifests(old, new)

        assert diff.errors == ["both manifests must carry a 'version' field"]
