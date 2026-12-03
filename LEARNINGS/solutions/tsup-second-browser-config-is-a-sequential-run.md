# A browser entry in tsup is a second sequential run, not a second config in the array

**Source:** #357 (canvastekk-workflow-sdk `/workflow-inputs`) · **Date:** 2026-12-03 · **Confidence:** high

tsup builds an array config with `Promise.all`, so a second config with `clean` races the main build's output, and the main node-platform ESM build injects `node:path` / `node:url` shims into every entry. Publish the browser subpath from its own config (`platform: "browser"`, `target: "es2022"`, `clean: false`) run after the main build: `tsup && tsup --config tsup.<entry>.config.ts`. Guard it with a test that bundles the entry for the browser and runs it in a bare `vm` context.
