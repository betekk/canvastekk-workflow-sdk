# A declared UI key never steers validation; validators classify by raw shape

**Source:** #357 (canvastekk-workflow-sdk) · **Date:** 2026-12-03 · **Confidence:** high

When one classifier serves both a UI contract (`x-input-type`, where a declared value wins and `anyOf`-nullable and file formats matter) and a validator that raises (`x-verdict`), give them two views of one shape reader. The validator's view ignores the declared key and the extra shapes, so adopting the key can never make a valid manifest raise. Prove it by comparing against the old classifier copied verbatim, over an exhaustive synthetic corpus and real manifests; a public-type-to-legacy-class map is wrong (an integer file ID is a `number` to the validator).
