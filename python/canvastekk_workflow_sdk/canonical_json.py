"""Canonical JSON: the one form two outputs are compared as (#372, epic betekk/canvastekk-tracker#4429).

Federation nodes hand files to each other and must give the same result with or
without a hand-off and in any language, so "same output" is defined on a
canonical form (design D18), not on what each runtime happens to print. Python
prints ``5.0`` and sorts strings by code point; JavaScript prints ``5`` and
sorts by UTF-16 code unit. This writer makes JavaScript's behaviour the
canonical one. The TypeScript SDK's ``canonicalJson`` is its twin: the same
document gives identical bytes from both.

The writer does this, and only this:

- Object keys are sorted by UTF-16 code unit, the order JavaScript sorts
  strings in.
- Every array named ``units`` is sorted by its items' ``unit_id``, in that same
  order (design §5.4: an output is keyed by unit of work).
- A number under a key ending in ``mm``, ``m``, ``m2`` or ``m3`` is rounded to
  the nearest 0.1 mm, or to the area or volume precision that matches it
  (:data:`UNIT_ROUNDING_STEPS`). Rounding happens here and only here: the
  document handed in is not changed, so computation keeps float64 and a verdict
  is computed before writing (design O18).
- Numbers, strings and whitespace print as JavaScript's ``JSON.stringify``
  prints them: no spaces, non-ASCII kept as it is, a lone surrogate escaped.

Nothing is coerced. A value that is not JSON (a non-finite number, a key that
is not a string, any other type) raises :class:`CanonicalJsonError` naming the
path, and the TypeScript writer refuses the same values at the same paths.
"""

from __future__ import annotations

import json
import math
import os
from collections.abc import Mapping, Sequence
from pathlib import Path
from types import MappingProxyType
from typing import Any

UNIT_ROUNDING_STEPS: Mapping[str, float] = MappingProxyType({"mm": 0.1, "m": 1e-4, "m2": 1e-8, "m3": 1e-12})
"""Rounding step of a key's unit suffix: 0.1 mm, and the area and volume precision that matches it."""

UNITS_KEY = "units"
"""Name of the array the writer sorts by :data:`UNIT_ID_KEY`."""

UNIT_ID_KEY = "unit_id"
"""Member of a unit record that names its unit of work."""


class CanonicalJsonError(ValueError):
    """A value cannot be written as canonical JSON; ``path`` names where, ``None`` for the whole document."""

    def __init__(self, message: str, path: str | None = None) -> None:
        super().__init__(message)
        self.path = path


def _parts(value: float) -> tuple[bool, int, int]:
    """Split a finite float into its shortest decimal digits.

    Returns:
        ``negative``, ``digits`` and ``exponent``, with ``abs(value) == digits * 10 ** exponent``.
    """
    text = float.__repr__(value)
    negative = text.startswith("-")
    mantissa, _, exponent_text = text.lstrip("-").partition("e")
    whole, _, fraction = mantissa.partition(".")
    return negative, int(whole + fraction), -len(fraction) + (int(exponent_text) if exponent_text else 0)


def _normalized(value: float) -> tuple[bool, int, int]:
    """``_parts`` with no trailing zero: the digits JavaScript prints. ``value`` is finite and not zero."""
    negative, digits, exponent = _parts(value)
    while digits % 10 == 0:
        digits //= 10
        exponent += 1
    return negative, digits, exponent


def _number_text(value: float) -> str:
    """Format a finite float as JavaScript's ``JSON.stringify`` prints it (ECMA-262 Number::toString)."""
    if value == 0:
        return "0"  # also -0.0, which JavaScript prints as 0
    text = float.__repr__(value)
    if "e" not in text:
        # Python and JavaScript print the same fixed notation from 1e-4 up to 1e16; Python adds ".0" to whole values.
        return text[:-2] if text.endswith(".0") else text
    negative, digits, exponent = _normalized(value)
    text = str(digits)
    size = len(text)
    point = exponent + size
    sign = "-" if negative else ""
    if size <= point <= 21:
        return sign + text + "0" * (point - size)
    if 0 < point <= 21:
        return sign + text[:point] + "." + text[point:]
    if -6 < point <= 0:
        return sign + "0." + "0" * -point + text
    return (
        sign
        + text[0]
        + (f".{text[1:]}" if size > 1 else "")
        + "e"
        + ("+" if point > 0 else "-")
        + str(abs(point - 1))
    )


def _decimal_places(step: float) -> int:
    """Decimal places of a step that is a power of ten: 4 for 0.0001 and 8 for 1e-8."""
    _, digits, exponent = _normalized(float(step))
    if digits != 1:
        raise ValueError(f"a rounding step is a power of ten, not {step!r}")
    return -exponent


_DECIMAL_PLACES: Mapping[str, int] = MappingProxyType(
    {suffix: _decimal_places(step) for suffix, step in UNIT_ROUNDING_STEPS.items()}
)


