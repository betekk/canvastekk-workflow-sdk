# Surface triangles

Shared vectors for the one rule that splits a user surface into triangles. There is no document schema here: the contract is a function, `split_into_triangles` (Python) and `splitIntoTriangles` (TypeScript), and this folder holds the cases both runtimes must reproduce.

| File | Holds |
|---|---|
| `vectors/split.json` | Outlines as `[x, y, z]` points in the given order, each with the expected index triples or the error code the splitter raises |

Copies: the Python wheel ships the vectors under `python/canvastekk_workflow_sdk/data/schemas/surface-triangles/`, and the TypeScript package embeds them in `typescript/src/surface-triangles.ts` (`SURFACE_TRIANGLE_TEST_VECTORS`). Tests in both runtimes fail when a copy drifts from this folder.

## The rule

A user surface is an ordered outline of points, anticlockwise seen from the side that reads positive.

- Only the given points, in the given order: no best-fit plane, no new or moved points.
- Ear clipping starting from the first point. A convex outline is the fan from it: A, B, C, D gives (A, B, C) and (A, C, D), folded along A-C. Reordering to B, C, D, A folds along B-D.
- Every triangle keeps the outline's order, so all its normals point to the outline's positive side (the right-hand rule; floors drawn anticlockwise from above read positive above).
- An outline with n points gives n - 2 triangles.

Refused, with a code on the error:

| Code | When |
|---|---|
| `TOO_FEW_POINTS` | fewer than 3 points |
| `TOO_MANY_POINTS` | more than 1000 points (`SURFACE_MAX_VERTICES`) |
| `INVALID_POINT` | a point without three finite `x`, `y`, `z` numbers |
| `REPEATED_POINT` | a point given twice, including a closed ring that repeats its first point at the end |
| `ZERO_AREA` | all points on one line |
| `SELF_INTERSECTING` | two edges meet, or the outline's area cancels out (a symmetric bow-tie) |
| `ZERO_AREA_TRIANGLE` | clipping finds no triangle with an area left to cut |

Array read/write stays in the nodes: the function takes and returns plain values only.
