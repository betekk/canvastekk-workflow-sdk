/**
 * The IFC federation artifact schemas and their shared header (#372, epic betekk/canvastekk-tracker#4429).
 *
 * Federation nodes hand each other files that any consumer must understand without knowing which node
 * wrote them: which schema a file follows, which files went into it and in which coordinate frame it is
 * expressed. Every artifact therefore carries the same self-describing header and the same unit-keyed
 * output. The schemas live in `schemas/federation/`; this module embeds byte-identical JSON copies of
 * them, and `canonicalJson` writes the files.
 *
 * This module reads them. It validates the shared header on its own, validates a whole artifact and
 * reads one from a file. A schema states most of the contract; the rules a schema cannot state are
 * checked here, in the same order and with the same paths as the Python SDK's `federation.py`:
 *
 * - header: files are in priority order with no file listed twice, there is one alignment per file, and
 *   a file has an alignment exactly when it is not excluded;
 * - units: they rise by `unit_id` with none repeated, and each unit's `step` and file indexes agree
 *   with its `unit_id` and the header (the schema already ties `scope` to `unit_id`);
 * - merge plan: a copy is renamed exactly when it has a new GlobalId, and an excluded file has no
 *   decision;
 * - reconciliation: every GlobalId of the built model belongs to one source copy, so a
 *   `model_global_id` listed twice is refused;
 * - clash: each element's source priority agrees with the unit's file pair.
 *
 * The merge plan judges nothing and neither does this module: a refused file is one that breaks its own
 * contract, never one whose content is unwelcome.
 */

import { readFileSync } from "node:fs";
import AjvModule from "ajv";
import type { ValidateFunction } from "ajv";
import headerSchema from "./federation-header-1.0.0.json" with { type: "json" };
import clashSchema from "./federation-ifc.clash-1.0.0.json" with { type: "json" };
import elementIndexSchema from "./federation-ifc.element_index-1.0.0.json" with { type: "json" };
import geometryDiffSchema from "./federation-ifc.geometry_diff-1.0.0.json" with { type: "json" };
import identityMatchesSchema from "./federation-ifc.identity_matches-1.0.0.json" with { type: "json" };
import mergePlanSchema from "./federation-ifc.merge_plan-1.0.0.json" with { type: "json" };
import preflightSchema from "./federation-ifc.preflight-1.0.0.json" with { type: "json" };
import propertyDiffSchema from "./federation-ifc.property_diff-1.0.0.json" with { type: "json" };
import reconciliationSchema from "./federation-ifc.reconciliation-1.0.0.json" with { type: "json" };

const Ajv = AjvModule.default ?? AjvModule;

/** Version of the shared header this SDK ships. */
export const FEDERATION_HEADER_VERSION = "1.0.0";

/** Every header version this SDK ships. */
export const FEDERATION_HEADER_VERSIONS: readonly string[] = [FEDERATION_HEADER_VERSION];

/** Version of every federation artifact schema this SDK ships. */
export const FEDERATION_SCHEMA_VERSION = "1.0.0";

/** Label of the readiness facts of each file and of each file pair. */
export const IFC_PREFLIGHT_SCHEMA = "ifc.preflight";

/** Label of the identity facts: GlobalId groups, coincident pairs, offsets between files. */
export const IFC_IDENTITY_MATCHES_SCHEMA = "ifc.identity_matches";

/** Label of the merge plan, the decision record the consolidated model is built from. */
export const IFC_MERGE_PLAN_SCHEMA = "ifc.merge_plan";

/** Label of the property differences between copies of a GlobalId. */
export const IFC_PROPERTY_DIFF_SCHEMA = "ifc.property_diff";

/** Label of the geometry comparisons between copies of a GlobalId. */
export const IFC_GEOMETRY_DIFF_SCHEMA = "ifc.geometry_diff";

