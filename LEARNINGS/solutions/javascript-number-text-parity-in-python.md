# Cross-runtime message parity needs JavaScript's number text, not Python's repr

**Source:** #357 (canvastekk-workflow-sdk) · **Date:** 2026-12-03 · **Confidence:** high

Python prints `1500.0`, `1e-07` and the exact binary value of `1.2345678901234568e20`; JavaScript prints `1500`, `1e-7` and `123456789012345680000`. For identical messages, format floats with ECMA-262 Number::toString rules over `Decimal(repr(value)).normalize()` (shortest round-trip digits, trailing zero dropped), print NaN and infinity as `null` like `JSON.stringify`, and pin the edge values in both languages' tests.
