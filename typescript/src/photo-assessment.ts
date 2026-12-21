/** Typed reader and packaged fixtures for the HS photo workflow output. */

import AjvModule from "ajv";
import type { ValidateFunction } from "ajv";
import schema from "../../schemas/workflow-output/assessment/1.0.0.json" with { type: "json" };
import examples from "../../schemas/workflow-output/assessment/examples.json" with { type: "json" };

const Ajv = AjvModule.default ?? AjvModule;

/** Discriminator retained for v1.30-compatible output. */
export const PHOTO_ASSESSMENT_VERSION = "assessment.v1";

/** Literal version member within the canonical assessment envelope. */
export const PHOTO_ASSESSMENT_VERSION_KEY = "v1";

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

export interface PhotoAssessmentV1 {
  unit_ref?: string;
  model: { provider: string; name: string };
  subjects: PhotoAssessmentSubject[];
  checks: PhotoAssessmentCheck[];
}

export interface PhotoAssessment extends PhotoAssessmentV1 {
  schema_version: typeof PHOTO_ASSESSMENT_VERSION;
}

export interface PhotoAssessmentOutput {
  assessment: PhotoAssessment;
}

export interface PhotoAssessmentVersions {
  [PHOTO_ASSESSMENT_VERSION_KEY]: PhotoAssessmentV1;
}

export interface PhotoAssessmentEnvelope {
  assessment: PhotoAssessmentVersions;
}

/** An invalid or unsupported HS photo assessment output. */
export class PhotoAssessmentError extends Error {
  override name = "PhotoAssessmentError";
}

let validator: ValidateFunction<PhotoAssessmentEnvelope> | undefined;

function buildEnvelopeSchema(): Record<string, unknown> {
  // Reuse the published findings contract; only replace its version field.
  const findings = schema.properties.assessment;
  return {
    ...schema,
    $id: "urn:canvastekk:workflow-output:assessment-envelope:1.0.0",
    title: "HS photo assessment envelope 1.0.0",
    properties: {
      assessment: {
        type: "object",
        additionalProperties: false,
        description: "Versioned photo assessment.",
        required: [PHOTO_ASSESSMENT_VERSION_KEY],
        properties: {
          [PHOTO_ASSESSMENT_VERSION_KEY]: {
            ...findings,
            required: findings.required.filter((key) => key !== "schema_version"),
            properties: Object.fromEntries(Object.entries(findings.properties).filter(([key]) => key !== "schema_version")),
          },
        },
      },
    },
  };
}

const envelopeSchema = buildEnvelopeSchema();

/** Return a fresh copy of the published v1.30 discriminator writer schema. */
export function loadPhotoAssessmentOutputSchema(): Record<string, unknown> {
  return structuredClone(schema);
}

/** Return a fresh Draft 7 writer schema for the literal assessment.v1 envelope. */
export function loadPhotoAssessmentEnvelopeSchema(): Record<string, unknown> {
  return structuredClone(envelopeSchema);
}

/** Validate either wire form and return the canonical envelope; throws PhotoAssessmentError on invalid data. */
export function readPhotoAssessmentEnvelope(value: unknown): PhotoAssessmentEnvelope {
  return read(value).envelope;
}

/** Validate either wire form and retain the v1.30 discriminator return shape. */
export function readPhotoAssessmentOutput(value: unknown): PhotoAssessmentOutput {
  const { envelope, legacy } = read(value);
  return legacy ?? legacyOutput(envelope);
}

function legacyOutput(envelope: PhotoAssessmentEnvelope): PhotoAssessmentOutput {
  return { assessment: { ...envelope.assessment.v1, schema_version: PHOTO_ASSESSMENT_VERSION } };
}

function adaptLegacy(value: unknown): object | undefined {
  if (value === null || typeof value !== "object" || !("assessment" in value) || !Object.hasOwn(value, "assessment")) {
    return undefined;
  }
  const { assessment } = value;
  if (assessment === null || typeof assessment !== "object" || !("schema_version" in assessment)
    || !Object.hasOwn(assessment, "schema_version")) {
    return undefined;
  }
  const { schema_version: version, ...findings } = assessment;
  if (typeof version !== "string") {
    throw new PhotoAssessmentError("Invalid photo assessment schema_version");
  }
  if (version !== PHOTO_ASSESSMENT_VERSION) {
    throw new PhotoAssessmentError("Unsupported photo assessment schema_version");
  }
  // Retain all other keys so a mixed envelope or an extra field still fails.
  return { ...value, assessment: { [PHOTO_ASSESSMENT_VERSION_KEY]: findings } };
}

function read(value: unknown): { envelope: PhotoAssessmentEnvelope; legacy?: PhotoAssessmentOutput } {
  const candidate = adaptLegacy(value) ?? value;
  validator ??= new Ajv({ ownProperties: true }).compile<PhotoAssessmentEnvelope>(envelopeSchema);
  if (!validator(candidate)) {
    const error = validator.errors?.[0];
    throw new PhotoAssessmentError(`Invalid photo assessment output at ${error?.instancePath || "/"} (${error?.keyword})`);
  }
  checkSubjectLinks(candidate.assessment.v1);
  return { envelope: candidate, legacy: candidate === value ? undefined : value as PhotoAssessmentOutput };
}

function checkSubjectLinks(assessment: PhotoAssessmentV1): void {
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

/** Return the bundled pilot examples in the v1.30 reader's return shape. */
export function loadPhotoAssessmentExamples(): Record<string, PhotoAssessmentOutput> {
  return Object.fromEntries(
    Object.entries(loadPhotoAssessmentEnvelopeExamples()).map(([name, envelope]) => [name, legacyOutput(envelope)]),
  );
}

/** Return independent, validated copies of the canonical nested pilot outputs. */
export function loadPhotoAssessmentEnvelopeExamples(): Record<string, PhotoAssessmentEnvelope> {
  return Object.fromEntries(
    Object.entries(examples).map(([name, value]) => [name, readPhotoAssessmentEnvelope(structuredClone(value))]),
  );
}
