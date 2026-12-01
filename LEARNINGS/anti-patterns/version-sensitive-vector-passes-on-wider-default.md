---
title: A version-sensitive refusal vector passes when the validator's default is the wider version
type: anti-pattern
---

# A version-sensitive refusal vector passes when the validator's default is the wider version

A validator that takes `version` with a default, and a "refused" table of
patches run without naming the version, tests the default's rules. When the
default is the newer, additive version, a vector that is refused only by the
older version passes and the test fails with "DID NOT RAISE". Seen 2026-12-01
(#330): `requirement` is unknown to 0.2.0 and known to 0.3.0; the table ran on
the 0.2.0 example against the 0.3.0 default.

Rule: every vector that depends on a version boundary names the version. A
bounds table that should hold across versions is parametrized over both, which
also locks "the new version kept every bound".
