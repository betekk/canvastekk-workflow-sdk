import { readFileSync } from "node:fs";
import AjvModule from "ajv";
import { describe, expect, it } from "vitest";
import {
  PHOTO_ASSESSMENT_VERSION,
  loadPhotoAssessmentEnvelopeExamples,
  loadPhotoAssessmentExamples,
  loadPhotoAssessmentOutputSchema,
  PhotoAssessmentError,
  readPhotoAssessmentEnvelope,
  readPhotoAssessmentOutput,
} from "../src/photo-assessment.js";
import type { PhotoAssessmentEnvelope, PhotoAssessmentOutput } from "../src/photo-assessment.js";

const Ajv = AjvModule.default ?? AjvModule;
const canonical = new URL("../../schemas/workflow-output/assessment/", import.meta.url);
const load = (name: string): unknown => JSON.parse(readFileSync(new URL(name, canonical), "utf8"));
const examples = load("examples.json") as Record<string, PhotoAssessmentEnvelope>;
type Wire = "legacy" | "nested";
const invalid = load("invalid.json") as {
  name: string;
  base: string;
  wire?: Wire;
  path: [ ...(string | number)[], string | number ];
  value: unknown;
  error?: string;
}[];

const legacyExample = (output: PhotoAssessmentEnvelope): PhotoAssessmentOutput => ({
  assessment: { schema_version: PHOTO_ASSESSMENT_VERSION, ...output.assessment.v1 },
});
const invalidWires = invalid.flatMap((testCase) =>
  (testCase.wire ? [testCase.wire] : ["nested", "legacy"]).map((wire) => ({
    ...testCase, onWire: wire, legacy: wire === "legacy",
  })),
);

describe("HS photo assessment output", () => {
  it("publishes the canonical schema and fixture values", () => {
    expect(loadPhotoAssessmentOutputSchema()).toEqual(load("1.0.0.json"));
    expect(loadPhotoAssessmentEnvelopeExamples()).toEqual(examples);
    const legacy = Object.fromEntries(Object.entries(examples).map(([name, value]) => [name, legacyExample(value)]));
    expect(loadPhotoAssessmentExamples()).toEqual(legacy);
  });

  it.each(Object.entries(examples))("reads %s as node output and an embedded assessment", (name, example) => {
    const output = loadPhotoAssessmentEnvelopeExamples()[name];
    const legacy = legacyExample(output);
    const schema = loadPhotoAssessmentOutputSchema();
    const ajv = new Ajv();
    const checkOutput = ajv.compile(schema);
    const checkAssessment = ajv.compile((schema.properties as Record<string, object>).assessment);
    expect(checkOutput(output)).toBe(true);
    expect(checkAssessment(output.assessment)).toBe(true);
    expect(checkOutput(legacy)).toBe(false);
    expect(readPhotoAssessmentEnvelope(output)).toBe(output);
    expect(readPhotoAssessmentEnvelope(legacy)).toEqual(example);
    expect(readPhotoAssessmentOutput(legacy)).toBe(legacy);
    expect(readPhotoAssessmentOutput(output)).toEqual(legacy);
  });

  it.each(invalidWires)("rejects $name on the $onWire wire", ({ base, path, wire, legacy, value, error }) => {
    const nested = structuredClone(examples[base]);
    const output = legacy ? legacyExample(nested) : nested;
    const keys = legacy || wire ? path : ["assessment", "v1", ...path.slice(1)];
    const parent = keys.slice(0, -1).reduce<unknown>(
      (container, key) => (container as Record<string | number, unknown>)[key], output,
    );
    (parent as Record<string | number, unknown>)[keys.at(-1)!] = value;
    for (const reader of [readPhotoAssessmentEnvelope, readPhotoAssessmentOutput]) {
      expect(() => reader(output)).toThrow(
        expect.objectContaining({ name: PhotoAssessmentError.name, message: expect.stringContaining(error ?? "Invalid photo assessment") }),
      );
    }
    if (wire) {
      expect(new Ajv().compile(loadPhotoAssessmentOutputSchema())(output)).toBe(false);
    }
  });

  it("preserves producer-defined check IDs and saved labels", () => {
    const output = loadPhotoAssessmentExamples().b2_single_photo;
    const check = output.assessment.checks[0];
    check.check = "another_check";
    check.label = "A new finding";
    expect(readPhotoAssessmentOutput(output).assessment.checks[0]).toEqual(check);
  });

  it("rejects a non-JSON NaN confidence", () => {
    const output = loadPhotoAssessmentExamples().b2_single_photo;
    output.assessment.subjects[0].confidence = { value: NaN, type: "model_score" };
    expect(() => readPhotoAssessmentOutput(output)).toThrow(PhotoAssessmentError);
  });
});