/** Label of the tiled hard clash facts with source attribution for both elements. */
export const IFC_CLASH_SCHEMA = "ifc.clash";

/** Label of the per-file GlobalId inventory and physical-element facts. */
export const IFC_ELEMENT_INDEX_SCHEMA = "ifc.element_index";

/** Label of the reconciliation of a consolidated model built from a merge plan. */
export const IFC_RECONCILIATION_SCHEMA = "ifc.reconciliation";

/** Every federation artifact schema, with the versions this SDK ships for it. */
export const FEDERATION_SCHEMAS: Readonly<Record<string, readonly string[]>> = Object.freeze({
  [IFC_PREFLIGHT_SCHEMA]: Object.freeze([FEDERATION_SCHEMA_VERSION]),
  [IFC_IDENTITY_MATCHES_SCHEMA]: Object.freeze([FEDERATION_SCHEMA_VERSION]),
  [IFC_MERGE_PLAN_SCHEMA]: Object.freeze([FEDERATION_SCHEMA_VERSION]),
  [IFC_PROPERTY_DIFF_SCHEMA]: Object.freeze([FEDERATION_SCHEMA_VERSION]),
  [IFC_GEOMETRY_DIFF_SCHEMA]: Object.freeze([FEDERATION_SCHEMA_VERSION]),
  [IFC_CLASH_SCHEMA]: Object.freeze([FEDERATION_SCHEMA_VERSION]),
  [IFC_ELEMENT_INDEX_SCHEMA]: Object.freeze([FEDERATION_SCHEMA_VERSION]),
  [IFC_RECONCILIATION_SCHEMA]: Object.freeze([FEDERATION_SCHEMA_VERSION]),
});

/** `alignment_reason` of a file that is kept out because its georeferencing does not align. */
export const EXCLUDED_ALIGNMENT_REASON = "crs_mismatch";

/** `action` of a merge-plan decision that gives a copy a new GlobalId. */
export const RENAME_ACTION = "rename";

/** The shared header file: the header definition and the other shared definitions every artifact embeds. */
export const FEDERATION_HEADER_SCHEMA_1_0_0: Readonly<Record<string, unknown>> = headerSchema;

/** The `ifc.preflight` 1.0.0 artifact schema. */
export const IFC_PREFLIGHT_SCHEMA_1_0_0: Readonly<Record<string, unknown>> = preflightSchema;

/** The `ifc.identity_matches` 1.0.0 artifact schema. */
export const IFC_IDENTITY_MATCHES_SCHEMA_1_0_0: Readonly<Record<string, unknown>> = identityMatchesSchema;

/** The `ifc.merge_plan` 1.0.0 artifact schema. */
export const IFC_MERGE_PLAN_SCHEMA_1_0_0: Readonly<Record<string, unknown>> = mergePlanSchema;

/** The `ifc.property_diff` 1.0.0 artifact schema. */
export const IFC_PROPERTY_DIFF_SCHEMA_1_0_0: Readonly<Record<string, unknown>> = propertyDiffSchema;

/** The `ifc.geometry_diff` 1.0.0 artifact schema. */
export const IFC_GEOMETRY_DIFF_SCHEMA_1_0_0: Readonly<Record<string, unknown>> = geometryDiffSchema;

/** The `ifc.clash` 1.0.0 artifact schema. */
export const IFC_CLASH_SCHEMA_1_0_0: Readonly<Record<string, unknown>> = clashSchema;

/** The `ifc.element_index` 1.0.0 artifact schema. */
export const IFC_ELEMENT_INDEX_SCHEMA_1_0_0: Readonly<Record<string, unknown>> = elementIndexSchema;

/** The `ifc.reconciliation` 1.0.0 artifact schema. */
export const IFC_RECONCILIATION_SCHEMA_1_0_0: Readonly<Record<string, unknown>> = reconciliationSchema;

/** One uploaded file and its position in the priority order. */
export interface FederationFile {
  priority: number;
  file_id: number | string;
  sha256: string;
}

