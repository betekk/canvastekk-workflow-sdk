import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";

import { workflowDefinitionMinimumBump as rootMinimumBump } from "../src/index.js";
import { workflowDefinitionMinimumBump } from "../src/workflow-inputs.js";
import { minimumBumpCases } from "./workflow-minimum-bump-cases.js";

describe("workflowDefinitionMinimumBump", () => {
  it("re-exports the classifier from the SDK root", () => {
    expect(rootMinimumBump).toBe(workflowDefinitionMinimumBump);
  });

  it("uses byte-identical vectors to Python", () => {
    const python = readFileSync(new URL("../../python/canvastekk_workflow_sdk/data/schemas/workflow-input-types/vectors/minimum-bump.json", import.meta.url));
    const copy = readFileSync(new URL("../src/workflow-input-minimum-bump-vectors.json", import.meta.url));
    expect(copy.equals(python)).toBe(true);
    expect(minimumBumpCases.length).toBeGreaterThan(40);
  });

  for (const testCase of minimumBumpCases) {
    it(testCase.name, () => {
      const result = workflowDefinitionMinimumBump(testCase.previous, testCase.following);
      expect(JSON.stringify(result)).toBe(JSON.stringify(testCase.expected));
      if (result.bump !== "none") {
        expect(result.reasons.length).toBeGreaterThan(0);
        expect(result.reasons.every(({ input }) => Boolean(input))).toBe(true);
      }
    });
  }
});
