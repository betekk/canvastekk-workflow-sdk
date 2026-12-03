/** Tests for manifest diff classification (DA-1955). */

import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";

import { diffWorkflowNodeManifests } from "../src/workflow-node-manifest-diff.js";

function manifest(overrides: Record<string, unknown> = {}): Record<string, unknown> {
  return {
    slug: "test-node",
    version: "1.0.0",
    input_schema: { type: "object", properties: {}, required: [] },
    output_schema: { type: "object", properties: {} },
    ...overrides,
  };
}

interface CompatibilityCase {
  name: string;
  old: Record<string, unknown>;
  new: Record<string, unknown>;
  breaking: boolean;
  version_error: boolean;
  path?: string;
}

const cases = JSON.parse(
  readFileSync(new URL("../../schemas/node-manifest/vectors/compatibility.json", import.meta.url), "utf8"),
) as CompatibilityCase[];

it.each(cases)("$name", (scenario) => {
  const diff = diffWorkflowNodeManifests(manifest(scenario.old), manifest(scenario.new));
  expect(diff.breaking).toBe(scenario.breaking);
  expect(diff.errors.length > 0).toBe(scenario.version_error);
  if (scenario.path) {
    const changes = diff.breaking ? diff.breakingChanges : diff.nonBreakingChanges;
    expect(changes.join("\n")).toContain(scenario.path);
  } else {
    expect(diff.nonBreakingChanges).toEqual([]);
  }
});

describe("breaking classification", () => {
  it("removed output is breaking", () => {
    const old = manifest({ output_schema: { type: "object", properties: { result: { type: "string" } } } });
    const next = manifest({ version: "2.0.0", output_schema: { type: "object", properties: {} } });

    const diff = diffWorkflowNodeManifests(old, next);

    expect(diff.breaking).toBe(true);
    expect(diff.breakingChanges.some((e) => e.includes("removed output") && e.includes("result"))).toBe(true);
  });

  it("new required input is breaking", () => {
    const old = manifest({ input_schema: { type: "object", properties: { msg: { type: "string" } }, required: [] } });
    const next = manifest({
      version: "2.0.0",
      input_schema: {
        type: "object",
        properties: { msg: { type: "string" }, data: { type: "string" } },
        required: ["data"],
      },
    });

    const diff = diffWorkflowNodeManifests(old, next);

    expect(diff.breaking).toBe(true);
    expect(diff.breakingChanges.some((e) => e.includes("new required input") && e.includes("data"))).toBe(true);
  });

  it("breaking with major bump has no version error", () => {
    const old = manifest({ output_schema: { type: "object", properties: { result: { type: "string" } } } });
    const next = manifest({ version: "2.0.0", output_schema: { type: "object", properties: {} } });

    const diff = diffWorkflowNodeManifests(old, next);

    expect(diff.breaking).toBe(true);
    expect(diff.errors.some((e) => e.includes("MAJOR"))).toBe(false);
  });
});

describe("non-breaking classification", () => {
  it("new optional input is not breaking", () => {
    const old = manifest();
    const next = manifest({
      version: "1.1.0",
      input_schema: { type: "object", properties: { opt: { type: "string" } }, required: [] },
    });

    const diff = diffWorkflowNodeManifests(old, next);

    expect(diff.breaking).toBe(false);
    expect(diff.nonBreakingChanges.some((e) => e.includes("new optional input") && e.includes("opt"))).toBe(true);
    expect(diff.breakingChanges).toEqual([]);
  });

  it("new output is not breaking", () => {
    const old = manifest();
    const next = manifest({ version: "1.1.0", output_schema: { type: "object", properties: { extra: { type: "string" } } } });

    const diff = diffWorkflowNodeManifests(old, next);

    expect(diff.breaking).toBe(false);
    expect(diff.nonBreakingChanges.some((e) => e.includes("new output") && e.includes("extra"))).toBe(true);
  });

  it("metadata-only change is not breaking", () => {
    const old = manifest({ name: "Old Title" });
    const next = manifest({ version: "1.0.1", name: "New Title" });

    const diff = diffWorkflowNodeManifests(old, next);

    expect(diff.breaking).toBe(false);
    expect(diff.nonBreakingChanges.some((e) => e.includes("metadata") && e.includes("name"))).toBe(true);
  });
});

