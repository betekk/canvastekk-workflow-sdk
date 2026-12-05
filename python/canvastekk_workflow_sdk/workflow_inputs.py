"""Workflow inputs: input types, allowed operators and checked defaults (#357, epic tracker#4419).

A node or a workflow definition declares each input as a JSON Schema property. This
module is the one place the SDK classifies those properties:

- :data:`INPUT_TYPE_MARK` (``x-input-type``): one of :class:`TekkWorkflowInputTypeEnum`.
- :data:`ALLOWED_MARK` (``x-allowed``): the allowed values, stated with the
  ``x-verdict`` operators (``{"GT": 0, "LTE": 1}``). The standard keywords stay and
  remain what validators enforce; ``x-allowed`` restates them so readers can show
  inclusive versus exclusive limits.
- :func:`workflow_input_type_of`: the declared type, else the type inferred from the shape.
- :func:`workflow_input_warnings`: every problem with an input's declaration. It never
  raises: SDK 1.x warns, it does not reject.
- :func:`workflow_definition_input_warnings`: every input warning of a workflow definition,
  which is the START lint with its cross-input requirements and then one warning per wired
  START input that disagrees with the node input it feeds (#386).
- :class:`WorkflowInputBuilder`: helpers that write the type, ``x-allowed`` and the
  standard keywords together, so they cannot disagree.

The rules live in one data file shared with the TypeScript SDK
(``data/schemas/workflow-input-types/``). ``x-verdict`` validation
(``check_verdict``) classifies through the shape-only :func:`workflow_input_verdict_type_of`
so that declaring ``x-input-type`` can never change which manifests validate.
"""

from __future__ import annotations

import copy
import enum
import json
import math
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from functools import cache
from importlib import resources
from itertools import combinations
from typing import Any, Literal, TypedDict, get_args

from jsonschema import Draft7Validator

INPUT_TYPE_MARK = "x-input-type"
"""Input-schema extension that declares an input's type."""

ALLOWED_MARK = "x-allowed"
"""Input-schema extension that states an input's allowed values with operators."""

ENGINE_INJECTED_MARK = "x-engine-injected"
"""Input-schema extension marking an input the engine fills, not the user."""

WORKFLOW_INPUT_TYPES_VERSION = "1.2.0"
"""Version of the shared workflow input contract this SDK reads."""

_VERDICT_MARK = "x-verdict"
_VERDICT_LIMIT_ROLES = ("LIMIT", "WARNING_LIMIT")

FILE_FORMAT = "cds-file-id"
"""``format`` of an input whose value is a CDS file ID the user picks."""


class TekkWorkflowInputTypeEnum(str, enum.Enum):  # noqa: UP042 — str mixin keeps JSON values plain
    """How an input is shown to the user. One value maps to one frontend component."""

    NUMBER = "NUMBER"
    INTEGER = "INTEGER"
    BOOLEAN = "BOOLEAN"
    CHOICE = "CHOICE"
    TEXT = "TEXT"
    TEXT_LIST = "TEXT_LIST"
    FILE = "FILE"
    FILE_LIST = "FILE_LIST"


WorkflowInputWarningCode = Literal[
    "input_type_missing",
    "input_type_unknown",
    "input_type_mismatch",
    "allowed_not_object",
    "allowed_unknown_operator",
    "allowed_operator_not_fit",
    "allowed_disagrees",
    "allowed_missing",
    "allowed_duplicate_bound",
    "allowed_fixed_input",
    "verdict_operator_not_fit",
    "description_missing",
    "default_not_allowed",
    "default_wrong_type",
    "default_not_allowed_by",
    "default_invalid",
    "check_failed",
    "requirement_invalid",
    "requirement_unknown_input",
    "requirement_non_user_input",
    "requirement_unsatisfiable",
    "wired_input_mismatch",
]
"""Stable identifiers of :func:`workflow_input_warnings` and :func:`workflow_definition_input_warnings` entries."""

WORKFLOW_INPUT_WARNING_CODES: frozenset[str] = frozenset(get_args(WorkflowInputWarningCode))

WorkflowInputVerdictType = Literal["number", "string", "boolean", "string_list"]
"""What an ``x-verdict`` rule compares for an input, by the JSON type of its value."""


# --- the shared contract -----------------------------------------------------------------------


@cache
def load_workflow_input_types() -> dict[str, Any]:
    """Return the shipped workflow input contract.

    Raises:
        FileNotFoundError: If the packaged data file is missing.
    """
    root = resources.files("canvastekk_workflow_sdk").joinpath(
        "data", "schemas", "workflow-input-types", f"{WORKFLOW_INPUT_TYPES_VERSION}.json"
    )
    return json.loads(root.read_text(encoding="utf-8"))  # type: ignore[no-any-return]


_CONTRACT = load_workflow_input_types()

WORKFLOW_INPUT_TYPES: Mapping[str, Mapping[str, Any]] = _CONTRACT["input_types"]
"""Per input type: label, help, required schema shape, allowed operators, default rule."""

WORKFLOW_INPUT_OPERATORS: Mapping[str, Mapping[str, Any]] = _CONTRACT["operators"]
"""Per operator: symbol, word and the standard keyword it restates."""

WORKFLOW_INPUT_VERDICT_OPERATORS: Mapping[str, tuple[str, ...]] = {
    value_type: tuple(operators) for value_type, operators in _CONTRACT["verdict_operators"].items()
}
"""``x-verdict`` operators that fit an input, by :func:`workflow_input_verdict_type_of`."""

PLATFORM_FILLED_INPUTS: frozenset[str] = frozenset(_CONTRACT["platform_filled_inputs"])
"""Input names the platform fills; they get the description and default checks only."""

_INPUT_TYPE_NAMES = list(TekkWorkflowInputTypeEnum.__members__)
_OPERATOR_NAMES = list(WORKFLOW_INPUT_OPERATORS)


def _is_platform_filled(name: str, prop: Any) -> bool:
    return name in PLATFORM_FILLED_INPUTS or (isinstance(prop, Mapping) and bool(prop.get(ENGINE_INJECTED_MARK)))


def _input_type_spec(input_type: TekkWorkflowInputTypeEnum) -> Mapping[str, Any]:
    return WORKFLOW_INPUT_TYPES[input_type.value]


def _allowed_operators(input_type: TekkWorkflowInputTypeEnum) -> list[str]:
    return list(_input_type_spec(input_type)["allowed_operators"])


# --- text that matches the TypeScript SDK -------------------------------------------------------


def _number_text(value: float) -> str:
    """Format a float the way JavaScript's ``String(number)`` does (ECMA-262 Number::toString).

    JavaScript prints the shortest digits that round-trip and no fraction mark for whole
    values, so ``1500.0`` is ``1500`` and ``1.2345678901234568e20`` is ``123456789012345680000``.
    Python's ``repr`` gives the same shortest digits; ``normalize()`` drops its trailing
    ``.0`` zero.
    """
    if not math.isfinite(value):
        return "null"  # JSON.stringify prints NaN and infinity as null
    if value == 0:
        return "0"
    sign, digits, exponent = Decimal(repr(value)).normalize().as_tuple()
    digits_text = "".join(str(digit) for digit in digits)
    k = len(digits_text)
    n = int(exponent) + k  # a str only for NaN and infinity, handled above
    if k <= n <= 21:
        body = digits_text + "0" * (n - k)
    elif 0 < n <= 21:
        body = digits_text[:n] + "." + digits_text[n:]
    elif -6 < n <= 0:
        body = "0." + "0" * -n + digits_text
    elif k == 1:
        body = f"{digits_text}e{'+' if n > 0 else '-'}{abs(n - 1)}"
    else:
        body = f"{digits_text[0]}.{digits_text[1:]}e{'+' if n > 0 else '-'}{abs(n - 1)}"
    return ("-" if sign else "") + body


def json_text(value: Any) -> str:
    """Return ``value`` as compact JSON text, identical to JavaScript ``JSON.stringify``.

    Numbers follow JavaScript (``1500.0`` prints ``1500``), strings use double quotes,
    and collections have no spaces.
    """
    if value is None:
        return "null"
    if value is True:
        return "true"
    if value is False:
        return "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        return _number_text(value)
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, (list, tuple)):
        return "[" + ",".join(json_text(item) for item in value) + "]"
    if isinstance(value, Mapping):
        return "{" + ",".join(json.dumps(str(key), ensure_ascii=False) + ":" + json_text(item) for key, item in value.items()) + "}"
    return json.dumps(value, ensure_ascii=False)  # type: ignore[no-any-return]


def json_equal(left: Any, right: Any) -> bool:
    """Return whether two JSON values are equal (``true`` is not ``1``; ``1`` equals ``1.0``)."""
    if isinstance(left, bool) or isinstance(right, bool):
        return left is right
    if isinstance(left, (int, float)) and isinstance(right, (int, float)):
        return left == right
    if isinstance(left, (list, tuple)) and isinstance(right, (list, tuple)):
        return len(left) == len(right) and all(json_equal(a, b) for a, b in zip(left, right, strict=True))
    if isinstance(left, Mapping) and isinstance(right, Mapping):
        return left.keys() == right.keys() and all(json_equal(value, right[key]) for key, value in left.items())
    return type(left) is type(right) and left == right


# --- classification ----------------------------------------------------------------------------


