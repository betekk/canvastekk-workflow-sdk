# Decisions

Decisions with a why, newest first (`civiltekk-memory-skill`). A new entry goes
above the previous newest; an entry a newer one replaces gets a
`Superseded-by:` line and stays.

## Bundled skills route only to skills this package ships, held by a test
Created: 2026-12-05
**Decision:** text shipped in the wheel (`python/canvastekk_workflow_sdk/data/skills/`, `data/templates/`) names only skills the wheel itself bundles; it never names a skill from a private catalog, not even as a history note. `python/tests/test_bundled_skill_routing.py` enforces it (#382).
**Why:** this repository is public and the betekk-skills catalog is private, so a pointer there dead-ends every reader outside the org. Removing a shipped skill left routing behind twice: #151 removed `canvastekk-node-builder` and seven references survived for seven weeks until #382; the second occurrence promoted the rule into a test.
**Alternatives:** a history note naming the removed skill (rejected: dead end for public readers, and not enforceable by a test); fixing references by hand on each removal (rejected: it already failed once).