def _rounded(value: float, places: int) -> float:
    """Round a float to ``places`` decimals on its shortest decimal digits; a tie goes away from zero."""
    negative, units, exponent = _parts(value)
    shift = exponent + places
    if shift >= 0:
        return value  # already a multiple of the step
    divisor = 10**-shift
    remainder = units % divisor
    units //= divisor
    if 2 * remainder >= divisor:
        units += 1
    if units == 0:
        return 0.0
    return float(f"{'-' if negative else ''}{units}e-{places}")


def _string(value: str) -> str:
    """Quote a string as JavaScript does: non-ASCII kept, control characters and lone surrogates escaped."""
    if value.isascii():
        return json.dumps(value)
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        # Each character is dumped on its own, so the escape is not escaped again.
        return '"' + "".join(
            f"\\u{ord(char):04x}" if 0xD800 <= ord(char) <= 0xDFFF else json.dumps(char, ensure_ascii=False)[1:-1]
            for char in value
        ) + '"'
    return json.dumps(value, ensure_ascii=False)


def _sort_key(text: str) -> bytes:
    return text.encode("utf-16-be", "surrogatepass")


def _unit_suffix(key: str) -> str:
    return key.rpartition("_")[2] if "_" in key else ""


def _refuse(path: str, message: str) -> CanonicalJsonError:
    return CanonicalJsonError(f"{path or '(root)'} {message}", path or None)


def _sorted_units(units: Sequence[Any], path: str) -> list[Mapping[str, Any]]:
    """Return the units sorted by ``unit_id``; every item must name its unit."""
    for index, unit in enumerate(units):
        if not isinstance(unit, Mapping) or not isinstance(unit.get(UNIT_ID_KEY), str):
            raise _refuse(f"{path}/{index}/{UNIT_ID_KEY}", "every item of units names its unit with a string unit_id")
    return sorted(units, key=lambda unit: _sort_key(unit[UNIT_ID_KEY]))


def _write_object(value: Mapping[Any, Any], path: str, out: list[str]) -> None:
    for key in value:
        if not isinstance(key, str):
            raise _refuse(
                f"{path}/{key}" if path else str(key), f"{type(key).__name__} is not a string: object keys are strings"
            )
    out.append("{")
    for index, key in enumerate(sorted(value, key=_sort_key)):
        if index:
            out.append(",")
        member_path = f"{path}/{key}" if path else key
        out.append(_string(key) + ":")
        member = value[key]
        if key == UNITS_KEY and isinstance(member, (list, tuple)):
            member = _sorted_units(member, member_path)
        _write(member, member_path, out, _DECIMAL_PLACES.get(_unit_suffix(key)))
    out.append("}")


def _write(value: Any, path: str, out: list[str], places: int | None) -> None:
    if value is None:
        out.append("null")
    elif value is True:
        out.append("true")
    elif value is False:
        out.append("false")
    elif isinstance(value, int):
        out.append(int.__repr__(value))
    elif isinstance(value, float):
        if not math.isfinite(value):
            raise _refuse(path, "is not a finite number")
        out.append(_number_text(_rounded(value, places) if places is not None else value))
    elif isinstance(value, str):
        out.append(_string(value))
    elif isinstance(value, (list, tuple)):
        out.append("[")
        for index, item in enumerate(value):
            if index:
                out.append(",")
            _write(item, f"{path}/{index}" if path else str(index), out, places)
        out.append("]")
    elif isinstance(value, Mapping):
        _write_object(value, path, out)
    else:
        raise _refuse(path, f"is not a JSON value: {type(value).__name__}")


def canonical_json(document: Any) -> str:
    """Return ``document`` as canonical JSON text: UTF-8, no spaces, no trailing newline.

    Args:
        document: JSON data: ``None``, booleans, numbers, strings, lists and string-keyed mappings.

    Returns:
        The canonical text. The same document gives the same bytes from the TypeScript writer.

    Raises:
        CanonicalJsonError: If a value is not JSON, a number is not finite, a key is not a string or a
            ``units`` item has no ``unit_id``. ``path`` names the member.
    """
    out: list[str] = []
    _write(document, "", out, None)
    return "".join(out)


def write_canonical_json(path: str | os.PathLike[str], document: Any) -> None:
    """Write ``document`` to ``path`` as canonical JSON bytes (UTF-8, no trailing newline).

    The document is not changed. The parent directory must exist.

    Raises:
        CanonicalJsonError: As :func:`canonical_json`. Nothing is written.
    """
    text = canonical_json(document)
    Path(path).write_bytes(text.encode("utf-8"))


__all__ = [
    "UNIT_ID_KEY",
    "UNIT_ROUNDING_STEPS",
    "UNITS_KEY",
    "CanonicalJsonError",
    "canonical_json",
    "write_canonical_json",
]