/** A rigid transform into the run frame: a point p becomes rotation times p plus translation_m. */
export interface FederationAlignment {
  rotation: number[][];
  translation_m: number[];
}

/** How one file maps into the run frame. */
export interface FederationFileAlignment {
  unit_scale: number;
  crs: string | null;
  alignment: FederationAlignment | null;
  alignment_reason: "run_frame" | "georeferenced" | "shared_frame" | "transform_input" | "crs_mismatch";
}

/** The run frame: the one coordinate frame every comparison uses. */
export interface FederationFrame {
  length_unit: "m";
  origin_m: number[];
  crs: string | null;
  files: FederationFileAlignment[];
}

/** The self-describing header every federation artifact carries. */
export interface FederationHeader {
  schema: string;
  schema_version: string;
  files: FederationFile[];
  frame: FederationFrame;
}

/** The envelope of a unit record; each artifact adds its own facts. */
export interface FederationUnit {
  unit_id: string;
  step: number;
  scope: "file" | "within" | "across";
}

/** A federation artifact: the shared header and the output keyed by unit of work. */
export interface FederationDocument {
  header: FederationHeader;
  units: FederationUnit[];
}

interface MergePlanDecision {
  global_id: string;
  priority: number;
  step_id: number;
  action: string;
  reason: string;
  new_global_id?: string;
}

interface MergePlanUnit {
  scope: string;
  step: number;
  decisions: MergePlanDecision[];
  merge_blockers: unknown[];
}

interface ReconciliationCopy {
  model_global_id?: string;
}

interface ReconciliationUnit {
  copies: ReconciliationCopy[];
}

interface ClashUnit extends FederationUnit {
  clashes: { elements: { priority: number }[] }[];
}

/**
 * A federation header or artifact is not valid; `path` names the first problem (`"(root)"` when the
 * document itself is the problem).
 */
export class FederationSchemaError extends Error {
  readonly path: string | null;

  constructor(message: string, path: string | null = null) {
    super(message);
    this.name = "FederationSchemaError";
    this.path = path;
  }
}

type Kind = "header" | "schema";

/** The embedded schema file of every header and artifact version this SDK ships, by `label/version`. */
const EMBEDDED: Readonly<Record<string, Readonly<Record<string, unknown>>>> = Object.freeze({
  [`header/${FEDERATION_HEADER_VERSION}`]: FEDERATION_HEADER_SCHEMA_1_0_0,
  [`${IFC_PREFLIGHT_SCHEMA}/${FEDERATION_SCHEMA_VERSION}`]: IFC_PREFLIGHT_SCHEMA_1_0_0,
  [`${IFC_IDENTITY_MATCHES_SCHEMA}/${FEDERATION_SCHEMA_VERSION}`]: IFC_IDENTITY_MATCHES_SCHEMA_1_0_0,
  [`${IFC_MERGE_PLAN_SCHEMA}/${FEDERATION_SCHEMA_VERSION}`]: IFC_MERGE_PLAN_SCHEMA_1_0_0,
  [`${IFC_PROPERTY_DIFF_SCHEMA}/${FEDERATION_SCHEMA_VERSION}`]: IFC_PROPERTY_DIFF_SCHEMA_1_0_0,
  [`${IFC_GEOMETRY_DIFF_SCHEMA}/${FEDERATION_SCHEMA_VERSION}`]: IFC_GEOMETRY_DIFF_SCHEMA_1_0_0,
  [`${IFC_CLASH_SCHEMA}/${FEDERATION_SCHEMA_VERSION}`]: IFC_CLASH_SCHEMA_1_0_0,
  [`${IFC_ELEMENT_INDEX_SCHEMA}/${FEDERATION_SCHEMA_VERSION}`]: IFC_ELEMENT_INDEX_SCHEMA_1_0_0,
  [`${IFC_RECONCILIATION_SCHEMA}/${FEDERATION_SCHEMA_VERSION}`]: IFC_RECONCILIATION_SCHEMA_1_0_0,
});

