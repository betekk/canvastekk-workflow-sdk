import { defineConfig } from "tsup";

/**
 * Browser build of the `/workflow-inputs` subpath (#357).
 *
 * A second, sequential tsup run. tsup builds an array config with `Promise.all`, so a
 * second config inside the main run would race the main build's `clean`. The main build
 * targets node24 and injects `node:path` / `node:url` shims into every ESM entry; this
 * one targets the browser, so consumers need no `transpilePackages`. `clean: false`
 * because the main run has already cleaned `dist/`.
 *
 * Run by `npm run build` after the main build; never add an entry here that imports a
 * Node built-in (tests/workflow-inputs-browser.test.ts guards it).
 */
export default defineConfig({
  entry: ["src/workflow-inputs.ts"],
  format: ["esm", "cjs"],
  platform: "browser",
  target: "es2022",
  dts: {
    resolve: true,
    compilerOptions: {
      target: "es2024",
    },
  },
  clean: false,
  sourcemap: true,
});
