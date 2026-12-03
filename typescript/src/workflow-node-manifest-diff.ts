/**
 * Manifest diff classification (DA-1955).
 *
 * Compare inputs in the old-to-new direction and outputs in the new-to-old
 * direction. Keep the engine's signals for new required inputs and removed
 * outputs. Unmodeled validation keywords are conservatively breaking.
 */

import { isDeepStrictEqual } from "node:util";

import { ALLOWED_MARK, INPUT_TYPE_MARK } from "./workflow-inputs.js";

/** Result of comparing two node manifests. */
export interface WorkflowNodeManifestDiff {
  breaking: boolean;
  breakingChanges: string[];
  nonBreakingChanges: string[];
  errors: string[];
  oldVersion: string | null;
  newVersion: string | null;
  versionBump: "major" | "minor" | "patch" | null;
}

type JsonObject = Record<string, unknown>;
type Side = "input" | "output";

const HANDLED_KEYS = new Set(["input_schema", "output_schema", "slug", "version", "id", "sdk_version"]);
const JSON_TYPES = new Set(["array", "boolean", "integer", "null", "number", "object", "string"]);
const BOUNDS: Record<string, readonly [sign: number, fallback: number]> = {
  minimum: [1, -Infinity],
  maximum: [-1, Infinity],
  minLength: [1, 0],
  maxLength: [-1, Infinity],
  minItems: [1, 0],
  maxItems: [-1, Infinity],
  minProperties: [1, 0],
  maxProperties: [-1, Infinity],
};
const SCHEMA_FIELDS = new Set([
  "type", "properties", "required", "items", "additionalProperties", "enum", "const",
  "exclusiveMinimum", "exclusiveMaximum", ...Object.keys(BOUNDS),
]);
// #357: x-input-type and x-allowed declare how an input is shown. They only restate the
// standard keywords (workflowInputWarnings checks that they agree), so adopting them on an
// existing node is not a breaking change; a real bound change is still caught through the
// keywords it restates.
const ANNOTATIONS = new Set([
  "title", "description", "default", "examples", "deprecated", "readOnly", "writeOnly", "$comment",
  INPUT_TYPE_MARK, ALLOWED_MARK,
]);

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

export function versionTuple(version: string): [number, number, number] {
  const parts = version.split(".");
  if (parts.length !== 3 || !parts.every((p) => /^\d+$/.test(p))) {
    throw new Error(`version must be strict MAJOR.MINOR.PATCH, got '${version}'`);
  }
  return [Number(parts[0]), Number(parts[1]), Number(parts[2])];
}

export function compareVersionTuples(
  a: [number, number, number],
  b: [number, number, number],
): number {
  for (let i = 0; i < 3; i++) {
    if (a[i] !== b[i]) return a[i] - b[i];
  }
  return 0;
}

function classifyBump(oldVersion: string, newVersion: string): "major" | "minor" | "patch" | null {
  const [oldMajor, oldMinor, oldPatch] = versionTuple(oldVersion);
  const [newMajor, newMinor, newPatch] = versionTuple(newVersion);
  if (newMajor !== oldMajor) return "major";
  if (newMinor !== oldMinor) return "minor";
  if (newPatch !== oldPatch) return "patch";
  return null;
}

function asObject(value: unknown): JsonObject {
  return isRecord(value) ? value : {};
}

function stringSet(value: unknown): Set<string> {
  return Array.isArray(value) ? new Set(value.filter((entry): entry is string => typeof entry === "string")) : new Set();
}

function allowedTypes(schema: JsonObject): Set<string> {
  const kind = schema.type;
  if (kind == null) return JSON_TYPES;
  const allowed = typeof kind === "string" ? new Set([kind]) : stringSet(kind);
  if (allowed.has("number")) allowed.add("integer");
  return allowed;
}

function choices(schema: JsonObject): unknown[] | null {
  const options: unknown[] | null = Array.isArray(schema.enum) ? schema.enum : null;
  if (!Object.hasOwn(schema, "const")) return options;
  const value = schema.const;
  return options === null || options.some((option) => isDeepStrictEqual(value, option)) ? [value] : [];
}

function choicesWithin(values: unknown[] | null, allowed: unknown[] | null): boolean {
  return allowed === null || (
    values !== null && values.every((value) => allowed.some((option) => isDeepStrictEqual(value, option)))
  );
}