describe("version rules", () => {
  it("same version with change is error", () => {
    const diff = diffWorkflowNodeManifests(manifest({ name: "Old" }), manifest({ name: "New" }));

    expect(diff.breaking).toBe(false);
    expect(diff.errors.some((e) => e.includes("same version"))).toBe(true);
  });

  it("same version identical is clean", () => {
    const diff = diffWorkflowNodeManifests(manifest(), manifest());

    expect(diff.breaking).toBe(false);
    expect(diff.breakingChanges).toEqual([]);
    expect(diff.nonBreakingChanges).toEqual([]);
    expect(diff.errors).toEqual([]);
  });

  it("breaking with minor bump is error", () => {
    const old = manifest({ output_schema: { type: "object", properties: { result: { type: "string" } } } });
    const next = manifest({ version: "1.1.0", output_schema: { type: "object", properties: {} } });

    const diff = diffWorkflowNodeManifests(old, next);

    expect(diff.breaking).toBe(true);
    expect(diff.errors.some((e) => e.includes("MAJOR version bump"))).toBe(true);
  });

  it("version bump classification", () => {
    expect(diffWorkflowNodeManifests(manifest(), manifest({ version: "2.0.0" })).versionBump).toBe("major");
    expect(diffWorkflowNodeManifests(manifest(), manifest({ version: "1.1.0" })).versionBump).toBe("minor");
    expect(diffWorkflowNodeManifests(manifest(), manifest({ version: "1.0.1" })).versionBump).toBe("patch");
    expect(diffWorkflowNodeManifests(manifest(), manifest()).versionBump).toBeNull();
  });

  it("versions recorded on result", () => {
    const diff = diffWorkflowNodeManifests(manifest(), manifest({ version: "1.1.0" }));

    expect(diff.oldVersion).toBe("1.0.0");
    expect(diff.newVersion).toBe("1.1.0");
  });
});

describe("error cases", () => {
  it("name mismatch is error", () => {
    const diff = diffWorkflowNodeManifests(manifest({ slug: "old-node" }), manifest({ slug: "new-node", version: "2.0.0" }));

    expect(diff.errors.some((e) => e.includes("slug mismatch"))).toBe(true);
  });

  it("missing version is error", () => {
    const diff = diffWorkflowNodeManifests({ slug: "test-node", input_schema: {} }, manifest({ version: "1.1.0" }));

    expect(diff.errors.some((e) => e.includes("version"))).toBe(true);
  });

  it("non-strict version is error", () => {
    const diff = diffWorkflowNodeManifests(manifest({ version: "1.0" }), manifest({ version: "1.1" }));

    expect(diff.errors.some((e) => e.includes("MAJOR.MINOR.PATCH"))).toBe(true);
  });

  it("non-object input throws TypeError", () => {
    expect(() => diffWorkflowNodeManifests("not an object", manifest())).toThrow(TypeError);
  });
});

// #357 upgrade safety: adopting x-input-type / x-allowed is an annotation, not a breaking change.
describe("x-input-type and x-allowed are annotations", () => {
  const old = manifest({
    input_schema: { type: "object", properties: { confidence: { type: "number", exclusiveMinimum: 0, maximum: 1 } } },
  });
  const adopted = (version: string, confidence: Record<string, unknown> = {}) =>
    manifest({
      version,
      input_schema: {
        type: "object",
        properties: { confidence: { type: "number", exclusiveMinimum: 0, maximum: 1, "x-input-type": "NUMBER", "x-allowed": { GT: 0, LTE: 1 }, ...confidence } },
      },
    });

  it("adopting both keys is not breaking", () => {
    const diff = diffWorkflowNodeManifests(old, adopted("1.1.0"));
    expect(diff.breaking).toBe(false);
    expect(diff.errors).toEqual([]);
    expect([...diff.nonBreakingChanges].sort()).toEqual([
      "input 'confidence': x-allowed changed",
      "input 'confidence': x-input-type changed",
    ]);
  });

  it("adopting the keys needs a version bump", () => {
    const diff = diffWorkflowNodeManifests(old, adopted("1.0.0"));
    expect(diff.breaking).toBe(false);
    expect(diff.errors.some((error) => error.includes("same version"))).toBe(true);
  });

  it("a real bound change is still caught", () => {
    const tightened = diffWorkflowNodeManifests(old, adopted("1.1.0", { exclusiveMinimum: 1, "x-allowed": { GT: 1, LTE: 1 } }));
    expect(tightened.breaking).toBe(true);
    expect(tightened.breakingChanges.some((change) => change.includes("minimum changed"))).toBe(true);
    const loosened = diffWorkflowNodeManifests(old, adopted("1.1.0", { maximum: 2, "x-allowed": { GT: 0, LTE: 2 } }));
    expect(loosened.breaking).toBe(false);
    expect(loosened.nonBreakingChanges.some((change) => change.includes("maximum changed"))).toBe(true);
  });
});
