# A consumer gate that is strict on SDK CLI warnings breaks on every new SDK warning

**Source:** #357 cross-repo review · **Date:** 2026-12-03 · **Confidence:** high

canvastekk-ifc-service-app's `apps/python/tests/platform/test_sdk_validate_gate.py` fails on any warning from the SDK's `_validate_definition`. An SDK release that adds warnings (1.15: input contract warnings) is additive at the SDK level yet turns that gate red until the consumer backfills. Before shipping new CLI warnings, grep sibling repos for gates that assert on the warning list and name them in the PR for the upgrade tickets.