function bound(schema: JsonObject, key: string, sign: number, fallback: number): [number, boolean] {
  const raw = schema[key];
  const inclusive = sign * (typeof raw === "number" ? raw : fallback);
  if (key === "minimum" || key === "maximum") {
    const exclusive = schema[key === "minimum" ? "exclusiveMinimum" : "exclusiveMaximum"];
    if (typeof exclusive === "number" && sign * exclusive >= inclusive) {
      return [sign * exclusive, true];
    }
  }
  return [inclusive, false];
}

function compareProperties(old: JsonObject, next: JsonObject, diff: WorkflowNodeManifestDiff, side: Side, path: string): void {
  const oldProps = asObject(old.properties);
  const newProps = asObject(next.properties);
  const oldRequired = stringSet(old.required);
  const newRequired = stringSet(next.required);
  const child = (name: string): string => path ? `${path}.${name}` : name;

  if (side === "input") {
    for (const name of [...newRequired.difference(oldRequired)].sort()) {
      diff.breakingChanges.push(`new required input '${child(name)}'`);
    }
    for (const name of [...oldRequired.difference(newRequired)].sort()) {
      if (Object.hasOwn(newProps, name)) diff.nonBreakingChanges.push(`optional input '${child(name)}'`);
    }
  } else {
    for (const name of [...oldRequired.difference(newRequired)].sort()) {
      if (Object.hasOwn(newProps, name) || !Object.hasOwn(oldProps, name)) {
        diff.breakingChanges.push(`output '${child(name)}' is no longer required`);
      }
    }
    for (const name of [...newRequired.difference(oldRequired)].sort()) {
      if (Object.hasOwn(oldProps, name)) diff.nonBreakingChanges.push(`required output '${child(name)}'`);
    }
  }

  const oldNames = new Set(Object.keys(oldProps));
  const newNames = new Set(Object.keys(newProps));
  for (const name of [...oldNames.difference(newNames)].sort()) {
    diff.breakingChanges.push(`removed ${side} '${child(name)}'`);
  }
  const { additionalProperties: additional = true } = old;
  for (const name of [...newNames.difference(oldNames)].sort()) {
    if (isRecord(additional) || (side === "output" && additional === false) || oldRequired.has(name)) {
      const breakingBefore = diff.breakingChanges.length;
      compareSchema(additional, newProps[name], diff, side, child(name));
      if (diff.breakingChanges.length !== breakingBefore) continue;
    }
    if (side === "output" || !newRequired.has(name)) {
      const label = side === "input" ? "optional input" : "output";
      diff.nonBreakingChanges.push(`new ${label} '${child(name)}'`);
    }
  }
  for (const name of [...oldNames.intersection(newNames)].sort()) {
    compareSchema(oldProps[name], newProps[name], diff, side, child(name));
  }
}

function compareSchema(previous: unknown, candidate: unknown, diff: WorkflowNodeManifestDiff, side: Side, path = ""): void {
  function record(keyword: string, breaking: boolean): void {
    const changes = breaking ? diff.breakingChanges : diff.nonBreakingChanges;
    changes.push(`${side} '${path || "$"}': ${keyword} changed`);
  }
  if (Object.is(previous, candidate)) return;
  const old = previous === true ? {} : previous;
  const next = candidate === true ? {} : candidate;
  if (old === false || next === false) {
    record("schema", (side === "input" ? next : old) === false);
    return;
  }
  if (!isRecord(old) || !isRecord(next)) {
    if (!isDeepStrictEqual(old, next)) record("unsupported schema", true);
    return;
  }
  const [source, target] = side === "input" ? [old, next] : [next, old];

  const sourceTypes = allowedTypes(source);
  const targetTypes = allowedTypes(target);
  const typeBreaking = !sourceTypes.isSubsetOf(targetTypes);
  if (typeBreaking || !targetTypes.isSubsetOf(sourceTypes)) record("type", typeBreaking);

  const sourceChoices = choices(source);
  const targetChoices = choices(target);
  const choicesBreaking = !choicesWithin(sourceChoices, targetChoices);
  if (choicesBreaking || !choicesWithin(targetChoices, sourceChoices)) record("enum or const", choicesBreaking);

  for (const [key, [sign, fallback]] of Object.entries(BOUNDS)) {
    const [before, beforeExclusive] = bound(source, key, sign, fallback);
    const [after, afterExclusive] = bound(target, key, sign, fallback);
    if (before !== after || beforeExclusive !== afterExclusive) {
      record(key, after > before || (after === before && afterExclusive));
    }
  }

  const keys = new Set([...Object.keys(old), ...Object.keys(next)]);
  for (const key of [...keys.difference(SCHEMA_FIELDS)].sort()) {
    if (!isDeepStrictEqual(old[key], next[key])) record(key, !ANNOTATIONS.has(key));
  }

  compareProperties(old, next, diff, side, path);
  const { items: oldItems = true, additionalProperties: oldAdditional = true } = old;
  const { items: newItems = true, additionalProperties: newAdditional = true } = next;
  compareSchema(oldItems, newItems, diff, side, `${path || "$"}[]`);
  compareSchema(oldAdditional, newAdditional, diff, side, `${path || "$"}.*`);
}