def _type_set(schema: Mapping[str, Any]) -> set[str]:
    """JSON types named by ``type``, without ``null``."""
    declared = schema.get("type")
    types = set(declared) if isinstance(declared, list) else ({declared} if isinstance(declared, str) else set())
    types.discard("null")
    return types


def _non_null_branch(schema: Mapping[str, Any]) -> Mapping[str, Any] | None:
    """The one ``anyOf`` branch that accepts a non-null value, if there is exactly one."""
    branches = schema.get("anyOf")
    if not isinstance(branches, list):
        return None
    candidates = [branch for branch in branches if isinstance(branch, Mapping) and _type_set(branch)]
    return candidates[0] if len(candidates) == 1 else None


def _nullable(schema: Mapping[str, Any]) -> bool:
    """Return whether ``null`` is an accepted value (a type list or an ``anyOf`` null branch)."""
    declared = schema.get("type")
    if (isinstance(declared, list) and "null" in declared) or declared == "null":
        return True
    branches = schema.get("anyOf")
    if isinstance(branches, list):
        for branch in branches:
            if isinstance(branch, Mapping) and (branch.get("type") == "null" or branch.get("type") == ["null"]):
                return True
    return False


def _effective_schema(schema: Mapping[str, Any]) -> Mapping[str, Any]:
    """The schema a non-null value must satisfy (the non-null ``anyOf`` branch, else the schema)."""
    if "type" not in schema:
        branch = _non_null_branch(schema)
        if branch is not None:
            return branch
    return schema


def _untyped(schema: Mapping[str, Any]) -> bool:
    """Return whether the schema says nothing about its type (so nothing can be inferred)."""
    return "type" not in schema and not isinstance(schema.get("anyOf"), list)


def _is_node_file(schema: Mapping[str, Any]) -> bool:
    """Return whether the input is a node's own file (``format: "file"``), not an end-user input."""
    if schema.get("format") == "file":
        return True
    items = schema.get("items")
    return _type_set(schema) == {"array"} and isinstance(items, Mapping) and items.get("format") == "file"


def workflow_input_verdict_type_of(schema: Mapping[str, Any]) -> WorkflowInputVerdictType | None:
    """Return the ``x-verdict`` value type of an input's shape, or None.

    This is the classification ``check_verdict`` validates against. It reads only the
    ``type`` keyword and ``items``, ignores ``x-input-type``, and is unchanged from the
    private classifier it replaces (#357): ``number`` for numbers and integers,
    ``string``, ``boolean``, ``string_list`` for an array of strings.

    Args:
        schema: One input's JSON Schema.

    Returns:
        ``number``, ``string``, ``boolean``, ``string_list`` or None.
    """
    if not isinstance(schema, Mapping):
        return None
    types = _type_set(schema)
    if types and types <= {"number", "integer"}:
        return "number"
    if types == {"string"}:
        return "string"
    if types == {"boolean"}:
        return "boolean"
    if types == {"array"}:
        items = schema.get("items")
        if isinstance(items, Mapping) and _type_set(items) == {"string"}:
            return "string_list"
    return None


def _inferred_input_type(schema: Mapping[str, Any]) -> TekkWorkflowInputTypeEnum | None:
    """Infer the input type from the shape alone."""
    value_type = workflow_input_verdict_type_of(schema)
    if value_type is None:
        if "type" not in schema:
            branch = _non_null_branch(schema)
            return _inferred_input_type(branch) if branch is not None else None
        if _type_set(schema) == {"array"}:
            items = schema.get("items")
            if isinstance(items, Mapping) and _type_set(items) and _type_set(items) <= {"number", "integer"}:
                return TekkWorkflowInputTypeEnum.FILE_LIST if items.get("format") == FILE_FORMAT else None
        return None
    fmt = schema.get("format")
    if value_type == "number":
        if fmt == FILE_FORMAT:
            return TekkWorkflowInputTypeEnum.FILE
        return TekkWorkflowInputTypeEnum.NUMBER if "number" in _type_set(schema) else TekkWorkflowInputTypeEnum.INTEGER
    if value_type == "string":
        if fmt == FILE_FORMAT:
            return TekkWorkflowInputTypeEnum.FILE
        if fmt == "file":
            return None
        return TekkWorkflowInputTypeEnum.CHOICE if isinstance(schema.get("enum"), list) else TekkWorkflowInputTypeEnum.TEXT
    if value_type == "boolean":
        return TekkWorkflowInputTypeEnum.BOOLEAN
    items_format = schema["items"].get("format")
    if items_format == FILE_FORMAT:
        return TekkWorkflowInputTypeEnum.FILE_LIST
    if items_format == "file":
        return None
    return TekkWorkflowInputTypeEnum.TEXT_LIST


def workflow_input_type_of(schema: Mapping[str, Any]) -> TekkWorkflowInputTypeEnum | None:
    """Return an input's type: its ``x-input-type`` when that is a known value, else the inferred type.

    Inference recognises "can be empty" as a type list (``[T, "null"]``) or as ``anyOf``
    with a null branch, and ``format: cds-file-id`` as :attr:`TekkWorkflowInputTypeEnum.FILE`
    or :attr:`TekkWorkflowInputTypeEnum.FILE_LIST`. A node's own file (``format: "file"``)
    and shapes with no end-user input type (objects, arrays of other values) give None.
    An unknown ``x-input-type`` value falls back to inference; :func:`workflow_input_warnings`
    reports it.

    Args:
        schema: One input's JSON Schema.

    Returns:
        The input type, or None.
    """
    if not isinstance(schema, Mapping):
        return None
    declared = schema.get(INPUT_TYPE_MARK)
    if isinstance(declared, str) and declared in TekkWorkflowInputTypeEnum.__members__:
        return TekkWorkflowInputTypeEnum(declared)
    return _inferred_input_type(schema)


def _keyword_path(operator: str, input_type: TekkWorkflowInputTypeEnum | None) -> str:
    """Path of the standard keyword an operator restates (``items.enum`` for ``IN`` on a list)."""
    spec = WORKFLOW_INPUT_OPERATORS[operator]
    if input_type is TekkWorkflowInputTypeEnum.TEXT_LIST and spec.get("items_keyword"):
        return "items." + str(spec["items_keyword"])
    return str(spec["keyword"])


def _get_path(schema: Mapping[str, Any], path: str) -> tuple[Any, bool]:
    node: Any = schema
    for part in path.split("."):
        if not isinstance(node, Mapping) or part not in node:
            return None, False
        node = node[part]
    return node, True


def _set_path(schema: dict[str, Any], path: str, value: Any) -> None:
    parts = path.split(".")
    node = schema
    for part in parts[:-1]:
        node = node.setdefault(part, {})
    node[parts[-1]] = value


# Keep the output order stable for consumers rendering mismatch messages.
_CONTRACT_LIMITS = (
    "minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum", "minLength", "maxLength",
    "minItems", "maxItems", "multipleOf", "pattern", "uniqueItems", "const", "not", "enum",
)
_CONTRACT_LIMIT_PATHS = (*_CONTRACT_LIMITS, *(f"items.{key}" for key in _CONTRACT_LIMITS))


def _declared_difference(start: Mapping[str, Any], node: Mapping[str, Any], path: str) -> bool:
    start_value, start_present = _get_path(start, path)
    node_value, node_present = _get_path(node, path)
    return start_present and node_present and not json_equal(start_value, node_value)


def _wiring_input_type(schema: Mapping[str, Any]) -> TekkWorkflowInputTypeEnum | None:
    try:
        return workflow_input_type_of(schema)
    except TypeError:
        # A malformed type list can contain objects or arrays. It has no resolved type.
        return None


def _complete_allowed(
    schema: Mapping[str, Any],
    allowed: Mapping[str, Any],
    other: Mapping[str, Any],
    input_type: TekkWorkflowInputTypeEnum | None,
) -> dict[str, Any]:
    """Backfill operators named by the other side only when our schema declares their keyword."""
    complete = dict(allowed)
    for operator in other:
        if operator in WORKFLOW_INPUT_OPERATORS and operator not in complete:
            value, present = _get_path(schema, _keyword_path(operator, input_type))
            if present:
                complete[operator] = value
    return complete


def workflow_input_contract_differences(start_property: Any, node_property: Any) -> list[str]:
    """Return differing contract keys for a direct START-to-node input connection.

    Compare limits only where both inputs declare them, including equivalent operator
    and keyword forms. Resolve both input types before comparing them. Descriptions
    are independent wording. Nested item limits are returned as dotted paths.
    """
    if not isinstance(start_property, Mapping) or not isinstance(node_property, Mapping):
        return []
    start_type = _wiring_input_type(start_property)
    node_type = _wiring_input_type(node_property)
    differences: list[str] = []
    if _declared_difference(start_property, node_property, INPUT_TYPE_MARK) or (
        start_type is not None and node_type is not None and start_type != node_type
    ):
        differences.append(INPUT_TYPE_MARK)

    start_allowed = start_property.get(ALLOWED_MARK)
    node_allowed = node_property.get(ALLOWED_MARK)
    if isinstance(start_allowed, Mapping) and isinstance(node_allowed, Mapping):
        if not json_equal(
            _complete_allowed(start_property, start_allowed, node_allowed, start_type),
            _complete_allowed(node_property, node_allowed, start_allowed, node_type),
        ):
            differences.append(ALLOWED_MARK)
    elif _declared_difference(start_property, node_property, ALLOWED_MARK):
        differences.append(ALLOWED_MARK)

    differences.extend(path for path in _CONTRACT_LIMIT_PATHS if _declared_difference(start_property, node_property, path))
    for source, allowed, target, input_type in (
        (start_property, start_allowed, node_property, start_type),
        (node_property, node_allowed, start_property, node_type),
    ):
        if not isinstance(allowed, Mapping) or ALLOWED_MARK in target:
            continue
        for operator in WORKFLOW_INPUT_OPERATORS:
            path = _keyword_path(operator, input_type)
            value, present = _get_path(target, path)
            _, source_has_keyword = _get_path(source, path)
            if operator in allowed and present and not source_has_keyword and not json_equal(allowed[operator], value):
                differences.append(path)
    return differences


