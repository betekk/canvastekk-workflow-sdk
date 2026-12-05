# Decisions

Decisions with a why, newest first (`civiltekk-memory-skill`). A new entry goes
above the previous newest; an entry a newer one replaces gets a
`Superseded-by:` line and stays.

## A nullable object with conditional branches carries `null` into every branch, and both validators test it
Created: 2026-12-06
**Decision:** when a federation schema allows an object or `null` and adds `if`/`then`/`else` branches, each branch inherits the parent's nullable type, and the shared fixtures include a `null` case run by both validators (#375, `ifc.element_index` 1.0.0, element geometry).
**Why:** an object-only `else` rejected valid elements without geometry (`null`) until it inherited the nullable type; the shipped fixtures now pin it in Python and TypeScript.
**Alternatives:** drop the nullable type (rejected: elements without body geometry exist); test only objects (rejected: that is how the defect hid).

## The reconciliation record mirrors the merge plan, plus one reader rule
Created: 2026-12-06
**Decision:** `ifc.reconciliation` uses the merge plan's units (`file:<k>`, `step:<k>/across:<i>`) and its four actions and eight reasons, plus `reason: reissued` for a GlobalId the build renames because an earlier file holds it (design A8). The readers add one rule a schema cannot state: a GlobalId of the built model belongs to exactly one source copy. They do not compare `model_global_id` with `global_id` (#376).
**Why:** one vocabulary across plan and build keeps the link back from a finding on the built model to its source file and original GlobalId; a duplicated built GlobalId would break that link, while a changed label would not.
**Alternatives:** a separate build vocabulary (rejected: two lists to keep in step); comparing old and new GlobalIds in the reader (rejected: affects only a label).

## Forbid a member with `{"not": {}}` so both validators name it
Created: 2026-12-06
**Decision:** to forbid a member in a federation schema, use `properties: {member: {"not": {}}}` (#376, `ifc.reconciliation` `copy.allOf[0].then`).
**Why:** both validators must refuse a file at the same path. `properties: {x: false}` names the member in Ajv but the parent object in jsonschema 4.26; `not` / `required` names the parent in both; `{"not": {}}` names the member in both.
**Alternatives:** `false` subschemas (rejected: paths differ by language); `not: {required: [...]}` (rejected: names the object, not the member).

## Federation schemas refuse the canonical writer's reserved `units` key in free-form objects
Created: 2026-12-05
**Decision:** a federation schema that accepts a nested free-form object (for example a property value) must refuse the key `units` inside it, because the canonical JSON writer reserves that key; `schemas/federation/vectors/header.json` pins the refusal in both SDKs (#374).
**Why:** a draft `ifc.property_diff` schema accepted `{"units": ["m"]}` as a property value, which the canonical writer then refused, so a document could validate and still fail to be written. Schema and writer must agree on what a valid document is.
**Alternatives:** let the writer accept the key (rejected: it carries the unit rounding contract from #372); leave it to each node (rejected: the mismatch would surface only at run time).

## An unset optional key leaves a FastAPI response body through the route flag, never a model serializer
Created: 2026-12-05
**Decision:** an optional field on a FastAPI response model that must be absent from the body when unset is dropped with `response_model_exclude_none=True` on the route (today `WorkflowNodeHealthResponse.app_version` on `/health`). No `model_serializer` is added to a model that serves as a `response_model`.
**Why:** with a wrap `model_serializer` FastAPI (0.162.4) derives the response schema from the serializer's return type, and the served OpenAPI showed `WorkflowNodeHealthResponse` as `{"type": "object", "additionalProperties": true}` with none of its properties. The workflow-nodes gateway merges each node app's components into one document, so every reader of `/openapi.json` would have lost the health schema while the wire looked right. Annotating the serializer `-> Self` raised `LookupError` during schema generation. The route flag kept every property and still omitted the key.
**Consequences:** `WorkflowNodeHealthResponse(...).model_dump()` of an unsupplied model carries `"app_version": null`; the wire never does. A later nullable field on this model is omitted the same way. `python/tests/test_health_app_version.py` pins the served schema.

## The SDK keeps its in-repo release tagger: a public repository cannot call a private reusable workflow
Created: 2026-12-05
**Decision:** `release.yml` keeps calling `./.github/workflows/reusable-release.yml` (same repository). That file stays a thin equivalent of the labelled-release mode of the organization's shared release workflow (`betekk/betekk-gha`, private): the same inputs (`tag_prefix`, `cliff_config`, `runner_pool`), the same outputs (`new_tag`, `new_version`, `is_release`), and the same fail-closed intent, one label lookup of the merged `dev` pull request at its exact merge SHA.
**Why:** this repository is public, and GitHub lets a `public` caller use reusable workflows only from `public` repositories or from the same repository ([access rules](https://docs.github.com/en/actions/reference/workflows-and-actions/reusing-workflow-configurations#access-to-reusable-workflows)). The first switch (#349) passed pull-request CI and failed after merge with zero jobs ([run 46869926843](https://github.com/betekk/canvastekk-workflow-sdk/actions/runs/46869926843)); #350 restored the in-repo file. Labelled-release support now exists in the shared workflow (`v1.34.0`) and is still unreachable from here (#380).
**Alternatives:** point the caller at the shared workflow's pinned commit (rejected: fails at job setup before any step runs); make this repository private (rejected: the packages, releases and documentation are public by design); keep a second, public copy of the shared workflow (rejected: two publishers to keep in step).
**Switch condition:** only when the shared workflow's repository is public or this repository is private. The change is then one `uses:` line to its pinned commit SHA plus `release_label_on_dev: true`; the publish job and the three outputs stay as they are.

## Bundled skills route only to skills this package ships, held by a test
Created: 2026-12-05
**Decision:** text shipped in the wheel (`python/canvastekk_workflow_sdk/data/skills/`, `data/templates/`) names only skills the wheel itself bundles; it never names a skill from a private catalog, not even as a history note. `python/tests/test_bundled_skill_routing.py` enforces it (#382).
**Why:** this repository is public and the betekk-skills catalog is private, so a pointer there dead-ends every reader outside the org. Removing a shipped skill left routing behind twice: #151 removed `canvastekk-node-builder` and seven references survived for seven weeks until #382; the second occurrence promoted the rule into a test.
**Alternatives:** a history note naming the removed skill (rejected: dead end for public readers, and not enforceable by a test); fixing references by hand on each removal (rejected: it already failed once).
