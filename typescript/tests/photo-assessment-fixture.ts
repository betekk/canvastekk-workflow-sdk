import { readPhotoAssessmentEnvelope, readPhotoAssessmentOutput } from "../src/photo-assessment.js";
import type { PhotoAssessmentEnvelope, PhotoAssessmentOutput, PhotoAssessmentReading } from "../src/photo-assessment.js";

export function checkReadingNarrowing(value: unknown): boolean | null {
  const envelope: PhotoAssessmentEnvelope = readPhotoAssessmentEnvelope(value);
  const reading = envelope.assessment.v1.checks[0].readings[0];
  if (reading.status !== "answered") {
    return reading.answer;
  }
  return reading.answer.type === "boolean" ? reading.answer.value : null;
}

export function legacyVersion(value: unknown): "assessment.v1" {
  const legacy: PhotoAssessmentOutput = readPhotoAssessmentOutput(value);
  return legacy.assessment.schema_version;
}

export function noDiscriminatorOnNested(value: unknown): unknown {
  // @ts-expect-error The nested envelope has only the version key.
  return readPhotoAssessmentEnvelope(value).assessment.schema_version;
}

const attempted = {
  subject_id: "photo", status: "uncertain", answer: { type: "boolean", value: false }, confidence: null,
} as const;
// @ts-expect-error An inconclusive reading cannot carry an answer.
export const invalid: PhotoAssessmentReading = attempted;
