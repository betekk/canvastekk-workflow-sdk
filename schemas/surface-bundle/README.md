# Surface bundle schemas

Canonical, published JSON Schema (draft-07) for the metadata of a surface bundle (epic betekk/canvastekk-tracker#4404, ticket #353). Guide: [`docs/RESULT-FILE.md`](../../docs/RESULT-FILE.md#surface-bundle-metadata-100-353).

| File | Describes |
|---|---|
| `1.0.0.json` | Surface bundle metadata, format 1.0.0 |
| `examples/ifc-surfaces.json`, `examples/user-surfaces.json` | One synthetic bundle per source |
| `vectors/metadata.json` | Shared accept and refuse cases; the Python and TypeScript validators must agree on every one, down to the path named |

A surface bundle is the triangle set a deviation run measures against: the ordered triangles with their positive side, produced once (IFC element geometry grouped into surfaces, or user surfaces split by [`split_into_triangles`](../surface-triangles/README.md)) and read by the shared measurement node. The metadata holds the small tables (`elements`, `surfaces`, `skipped`, `duplicates_dropped`), the IFC provenance and an `arrays` table that describes the three node-owned files (vertex coordinates, triangle vertex indices, per-triangle surface index) by `file`, `dtype` and `shape`. The SDK validates the metadata and never reads or writes the arrays, so it needs no numpy.

Copies: the Python wheel ships everything under `python/canvastekk_workflow_sdk/data/schemas/surface-bundle/`, and the TypeScript package embeds the schema in `typescript/src/surface-bundle.ts`. Tests in both runtimes fail when a copy drifts from this folder.

Never edit a released schema in place; add a new version file.