const compiled = new Map<string, ValidateFunction>();

function checkSupported(kind: Kind, label: string, version: string): void {
  const versions = kind === "header" ? FEDERATION_HEADER_VERSIONS : FEDERATION_SCHEMAS[label];
  if (versions === undefined) throw new FederationSchemaError(`Unsupported federation schema '${label}'`);
  if (!versions.includes(version)) {
    throw new FederationSchemaError(`Unsupported federation ${kind} version '${version}' for '${label}'`);
  }
}

/** The compiled validator of a shipped version; `$id` is dropped so instances of Ajv do not share schemas. */
function validator(kind: Kind, label: string, version: string): ValidateFunction {
  checkSupported(kind, label, version);
  const key = `${label}/${version}`;
  let validate = compiled.get(key);
  if (!validate) {
    const embedded = EMBEDDED[key];
    if (!embedded) throw new Error(`federation schema ${key} is listed as shipped but has no embedded file`);
    const schema = structuredClone(embedded) as Record<string, unknown>;
    delete schema.$id;
    validate = new Ajv({ allErrors: true, strict: false }).compile(schema);
    compiled.set(key, validate);
  }
  return validate;
}

function errorPath(error: { instancePath: string; keyword: string; params: Record<string, unknown> }): string {
  const steps = error.instancePath.split("/").filter((step) => step !== "");
  if (error.keyword === "additionalProperties") steps.push(String(error.params.additionalProperty));
  if (error.keyword === "required") steps.push(String(error.params.missingProperty));
  return steps.join("/");
}

function compareText(left: string, right: string): number {
  return left < right ? -1 : left > right ? 1 : 0;
}

/** The first schema error by path, the way the Python SDK's `jsonschema` sorts them. */
function firstError(errors: ValidateFunction["errors"], what: string): FederationSchemaError {
  const first = (errors ?? [])
    .filter((error) => error.keyword !== "if") // an "if" error only repeats that its "then" branch failed
    .sort((a, b) => compareText(errorPath(a), errorPath(b)))[0];
  if (!first) return new FederationSchemaError(`${what} is invalid`, null);
  const path = errorPath(first) || "(root)"; // the document itself: the same path the Python SDK reports
  return new FederationSchemaError(`${what} is invalid at ${path}: ${first.message}`, path);
}

function refuse(what: string, path: string, message: string): FederationSchemaError {
  return new FederationSchemaError(`${what} is invalid at ${path}: ${message}`, path);
}

function named(value: unknown): string {
  return String(JSON.stringify(value)); // the same text as the Python SDK's messages
}

function checkHeader(header: FederationHeader): void {
  const what = "federation header";
  const seen = new Set<unknown>();
  header.files.forEach((entry, index) => {
    if (entry.priority !== index) {
      throw refuse(what, `header/files/${index}/priority`, `files are in priority order; entry ${index} has priority ${entry.priority}`);
    }
    if (seen.has(entry.file_id)) throw refuse(what, `header/files/${index}/file_id`, `file_id ${named(entry.file_id)} is listed twice`);
    seen.add(entry.file_id);
  });
  const alignments = header.frame.files;
  if (alignments.length !== header.files.length) {
    throw refuse(what, "header/frame/files", `one alignment per file, in priority order; ${alignments.length} entries for ${header.files.length} files`);
  }
  alignments.forEach((entry, index) => {
    const excluded = entry.alignment_reason === EXCLUDED_ALIGNMENT_REASON;
    if (excluded && entry.alignment !== null) {
      throw refuse(what, `header/frame/files/${index}/alignment`, `a file with alignment_reason ${EXCLUDED_ALIGNMENT_REASON} has no alignment`);
    }
    if (!excluded && entry.alignment === null) {
      throw refuse(what, `header/frame/files/${index}/alignment`, `a file with alignment_reason ${entry.alignment_reason} has an alignment`);
    }
  });
}