/**
 * Classify changes between two exported manifest JSON objects.
 *
 * @param oldManifest - Previous manifest (parsed JSON object)
 * @param newManifest - New manifest (parsed JSON object)
 * @returns Diff result with breaking/non-breaking changes and errors
 */
export function diffWorkflowNodeManifests(
  oldManifest: unknown,
  newManifest: unknown,
): WorkflowNodeManifestDiff {
  if (!isRecord(oldManifest) || !isRecord(newManifest)) {
    throw new TypeError("diffWorkflowNodeManifests expects two JSON objects");
  }

  const diff: WorkflowNodeManifestDiff = {
    breaking: false,
    breakingChanges: [],
    nonBreakingChanges: [],
    errors: [],
    oldVersion: null,
    newVersion: null,
    versionBump: null,
  };

  const oldSlug = oldManifest["slug"] ?? oldManifest["name"];
  const newSlug = newManifest["slug"] ?? newManifest["name"];
  if (typeof oldSlug === "string" && typeof newSlug === "string" && oldSlug !== newSlug) {
    diff.errors.push(`slug mismatch: '${oldSlug}' -> '${newSlug}' (publish a new node, not a new version)`);
  }

  const oldVersion = oldManifest["version"];
  const newVersion = newManifest["version"];
  let versionsParsed = false;
  if (typeof oldVersion !== "string" || typeof newVersion !== "string") {
    diff.errors.push("both manifests must carry a 'version' field");
  } else {
    diff.oldVersion = oldVersion;
    diff.newVersion = newVersion;
    try {
      diff.versionBump = classifyBump(oldVersion, newVersion);
      versionsParsed = true;
      if (compareVersionTuples(versionTuple(oldVersion), versionTuple(newVersion)) > 0) {
        diff.errors.push(
          `version downgrade: '${oldVersion}' -> '${newVersion}' (publish a higher semver)`,
        );
      }
    } catch (error) {
      diff.errors.push(error instanceof Error ? error.message : String(error));
    }
  }

  const { input_schema: oldInput = {}, output_schema: oldOutput = {} } = oldManifest;
  const { input_schema: newInput = {}, output_schema: newOutput = {} } = newManifest;
  compareSchema(oldInput, newInput, diff, "input");
  compareSchema(oldOutput, newOutput, diff, "output");

  const metadataKeys = new Set([...Object.keys(oldManifest), ...Object.keys(newManifest)]);
  for (const key of [...metadataKeys].sort()) {
    if (HANDLED_KEYS.has(key)) continue;
    if (!isDeepStrictEqual(oldManifest[key] ?? null, newManifest[key] ?? null)) {
      diff.nonBreakingChanges.push(`metadata '${key}' changed`);
    }
  }

  diff.breaking = diff.breakingChanges.length > 0;

  if (
    versionsParsed &&
    diff.versionBump === null &&
    (diff.breakingChanges.length > 0 || diff.nonBreakingChanges.length > 0)
  ) {
    diff.errors.push(
      `same version '${String(oldVersion)}' but the manifest changed; publish a higher semver`,
    );
  }
  if (diff.breaking && diff.versionBump !== "major") {
    diff.errors.push(
      `breaking changes require a MAJOR version bump (got '${String(oldVersion)}' -> '${String(newVersion)}')`,
    );
  }

  return diff;
}
