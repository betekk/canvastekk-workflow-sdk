import { readFileSync } from "node:fs";
import AjvModule from "ajv";
import { describe, expect, it } from "vitest";
import {
  loadPhotoAssessmentExamples,
  loadPhotoAssessmentOutputSchema,
  PhotoAssessmentError,
  readPhotoAssessmentOutput,
} from "../src/photo-assessment.js";

const Ajv = AjvModule.default ?? AjvModule;
const canonical = new URL("../../schemas/workflow-output/assessment/", import.meta.url);
const load = (name: string): unknown => JSON.parse(readFileSync(new URL(name, canonical), "utf8"));
const examples = load("examples.json") as Record<string, unknown>;
const invalid = load("invalid.json") as {
  name: string;
  base: string;
  path: [ ...(string | number)[], string | number ];
  value: unknown;
  error?: string;
}[];

describe("HS photo assessment output", () => {
  it("publishes the canonical schema and fixture values", () => {
    expect(loadPhotoAssessmentOutputSchema()).toEqual(load("1.0.0.json"));
    expect(loadPhotoAssessmentExamples()).toEqual(examples);
  });

  it.each(Object.entries(examples))("reads %s as node output and an embedded assessment", (name, example) => {
    const output = loadPhotoAssessmentExamples()[name];
    const schema = loadPhotoAssessmentOutputSchema();
    const ajv = new Ajv();
    const checkOutput = ajv.compile(schema);
    const checkAssessment = ajv.compile((schema.properties as Record<string, object>).assessment);
    expect(checkOutput(output)).toBe(true);
    expect(checkAssessment(output.assessment)).toBe(true);
    expect(readPhotoAssessmentOutput(output)).toEqual(example);
  });

  it.each(invalid)("rejects $name", ({ base, path, value, error }) => {
    const output = loadPhotoAssessmentExamples()[base];
    const parent = path.slice(0, -1).reduce<unknown>(
      (container, key) => (container as Record<string | number, unknown>)[key], output,
    );
    (parent as Record<string | number, unknown>)[path.at(-1)!] = value;
    expect(() => readPhotoAssessmentOutput(output)).toThrow(
      expect.objectContaining({ name: PhotoAssessmentError.name, message: expect.stringContaining(error ?? "Invalid photo assessment") }),
    );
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