/**
 * The unit id grammar, read from the embedded schema so the two cannot drift.
 * Capture groups: file index, step index, earlier file.
 */
const UNIT_ID = new RegExp(
  String((FEDERATION_HEADER_SCHEMA_1_0_0.definitions as Record<string, { pattern: string }>).unit_id.pattern),
);

function checkUnits(document: FederationDocument): void {
  const what = "federation document";
  const fileCount = document.header.files.length;
  const isClash = document.header.schema === IFC_CLASH_SCHEMA;
  let previous: string | null = null;
  document.units.forEach((unit, index) => {
    const unitId = unit.unit_id;
    const step = unit.step;
    const match = UNIT_ID.exec(unitId);
    if (!match) throw refuse(what, `units/${index}/unit_id`, `${named(unitId)} is not a unit id`);
    const fileIndex = match[2] as string | undefined;
    const against = match[5] as string | undefined;
    const stepIndex = Number(fileIndex ?? match[3]);
    if (stepIndex >= fileCount) {
      throw refuse(what, `units/${index}/unit_id`, `names file ${stepIndex}, which is not in header.files (${fileCount} files)`);
    }
    if (step !== stepIndex) throw refuse(what, `units/${index}/step`, `step is ${step} but unit_id ${unitId} belongs to step ${stepIndex}`);
    if (against !== undefined && Number(against) >= stepIndex) {
      throw refuse(what, `units/${index}/unit_id`, `across unit ${unitId} names file ${against}, which is not earlier than step ${stepIndex}`);
    }
    if (previous !== null && unitId <= previous) {
      throw refuse(what, `units/${index}/unit_id`, `unit_id values rise from record to record; got ${unitId} after ${previous}`);
    }
    previous = unitId;
    if (isClash) {
      const earlier = against === undefined ? stepIndex : Number(against);
      checkClashSources(unit as ClashUnit, index, [earlier, stepIndex]);
    }
  });
}

/** Require the two source priorities to match the tile's validated file pair. */
function checkClashSources(unit: ClashUnit, unitIndex: number, expected: readonly [number, number]): void {
  unit.clashes.forEach((clash, clashIndex) => {
    clash.elements.forEach((element, elementIndex) => {
      const priority = expected[elementIndex];
      if (element.priority !== priority) {
        throw refuse(
          "federation document",
          `units/${unitIndex}/clashes/${clashIndex}/elements/${elementIndex}/priority`,
          `element must come from file ${priority} in unit ${unit.unit_id}, got file ${element.priority}`,
        );
      }
    });
  });
}

function checkMergePlan(document: FederationDocument): void {
  const what = "federation document";
  const units = document.units as unknown as MergePlanUnit[]; // the schema has checked the merge-plan shape
  const excluded = new Set(
    units.filter((unit) => unit.scope === "file" && unit.merge_blockers.length > 0).map((unit) => unit.step),
  );
  units.forEach((unit, unitIndex) => {
    unit.decisions.forEach((decision, decisionIndex) => {
      const where = `units/${unitIndex}/decisions/${decisionIndex}`;
      if ((decision.action === RENAME_ACTION) !== Object.hasOwn(decision, "new_global_id")) {
        throw refuse(what, `${where}/new_global_id`, `a copy with action ${RENAME_ACTION} has new_global_id, and only such a copy has one`);
      }
      if (excluded.has(decision.priority)) {
        throw refuse(what, `${where}/priority`, `file ${decision.priority} is excluded by its merge_blockers, so none of its copies enter the plan`);
      }
    });
  });
}

/**
 * The reconciliation rule the schema cannot state: a GlobalId of the built model belongs to one
 * source copy.
 */
