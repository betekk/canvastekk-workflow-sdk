import { defineConfig } from "tsup";

// Run after the main build, which cleans dist/ and injects Node shims.
export default defineConfig({
  entry: ["src/surface-triangles.ts"],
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