def workflow_input_contract_to_copy(node_property: Any) -> dict[str, Any]:
    """Return only the node's declared contract keys for merging over a START input.

    Merge the nested ``items`` patch separately to preserve unrelated item metadata.
    No types or limits are inferred for copying.
    """
    if not isinstance(node_property, Mapping):
        return {}
    patch: dict[str, Any] = {}
    for path in (INPUT_TYPE_MARK, ALLOWED_MARK, *_CONTRACT_LIMIT_PATHS, "description"):
        value, present = _get_path(node_property, path)
        if present:
            _set_path(patch, path, value)
    return patch


# --- warnings ----------------------------------------------------------------------------------


@dataclass(frozen=True)
class WorkflowInputWarning:
    """One problem with an input declaration.

    Attributes:
        code: A :data:`WorkflowInputWarningCode`; stable, for tests and backfills.
        input: The input's name, or empty for a rule-level problem without a single input.
        message: The problem in words, identical in the TypeScript SDK.
    """

    code: WorkflowInputWarningCode
    input: str
    message: str

    def __str__(self) -> str:
        return self.message


def _warn(code: WorkflowInputWarningCode, name: str, message: str) -> WorkflowInputWarning:
    return WorkflowInputWarning(code, name, f"Input '{name}' {message}")


def _input_type_warnings(name: str, schema: Mapping[str, Any]) -> list[WorkflowInputWarning]:
    declared = schema.get(INPUT_TYPE_MARK)
    declared_type = (
        TekkWorkflowInputTypeEnum(declared) if isinstance(declared, str) and declared in TekkWorkflowInputTypeEnum.__members__ else None
    )
    inferred = _inferred_input_type(schema)
    if declared is not None and declared_type is None:
        return [_warn("input_type_unknown", name, f"x-input-type {json_text(declared)} is not one of {', '.join(_INPUT_TYPE_NAMES)}.")]
    if declared_type is None:
        return [_warn("input_type_missing", name, f"has no x-input-type; {inferred.value} fits its schema.")] if inferred else []
    if inferred is not None:
        if declared_type != inferred:
            return [_warn("input_type_mismatch", name, f"x-input-type {declared_type.value} does not match its schema, which reads as {inferred.value}.")]
        return []
    if _untyped(schema):
        return []
    if _is_node_file(schema):
        return [_warn("input_type_mismatch", name, f"x-input-type {declared_type.value} does not fit a node file input (format 'file'), which is not an end-user input.")]
    return [_warn("input_type_mismatch", name, f"x-input-type {declared_type.value} does not fit its schema, which has no end-user input type.")]


def _allowed_warnings(name: str, schema: Mapping[str, Any], input_type: TekkWorkflowInputTypeEnum | None) -> list[WorkflowInputWarning]:
    allowed = schema[ALLOWED_MARK]
    if not isinstance(allowed, Mapping):
        return [_warn("allowed_not_object", name, "x-allowed must be an object of operator → value.")]
    out: list[WorkflowInputWarning] = []
    fitting = _allowed_operators(input_type) if input_type is not None else []
    for operator, value in allowed.items():
        if operator not in WORKFLOW_INPUT_OPERATORS:
            out.append(_warn("allowed_unknown_operator", name, f"x-allowed operator {json_text(operator)} is not one of {', '.join(_OPERATOR_NAMES)}."))
            continue
        if input_type is None:
            out.append(_warn("allowed_operator_not_fit", name, f"x-allowed {operator} does not fit an input that has no end-user input type."))
            continue
        if operator not in fitting:
            out.append(_warn("allowed_operator_not_fit", name, f"x-allowed {operator} does not fit a {input_type.value} input; allowed: {', '.join(fitting)}."))
            continue
        path = _keyword_path(operator, input_type)
        actual, present = _get_path(schema, path)
        if not present:
            out.append(_warn("allowed_disagrees", name, f"x-allowed {operator} {json_text(value)} disagrees with the schema: it has no {path}."))
        elif not json_equal(actual, value):
            out.append(_warn("allowed_disagrees", name, f"x-allowed {operator} {json_text(value)} disagrees with the schema: {path} is {json_text(actual)}."))
    if input_type is not None:
        for operator in WORKFLOW_INPUT_OPERATORS:
            if operator in allowed or operator not in fitting:
                continue
            path = _keyword_path(operator, input_type)
            actual, present = _get_path(schema, path)
            if present:
                out.append(_warn("allowed_missing", name, f"schema {path} {json_text(actual)} is not restated in x-allowed ({operator})."))
    if "GT" in allowed and "GTE" in allowed:
        out.append(_warn("allowed_duplicate_bound", name, "x-allowed states two lower bounds (GT and GTE); keep one."))
    if "LT" in allowed and "LTE" in allowed:
        out.append(_warn("allowed_duplicate_bound", name, "x-allowed states two upper bounds (LT and LTE); keep one."))
    if "EQ" in allowed and "EQ" in fitting:
        out.append(_warn("allowed_fixed_input", name, f"x-allowed EQ {json_text(allowed['EQ'])} fixes the input; a fixed input is not really an input."))
    return out


def _verdict_fit_warnings(name: str, schema: Mapping[str, Any]) -> list[WorkflowInputWarning]:
    mark = schema.get(_VERDICT_MARK)
    if not isinstance(mark, Mapping) or mark.get("role") not in _VERDICT_LIMIT_ROLES:
        return []
    operator = mark.get("operator")
    if operator not in WORKFLOW_INPUT_OPERATORS:
        return []  # check_verdict reports unknown operators
    value_type = workflow_input_verdict_type_of(schema)
    if value_type is None:
        return [_warn("verdict_operator_not_fit", name, f"x-verdict {operator} needs a number, string, boolean or string-list input.")]
    if operator not in WORKFLOW_INPUT_VERDICT_OPERATORS[value_type]:
        fitting = ", ".join(WORKFLOW_INPUT_VERDICT_OPERATORS[value_type])
        return [_warn("verdict_operator_not_fit", name, f"x-verdict {operator} does not fit a {value_type} input; allowed: {fitting}.")]
    return []


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _is_integer(value: Any) -> bool:
    return (isinstance(value, int) and not isinstance(value, bool)) or (isinstance(value, float) and value.is_integer())


def _is_file_id(value: Any) -> bool:
    return (isinstance(value, int) and not isinstance(value, bool)) or isinstance(value, str)


def _wrong_input_type(value: Any, input_type: TekkWorkflowInputTypeEnum) -> bool:
    """Return whether ``value`` cannot be a value of ``input_type``."""
    if input_type is TekkWorkflowInputTypeEnum.NUMBER:
        return not _is_number(value)
    if input_type is TekkWorkflowInputTypeEnum.INTEGER:
        return not _is_integer(value)
    if input_type is TekkWorkflowInputTypeEnum.BOOLEAN:
        return not isinstance(value, bool)
    if input_type in (TekkWorkflowInputTypeEnum.CHOICE, TekkWorkflowInputTypeEnum.TEXT):
        return not isinstance(value, str)
    if input_type is TekkWorkflowInputTypeEnum.TEXT_LIST:
        return not (isinstance(value, list) and all(isinstance(item, str) for item in value))
    if input_type is TekkWorkflowInputTypeEnum.FILE:
        return not _is_file_id(value)
    return not (isinstance(value, list) and all(_is_file_id(item) for item in value))


def _operator_holds(operator: str, value: Any, bound: Any) -> bool | None:
    """Return whether ``value`` satisfies ``operator bound``; None when they cannot be compared."""
    if operator in ("GT", "GTE", "LT", "LTE"):
        if not (_is_number(value) and _is_number(bound)):
            return None
        return {"GT": value > bound, "GTE": value >= bound, "LT": value < bound, "LTE": value <= bound}[operator]  # type: ignore[no-any-return]
    if operator in ("EQ", "NE"):
        return json_equal(value, bound) if operator == "EQ" else not json_equal(value, bound)
    members = bound if isinstance(bound, list) else None
    if members is None:
        return None
    if isinstance(value, list):
        holds = all(any(json_equal(item, member) for member in members) for item in value)
    else:
        holds = any(json_equal(value, member) for member in members)
    return holds if operator == "IN" else not holds


def _has_json_type(value: Any, name: str) -> bool:
    if name == "number":
        return _is_number(value)
    if name == "integer":
        return _is_integer(value)
    if name == "boolean":
        return isinstance(value, bool)
    if name == "string":
        return isinstance(value, str)
    if name == "array":
        return isinstance(value, list)
    if name == "object":
        return isinstance(value, Mapping)
    return value is None


