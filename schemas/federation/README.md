# Federation schemas

Canonical, published JSON Schema (draft-07) for the files IFC federation nodes hand to each other (epic betekk/canvastekk-tracker#4429, ticket #372). The design is `docs/ifc-federation.md` in canvastekk-ifc-service-app (§4 for steps and units, §5.3-5.5 for the frame and the facts, §7.1 and §8.2 for the merge plan and its build, §8.3 for the reconciliation, §11.2 for the contract and its bindings).

| File | Describes |
|---|---|
| `header/1.0.0.json` | The shared self-describing header and the other definitions every artifact embeds: a file and its priority, the run frame and each file's alignment into it, the unit id, step and scope |
| `ifc.preflight/1.0.0.json` | Readiness facts of each file and of each file pair: what the file says about itself, its storeys, its GlobalId inventory and how much it shares with each earlier file |
| `ifc.identity_matches/1.0.0.json` | Identity facts: every GlobalId that two or more copies share, the coincident pairs with different GlobalIds, and the offset left between two files after alignment |
| `ifc.merge_plan/1.0.0.json` | The merge plan: which element copies enter the merged model, which are left out as identical, which get a new GlobalId and which files are kept out of the merge and why |
| `ifc.property_diff/1.0.0.json` | Property changes for copies of a GlobalId, including both values for each changed property |
| `ifc.geometry_diff/1.0.0.json` | Tiled geometry comparisons for copies of a GlobalId: identical, relocated or reshaped, and the largest difference in millimetres |
| `ifc.clash/1.0.0.json` | Tiled hard clashes with both source elements, overlap shape, penetration, overlap volume, and parallelism |
| `ifc.element_index/1.0.0.json` | Per-file GlobalId inventory, physical element descriptions, trade decisions, and clash exclusions |
| `ifc.reconciliation/1.0.0.json` | The reconciliation of a consolidated model built from a merge plan: for each source copy, the GlobalId it has in its file, the decision taken on it and its GlobalId in the built model |
| `vectors/header.json` | Header fixtures: one valid document per schema and the cases both language runners must judge alike, down to the path named |
| `vectors/canonical.json` | Canonical JSON vectors: documents with their keys and units out of order, and the exact text both writers must produce |
| `vectors/thresholds.json` | Threshold comparisons around the smallest tolerance; rounding to 0.1 mm must not change any verdict (O18) |

## The envelope

Every artifact is `{"header": {...}, "units": [...]}`.

The header says which schema the document follows and at which version, which files went into it (`files`: file ids and SHA-256 in priority order, entry `i` being file `i`) and the one coordinate frame every coordinate is expressed in (`frame`: metres, one run origin, and for each file its unit scale, its CRS and its alignment into the run frame). A hand-off is accepted only when its files and frame match the receiving run's own.

The output is keyed by unit of work. Each unit record carries `unit_id`, `step` and `scope`, then the artifact's facts for that unit:

| `unit_id` | `scope` | Holds the facts of |
|---|---|---|
| `file:<i>` | `file` | file `i` on its own |
| `step:<k>/within` | `within` | element pairs inside file `k` |
| `step:<k>/across:<i>` | `across` | the pairs between file `i` and file `k`, `i` below `k` |
| either of the last two with `/tile:<t>` | as above | one spatial cell of the unit |

Which facts a scope carries, and which `unit_id` goes with which `scope`, is part of each schema. The SDK's validators add what a schema cannot state: files are in priority order with no file listed twice, there is one alignment per file and an alignment exactly when the file is not excluded, units rise by `unit_id` with none repeated, and each unit's `step` and file indexes agree with its `unit_id` and the header.

### Diff facts

For both diff schemas, each unit's `guid_groups` contains a `global_id`, a `kept` reference and `copies` compared against the kept copy. Each reference identifies a source file by its `priority` in `header.files` and an element by its `step_id` in that file, including when both elements are from one file.

- `ifc.property_diff` uses `within` and `across` units without tiles. Each compared copy has `changes` with a `property` (for example `Name` or `Pset_WallCommon.FireRating`), `kept_value` and `copy_value`. Values are scalars or lists of values. Use qualified names for the members of structured properties, `null` for a missing value, and omit copies with no changes.
- `ifc.geometry_diff` uses tiled `within` and `across` units. Each compared copy has a `classification`: `identical`, `relocated` (same shape, different location) or `reshaped` (different shape). `largest_delta_mm` is the largest difference in the run frame, written to 0.1 mm by the canonical writer. The producer calculates the classification before rounding.

Use a stable order for groups, copies and property changes. The canonical writer sorts the units and preserves the order of these inner arrays.

### Element index

`ifc.element_index` uses one `file:<i>` unit per indexed file. The
unit's `step` is the index into `header.files`. Each unit carries:

| Member | Holds |
|---|---|
| `guid_inventory` | Every GlobalId occurrence, including repeated IDs and non-physical entities. Each entry carries `global_id`, `step_id`, and `ifc_class`. |
| `elements` | The physical elements, with the same source identity, IFC `tag`, `storey_global_id`, `geometry`, and shape and property fingerprints. The shape fingerprint is independent of placement. |
| `exclusion_relationships` | Pairs of STEP ids in this file with the IFC relationship class that excludes the pair from clash detection. A pair can include an entity outside `elements`, such as an opening. |

Each element's `trade_source` tells whether its `trade` came from
`file_trades`, `class_map`, or was `undecided`. Custom trade names are valid;
an undecided trade is `null`. The IFC tag and storey reference are `null`
when unavailable.

`geometry` is `null` when there is no usable mesh. Otherwise it carries
`aabb_min_m`, `aabb_max_m`, `centroid_m`, `obb_center_m`, and `obb_half_m`
as three-component vectors in run-frame metres. `obb_axes` is a
3×3 row-major matrix with the axes in its columns, in the same order as
the half extents. The axes and `principal_axis` are unitless and keep
their precision. `closed` distinguishes closed and open meshes.
`volume_m3` is `null` for an open mesh.

### Clash facts

`ifc.clash` uses tiled `within` and `across` units. A unit's `clashes`
array contains the pairs left after the producer applies its filters.
Version 1 has `clash_type: "hard"`. `trade_scope` is a producer filter.
Each clash has `intersection` (`protrusion`, `pierce`, or `contained`),
`penetration_mm`, `overlap_volume_m3`, and a `parallel` flag. Full
containment can have `penetration_mm: null` when no surface crossing
supplies a penetration measurement.

Each clash carries exactly two `elements`, with the original `global_id`
and `step_id` in each file. The SDK checks that their `priority` values
match the unit: both name the step's file in a within unit, and the
earlier file comes first in an across unit. A `model_check.check` 2.3.0
finding uses each `global_id` as `element_id` and the corresponding
`header.files[priority].file_id` as `element_id_source_file`.

Both artifacts use stable order inside a unit. The canonical writer
sorts the units and preserves the order of the inner arrays.

### The reconciliation

`ifc.reconciliation` is what the consolidator writes when it builds the consolidated model from a merge plan (design §7.1, §8.3). It uses the merge plan's units: `file:<k>` for file k's own copies and `step:<k>/across:<i>` for file k's copies decided against the kept copies in file i, without tiles. Each unit's `copies` holds one record per source copy:

| Member | Holds |
|---|---|
| `global_id` | the GlobalId the copy has in its source file, the one the user knows |
| `priority`, `step_id` | the copy in that file: its priority in `header.files` and its STEP id in the file |
| `action`, `reason` | the decision, with the merge plan's vocabulary: `keep`, `drop`, `rename` or `unify`, and why |
| `model_global_id` | the GlobalId the copy has in the built model, present exactly when the copy is in the model |
| `kept_priority` | the file of the copy this one was decided against |

There is one record for every decision of the merge plan on a copy of the unit, then one for every other rooted entity (a property set, a relationship, a type) whose GlobalId the build re-issued: `action` `rename` with reason `reissued`. A file the merge plan kept out has no record, because none of its copies are in the built model.

The schema ties `model_global_id` to `action`: a kept or renamed copy has one, a dropped copy has none, and a shared spatial element has one on the copy the model holds. The SDK's readers add the rule a schema cannot state: a `model_global_id` listed twice is refused, because every GlobalId of the built model belongs to one source copy.

To trace an element of the built model back to its source, find the copy whose `model_global_id` is the element's GlobalId: `priority` names its file in `header.files`, `step_id` the entity in that file, and `global_id` the GlobalId the user knows. Use a stable order for the copies; the canonical writer sorts the units and preserves it.

## The canonical form

Two outputs are the same output when their canonical JSON is equal, whatever language or wiring produced them (design D18). Both SDKs write it with `canonical_json` (Python) and `canonicalJson` (TypeScript):

- object keys are sorted by UTF-16 code unit, the order JavaScript sorts strings in;
- every array named `units` is sorted by `unit_id`, in that same order;
- a number under a key ending in `mm`, `m`, `m2` or `m3` is rounded to the nearest 0.1 mm, or to the matching area or volume precision (`UNIT_ROUNDING_STEPS`), when written and only then: computation stays in float64 and the document handed to the writer is not changed. A tie goes away from zero. Integers, and every number under any other key, are written unchanged;
- numbers, strings and whitespace print as JavaScript's `JSON.stringify` prints them; the file is UTF-8 with no trailing newline.

A verdict never comes from a written value. Rounding to 0.1 mm can move a comparison only when the unrounded value lies within half a step (0.05 mm) past its threshold on the failing side: for `LTE 1 mm`, a value in (1.0, 1.05) fails unrounded and would pass once written. So comparisons use the unrounded value, and a fixture whose value lies that close to its threshold fails `vectors/thresholds.json` and must be decided on its unrounded value.

## Copies

The Python wheel ships everything under `python/canvastekk_workflow_sdk/data/schemas/federation/`, loaded by `canvastekk_workflow_sdk.federation`. The TypeScript package imports byte-identical schema files from `typescript/src/federation-*.json`, read by `federation.ts`; the vectors are read from this folder at test time. Tests in both runtimes fail when a copy drifts from this folder, and fail when an artifact schema's embedded copy of a shared definition differs from `header/1.0.0.json`.

Never edit a released schema in place; add a new version file.
