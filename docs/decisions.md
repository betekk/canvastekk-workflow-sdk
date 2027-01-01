# Decisions

Decisions with a why, newest first (`civiltekk-memory-skill`). A new entry goes
above the previous newest; an entry a newer one replaces gets a
`Superseded-by:` line and stays.

## Server cleanup preserves custom output volumes
Created: 2027-01-01

**Decision:** Clean attempt-owned downloads after execution and uploads,
including after a timed-out worker settles; keep successful unuploaded
pass-through files (#457). On any base resolving to `/tmp`, Python's
whole-node deletion on a normal return or failure is unchanged and may
remove an overlapping attempt's files; this legacy behavior is accepted.
**Why:** Per-attempt downloads let retries clean independently across workers
while preserving outputs on a mounted volume.

## Published skill surfaces read the packaged canonical, never the repository mirror
Created: 2026-12-21
**Decision:** `installer/init.mjs` reads its skill source from the packaged canonical (`python/canvastekk_workflow_sdk/data/skills`), so `npx … list` and `npx … add` offer exactly the skills the wheel ships. The `skill-mirror-guard` job keeps its name and its `.agents/skills/**` trigger, but compares each bundled skill directory against its own `.agents/skills/<name>` mirror — it fails on an empty canonical directory, a missing mirror, or a drifted mirror, and never inspects directories that are not bundled. Dev-only catalog skills installed under `.agents/skills/` (the #446 CivilTekk rollout) are invisible to SDK consumers. A guard step runs the installer parity probe: both bundled skills are listed and accepted (`add --dry-run`), and every skill present only in the mirror is neither listed nor accepted (#446).
**Why:** the rollout put 18 CivilTekk process skills into `.agents/skills/`, which broke the whole-directory guard (18 `Only in` lines) and would have offered them to every SDK consumer through `npx` (`installer/init.mjs` enumerated the whole mirror; the README teaches `npx github:betekk/canvastekk-workflow-sdk list` / `add`). One directory serves three roles — agent discovery in this repository, published-mirror check, installer source — and only the discovery role may see dev-only skills. Pointing the installer at the packaged canonical preserves published behavior exactly: the pre-rollout `list` returned the two bundled skills, and it does again. The per-skill guard keeps the mirror contract for the bundled set, which is what repository agents load and what the wheel ships.
**Alternatives:** remove the dev-only skills from `.agents/skills/` (rejected: the rollout requires repository agents to load them); move them to a different discovery directory (rejected: the rollout contract pins `.agents/skills/<id>/SKILL.md` as OpenCode's project discovery path); keep the whole-directory diff and bundle the catalog skills into the wheel (rejected: it widens the published SDK product scope with another catalog's process skills).
**Evidence:** the pre-fix installer listed `plan-execution-skill` and accepted `add plan-execution-skill --dry-run`; after the fix both refuse. The guard's empty/missing/drift fixtures fail in a sandboxed copy of the exact job snippet, and the job passes on the tree. `npm pack --dry-run` shows `python/canvastekk_workflow_sdk/data/skills/**` ships in the tarball the npx route installs.

## A multi-format scalar output names its suffix only when the engine advertises it
Created: 2026-12-21
**Decision:** When an output's descriptor carries `scalar_suffixes` and the file the node wrote has one of those extensions, both SDKs send it as a top-level `suffix` on upload initiation. A capability repeats it on complete, abort and status, because the engine keeps no session binding for it (#409; the engine contract is canvastekk-workflow-engine#2100). Any other file, and every descriptor without the list, upload exactly as before. The multipart helper returns the `s3_uri` of the completion response; node results keep carrying the local path.
**Why:** the engine mints the key before the node runs and cannot tell `.las` from `.laz` when the input is a `.tgz`, so LAZ bytes were stored under a `.las` name. The engine refuses a suffix it did not advertise with a 400, which would fail the node's upload, so the SDK never guesses: it sends a suffix only for an advertised extension and otherwise stays on the old path. An SDK released before this change ignores the new descriptor field (pydantic's default and zod's object stripping), and this SDK sends nothing to an engine that predates the contract, so either side can deploy first.
**Alternatives:** let the engine relabel the key from the node's result path (rejected: the SDK uploads before the engine sees the result, so the bytes are already at the pre-minted key); always send the file's extension (rejected: an unlisted extension is a 400 at initiate); add a field to the node result or callback (rejected: the engine already learns the key from the upload, so a result field would be a second source of truth).
**Evidence:** `python/tests/test_uploads.py` and `python/tests/test_multipart_uploads.py`, `typescript/tests/uploads.test.ts` and `typescript/tests/multipart.test.ts` run the same cases in both runtimes on both contracts, and each fails on `36545d0`. `typescript/tests/node-output-upload-session-fixture.ts` pins the field on the public type.

## The `[jwt]` extra stays while the shared-secret JWT login is deprecated

Created: 2026-12-19
**Decision:** `[jwt]` keeps declaring `PyJWT` in this release. The shared-secret JWT login it serves (`NodeAuth.jwt()`, `TekkJwtAuth`) is deprecated and not removed (#433), the third credential retirement tracked in its ticket after #413 and #415; its TypeScript twin `TekkNodeAuth.jwt()` warns the same way.
**Why:** no other extra or backend needs `[jwt]`: `keycloak` declares its own `PyJWT` pin, so removing the extra would simplify no install. A deprecated login has to keep working until it is removed, and that removal, in a later major, is when the extra goes with it.
**Alternatives:** remove `[jwt]` now (rejected: a packaging change inside a deprecation release, and the still-supported login would fail at request time for anyone selecting it); make `[keycloak]` depend on `[jwt]` for `PyJWT` (rejected: it changes an extra that is not deprecated).

## A served contract names only routes the node can answer
Created: 2026-12-19
**Decision:** `GET /manifest` leaves `/hook` out of the SDK default contract unless the node overrides `hook()`. A declared contract is served exactly as declared, and the `/hook` route stays mounted in both runtimes, answering 501 when nothing overrides it. The TypeScript adapter recognises the default by a brand on the function (`DEFAULT_HOOK_BRAND`, read by `stampedContract`), never by identity with an imported class. The release-verification suite pins the default contract as a shared expectation for a hook-less node and for a hooked node, and its self-check fails each of them once per run (#427).
**Why:** the engine's registration gate (#658) refuses a declared route that answers 5xx. The TypeScript adapter stamped the whole default, so every TypeScript node without a hook override was unregisterable (seen 2026-12-19: `cad-dxf-preflight-node`, canvastekk-cad-service-app deploy run 50445426115). Python had stamped the route out since #139, and the harness then pinned the remaining split as a known exception (#346), which kept the bug visible and unfixed. A brand rather than an identity check because tsup bundles each entry on its own for CommonJS: the base class a node extends and the adapter that serves it are two copies there, so `node.hook === WorkflowNodeBase.prototype.hook` is false for every node (measured; true in ESM, where esbuild shares one chunk and hides it).
**Consequences:** a TypeScript node registered under the old default serves a different contract once it upgrades, and the engine refuses a same-version re-registration whose data changed (`node_version_immutable`, HTTP 409), so such a node publishes a higher version. `ctk diff` reports the change as a changed `contract` metadata key.
**Alternatives:** stop mounting `/hook` (rejected: a wire change for every node, and a declared contract may name the route); make `effectiveContract` drop the route (rejected: it has no access to the node class, Python's `effective_contract` is likewise whole, and its other readers use `capabilities` only); keep the split pinned as a known exception (rejected: it documented the bug instead of detecting it).

## A request that carries a credential never follows a redirect
Created: 2026-12-19
**Decision:** Every SDK request that carries a credential refuses a redirect. The urllib call sites go through `urlopen_refusing_redirects` (`_redirects.py`), the httpx call sites state `follow_redirects=False`, and the TypeScript call sites go through `fetchRefusingRedirects` (`url-policy.ts`). A redirect raises an error that names the `Location`, and engine collections are called on their canonical slashed path (#424).
**Why:** urllib rebuilds a redirected request from the original headers, `Authorization` included. The engine answered the unslashed nodes collection with a `307` to an `http://` address, so the registry convergence check sent its `ctk_` key over one unencrypted hop on every node deploy that still runs it (the `prod` lanes of three node repos when this was fixed). Node's `fetch` strips the header on a cross-origin redirect but re-sends a POST body, so the TypeScript verify call re-sent the node token. Refusing the redirect, rather than requiring HTTPS, keeps the URL scheme the deployer's choice (the 2026-12-18 entry below) and holds for any future engine change.
**Alternatives:** require HTTPS for engine URLs (rejected: the scheme is the deployer's choice, and HTTPS alone does not stop a redirect from being followed); allow same-origin redirects (rejected: a canonical URL never needs one, and an origin comparison is easy to get wrong); rely on each client's default (rejected: urllib and `fetch` follow, httpx does not, and nothing tested it).

## Credential retirements use tickets; ADR 0001 markers are for renames
Created: 2026-12-18
**Decision:** The [ADR 0001](adr/0001-explicit-node-naming.md) `DeprecationWarning` marker convention covers renamed API paths and symbols only. Track credential retirements in their tickets (#413, #415); the affected entry points emit runtime warnings when selected.
**Why:** Consumer tripwires interpret the rename marker as an alias to migrate. Credential retirements change which login to use and have their own rollout and release decisions.

## The SDK leaves the engine verifier URL scheme to the node deployer
Created: 2026-12-18
**Decision:** The SDK does not require HTTPS for `CWE_API_BASE_URL`. Deployed values are HTTPS; local verification can use a loopback or Compose service URL over HTTP (#415).
**Why:** The URL comes from the node's own environment. Whoever sets it already controls the node. Enforcing HTTPS in the SDK would require exceptions for loopback and Compose services without changing who can set the URL.

## A contour result stores local geometry when its placement cannot be verified, and says so
Created: 2026-12-08
**Decision:** `point_cloud.contours` 1.0.0 records `spatial.placement` as `wgs84`, `local` or `needs_review`. Only a verified placement stores WGS84; a scan with no declared CRS is `local`; a declared CRS whose geographic placement cannot be verified is `needs_review`, and the local file stays displayable. The stored file's `crs_space` is `wgs84` exactly when the placement is verified, and the new path carries no Singapore-only guard (#400; approved in betekk/canvastekk-tracker#4451).
**Why:** the old node refuses any centroid outside Singapore, so a correctly placed scan elsewhere fails the run. And a scan whose placement cannot be verified still has usable local geometry — refusing it would throw away a drawable result. Naming the state lets a surface draw the lines locally and flag the placement for review instead of hiding them.
**Alternatives:** refuse unverifiable placements (rejected: discards valid local geometry); keep the Singapore rectangle (rejected: wrong for scans outside it); store WGS84 with a warning flag (rejected: unverified coordinates would render as fact).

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

## A JSON Schema `pattern` is read as ECMA-262 reads it, and the sibling validators still carry the old gap
Created: 2026-12-05
**Decision:** a schema validated by `jsonschema` in Python and by Ajv in TypeScript must refuse the same document at the same path. The federation validator extends `Draft7Validator` so that `$` matches only at the end of the string (`_ecma_pattern` in `federation.py`), and the TypeScript validator names the paths Python names: an `if` error is skipped, and `additionalProperties` and `required` append the key they name.
**Why:** Python's `$` also matches just before a final newline and ECMA-262's does not, so a value ending in a newline passed a sha256 `pattern` in Python and failed it in TypeScript. A shared fixture can hold only cases both runtimes judge alike.
**Consequences:** `surface_bundle.py`, `point_cloud_check.py`, `model_check_suggestion.py` and `ifc_consolidation.py` still use plain `Draft7Validator` and carry the same gap for their patterns; none of their fixtures ends a string in a newline. Two more Ajv behaviours matter to any schema checked in both languages: in strict mode Ajv refuses `additionalItems` beside an object-form `items`, and a failing `then` branch reports an `if` error at the parent path, so a `oneOf` over several closed object shapes is pinned with `if`/`then` on the row's discriminator (#353, #372).

## Manifest inputs and outputs are diffed in opposite directions
Created: 2026-12-02
**Decision:** `ctk diff` compares the old accepted requests against the new input contract, and the new possible results against the old output contract: for `input_schema` the old schema is the source and the new one the target, for `output_schema` the reverse (`_compare_schema` in `workflow_node_manifest_diff.py`). The generated `sdk_version` stamp is a handled key, so a changed stamp is never reported as changed manifest data.
**Why:** a narrower enum or bound can be safe for an output and breaking for an input; one direction for both sides reports one of those two wrongly. Shared Python and TypeScript fixtures cover both directions (#338).

## Release notes are the squash-merge subjects, so a requirement goes in the pull request title
Created: 2026-12-01
**Decision:** the GitHub Release body and the section recorded at the top of `CHANGELOG.md` are rendered by git-cliff from commit subjects (`cliff.toml` renders `commit.message`; `reusable-release.yml` publishes that file as the Release body). A squash merge makes the subject the pull request title.
**Why:** nothing from the pull request body reaches the notes. In #330 a ticket criterion asked the notes to name the affected consumers, and only the title could carry them.
**Consequences:** a conventional-commit subject is written for the reader of the release notes, and `chore(release)` commits are skipped. The bump size comes from the pull request's semver label, not from the commit type (README, "Cutting a release").

## A release-verification leg proves it imported the installed artifact, not the source tree
Created: 2026-11-29
**Decision:** every leg of `release-verify/` reports where its SDK module was loaded from in the boot handshake, and the runner fails the leg unless that location is inside the isolated install.
**Why:** for `python -` and `python -c` the current directory (or `''`) sits ahead of `PYTHONPATH` on `sys.path`, so a smoke run started from the package directory imports the checkout. In #303 a wheel smoke that set `PYTHONPATH` to the unzipped wheel from `python/` resolved `canvastekk_workflow_sdk` under the worktree: every assertion would have passed against the source tree and proven nothing about the artifact, the one thing that check exists to catch (the stale-wheel class, DA-1302).
**Rule for any other smoke:** run it from a neutral directory with the artifact on `PYTHONPATH`, and make the first assertion `Path(module.__file__).is_relative_to(<artifact dir>)`; fail on it before anything else is checked.

## An SDK-side output limit applies only when the engine states one
Created: 2026-11-29
**Decision:** `WorkflowNodeBase.run()` measures outputs against `request.node_output_max_bytes` and nothing else: `None` means that no limit was stated and nothing is measured. The SDK keeps no fallback for a missing `limits` key.
**Why:** the engine scoped its output limit to workflow runs (CWE#1629), which leaves the direct proxy endpoint, the finding-statements service and the dry-run probes unlimited. A library-side default would live in the shared `run()` path, so it would apply to every caller of that path, including the ones the sender had excluded. A plan review of #308 caught the planned 1,000,000-byte fallback before it shipped.
**Consequences:** when a sender decides who receives a policy, every consumer-side default for it is checked as well; in a shared path the default is "no stated value, no enforcement". The engine's own check after the call stays the authority, because the SDK measures before file paths become `s3://` URIs.

## A result body version opens only when that exact version's schema resource ships
Created: 2026-11-28
**Decision:** the grouped check-result reader recognizes a 2.x `result_schema_version` syntactically and opens the body only when the package ships a schema resource for that exact version; otherwise it raises `UNSUPPORTED_RESULT_SCHEMA_VERSION` before any finding is read. Optional cleanup for 2.1 and later may follow the minor-version predicate, and never lets an unshipped future body borrow the newest schema.
**Why:** this keeps additive-minor tolerance without turning it into silent forward compatibility. The 2.1.0-content-read-as-2.2.0 case proves that references survive, and a version with no shipped body fails at open with a named error (#297).

## The consumer-import freeze is the rename-completeness oracle, and a rename never edits it
Created: 2026-11-19
**Decision:** `python/tests/test_consumer_import_freeze.py` lists the imports that migrated consumer repositories actually perform. A public-API rename leaves the suite untouched and keeps every row resolving; a red row is a missed alias, not a stale row. Retargeting a row is a separate, deliberately reviewed change, as #272 did for the 2026-11-01 audit rows after every consumer had migrated.
**Why:** through the five phases of #271 the freeze stayed byte-identical, and that was the standing proof that the consumer surface held; a rename that edits its own oracle can turn it green while dropping a consumer. The inventory is a snapshot, so names adopted after the audit are not in it, and alias tests still enumerate the full ADR 0001 map. The freeze pins reality; the map pins intent.

## A parse boundary admits superseded wire shapes; the domain seam raises the domain error
Created: 2026-09-30
**Decision:** when a member leaves a wire-level union, the request-parse boundary keeps accepting it and the seam that knows the domain raises. `output_upload_url` stays `dict[str, str | NodeOutputUploadSession] | None` and the TypeScript parse union keeps `z.string()`, while `upload_file` raises `NodeIOError("engine sent deprecated presigned target — upgrade the engine")`, which the app turns into a `fail` response with `UPLOAD_FAILED`.
**Why:** narrowing the parse field would 422 legacy payloads at the boundary, so the required `NodeIOError` would be unreachable and authors would debug an opaque validation error instead of the upgrade message (DA-3340).

## Post-execution heap trim runs in the endpoint's `finally`, not a BackgroundTask
Created: 2026-09-25
**Decision:** `gc.collect()` and `malloc_trim(0)` run synchronously in the `/execute` endpoint's `finally` (`_release_freed_heap`), not as a FastAPI `BackgroundTask`. `CANVASTEKK_SDK_MEMORY_TRIM=0` opts out, and the call is a silent no-op off glibc.
**Why:** a warm Lambda sandbox freezes right after the response is dispatched, so a background task is not guaranteed to run before the freeze; the freed heap would stay mapped into the next invocation, which is the poisoning DA-3009 fixes.
**Consequences:** the trim's latency (single-digit milliseconds) lands on response time. A helper called from `finally` runs on the success and the exception path, so it is built so that nothing escapes it: environment and platform checks first, each raise-able step in its own `try`, a miss logged at debug. Its unlocked module-global memoization is deliberately race-tolerant: the worst case is one skipped trim or one redundant `dlopen`, and both self-heal on the next call.

## Repository skills mirror the bundled copy, held equal by a CI guard
Created: 2026-09-25
**Decision:** `.agents/skills/` and `python/canvastekk_workflow_sdk/data/skills/` hold the same skill text, and the `skill-mirror-guard` job (`diff -r` in `ci-python.yml`) fails when they differ. An edit to a bundled skill lands in both in the same commit, and `.agents/skills/**` is a trigger path so that a mirror-only pull request runs the guard.
**Why:** hand-maintaining two copies let them drift silently: at DA-2982 the repository mirror taught the deprecated manifest vocabulary while the shipped copy taught the current one, and agents working in this repository loaded the stale one. DA-3026 chose a `diff -r` guard over single-sourcing (a build step or a symlink equivalent) because it adds no build complexity, and the recursion covers any future skill directory.
**Consequences:** the repository copy is what agents load here and what the npx installer reads (`installer/init.mjs`); the packaged copy is what the wheel ships, so a change to either changes the published package.
Superseded-by: [Published skill surfaces read the packaged canonical, never the repository mirror](#published-skill-surfaces-read-the-packaged-canonical-never-the-repository-mirror) — for the installer source and the guard's comparison scope only (2026-12-21, #446); the bundled-skill mirror equality itself stays in force.