_EVALUATED_KEYWORDS: frozenset[str] = frozenset(
    {
        "type",
        "enum",
        "const",
        "minimum",
        "maximum",
        "exclusiveMinimum",
        "exclusiveMaximum",
        "minLength",
        "maxLength",
        "pattern",
        "minItems",
        "maxItems",
        "uniqueItems",
        "items",
        "not",
    }
)
"""Draft 7 keywords checked against a default. The TypeScript SDK evaluates the same ones."""


def _reduced(schema: Mapping[str, Any]) -> dict[str, Any]:
    """Copy of ``schema`` keeping only the evaluated keywords (recursively under ``items`` and ``not``)."""
    out: dict[str, Any] = {}
    for key, value in schema.items():
        if key not in _EVALUATED_KEYWORDS:
            continue
        if key in ("items", "not") and isinstance(value, Mapping):
            out[key] = _reduced(value)
        else:
            out[key] = value
    return out


def _text_length(value: str) -> int:
    return len(value)


def _unique(items: list[Any]) -> bool:
    seen: list[Any] = []
    for item in items:
        if any(json_equal(item, previous) for previous in seen):
            return False
        seen.append(item)
    return True


def _keyword_problem(schema: Mapping[str, Any], value: Any) -> str | None:
    """Return why ``value`` fails the schema's evaluated keywords, in a fixed order, or None."""
    if "type" in schema:
        names = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
        if not any(isinstance(name, str) and _has_json_type(value, name) for name in names):
            return "is not of type " + " or ".join(str(name) for name in names)
    if isinstance(schema.get("enum"), list) and not any(json_equal(value, option) for option in schema["enum"]):
        return f"is not one of {json_text(schema['enum'])}"
    if "const" in schema and not json_equal(value, schema["const"]):
        return f"is not {json_text(schema['const'])}"
    if _is_number(value):
        minimum = schema.get("minimum")
        if _is_number(minimum) and value < minimum:
            return f"is below the minimum {json_text(minimum)}"
        exclusive_minimum = schema.get("exclusiveMinimum")
        if _is_number(exclusive_minimum) and value <= exclusive_minimum:
            return f"is at or below the exclusiveMinimum {json_text(exclusive_minimum)}"
        maximum = schema.get("maximum")
        if _is_number(maximum) and value > maximum:
            return f"is above the maximum {json_text(maximum)}"
        exclusive_maximum = schema.get("exclusiveMaximum")
        if _is_number(exclusive_maximum) and value >= exclusive_maximum:
            return f"is at or above the exclusiveMaximum {json_text(exclusive_maximum)}"
    if isinstance(value, str):
        min_length = schema.get("minLength")
        if isinstance(min_length, int) and _text_length(value) < min_length:
            return f"is shorter than minLength {json_text(min_length)}"
        max_length = schema.get("maxLength")
        if isinstance(max_length, int) and _text_length(value) > max_length:
            return f"is longer than maxLength {json_text(max_length)}"
        pattern = schema.get("pattern")
        if isinstance(pattern, str) and re.search(pattern, value) is None:
            return f"does not match the pattern {json_text(pattern)}"
    if isinstance(value, list):
        min_items = schema.get("minItems")
        if isinstance(min_items, int) and len(value) < min_items:
            return f"has fewer than minItems {json_text(min_items)} items"
        max_items = schema.get("maxItems")
        if isinstance(max_items, int) and len(value) > max_items:
            return f"has more than maxItems {json_text(max_items)} items"
        if schema.get("uniqueItems") is True and not _unique(value):
            return "has duplicate items"
        items = schema.get("items")
        if isinstance(items, Mapping):
            for index, item in enumerate(value):
                problem = _keyword_problem(items, item)
                if problem is not None:
                    return f"item {index + 1} {problem}"
    forbidden = schema.get("not")
    if isinstance(forbidden, Mapping) and _reduced(forbidden):
        if _keyword_problem(forbidden, value) is None:
            if "const" in forbidden:
                return f"is a forbidden value {json_text(forbidden['const'])}"
            if isinstance(forbidden.get("enum"), list):
                return f"is one of the forbidden values {json_text(forbidden['enum'])}"
            return "matches a forbidden value"
    return None


def _default_warnings(name: str, schema: Mapping[str, Any], input_type: TekkWorkflowInputTypeEnum | None) -> list[WorkflowInputWarning]:
    """Check ``default`` in order: the input type, then ``x-allowed``, then the keywords. First failure wins."""
    value = schema["default"]
    if value is None:
        if not _nullable(schema):
            return [_warn("default_wrong_type", name, 'default null, but the input cannot be empty (add "null" to its type).')]
        return []
    if input_type is not None:
        if not _input_type_spec(input_type)["default_allowed"]:
            return [_warn("default_not_allowed", name, f"is a {input_type.value} input and takes no default: file IDs belong to one project.")]
        if _wrong_input_type(value, input_type):
            expected = str(_input_type_spec(input_type)["value_help"])
            return [_warn("default_wrong_type", name, f"default {json_text(value)} is not a valid {input_type.value} value (expected {expected}).")]
    allowed = schema.get(ALLOWED_MARK)
    if isinstance(allowed, Mapping) and input_type is not None:
        for operator, bound in allowed.items():
            if operator in WORKFLOW_INPUT_OPERATORS and _operator_holds(operator, value, bound) is False:
                word = str(WORKFLOW_INPUT_OPERATORS[operator]["word"])
                return [_warn("default_not_allowed_by", name, f"default {json_text(value)} is not allowed: {operator} {json_text(bound)} ({word} {json_text(bound)}).")]
    effective = _effective_schema(schema)
    problem = _keyword_problem(effective, value)
    if problem is None and Draft7Validator(_reduced(effective)).is_valid(value):
        return []
    return [_warn("default_invalid", name, f"default {json_text(value)} is invalid: {problem or 'does not satisfy the schema'}.")]


def _input_warnings(name: str, schema: Mapping[str, Any]) -> list[WorkflowInputWarning]:
    try:
        out: list[WorkflowInputWarning] = []
        input_type = workflow_input_type_of(schema)
        if not _is_platform_filled(name, schema):
            out.extend(_input_type_warnings(name, schema))
            if ALLOWED_MARK in schema:
                out.extend(_allowed_warnings(name, schema, input_type))
            out.extend(_verdict_fit_warnings(name, schema))
        description = schema.get("description")
        if not isinstance(description, str) or not description.strip():
            out.append(_warn("description_missing", name, "has no description; every input needs one a user can read."))
        if "default" in schema:
            # A default is judged by what validators enforce: the shape. The declared type
            # only steps in when the shape cannot be inferred.
            default_type = _inferred_input_type(schema) or input_type
            out.extend(_default_warnings(name, schema, default_type))
    except Exception as exc:  # noqa: BLE001 — a warning must never raise
        return [_warn("check_failed", name, f"could not be checked ({type(exc).__name__}).")]
    return out


def workflow_input_warnings(input_schema: Mapping[str, Any], *, start: bool = False) -> list[WorkflowInputWarning]:
    """Return every problem with the inputs declared in ``input_schema``. Never raises.

    Per input, in this order:

    - ``x-input-type`` missing (when a type fits the schema), unknown, or not matching the shape;
    - ``x-allowed`` that is not an object, names an unknown operator, uses an operator
      that does not fit the input type, disagrees with the standard keywords, leaves a
      keyword unstated, states two lower or two upper bounds, or fixes the input with ``EQ``;
    - an ``x-verdict`` operator that does not fit the input's shape;
    - a missing or empty ``description``;
    - an invalid ``default``, checked in order: the input type, then ``x-allowed``, then
      the property's own keywords via Draft 7.

    Platform-filled names (:data:`PLATFORM_FILLED_INPUTS`) and ``x-engine-injected``
    inputs get only the description and default checks. Node files (``format: "file"``)
    and inputs with no end-user input type never get an "``x-input-type`` missing" warning.

    Args:
        input_schema: A node's or a definition's input JSON Schema.
        start: Also check cross-input rules when this is the START input schema.

    Returns:
        One entry per problem, each naming its input.
    """
    if not isinstance(input_schema, Mapping):
        return []
    out: list[WorkflowInputWarning] = []
    for name, schema in _input_properties(input_schema).items():
        if isinstance(schema, Mapping):
            out.extend(_input_warnings(str(name), schema))
    if start:
        _, warnings = _parse_requirements(input_schema)
        out.extend(warnings)
    return out


# --- definition input warnings ------------------------------------------------------------------

_START_NODE_SLUG = "__start__"
_END_NODE_SLUG = "__end__"
# Edges that carry no single START input into a single node input. These are the workflow
# engine's own rules (its ``definition_input_warnings``), moved here unchanged (#386).
_GENERIC_FROM_OUTPUTS: frozenset[str] = frozenset({"output", "default"})
_GENERIC_TO_INPUTS: frozenset[str] = frozenset({"input", "default"})
_LITERAL_FROM_OUTPUT_PREFIX = "literal:"


