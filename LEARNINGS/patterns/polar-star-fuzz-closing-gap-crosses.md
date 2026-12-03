---
title: A polar-angle star polygon is only simple when the closing gap is under 180 degrees
type: pattern
---

# A polar-angle star polygon is only simple when the closing gap is under 180 degrees

**Category:** pattern · **Confidence:** high · **Scope:** any polygon-triangulation test (split-into-triangles, ear clipping)
**Date:** 2026-12-03 · **Ticket:** betekk/canvastekk-workflow-sdk#353

A quick fuzz generator for simple polygons sorts random angles around the origin and places a
vertex at a random radius on each. That outline is star-shaped, hence simple, only while every
consecutive angle gap stays under π, including the wrap from the last vertex back to the first.
Once the wrap gap passes π the closing edge is a straight segment that cuts across the shape and
genuinely crosses other edges: a correct splitter refuses it as self-crossing. In #353 four of
996 "planar" cases looked like false positives until the same crossings showed up in the
original plane.

What made the fuzz trustworthy:

- build the angles as cumulative gaps below π;
- check every triangle's normal against the outline's Newell normal (zero violations over 3000
  polygons once the generator was fixed);
- check area conservation in the projection plane with a fan from vertex 0, not from the origin
  (the origin is outside a triangle whose vertices span less than π), max relative error 4e-16;
- `x ** 2` is fine, but a per-vertex rotation angle and a "comb" that closes along its own base
  are two easy ways to make a supposedly planar, simple test polygon neither.
