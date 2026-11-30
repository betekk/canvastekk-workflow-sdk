# File bundle schemas

Canonical, published JSON Schema (draft-07) for the standard file bundle (epic betekk/canvastekk-tracker#4378). Guide: [`docs/BUNDLE.md`](../../docs/BUNDLE.md).

| File | Describes |
|---|---|
| `1.0.0.json` | The bundle manifest, format 1.0.0 |
| `golden/` | Shared input and expected bytes; the Python and TypeScript writers must reproduce `expected.zip` exactly |

Copies: the Python wheel ships `1.0.0.json` under `python/canvastekk_workflow_sdk/data/schemas/bundle/`, and the TypeScript package embeds it in `typescript/src/bundle.ts`. Tests in both runtimes fail when a copy drifts from this folder.

Never edit a released schema in place; add a new version file.