def workflow_definition_input_warnings(
    spec: Any,
    node_input_schemas: Mapping[str, Mapping[str, Any] | None] | None = None,
) -> list[WorkflowInputWarning]:
    """Return every input warning of a workflow definition. Never raises.

    The START input schema is linted first, with its cross-input requirements
    (:func:`workflow_input_warnings` with ``start``). Then every direct edge from START into a
    node that carries one START input into one node input is compared with
    :func:`workflow_input_contract_differences`; declarations that differ give one
    ``wired_input_mismatch`` per edge, in ``edges`` order. A wired warning names the START
    input in ``input`` and both sides in its message.

    An edge is skipped when its source node's slug is not ``__start__`` or its target node's
    slug is ``__end__``; when ``from_output`` is ``output`` or ``default``; when ``to_input``
    is ``input`` or ``default``; when ``from_output`` starts with ``literal:``; when either
    name contains a dot; or when ``edge_type`` is ``failure``. It is skipped as well when a
    node is missing from ``node_input_schemas`` or maps to None, when the node declares no
    input schema, when either input is not declared, or when the edge lacks four string
    endpoints. Edge structure is the caller's to validate; this check reports input contract
    problems only.

    Args:
        spec: A workflow definition spec (``input_schema``, ``nodes``, ``edges``).
        node_input_schemas: Each spec node id mapped to its node's ``slug`` and
            ``input_schema`` as the registry resolved them, or None for a node that did not
            resolve. Other keys are ignored. None lints the START schema alone.

    Returns:
        One entry per problem: the START warnings, then the wired mismatches.
    """
    if not isinstance(spec, Mapping):
        return []
    input_schema = spec.get("input_schema")
    warnings = workflow_input_warnings(input_schema, start=True)
    if not isinstance(node_input_schemas, Mapping) or not isinstance(input_schema, Mapping):
        return warnings
    start_properties = input_schema.get("properties")
    edges = spec.get("edges")
    if not isinstance(start_properties, Mapping) or not isinstance(edges, list):
        return warnings
    for edge in edges:
        if not isinstance(edge, Mapping):
            continue
        from_node, to_node = edge.get("from_node"), edge.get("to_node")
        start_input, node_input = edge.get("from_output"), edge.get("to_input")
        if not all(isinstance(part, str) for part in (from_node, to_node, start_input, node_input)):
            continue
        source = node_input_schemas.get(from_node)
        target = node_input_schemas.get(to_node)
        if (
            not isinstance(source, Mapping)
            or source.get("slug") != _START_NODE_SLUG
            or not isinstance(target, Mapping)
            or target.get("slug") == _END_NODE_SLUG
        ):
            continue
        if (
            start_input in _GENERIC_FROM_OUTPUTS
            or node_input in _GENERIC_TO_INPUTS
            or start_input.startswith(_LITERAL_FROM_OUTPUT_PREFIX)
            or "." in start_input
            or "." in node_input
            or edge.get("edge_type") == "failure"
        ):
            continue
        target_schema = target.get("input_schema")
        target_properties = target_schema.get("properties") if isinstance(target_schema, Mapping) else None
        start_property = start_properties.get(start_input)
        target_property = target_properties.get(node_input) if isinstance(target_properties, Mapping) else None
        if not isinstance(start_property, Mapping) or not isinstance(target_property, Mapping):
            continue
        differing = workflow_input_contract_differences(start_property, target_property)
        if differing:
            warnings.append(
                WorkflowInputWarning(
                    "wired_input_mismatch",
                    start_input,
                    f"Start input '{start_input}' differs from '{to_node}.{node_input}' in {', '.join(differing)}.",
                )
            )
    return warnings


# --- START cross-input requirements ------------------------------------------------------------

_RequirementKeyword = Literal["anyOf", "oneOf", "dependentRequired"]


@dataclass(frozen=True)
class _RequirementRule:
    keyword: _RequirementKeyword
    groups: list[list[str]]
    trigger: str | None = None


@dataclass(frozen=True)
class WorkflowInputRequirementField:
    """Stable input name and display title."""

    name: str
    title: str


@dataclass(frozen=True)
class WorkflowInputRequirementGroup:
    """The inputs in one group and the subset the current values leave empty."""

    required: list[WorkflowInputRequirementField]
    missing: list[WorkflowInputRequirementField]


@dataclass(frozen=True)
class WorkflowInputRequirementRule:
    """An evaluated rule; a conflict means more than one ``oneOf`` group matches."""

    keyword: _RequirementKeyword
    trigger: WorkflowInputRequirementField | None
    groups: list[WorkflowInputRequirementGroup]
    status: Literal["met", "missing", "conflict", "inactive"]


@dataclass(frozen=True)
class WorkflowInputRequirementRead:
    """Rules for the current values, alongside any START schema warnings."""

    rules: list[WorkflowInputRequirementRule]
    warnings: list[WorkflowInputWarning]


@dataclass(frozen=True)
class WorkflowInputRequirementValidation:
    """Whether START requirements pass, and schema warnings and unmet rules if any."""

    valid: bool
    unmet: list[WorkflowInputRequirementRule]
    warnings: list[WorkflowInputWarning]


def _input_properties(schema: Mapping[str, Any]) -> Mapping[str, Any]:
    properties = schema.get("properties")
    return properties if isinstance(properties, Mapping) else {}


def _name_list(value: Any) -> bool:
    return isinstance(value, list) and all(isinstance(name, str) for name in value) and len(set(value)) == len(value)


def _requirement_warning(
    code: WorkflowInputWarningCode, path: str, message: str, name: str = "",
) -> WorkflowInputWarning:
    return WorkflowInputWarning(code, name, f"{path}: {message}")


def _check_requirement_names(
    names: list[str], properties: Mapping[str, Any], path: str,
) -> list[WorkflowInputWarning]:
    warnings: list[WorkflowInputWarning] = []
    for name in dict.fromkeys(names):
        if name not in properties:
            warnings.append(_requirement_warning("requirement_unknown_input", path, f"unknown input {json_text(name)}.", name))
        elif _is_platform_filled(name, properties[name]):
            warnings.append(_requirement_warning(
                "requirement_non_user_input", path, f"input {json_text(name)} is filled by the platform or engine.", name,
            ))
    return warnings


def _parse_requirements(schema: Mapping[str, Any]) -> tuple[list[_RequirementRule], list[WorkflowInputWarning]]:
    rules: list[_RequirementRule] = []
    warnings: list[WorkflowInputWarning] = []
    properties = _input_properties(schema)
    for keyword in ("anyOf", "oneOf"):
        if keyword not in schema:
            continue
        branches = schema[keyword]
        if not isinstance(branches, list) or not branches:
            warnings.append(_requirement_warning("requirement_invalid", keyword, "expected a non-empty array of required groups."))
            continue
        groups: list[list[str]] = []
        for index, branch in enumerate(branches):
            path = f"{keyword}[{index}]"
            if not isinstance(branch, Mapping) or branch.keys() != {"required"} or not _name_list(branch["required"]):
                warnings.append(_requirement_warning(
                    "requirement_invalid", path, 'expected an object with only "required", an array of unique input names.',
                ))
                continue
            issues = _check_requirement_names(branch["required"], properties, path)
            warnings.extend(issues)
            if not issues:
                groups.append(branch["required"])
        if len(groups) == len(branches):
            rules.append(_RequirementRule(keyword, groups))
    if "dependentRequired" in schema:
        dependencies = schema["dependentRequired"]
        if not isinstance(dependencies, Mapping) or not all(isinstance(name, str) for name in dependencies):
            warnings.append(_requirement_warning("requirement_invalid", "dependentRequired", "expected an object mapping input names to required groups."))
        else:
            # Match JavaScript's string sort, including astral characters.
            for trigger in sorted(dependencies, key=lambda name: name.encode("utf-16-be", "surrogatepass")):
                path = f"dependentRequired[{json_text(trigger)}]"
                group = dependencies[trigger]
                if not _name_list(group):
                    warnings.append(_requirement_warning("requirement_invalid", path, "expected an array of unique input names.", trigger))
                    continue
                issues = _check_requirement_names([trigger, *group], properties, path)
                warnings.extend(issues)
                if not issues:
                    rules.append(_RequirementRule("dependentRequired", [group], trigger))
    if not warnings and rules:
        warnings.extend(_satisfiability_warnings(schema, properties, rules))
    return rules, warnings


def _rejects_presence(prop: Any, *, filled: bool) -> bool:
    """Whether direct property constraints rule out null or all non-null values."""
    if prop is False:
        return True
    if not isinstance(prop, Mapping):
        return False
    declared = prop.get("type")
    types = declared if isinstance(declared, list) else [declared]
    return (
        isinstance(declared, (str, list)) and not any((name != "null") == filled for name in types)
        or "const" in prop and (prop["const"] is not None) != filled
        or isinstance(prop.get("enum"), list) and not any((value is not None) == filled for value in prop["enum"])
    )


def _requirement_closure(seed: set[str], dependencies: Mapping[str, list[str]]) -> set[str]:
    filled = set(seed)
    pending = list(seed)
    while pending:
        for name in dependencies.get(pending.pop(), []):
            if name not in filled:
                filled.add(name)
                pending.append(name)
    return filled