function checkReconciliation(document: FederationDocument): void {
  const what = "federation document";
  const seen = new Set<string>();
  const units = document.units as unknown as ReconciliationUnit[]; // the schema has checked the reconciliation shape
  units.forEach((unit, unitIndex) => {
    unit.copies.forEach((copy, copyIndex) => {
      const modelGlobalId = copy.model_global_id;
      if (modelGlobalId === undefined) return;
      if (seen.has(modelGlobalId)) {
        throw refuse(
          what,
          `units/${unitIndex}/copies/${copyIndex}/model_global_id`,
          `model_global_id ${named(modelGlobalId)} is listed twice; every GlobalId in the built model belongs to one source copy`,
        );
      }
      seen.add(modelGlobalId);
    });
  });
}

/**
 * Check the shared header of a federation artifact against its schema, then the rules a schema cannot state.
 *
 * The extra rules: files are in priority order with no file listed twice, there is one alignment per
 * file, and a file has an alignment exactly when it is not excluded.
 *
 * @param header The `header` member of a federation artifact.
 * @param version The header version to check against.
 * @throws {FederationSchemaError} If the version is not shipped, or naming the first problem found, by path
 */
export function validateFederationHeader(header: unknown, version: string = FEDERATION_HEADER_VERSION): void {
  const validate = validator("header", "header", version);
  if (!validate({ header })) throw firstError(validate.errors, "federation header");
  checkHeader(header as FederationHeader);
}

/**
 * Check a federation artifact against its schema, the shared header and the rules a schema cannot state.
 *
 * The schema pins the artifact's label and version, so a document that names another artifact is
 * refused at `header/schema`. The extra rules are those of `validateFederationHeader`, the unit rules
 * (units rise by `unit_id`; each unit's `step` and file indexes agree with its `unit_id` and the header),
 * for the merge plan that a copy is renamed exactly when it has a new GlobalId and that an excluded
 * file has no decision, for the reconciliation that a GlobalId of the built model is listed once,
 * and for a clash that both sources match the unit's file pair.
 *
 * @param document The parsed artifact.
 * @param schema The artifact's label, a key of `FEDERATION_SCHEMAS`.
 * @param version The schema version to check against.
 * @throws {FederationSchemaError} If the label or version is not shipped, or naming the first problem found, by path
 */
export function validateFederationDocument(
  document: unknown,
  schema: string,
  version: string = FEDERATION_SCHEMA_VERSION,
): void {
  const validate = validator("schema", schema, version);
  if (!validate(document)) throw firstError(validate.errors, `${schema} document`);
  const typed = document as FederationDocument;
  checkHeader(typed.header);
  checkUnits(typed);
  if (schema === IFC_MERGE_PLAN_SCHEMA) checkMergePlan(typed);
  if (schema === IFC_RECONCILIATION_SCHEMA) checkReconciliation(typed);
}

/**
 * Read a federation artifact from a JSON file and validate it.
 *
 * @param path The file to read: a path, a `Buffer` or a `URL`.
 * @param schema The artifact's label, a key of `FEDERATION_SCHEMAS`.
 * @param version The schema version to check against.
 * @returns The parsed artifact.
 * @throws {FederationSchemaError} If the label or version is not shipped, the file is not JSON, or the
 *   artifact is invalid, naming the first problem found, by path
 */
export function readFederationDocument(
  path: string | Buffer | URL,
  schema: string,
  version: string = FEDERATION_SCHEMA_VERSION,
): FederationDocument {
  checkSupported("schema", schema, version); // before the file is read, as the Python SDK does
  const text = readFileSync(path, "utf8"); // a missing file is a file error, not a schema error
  let document: unknown;
  try {
    document = JSON.parse(text);
  } catch (error) {
    throw new FederationSchemaError(`${String(path)} is not JSON: ${(error as Error).message}`);
  }
  validateFederationDocument(document, schema, version);
  return document as FederationDocument;
}
