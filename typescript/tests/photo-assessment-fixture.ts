import { readPhotoAssessmentOutput } from "../src/photo-assessment.js";
import type { PhotoAssessmentReading } from "../src/photo-assessment.js";

export function checkReadingNarrowing(value: unknown): boolean | null {
  const reading = readPhotoAssessmentOutput(value).assessment.checks[0].readings[0];
  if (reading.status !== "answered") {
    return reading.answer;
  }
  return reading.answer.type === "boolean" ? reading.answer.value : null;
}

const attempted = {
  subject_id: "photo", status: "uncertain", answer: { type: "boolean", value: false }, confidence: null,
} as const;
// @ts-expect-error An inconclusive reading cannot carry an answer.
export const invalid: PhotoAssessmentReading = attempted;