def _satisfiability_warnings(
    schema: Mapping[str, Any], properties: Mapping[str, Any], rules: list[_RequirementRule],
) -> list[WorkflowInputWarning]:
    alternatives = next((rule.groups for rule in rules if rule.keyword == "anyOf"), [[]])
    exclusive = next((rule.groups for rule in rules if rule.keyword == "oneOf"), None)
    dependencies = {rule.trigger: rule.groups[0] for rule in rules if rule.trigger is not None}
    mentioned = {name for rule in rules for group in rule.groups for name in group} | dependencies.keys()
    required = schema.get("required")
    mandatory = {
        name for name in required if name in mentioned and _rejects_presence(properties[name], filled=False)
    } if _name_list(required) else set()
    impossible = {name for name in mentioned if _rejects_presence(properties[name], filled=True)}

    def viable(filled: set[str]) -> bool:
        return not impossible.intersection(filled) and (
            exclusive is None or sum(filled.issuperset(group) for group in exclusive) == 1
        )

    # Each solution includes one group from each choice. This minimal closure is
    # enough to test it: adding other inputs can only increase the matching count.
    witnesses = []
    for alternative in alternatives:
        for group in exclusive if exclusive is not None else [[]]:
            filled = _requirement_closure(mandatory.union(alternative, group), dependencies)
            if viable(filled):
                witnesses.append(filled)
    if not witnesses:
        return [_requirement_warning("requirement_unsatisfiable", "START input requirements", "no filled input set can satisfy all rules.")]
    warnings: list[WorkflowInputWarning] = []
    for rule in rules:
        if rule.trigger is not None:
            activated = _requirement_closure({rule.trigger}, dependencies)
            if not any(viable(filled | activated) for filled in witnesses):
                warnings.append(_requirement_warning(
                    "requirement_unsatisfiable", f"dependentRequired[{json_text(rule.trigger)}]",
                    "the trigger cannot be filled while satisfying all rules.", rule.trigger,
                ))
        else:
            for index, group in enumerate(rule.groups):
                if not any(filled.issuperset(group) for filled in witnesses):
                    warnings.append(_requirement_warning(
                        "requirement_unsatisfiable", f"{rule.keyword}[{index}]", "this group cannot be filled while satisfying all rules.",
                    ))
    return warnings


def read_workflow_input_requirements(input_schema: Any, values: Any) -> WorkflowInputRequirementRead:
    """Read rules on START's ``input_schema`` and evaluate them for the supplied values.

    Missing and None are empty. Defaults are not applied. Check ``warnings`` before
    using rules from an invalid schema. A ``oneOf`` conflict has multiple groups
    with nothing missing.
    """
    if not isinstance(input_schema, Mapping):
        return WorkflowInputRequirementRead([], [])
    rules, warnings = _parse_requirements(input_schema)
    properties = _input_properties(input_schema)

    def filled(name: str) -> bool:
        return isinstance(values, Mapping) and values.get(name) is not None

    def field(name: str) -> WorkflowInputRequirementField:
        prop = properties[name]
        title = prop.get("title") if isinstance(prop, Mapping) else None
        return WorkflowInputRequirementField(name, title if isinstance(title, str) and title.strip() else name)

    evaluated: list[WorkflowInputRequirementRule] = []
    for rule in rules:
        groups = []
        for group in rule.groups:
            required = [field(name) for name in group]
            groups.append(WorkflowInputRequirementGroup(required, [item for item in required if not filled(item.name)]))
        matches = sum(not group.missing for group in groups)
        status: Literal["met", "missing", "conflict", "inactive"] = "met"
        if rule.trigger is not None and not filled(rule.trigger):
            status = "inactive"
        elif matches == 0:
            status = "missing"
        elif rule.keyword == "oneOf" and matches > 1:
            status = "conflict"
        trigger = field(rule.trigger) if rule.trigger is not None else None
        evaluated.append(WorkflowInputRequirementRule(rule.keyword, trigger, groups, status))
    return WorkflowInputRequirementRead(evaluated, warnings)


def validate_workflow_input_requirements(input_schema: Any, values: Any) -> WorkflowInputRequirementValidation:
    """Validate START's cross-input rules. Ordinary property and value validation is separate."""
    result = read_workflow_input_requirements(input_schema, values)
    unmet = [rule for rule in result.rules if rule.status in ("missing", "conflict")]
    return WorkflowInputRequirementValidation(not result.warnings and not unmet, unmet, result.warnings)


# --- START input versioning ---------------------------------------------------------------------

WorkflowInputBump = Literal["none", "patch", "minor", "major"]


class WorkflowInputBumpReason(TypedDict):
    """An input change that determines the minimum bump."""

    code: str
    input: str
    message: str


class WorkflowInputMinimumBump(TypedDict):
    """The minimum bump and its reasons, in stable input order."""

    bump: WorkflowInputBump
    reasons: list[WorkflowInputBumpReason]


_BUMP_DISPLAY = frozenset({"title", "description", "examples", "$comment", "deprecated", "readOnly", "writeOnly"})
_BUMP_BEHAVIOR = frozenset({"default", INPUT_TYPE_MARK, ENGINE_INJECTED_MARK, _VERDICT_MARK})
_BUMP_ANNOTATIONS = _BUMP_DISPLAY | _BUMP_BEHAVIOR | {ALLOWED_MARK, "$schema", "$id"}
_BUMP_TYPE_ATOMS = frozenset({"null", "integer", "fractional", "string", "boolean", "array", "object"})
_BUMP_REQUIREMENTS = frozenset({"anyOf", "oneOf", "dependentRequired"})
_BUMP_SCALAR_KEYWORDS = frozenset({
    "type", "enum", "const", "not", "minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum",
    "multipleOf", "minLength", "maxLength",
})
_ABSENT = object()


def _bump_schema(value: Any) -> Mapping[str, Any]:
    if isinstance(value, Mapping):
        return value
    return {"type": []} if value is False else {}


def _bump_nullable_branch(schema: Mapping[str, Any]) -> Mapping[str, Any]:
    branches = schema.get("anyOf")
    if not isinstance(branches, list) or len(branches) != 2 or schema.keys() - _BUMP_ANNOTATIONS != {"anyOf"}:
        return schema
    for null_branch, other in (branches, branches[::-1]):
        if null_branch not in ({"type": "null"}, {"type": ["null"]}) or not isinstance(other, Mapping):
            continue
        declared = other.get("type")
        if not isinstance(declared, str) or declared not in (_BUMP_TYPE_ATOMS | {"number"}) - {"null", "fractional"}:
            continue
        if other.keys() - _BUMP_ANNOTATIONS - _BUMP_SCALAR_KEYWORDS - {"pattern", "items", "minItems", "maxItems", "uniqueItems", "minProperties", "maxProperties"}:
            continue
        flattened = {**other, **{key: schema[key] for key in schema if key != "anyOf"}, "type": [declared, "null"]}
        # Unlike a type union, this anyOf permits null even when the other branch
        # lists choices or forbids null. Keep those constraints on non-null values.
        if "enum" in other and isinstance(other["enum"], list):
            flattened["enum"] = [*other["enum"], None]
        if "const" in other:
            flattened["enum"] = [*(_bump_choices(other) or []), None]
            del flattened["const"]
        if "not" in other:
            forbidden = _forbidden_choices(other)
            if forbidden is None:
                return schema
            flattened["not"] = {"enum": [choice for choice in forbidden if choice is not None]}
        return flattened
    return schema


def _bump_types(schema: Mapping[str, Any]) -> set[str]:
    declared = schema.get("type", _ABSENT)
    if declared is _ABSENT:
        return set(_BUMP_TYPE_ATOMS)
    parts = declared if isinstance(declared, list) else [declared]
    atoms = {name for name in parts if isinstance(name, str)}
    if "number" in atoms:
        atoms.remove("number")
        atoms.update(("integer", "fractional"))
    return atoms


def _bump_bound(schema: Mapping[str, Any], *, lower: bool, integer: bool) -> tuple[float, bool]:
    inclusive = schema.get("minimum" if lower else "maximum")
    exclusive = schema.get("exclusiveMinimum" if lower else "exclusiveMaximum")
    sign = 1 if lower else -1
    bound = max(
        (sign * inclusive, False) if _is_number(inclusive) else (-math.inf, False),
        (sign * exclusive, True) if _is_number(exclusive) else (-math.inf, False),
    )
    if integer and math.isfinite(bound[0]):
        return (math.floor(bound[0]) + 1 if bound[1] else math.ceil(bound[0])), False
    return bound


def _bump_choices(schema: Mapping[str, Any]) -> list[Any] | None:
    options = schema.get("enum")
    if "const" in schema:
        choice = schema["const"]
        return [choice] if not isinstance(options, list) or any(json_equal(choice, item) for item in options) else []
    return options if isinstance(options, list) else None


def _forbidden_choices(schema: Mapping[str, Any]) -> list[Any] | None:
    rule = schema.get("not", _ABSENT)
    if rule is _ABSENT:
        return []
    if isinstance(rule, Mapping) and rule and rule.keys() <= {"enum", "const"}:
        return _bump_choices(rule)
    return None


def _choice_loss(previous: list[Any], following: list[Any]) -> bool:
    return any(not any(json_equal(value, other) for other in following) for value in previous)


def _bump_annotation_changed(previous: Mapping[str, Any], following: Mapping[str, Any], keys: frozenset[str]) -> bool:
    if any(not json_equal(previous.get(key, _ABSENT), following.get(key, _ABSENT)) for key in keys):
        return True
    return (
        "items" in previous and "items" in following
        and _bump_annotation_changed(_bump_schema(previous["items"]), _bump_schema(following["items"]), keys)
    )


