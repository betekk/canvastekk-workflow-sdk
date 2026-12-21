/** Typed reader and packaged fixtures for the HS photo workflow output. */

import AjvModule from "ajv";
import type { ValidateFunction } from "ajv";
import schema from "../../schemas/workflow-output/assessment/1.0.0.json" with { type: "json" };
import examples from "../../schemas/workflow-output/assessment/examples.json" with { type: "json" };

const Ajv = AjvModule.default ?? AjvModule;

/** Selects the wire contract independently of the SDK release. */
export const PHOTO_ASSESSMENT_VERSION = "assessment.v1";

export interface PhotoAssessmentConfidence {
  value: number;
  type: "probability" | "model_score";
}

export interface PhotoAssessmentSubject {
  subject_id: string;
  classification: "matched" | "wrong_object" | "insufficient_evidence" | "unavailable";
  confidence: PhotoAssessmentConfidence | null;
}

export type PhotoAssessmentAnswer =
  | { type: "boolean"; value: boolean }
  | { type: "number"; value: number }
  | { type: "string"; value: string };

export type PhotoAssessmentReading = {
  subject_id: string;
  confidence: PhotoAssessmentConfidence | null;
} & (
  | { status: "answered"; answer: PhotoAssessmentAnswer }
  | { status: "uncertain" | "not_evaluated"; answer: null }
);

export interface PhotoAssessmentCheck {
  check: string;
  label: string;
  readings: PhotoAssessmentReading[];
}

export interface PhotoAssessment {
  schema_version: typeof PHOTO_ASSESSMENT_VERSION;
  unit_ref?: string;
  model: { provider: string; name: string };
  subjects: PhotoAssessmentSubject[];
  checks: PhotoAssessmentCheck[];
}

export interface PhotoAssessmentOutput {
  assessment: PhotoAssessment;
}

/** An invalid or unsupported HS photo assessment output. */
export class PhotoAssessmentError extends Error {
  override name = "PhotoAssessmentError";
}

let validator: ValidateFunction<PhotoAssessmentOutput> | undefined;

/** Return a fresh Draft 7 schema for use as a workflow node's output_schema. */
export function loadPhotoAssessmentOutputSchema(): Record<string, unknown> {
  return structuredClone(schema);
}

/** Validate a decoded workflow output; throws PhotoAssessmentError on invalid data. */
export function readPhotoAssessmentOutput(value: unknown): PhotoAssessmentOutput {
  const assessment = value && typeof value === "object" && "assessment" in value ? value.assessment : undefined;
  const version = assessment && typeof assessment === "object" && "schema_version" in assessment
    ? assessment.schema_version : undefined;
  if (typeof version === "string" && version !== PHOTO_ASSESSMENT_VERSION) {
    throw new PhotoAssessmentError("Unsupported photo assessment schema_version");
  }
  validator ??= new Ajv({ ownProperties: true }).compile<PhotoAssessmentOutput>(schema);
  if (!validator(value)) {
    const error = validator.errors?.[0];
    throw new PhotoAssessmentError(`Invalid photo assessment output at ${error?.instancePath || "/"} (${error?.keyword})`);
  }
  checkSubjectLinks(value.assessment);
  return value;
}

function checkSubjectLinks(assessment: PhotoAssessment): void {
  const subjects = new Map(assessment.subjects.map((subject) => [subject.subject_id, subject.classification]));
  if (subjects.size !== assessment.subjects.length) {
    throw new PhotoAssessmentError("Duplicate subject_id in assessment.subjects");
  }
  if (new Set(assessment.checks.map((check) => check.check)).size !== assessment.checks.length) {
    throw new PhotoAssessmentError("Duplicate check ID in assessment.checks");
  }
  for (const { readings } of assessment.checks) {
    const ids = new Set(readings.map((reading) => reading.subject_id));
    if (readings.length !== subjects.size || ids.size !== subjects.size || [...ids].some((id) => !subjects.has(id))) {
      throw new PhotoAssessmentError("Each check must have one reading per declared subject_id");
    }
    for (const reading of readings) {
      if (subjects.get(reading.subject_id) !== "matched" && reading.status !== "not_evaluated") {
        throw new PhotoAssessmentError("A subject that did not match must have status not_evaluated");
      }
    }
  }
}

/** Return independent, validated copies of the bundled pilot outputs by name. */
export function loadPhotoAssessmentExamples(): Record<string, PhotoAssessmentOutput> {
  return Object.fromEntries(
    Object.entries(examples).map(([name, value]) => [name, readPhotoAssessmentOutput(structuredClone(value))]),
  );
}
