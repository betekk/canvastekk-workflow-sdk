"""Breaking-change classification for workflow node manifests.

Previously accepted requests must remain valid; new results must still fit
the old output contract. Keep the engine's original signals (new required
inputs and removed outputs) and check existing fields recursively.

This is a pre-deploy check, not a JSON Schema subsumption solver. Changes to
unmodeled validation keywords, including references and schema combinators,
are treated as breaking because compatibility cannot be established here.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

# #357: x-input-type and x-allowed declare how an input is shown. They only restate the
# standard keywords (workflow_input_warnings checks that they agree), so adopting them on
# an existing node is not a breaking change; a real bound change is still caught through
# the keywords it restates.
from canvastekk_workflow_sdk.workflow_inputs import ALLOWED_MARK, INPUT_TYPE_MARK

VERSION_BUMPS = ("major", "minor", "patch")

_SCHEMA_KEYS = ("input_schema", "output_schema")
_HANDLED_KEYS = _SCHEMA_KEYS + ("slug", "version", "id", "sdk_version")
_JSON_TYPES = frozenset({"array", "boolean", "integer", "null", "number", "object", "string"})
_BOUNDS = {
    "minimum": (1, float("-inf")),
    "maximum": (-1, float("inf")),
    "minLength": (1, 0),
    "maxLength": (-1, float("inf")),
    "minItems": (1, 0),
    "maxItems": (-1, float("inf")),
    "minProperties": (1, 0),
    "maxProperties": (-1, float("inf")),
}
_SCHEMA_FIELDS = {
    "type", "properties", "required", "items", "additionalProperties", "enum", "const",
    "exclusiveMinimum", "exclusiveMaximum", *_BOUNDS,
}
_ANNOTATIONS = {
    "title", "description", "default", "examples", "deprecated", "readOnly", "writeOnly", "$comment",
    INPUT_TYPE_MARK, ALLOWED_MARK,
}


def _version_tuple(version: str) -> tuple[int, ...]:
    """Split a strict ``MAJOR.MINOR.PATCH`` string into an int tuple.

    Args:
        version: The semver string to parse.

    Returns:
        A tuple of three ints.

    Raises:
        ValueError: If the string is not strict ``X.Y.Z``.
    """
    parts = version.split(".")
    if len(parts) != 3 or not all(p.isdigit() for p in parts):
        raise ValueError(version)
    return tuple(int(p) for p in parts)  # type: ignore[return-value]


def _classify_bump(old_version: str, new_version: str) -> str | None:
    """Classify the version bump between two versions.

    Args:
        old_version: The previous version string.
        new_version: The next version string.

    Returns:
        ``"major"``, ``"minor"``, ``"patch"`` or ``None`` when identical.
    """
    old_t = _version_tuple(old_version)
    new_t = _version_tuple(new_version)
    if new_t == old_t:
        return None
    if new_t[0] != old_t[0]:
        return "major"
    if new_t[1] != old_t[1]:
        return "minor"
    return "patch"


def _object(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _strings(value: Any) -> set[str]:
    return {item for item in value if isinstance(item, str)} if isinstance(value, list) else set()


def _types(schema: dict[str, Any]) -> set[str] | frozenset[str]:
    kind = schema.get("type")
    if kind is None:
        return _JSON_TYPES
    allowed = {kind} if isinstance(kind, str) else _strings(kind)
    if "number" in allowed:
        allowed.add("integer")
    return allowed


def _json_equal(left: Any, right: Any) -> bool:
    if isinstance(left, bool) or isinstance(right, bool):
        return left is right
    if isinstance(left, list) and isinstance(right, list):
        return len(left) == len(right) and all(_json_equal(a, b) for a, b in zip(left, right))
    if isinstance(left, dict) and isinstance(right, dict):
        return left.keys() == right.keys() and all(_json_equal(value, right[key]) for key, value in left.items())
    return left == right


def _choices(schema: dict[str, Any]) -> list[Any] | None:
    values = schema.get("enum")
    options = values if isinstance(values, list) else None
    if "const" not in schema:
        return options
    value = schema["const"]
    return [value] if options is None or any(_json_equal(value, option) for option in options) else []


def _choices_within(values: list[Any] | None, allowed: list[Any] | None) -> bool:
    return allowed is None or (
        values is not None and all(any(_json_equal(value, option) for option in allowed) for value in values)
    )


def _bound(schema: dict[str, Any], key: str, sign: int, fallback: float) -> tuple[float, bool]:
    """Normalize both ends so the greater tuple is always more restrictive."""
    raw = schema.get(key)
    inclusive = raw if type(raw) in (int, float) else fallback
    if key in ("minimum", "maximum"):
        exclusive = schema.get(f"exclusive{key.capitalize()}")
        if type(exclusive) in (int, float):
            return max((sign * inclusive, False), (sign * exclusive, True))
    return (sign * inclusive, False)


@dataclass
class WorkflowNodeManifestDiff:
    """Result of comparing two manifest dictionaries.

    Attributes:
        breaking: ``True`` when at least one breaking change was detected.
        breaking_changes: Human-readable breaking change descriptions.
        non_breaking_changes: Human-readable non-breaking change descriptions.
        errors: Conditions that make the diff itself invalid (name mismatch,
            same-version drift, breaking change without a MAJOR bump, missing
            or unparsable versions).
        old_version: The ``version`` field of the old manifest, if present.
        new_version: The ``version`` field of the new manifest, if present.
        version_bump: ``"major"``, ``"minor"``, ``"patch"`` or ``None``.
    """

    breaking: bool = False
    breaking_changes: list[str] = field(default_factory=list)
    non_breaking_changes: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    old_version: str | None = None
    new_version: str | None = None
    version_bump: str | None = None


def _compare_properties(
    old: dict[str, Any], new: dict[str, Any], diff: WorkflowNodeManifestDiff, side: str, path: str
) -> None:
    old_props, new_props = _object(old.get("properties")), _object(new.get("properties"))
    old_required, new_required = _strings(old.get("required")), _strings(new.get("required"))

    def child(name: str) -> str:
        return f"{path}.{name}" if path else name

    if side == "input":
        for name in sorted(new_required - old_required):
            diff.breaking_changes.append(f"new required input '{child(name)}'")
        for name in sorted((old_required - new_required) & new_props.keys()):
            diff.non_breaking_changes.append(f"optional input '{child(name)}'")
    else:
        for name in sorted((old_required - new_required) - (old_props.keys() - new_props.keys())):
            diff.breaking_changes.append(f"output '{child(name)}' is no longer required")
        for name in sorted((new_required - old_required) & old_props.keys()):
            diff.non_breaking_changes.append(f"required output '{child(name)}'")

    for name in sorted(old_props.keys() - new_props.keys()):
        diff.breaking_changes.append(f"removed {side} '{child(name)}'")
    additional = old.get("additionalProperties", True)
    for name in sorted(new_props.keys() - old_props.keys()):
        # An explicit additional-properties schema already defines a contract
        # for the new name. An old required name can also lack a property schema.
        if isinstance(additional, dict) or (side == "output" and additional is False) or name in old_required:
            breaking_before = len(diff.breaking_changes)
            _compare_schema(additional, new_props[name], diff, side, child(name))
            if len(diff.breaking_changes) != breaking_before:
                continue
        if side == "output" or name not in new_required:
            label = "optional input" if side == "input" else "output"
            diff.non_breaking_changes.append(f"new {label} '{child(name)}'")
    for name in sorted(old_props.keys() & new_props.keys()):
        _compare_schema(old_props[name], new_props[name], diff, side, child(name))


def _compare_schema(old: Any, new: Any, diff: WorkflowNodeManifestDiff, side: str, path: str = "") -> None:
    def record(keyword: str, breaking: bool) -> None:
        changes = diff.breaking_changes if breaking else diff.non_breaking_changes
        changes.append(f"{side} '{path or '$'}': {keyword} changed")

    if old is new:
        return
    old = {} if old is True else old
    new = {} if new is True else new
    source, target = (old, new) if side == "input" else (new, old)
    if source is False or target is False:
        record("schema", target is False)
        return
    if not isinstance(old, dict) or not isinstance(new, dict):
        if not _json_equal(old, new):
            record("unsupported schema", True)
        return

    source_types, target_types = _types(source), _types(target)
    if source_types != target_types:
        record("type", not source_types <= target_types)

    source_choices, target_choices = _choices(source), _choices(target)
    choices_breaking = not _choices_within(source_choices, target_choices)
    if choices_breaking or not _choices_within(target_choices, source_choices):
        record("enum or const", choices_breaking)

    for key, (sign, fallback) in _BOUNDS.items():
        before, after = _bound(source, key, sign, fallback), _bound(target, key, sign, fallback)
        if before != after:
            record(key, after > before)

    for key in sorted((old.keys() | new.keys()) - _SCHEMA_FIELDS):
        if (key in old) != (key in new) or not _json_equal(old.get(key), new.get(key)):
            record(key, key not in _ANNOTATIONS)

    _compare_properties(old, new, diff, side, path)
    _compare_schema(old.get("items", True), new.get("items", True), diff, side, f"{path or '$'}[]")
    _compare_schema(
        old.get("additionalProperties", True),
        new.get("additionalProperties", True),
        diff,
        side,
        f"{path or '$'}.*",
    )


def diff_workflow_node_manifests(old: dict[str, Any], new: dict[str, Any]) -> WorkflowNodeManifestDiff:
    """Classify the differences between two manifest dictionaries.

    Args:
        old: The previous manifest dictionary.
        new: The next manifest dictionary.

    Returns:
        A :class:`WorkflowNodeManifestDiff` describing breaking changes, non-breaking
        changes and error conditions.

    Raises:
        TypeError: If either argument is not a dictionary.
    """
    if not isinstance(old, dict) or not isinstance(new, dict):
        raise TypeError("diff_workflow_node_manifests expects two manifest dictionaries")

    diff = WorkflowNodeManifestDiff()
    diff.old_version = old.get("version")
    diff.new_version = new.get("version")

    old_slug = old.get("slug", old.get("name"))
    new_slug = new.get("slug", new.get("name"))
    if old_slug and new_slug and old_slug != new_slug:
        diff.errors.append(f"slug mismatch: '{old_slug}' -> '{new_slug}' (publish a new node, not a new version)")

    bump: str | None = None
    versions_parsed = False
    if diff.old_version is None or diff.new_version is None:
        diff.errors.append("both manifests must carry a 'version' field")
    else:
        try:
            bump = _classify_bump(diff.old_version, diff.new_version)
            diff.version_bump = bump
            versions_parsed = True
        except ValueError:
            diff.errors.append(
                f"versions must be strict MAJOR.MINOR.PATCH (got '{diff.old_version}' -> '{diff.new_version}')"
            )
        else:
            if _version_tuple(str(diff.old_version)) > _version_tuple(str(diff.new_version)):
                diff.errors.append(
                    f"version downgrade: '{diff.old_version}' -> '{diff.new_version}' (publish a higher semver)"
                )

    _compare_schema(old.get("input_schema", {}), new.get("input_schema", {}), diff, "input")
    _compare_schema(old.get("output_schema", {}), new.get("output_schema", {}), diff, "output")

    metadata_keys = sorted({k for k in old if k not in _HANDLED_KEYS} | {k for k in new if k not in _HANDLED_KEYS})
    for key in metadata_keys:
        if not _json_equal(old.get(key), new.get(key)):
            diff.non_breaking_changes.append(f"metadata '{key}' changed")

    diff.breaking = bool(diff.breaking_changes)

    if versions_parsed and bump is None and (diff.breaking_changes or diff.non_breaking_changes):
        diff.errors.append(f"same version '{diff.old_version}' but the manifest changed; publish a higher semver")
    if diff.breaking and bump != "major":
        diff.errors.append(
            f"breaking changes require a MAJOR version bump (got '{diff.old_version}' -> '{diff.new_version}')"
        )

    return diff