def _allows_multiple(previous: Any, following: Any) -> bool:
    if not _is_number(following) or following <= 0:
        return True
    if not _is_number(previous) or previous < 0:
        return False
    old_numerator, old_denominator = Decimal(json_text(previous)).as_integer_ratio()
    new_numerator, new_denominator = Decimal(json_text(following)).as_integer_ratio()
    return (old_numerator * new_denominator) % (new_numerator * old_denominator) == 0


def _bump_value_loss(previous: Mapping[str, Any], following: Mapping[str, Any]) -> str | None:
    """Name the first constraint in following that may reject a previous value."""
    previous_types, next_types = _bump_types(previous), _bump_types(following)
    if not previous_types:
        return None
    choices_before, choices_after = _bump_choices(previous), _bump_choices(following)
    forbidden_before, forbidden_after = _forbidden_choices(previous), _forbidden_choices(following)
    if (
        choices_before is not None and forbidden_before is not None and forbidden_after is not None
        and not (previous.keys() | following.keys()) - _BUMP_SCALAR_KEYWORDS - _BUMP_ANNOTATIONS
        and all(not isinstance(choice, (Mapping, list)) for choice in choices_before)
    ):
        # Finite choices can be checked directly. A bound only narrows this input
        # if it actually excludes one of its previously valid choices.
        def accepts(schema: Mapping[str, Any], value: Any) -> bool:
            scalar = {key: schema[key] for key in schema.keys() & (_BUMP_SCALAR_KEYWORDS - {"multipleOf", "not"})}
            forbidden = _forbidden_choices(schema) or []
            return (
                Draft7Validator(scalar).is_valid(value)
                and not any(json_equal(value, choice) for choice in forbidden)
                and (not _is_number(value) or _allows_multiple(abs(value), schema.get("multipleOf")))
            )

        return "choices" if any(accepts(previous, choice) and not accepts(following, choice) for choice in choices_before) else None
    if previous_types - next_types:
        return "type"
    if choices_after is not None and (choices_before is None or _choice_loss(choices_before, choices_after)):
        return "choices"
    if forbidden_before is not None and forbidden_after is not None:
        if _choice_loss(forbidden_after, forbidden_before):
            return "forbidden choices"
    elif not json_equal(previous.get("not", _ABSENT), following.get("not", _ABSENT)):
        return "not"

    handled = {"type", "enum", "const", "not"}
    if previous_types & {"integer", "fractional"}:
        integer = "fractional" not in previous_types
        for lower in (True, False):
            if _bump_bound(following, lower=lower, integer=integer) > _bump_bound(previous, lower=lower, integer=integer):
                return "minimum" if lower else "maximum"
        if not _allows_multiple(previous.get("multipleOf", 1 if integer else None), following.get("multipleOf")):
            return "multipleOf"
    handled.update(("minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum", "multipleOf"))

    for kind, suffix in (("string", "Length"), ("array", "Items"), ("object", "Properties")):
        low, high = f"min{suffix}", f"max{suffix}"
        handled.update((low, high))
        if kind in previous_types:
            for key, default, sign in ((low, 0, 1), (high, math.inf, -1)):
                old, new = previous.get(key), following.get(key)
                if sign * (new if _is_number(new) else default) > sign * (old if _is_number(old) else default):
                    return key
    if "string" in previous_types and "pattern" in following and not json_equal(previous.get("pattern"), following["pattern"]):
        return "pattern"
    if "array" in previous_types:
        if following.get("uniqueItems") is True and previous.get("uniqueItems") is not True:
            return "uniqueItems"
        old_items, new_items = previous.get("items"), following.get("items")
        if not isinstance(old_items, list) and not isinstance(new_items, list):
            old_item_schema = _bump_nullable_branch(_bump_schema(old_items))
            new_item_schema = _bump_nullable_branch(_bump_schema(new_items))
            if not json_equal(old_item_schema, new_item_schema) and (nested := _bump_value_loss(old_item_schema, new_item_schema)):
                return f"items.{nested}"
        elif not json_equal(old_items, new_items):
            return "items"
    if "object" in previous_types:
        old_extra = previous.get("additionalProperties", True)
        new_extra = following.get("additionalProperties", True)
        if new_extra is not True and old_extra is not False and not json_equal(old_extra, new_extra):
            return "additionalProperties"
    handled.update(("pattern", "uniqueItems", "items", "additionalProperties"))
    for key in sorted((previous.keys() | following.keys()) - handled - _BUMP_ANNOTATIONS, key=_bump_sort_key):
        if not json_equal(previous.get(key, _ABSENT), following.get(key, _ABSENT)):
            return key
    return None


def _bump_sort_key(name: str) -> bytes:
    return name.encode("utf-16-be", "surrogatepass")


def _requirement_loss(schema: Mapping[str, Any], rules: list[_RequirementRule], target: _RequirementRule) -> bool:
    properties = _input_properties(schema)
    required = schema.get("required")
    mandatory = {
        name for name in required if name in properties and _rejects_presence(_bump_nullable_branch(_bump_schema(properties[name])), filled=False)
    } if _name_list(required) else set()
    dependencies = {rule.trigger: rule.groups[0] for rule in rules if rule.trigger is not None}
    alternatives = next((rule.groups for rule in rules if rule.keyword == "anyOf"), [[]])
    exclusive = next((rule.groups for rule in rules if rule.keyword == "oneOf"), None)

    # A missing target group remains missing in a minimal source witness. To find
    # a conflict, start with two target groups; filling more inputs cannot resolve it.
    seeds: list[list[str]] = [[target.trigger]] if target.trigger is not None else [[]]
    if target.keyword == "oneOf":
        seeds.extend(left + right for left, right in combinations(target.groups, 2))
    for seed in seeds:
        for alternative in alternatives:
            for group in exclusive if exclusive is not None else [[]]:
                filled = _requirement_closure(mandatory.union(seed, alternative, group), dependencies)
                if any(
                    name not in properties or _rejects_presence(_bump_nullable_branch(_bump_schema(properties[name])), filled=True)
                    for name in filled
                ):
                    continue
                if exclusive is not None and sum(filled.issuperset(group) for group in exclusive) != 1:
                    continue
                matches = sum(filled.issuperset(choice) for choice in target.groups)
                if matches == 0 or (target.keyword == "oneOf" and matches > 1):
                    return True
    return False


def workflow_definition_minimum_bump(previous_input_schema: Any, next_input_schema: Any) -> WorkflowInputMinimumBump:
    """Compare two START input schemas and return the minimum compatible version bump.

    The SDK compares the supported input and cross-input contracts. Unsupported
    validation changes are treated as potentially breaking. Reasons list the
    inputs that determine the highest bump. An absent schema has no inputs.
    """
    previous, following = _bump_schema(previous_input_schema), _bump_schema(next_input_schema)
    old_properties, new_properties = _input_properties(previous), _input_properties(following)
    levels: dict[WorkflowInputBump, list[WorkflowInputBumpReason]] = {"major": [], "minor": [], "patch": [], "none": []}

    def add(level: WorkflowInputBump, code: str, name: str, detail: str) -> None:
        levels[level].append({"code": code, "input": name, "message": f"Input {json_text(name)} {detail}."})

    def required(schema: Mapping[str, Any]) -> set[str]:
        names = schema.get("required")
        return set(names) if _name_list(names) else set()

    old_required, new_required = required(previous), required(following)
    names = sorted(old_properties.keys() | new_properties.keys() | old_required | new_required, key=_bump_sort_key)
    if names:
        ignored = _BUMP_ANNOTATIONS | _BUMP_REQUIREMENTS | {"properties", "required"}
        old_root = {"type": "object", **{key: value for key, value in previous.items() if key not in ignored}}
        new_root = {"type": "object", **{key: value for key, value in following.items() if key not in ignored}}
        if constraint := _bump_value_loss(old_root, new_root):
            add("major", "input_object_narrowed", names[0], f"belongs to a stricter START object ({constraint})")
        elif constraint := _bump_value_loss(new_root, old_root):
            add("minor", "input_object_widened", names[0], f"belongs to a less restrictive START object ({constraint})")
    for name in names:
        if name in old_properties and name not in new_properties:
            add("major", "input_removed", name, "was removed")
        elif name in new_required and name not in old_required:
            add("major", "input_required", name, "is now required")
        elif name not in old_properties and name in new_properties:
            add("minor", "input_added", name, "was added")
        elif name in old_required and name not in new_required:
            add("minor", "input_optional", name, "is now optional")

        if name not in old_properties or name not in new_properties:
            continue
        before = _bump_nullable_branch(_bump_schema(old_properties[name]))
        after = _bump_nullable_branch(_bump_schema(new_properties[name]))
        if json_equal(before, after):
            continue
        if constraint := _bump_value_loss(before, after):
            add("major", "input_values_rejected", name, f"may reject previous values ({constraint})")
        elif constraint := _bump_value_loss(after, before):
            add("minor", "input_values_accepted", name, f"accepts more values ({constraint})")
        elif _bump_annotation_changed(before, after, _BUMP_BEHAVIOR):
            add("minor", "input_behavior_changed", name, "has a behavior change")
        elif _bump_annotation_changed(before, after, _BUMP_DISPLAY):
            add("patch", "input_display_changed", name, "has a display change")

    if _bump_annotation_changed(previous, following, _BUMP_REQUIREMENTS):
        old_rules, old_warnings = _parse_requirements(previous)
        new_rules, new_warnings = _parse_requirements(following)
        if any(warning.code != "requirement_unsatisfiable" for warning in old_warnings + new_warnings):
            if names:
                add("major", "requirements_unclassified", names[0], "belongs to a changed schema with unsupported or invalid requirements")
        else:
            for schema, source, targets, level, code, detail in (
                (previous, old_rules, new_rules, "major", "requirement_tightened", "is affected by a tighter"),
                (following, new_rules, old_rules, "minor", "requirement_relaxed", "is affected by a looser"),
            ):
                for target in targets:
                    if _requirement_loss(schema, source, target):
                        affected = [target.trigger] if target.trigger is not None else sorted(
                            {name for group in target.groups for name in group}, key=_bump_sort_key,
                        )
                        for name in affected or names[:1]:
                            add(level, code, name, f"{detail} {target.keyword} requirement")
    for bump, reasons in levels.items():
        if reasons:
            return {"bump": bump, "reasons": sorted(reasons, key=lambda reason: _bump_sort_key(reason["input"]))}
    return {"bump": "none", "reasons": []}


# --- helpers -----------------------------------------------------------------------------------

_UNSET = object()
_HELPER_RESERVED: frozenset[str] = frozenset(
    {
        "type",
        "format",
        "items",
        "enum",
        "const",
        "minimum",
        "maximum",
        "exclusiveMinimum",
        "exclusiveMaximum",
        "not",
        INPUT_TYPE_MARK,
        ALLOWED_MARK,
        "description",
        "default",
    }
)


class WorkflowInputBuilder:
    """Write one input's schema with ``x-input-type``, ``x-allowed`` and the standard keywords together.

    Every helper takes ``description`` first (required) and returns the property schema::

        "min_confidence": WorkflowInputBuilder.number(
            description="Smallest confidence a finding needs before the check reports it.",
            allowed={"GT": 0, "LTE": 1},
            default=0.6,
        )

    ``allowed`` maps an operator to its value; the helper writes both ``x-allowed`` and
    the keyword it restates. ``nullable=True`` lets the input be empty (``[T, "null"]``).
    Other keywords (``title``, ``minLength``, ...) pass through. The keywords an operator
    restates, ``default`` and ``description`` are refused: state them through the parameters.
    """

    @classmethod
    def number(
        cls,
        description: str,
        *,
        allowed: Mapping[str, Any] | None = None,
        default: Any = _UNSET,
        nullable: bool = False,
        **keywords: Any,
    ) -> dict[str, Any]:
        """A number input the user types, with or without decimals."""
        return cls._build(TekkWorkflowInputTypeEnum.NUMBER, description, allowed, default, nullable, keywords)

    @classmethod
    def integer(
        cls,
        description: str,
        *,
        allowed: Mapping[str, Any] | None = None,
        default: Any = _UNSET,
        nullable: bool = False,
        **keywords: Any,
    ) -> dict[str, Any]:
        """A whole-number input the user types."""
        return cls._build(TekkWorkflowInputTypeEnum.INTEGER, description, allowed, default, nullable, keywords)

    @classmethod
    def boolean(
        cls,
        description: str,
        *,
        default: Any = _UNSET,
        nullable: bool = False,
        **keywords: Any,
    ) -> dict[str, Any]:
        """A yes or no switch."""
        return cls._build(TekkWorkflowInputTypeEnum.BOOLEAN, description, None, default, nullable, keywords)

    @classmethod
    def choice(
        cls,
        description: str,
        *,
        choices: Sequence[str],
        default: Any = _UNSET,
        nullable: bool = False,
        **keywords: Any,
    ) -> dict[str, Any]:
        """One option from a fixed list; the list is written as ``enum`` and restated as ``IN``.

        Raises:
            ValueError: ``choices`` is empty or holds a non-string.
        """
        if not choices or not all(isinstance(choice, str) for choice in choices):
            raise ValueError("choices must be a non-empty list of strings")
        return cls._build(TekkWorkflowInputTypeEnum.CHOICE, description, {"IN": list(choices)}, default, nullable, keywords)

    @classmethod
    def text(
        cls,
        description: str,
        *,
        allowed: Mapping[str, Any] | None = None,
        default: Any = _UNSET,
        nullable: bool = False,
        **keywords: Any,
    ) -> dict[str, Any]:
        """A single line of text."""
        return cls._build(TekkWorkflowInputTypeEnum.TEXT, description, allowed, default, nullable, keywords)

    @classmethod
    def text_list(
        cls,
        description: str,
        *,
        allowed: Mapping[str, Any] | None = None,
        default: Any = _UNSET,
        nullable: bool = False,
        **keywords: Any,
    ) -> dict[str, Any]:
        """Several lines of text; ``IN`` lists the items allowed (``items.enum``)."""
        return cls._build(TekkWorkflowInputTypeEnum.TEXT_LIST, description, allowed, default, nullable, keywords)

    @classmethod
    def file(cls, description: str, *, nullable: bool = False, **keywords: Any) -> dict[str, Any]:
        """One CDS file the user picks, by its file ID. Takes no default: file IDs belong to one project."""
        return cls._build(TekkWorkflowInputTypeEnum.FILE, description, None, _UNSET, nullable, keywords)

    @classmethod
    def file_list(cls, description: str, *, nullable: bool = False, **keywords: Any) -> dict[str, Any]:
        """Several CDS files the user picks, by their file IDs. Takes no default."""
        return cls._build(TekkWorkflowInputTypeEnum.FILE_LIST, description, None, _UNSET, nullable, keywords)

    @classmethod
    def _build(
        cls,
        input_type: TekkWorkflowInputTypeEnum,
        description: str,
        allowed: Mapping[str, Any] | None,
        default: Any,
        nullable: bool,
        keywords: Mapping[str, Any],
    ) -> dict[str, Any]:
        """Write one input's schema.

        Raises:
            ValueError: ``description`` is missing or blank, a refused keyword is passed,
                an operator is unknown or does not fit the input type, or a type that
                takes no default is given one.
        """
        if not isinstance(description, str) or not description.strip():
            raise ValueError("description is required: every input needs one a user can read")
        if "default" in keywords and not _input_type_spec(input_type)["default_allowed"]:
            raise ValueError(f"a {input_type.value} input takes no default: file IDs belong to one project")
        refused = sorted(_HELPER_RESERVED.intersection(keywords))
        if refused:
            raise ValueError(f"the helper writes {', '.join(refused)}: state limits with allowed= and a default with default=")
        schema: dict[str, Any] = copy.deepcopy(dict(_input_type_spec(input_type)["shape"]))
        if nullable:
            schema["type"] = [schema["type"], "null"]
        x_allowed: dict[str, Any] = {}
        for operator, value in (allowed or {}).items():
            if operator not in WORKFLOW_INPUT_OPERATORS:
                raise ValueError(f"unknown operator {operator!r}; allowed: {', '.join(_OPERATOR_NAMES)}")
            fitting = _allowed_operators(input_type)
            if operator not in fitting:
                raise ValueError(f"{operator} does not fit a {input_type.value} input; allowed: {', '.join(fitting)}")
            _set_path(schema, _keyword_path(operator, input_type), copy.deepcopy(value))
            x_allowed[operator] = copy.deepcopy(value)
        schema["x-allowed"] = x_allowed
        if default is not _UNSET:
            if not _input_type_spec(input_type)["default_allowed"]:
                raise ValueError(f"a {input_type.value} input takes no default: file IDs belong to one project")
            schema["default"] = default
        schema["description"] = description
        schema[INPUT_TYPE_MARK] = input_type.value
        schema.update(keywords)
        return schema


__all__ = [
    "ALLOWED_MARK",
    "ENGINE_INJECTED_MARK",
    "FILE_FORMAT",
    "INPUT_TYPE_MARK",
    "PLATFORM_FILLED_INPUTS",
    "WORKFLOW_INPUT_OPERATORS",
    "WORKFLOW_INPUT_TYPES",
    "WORKFLOW_INPUT_TYPES_VERSION",
    "WORKFLOW_INPUT_VERDICT_OPERATORS",
    "WORKFLOW_INPUT_WARNING_CODES",
    "TekkWorkflowInputTypeEnum",
    "WorkflowInputBuilder",
    "WorkflowInputBump",
    "WorkflowInputBumpReason",
    "WorkflowInputMinimumBump",
    "WorkflowInputRequirementField",
    "WorkflowInputRequirementGroup",
    "WorkflowInputRequirementRead",
    "WorkflowInputRequirementRule",
    "WorkflowInputRequirementValidation",
    "WorkflowInputWarning",
    "WorkflowInputWarningCode",
    "WorkflowInputVerdictType",
    "json_equal",
    "json_text",
    "load_workflow_input_types",
    "read_workflow_input_requirements",
    "validate_workflow_input_requirements",
    "workflow_definition_input_warnings",
    "workflow_definition_minimum_bump",
    "workflow_input_contract_differences",
    "workflow_input_contract_to_copy",
    "workflow_input_type_of",
    "workflow_input_verdict_type_of",
    "workflow_input_warnings",
]
