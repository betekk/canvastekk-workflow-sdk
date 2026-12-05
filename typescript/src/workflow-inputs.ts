/**
 * Workflow inputs (#357): input types, allowed operators and checked defaults.
 *
 * TypeScript mirror of the Python `workflow_inputs` module. Both read one data file
 * (`workflow-input-types.json`, a byte-identical copy of the Python package's
 * versioned `data/schemas/workflow-input-types/` contract) and produce identical input types,
 * warnings and messages for the shared vectors.
 *
 * - `INPUT_TYPE_MARK` (`x-input-type`): one of `TekkWorkflowInputTypeEnum`.
 * - `ALLOWED_MARK` (`x-allowed`): the allowed values, stated with the `x-verdict` operators
 *   (`{ GT: 0, LTE: 1 }`). The standard keywords stay and remain what validators
 *   enforce; `x-allowed` restates them so readers can show inclusive versus exclusive limits.
 * - `workflowInputTypeOf()`: the declared type, else the type inferred from the shape.
 * - `workflowInputWarnings()`: every problem with an input's declaration. Never throws.
 * - `workflowDefinitionInputWarnings()`: every input warning of a workflow definition, which is
 *   the START lint with its cross-input requirements and then one warning per wired START input
 *   that disagrees with the node input it feeds. Never throws.
 * - `WorkflowInputBuilder`: helpers that write the type, `x-allowed` and the standard
 *   keywords together, so they cannot disagree.
 *
 * Browser-safe by contract: this module imports only zod, the JSON copy and the operator
 * enum, and is published as `@betekk/canvastekk-workflow-sdk/workflow-inputs`. A default
 * is checked against the Draft 7 keywords the eight input types carry (see
 * `EVALUATED_KEYWORDS`); the Python SDK additionally validates it with `Draft7Validator`.
 */

import { z } from "zod";

import contract from "./workflow-input-types.json" with { type: "json" };
import { TekkCheckOperatorEnum, type TekkCheckOperator, VERDICT_MARK } from "./check-verdict.js";

export { TekkCheckOperatorEnum, VERDICT_MARK };
export { TekkCheckRoleEnum } from "./check-verdict.js";
export type { TekkCheckOperator };
export type { TekkCheckRole } from "./check-verdict.js";

/** Input-schema extension that declares an input's type. */
export const INPUT_TYPE_MARK = "x-input-type";

/** Input-schema extension that states an input's allowed values with operators. */
export const ALLOWED_MARK = "x-allowed";

/** Input-schema extension marking an input the engine fills, not the user. */
export const ENGINE_INJECTED_MARK = "x-engine-injected";

/** `format` of an input whose value is a CDS file ID the user picks. */
export const FILE_FORMAT = "cds-file-id";

/** How an input is shown to the user. One value maps to one frontend component. */
export const TekkWorkflowInputTypeEnum = {
  NUMBER: "NUMBER",
  INTEGER: "INTEGER",
  BOOLEAN: "BOOLEAN",
  CHOICE: "CHOICE",
  TEXT: "TEXT",
  TEXT_LIST: "TEXT_LIST",
  FILE: "FILE",
  FILE_LIST: "FILE_LIST",
} as const;
export type TekkWorkflowInputType = (typeof TekkWorkflowInputTypeEnum)[keyof typeof TekkWorkflowInputTypeEnum];

/** What an `x-verdict` rule compares for an input, by the JSON type of its value. */
export type TekkWorkflowInputVerdictType = "number" | "string" | "boolean" | "string_list";

/** Stable identifiers of `workflowInputWarnings` and `workflowDefinitionInputWarnings` entries. */
export const WORKFLOW_INPUT_WARNING_CODES = [
  "input_type_missing",
  "input_type_unknown",
  "input_type_mismatch",
  "allowed_not_object",
  "allowed_unknown_operator",
  "allowed_operator_not_fit",
  "allowed_disagrees",
  "allowed_missing",
  "allowed_duplicate_bound",
  "allowed_fixed_input",
  "verdict_operator_not_fit",
  "description_missing",
  "default_not_allowed",
  "default_wrong_type",
  "default_not_allowed_by",
  "default_invalid",
  "check_failed",
  "requirement_invalid",
  "requirement_unknown_input",
  "requirement_non_user_input",
  "requirement_unsatisfiable",
  "wired_input_mismatch",
] as const;
export type WorkflowInputWarningCode = (typeof WORKFLOW_INPUT_WARNING_CODES)[number];

/** A declaration problem; `input` is empty for rule-level problems without a single input. */
export interface WorkflowInputWarning {
  code: WorkflowInputWarningCode;
  input: string;
  message: string;
}

/** One input type of the shared contract. */
export interface WorkflowInputTypeSpec {
  label: string;
  help: string;
  shape: Record<string, unknown>;
  allowed_operators: TekkCheckOperator[];
  default_allowed: boolean;
  value_help: string;
}

/** One operator of the shared contract. */
export interface WorkflowOperatorSpec {
  symbol: string;
  word: string;
  keyword: string;
  items_keyword?: string;
}

const ContractSchema = z.object({
  version: z.string(),
  marks: z.object({ input_type: z.string(), allowed: z.string(), engine_injected: z.string() }),
  platform_filled_inputs: z.array(z.string()),
  input_types: z.record(
    z.enum(TekkWorkflowInputTypeEnum),
    z.object({
      label: z.string(),
      help: z.string(),
      shape: z.record(z.string(), z.unknown()),
      allowed_operators: z.array(z.enum(TekkCheckOperatorEnum)),
      default_allowed: z.boolean(),
      value_help: z.string(),
    }),
  ),
  operators: z.record(
    z.enum(TekkCheckOperatorEnum),
    z.object({ symbol: z.string(), word: z.string(), keyword: z.string(), items_keyword: z.string().optional() }),
  ),
  verdict_operators: z.record(z.string(), z.array(z.enum(TekkCheckOperatorEnum))),
});
const CONTRACT = ContractSchema.parse(contract);

/** Version of the shared workflow input contract this SDK reads. */
export const WORKFLOW_INPUT_TYPES_VERSION: string = CONTRACT.version;

/** Per input type: label, help, required schema shape, allowed operators, default rule. */
export const WORKFLOW_INPUT_TYPES: Readonly<Record<TekkWorkflowInputType, Readonly<WorkflowInputTypeSpec>>> =
  CONTRACT.input_types;

/** Per operator: symbol, word and the standard keyword it restates. */
export const WORKFLOW_INPUT_OPERATORS: Readonly<Record<TekkCheckOperator, Readonly<WorkflowOperatorSpec>>> =
  CONTRACT.operators;

/** `x-verdict` operators that fit an input, by `workflowInputVerdictTypeOf`. */
export const WORKFLOW_INPUT_VERDICT_OPERATORS: Readonly<Record<string, readonly TekkCheckOperator[]>> =
  CONTRACT.verdict_operators;

/** Input names the platform fills; they get the description and default checks only. */
export const PLATFORM_FILLED_INPUTS: ReadonlySet<string> = new Set(CONTRACT.platform_filled_inputs);

const INPUT_TYPE_NAMES = Object.keys(TekkWorkflowInputTypeEnum);
const OPERATOR_NAMES = Object.keys(TekkCheckOperatorEnum);
const VERDICT_LIMIT_ROLES: ReadonlySet<string> = new Set(["LIMIT", "WARNING_LIMIT"]);

type Schema = Record<string, unknown>;

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function isPlatformFilled(name: string, property: unknown): boolean {
  return PLATFORM_FILLED_INPUTS.has(name) || (isRecord(property) && Boolean(property[ENGINE_INJECTED_MARK]));
}

function spec(inputType: TekkWorkflowInputType): Readonly<WorkflowInputTypeSpec> {
  return WORKFLOW_INPUT_TYPES[inputType];
}

function allowedOperators(inputType: TekkWorkflowInputType): readonly TekkCheckOperator[] {
  return spec(inputType).allowed_operators;
}

function clone<T>(value: T): T {
  return JSON.parse(JSON.stringify(value)) as T;
}

// --- text that matches the Python SDK ---------------------------------------------------------

/** `value` as compact JSON text. Identical to the Python SDK's `json_text` (whole floats print without a fraction). */
export function jsonText(value: unknown): string {
  return String(JSON.stringify(value));
}

/** Whether two JSON values are equal (`true` is not `1`; `1` equals `1.0`; object key order does not matter). */
export function jsonEqual(left: unknown, right: unknown): boolean {
  if (typeof left !== typeof right) return false;
  if (left === null || right === null) return left === right;
  if (Array.isArray(left) || Array.isArray(right)) {
    return Array.isArray(left) && Array.isArray(right) && left.length === right.length && left.every((item, i) => jsonEqual(item, right[i]));
  }
  if (typeof left === "object") {
    const a = left as Record<string, unknown>;
    const b = right as Record<string, unknown>;
    const keys = Object.keys(a);
    return keys.length === Object.keys(b).length && keys.every((key) => key in b && jsonEqual(a[key], b[key]));
  }
  return left === right;
}

// --- classification -----------------------------------------------------------------------------

/** JSON types named by `type`, without `null`. */
function typeSet(schema: Schema): Set<unknown> {
  const declared = schema.type;
  const types = new Set<unknown>(Array.isArray(declared) ? declared : typeof declared === "string" ? [declared] : []);
  types.delete("null");
  return types;
}

/** The one `anyOf` branch that accepts a non-null value, if there is exactly one. */
function nonNullBranch(schema: Schema): Schema | null {
  const branches = schema.anyOf;
  if (!Array.isArray(branches)) return null;
  const candidates = branches.filter((branch) => isRecord(branch) && typeSet(branch).size > 0);
  return candidates.length === 1 ? (candidates[0] as Schema) : null;
}

/** Whether `null` is an accepted value (a type list or an `anyOf` null branch). */
function nullable(schema: Schema): boolean {
  const declared = schema.type;
  if ((Array.isArray(declared) && declared.includes("null")) || declared === "null") return true;
  const branches = schema.anyOf;
  if (Array.isArray(branches)) {
    for (const branch of branches) {
      if (isRecord(branch) && (branch.type === "null" || (Array.isArray(branch.type) && branch.type.length === 1 && branch.type[0] === "null"))) {
        return true;
      }
    }
  }
  return false;
}

/** The schema a non-null value must satisfy (the non-null `anyOf` branch, else the schema). */
function effectiveSchema(schema: Schema): Schema {
  if (!("type" in schema)) {
    const branch = nonNullBranch(schema);
    if (branch) return branch;
  }
  return schema;
}

/** Whether the schema says nothing about its type (so nothing can be inferred). */
function untyped(schema: Schema): boolean {
  return !("type" in schema) && !Array.isArray(schema.anyOf);
}

/** Whether the input is a node's own file (`format: "file"`), not an end-user input. */
function isNodeFile(schema: Schema): boolean {
  if (schema.format === "file") return true;
  const items = schema.items;
  return typeSet(schema).size === 1 && typeSet(schema).has("array") && isRecord(items) && items.format === "file";
}

/**
 * The `x-verdict` value type of an input's shape, or null.
 *
 * This reads only the `type` keyword and `items`, and ignores `x-input-type`, so a
 * declared type never changes which manifests validate. `number` covers numbers and
 * integers, `string_list` an array of strings.
 */
export function workflowInputVerdictTypeOf(schema: unknown): TekkWorkflowInputVerdictType | null {
  if (!isRecord(schema)) return null;
  const types = typeSet(schema);
  const only = (name: string): boolean => types.size === 1 && types.has(name);
  if (types.size > 0 && [...types].every((t) => t === "number" || t === "integer")) return "number";
  if (only("string")) return "string";
  if (only("boolean")) return "boolean";
  if (only("array")) {
    const items = schema.items;
    if (isRecord(items)) {
      const itemTypes = typeSet(items);
      if (itemTypes.size === 1 && itemTypes.has("string")) return "string_list";
    }
  }
  return null;
}

function inferredInputType(schema: Schema): TekkWorkflowInputType | null {
  const valueType = workflowInputVerdictTypeOf(schema);
  if (valueType === null) {
    if (!("type" in schema)) {
      const branch = nonNullBranch(schema);
      return branch ? inferredInputType(branch) : null;
    }
    const types = typeSet(schema);
    if (types.size === 1 && types.has("array")) {
      const items = schema.items;
      if (isRecord(items)) {
        const itemTypes = typeSet(items);
        if (itemTypes.size > 0 && [...itemTypes].every((t) => t === "number" || t === "integer")) {
          return items.format === FILE_FORMAT ? "FILE_LIST" : null;
        }
      }
    }
    return null;
  }
  const format = schema.format;
  const types = typeSet(schema);
  if (valueType === "number") {
    if (format === FILE_FORMAT) return "FILE";
    return types.has("number") ? "NUMBER" : "INTEGER";
  }
  if (valueType === "string") {
    if (format === FILE_FORMAT) return "FILE";
    if (format === "file") return null;
    return Array.isArray(schema.enum) ? "CHOICE" : "TEXT";
  }
  if (valueType === "boolean") return "BOOLEAN";
  const itemsFormat = (schema.items as Schema).format;
  if (itemsFormat === FILE_FORMAT) return "FILE_LIST";
  if (itemsFormat === "file") return null;
  return "TEXT_LIST";
}

/**
 * An input's type: its `x-input-type` when that is a known value, else the type inferred from the shape.
 *
 * Inference recognises "can be empty" as a type list (`[T, "null"]`) or as `anyOf` with
 * a null branch, and `format: cds-file-id` as `FILE` or `FILE_LIST`. A node's own file
 * (`format: "file"`) and shapes with no end-user input type (objects, arrays of other
 * values) give null. An unknown `x-input-type` value falls back to inference;
 * `workflowInputWarnings` reports it.
 */
export function workflowInputTypeOf(schema: unknown): TekkWorkflowInputType | null {
  if (!isRecord(schema)) return null;
  const declared = schema[INPUT_TYPE_MARK];
  if (typeof declared === "string" && Object.hasOwn(TekkWorkflowInputTypeEnum, declared)) return declared as TekkWorkflowInputType;
  return inferredInputType(schema);
}

/** Path of the standard keyword an operator restates (`items.enum` for `IN` on a list). */
function keywordPath(operator: TekkCheckOperator, inputType: TekkWorkflowInputType | null): string {
  const operatorSpec = WORKFLOW_INPUT_OPERATORS[operator];
  if (inputType === "TEXT_LIST" && operatorSpec.items_keyword) return `items.${operatorSpec.items_keyword}`;
  return operatorSpec.keyword;
}

function getPath(schema: Schema, path: string, ownOnly = false): { value: unknown; present: boolean } {
  let node: unknown = schema;
  for (const part of path.split(".")) {
    if (!isRecord(node) || !(ownOnly ? Object.hasOwn(node, part) : part in node)) return { value: undefined, present: false };
    node = node[part];
  }
  return { value: node, present: true };
}

function setPath(schema: Schema, path: string, value: unknown): void {
  const parts = path.split(".");
  let node = schema;
  for (const part of parts.slice(0, -1)) {
    if (!isRecord(node[part])) node[part] = {};
    node = node[part] as Schema;
  }
  node[parts[parts.length - 1]] = value;
}

// Keep the output order stable for consumers rendering mismatch messages.
const CONTRACT_LIMITS = [
  "minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum", "minLength", "maxLength",
  "minItems", "maxItems", "multipleOf", "pattern", "uniqueItems", "const", "not", "enum",
];
const CONTRACT_LIMIT_PATHS = [...CONTRACT_LIMITS, ...CONTRACT_LIMITS.map((key) => `items.${key}`)];

function declaredDifference(start: Schema, node: Schema, path: string): boolean {
  const left = getPath(start, path, true);
  const right = getPath(node, path, true);
  return left.present && right.present && !jsonEqual(left.value, right.value);
}

/** Backfill operators named by the other side only when our schema declares their keyword. */
function completeAllowed(schema: Schema, allowed: Schema, other: Schema, inputType: TekkWorkflowInputType | null): Schema {
  const complete = { ...allowed };
  for (const operator of OPERATOR_NAMES as TekkCheckOperator[]) {
    if (Object.hasOwn(other, operator) && !Object.hasOwn(complete, operator)) {
      const { value, present } = getPath(schema, keywordPath(operator, inputType), true);
      if (present) complete[operator] = value;
    }
  }
  return complete;
}

/**
 * Return differing contract keys for a direct START-to-node input connection.
 * Compare limits only where both inputs declare them, including equivalent operator
 * and keyword forms. Resolve both input types before comparing them. Descriptions
 * are independent wording. Nested item limits are returned as dotted paths.
 */
export function workflowInputContractDifferences(startProperty: unknown, nodeProperty: unknown): string[] {
  if (!isRecord(startProperty) || !isRecord(nodeProperty)) return [];
  const startType = workflowInputTypeOf(startProperty);
  const nodeType = workflowInputTypeOf(nodeProperty);
  const differences: string[] = [];
  if (declaredDifference(startProperty, nodeProperty, INPUT_TYPE_MARK) ||
      (startType !== null && nodeType !== null && startType !== nodeType)) {
    differences.push(INPUT_TYPE_MARK);
  }

  const startAllowed = getPath(startProperty, ALLOWED_MARK, true).value;
  const nodeAllowed = getPath(nodeProperty, ALLOWED_MARK, true).value;
  const allowedDiffers = isRecord(startAllowed) && isRecord(nodeAllowed)
    ? !jsonEqual(
        completeAllowed(startProperty, startAllowed, nodeAllowed, startType),
        completeAllowed(nodeProperty, nodeAllowed, startAllowed, nodeType),
      )
    : declaredDifference(startProperty, nodeProperty, ALLOWED_MARK);
  if (allowedDiffers) differences.push(ALLOWED_MARK);

  differences.push(...CONTRACT_LIMIT_PATHS.filter((path) => declaredDifference(startProperty, nodeProperty, path)));
  for (const [source, allowed, target, inputType] of [
    [startProperty, startAllowed, nodeProperty, startType],
    [nodeProperty, nodeAllowed, startProperty, nodeType],
  ] as const) {
    if (!isRecord(allowed) || Object.hasOwn(target, ALLOWED_MARK)) continue;
    for (const operator of OPERATOR_NAMES as TekkCheckOperator[]) {
      const path = keywordPath(operator, inputType);
      const { value, present } = getPath(target, path, true);
      if (Object.hasOwn(allowed, operator) && present && !getPath(source, path, true).present && !jsonEqual(allowed[operator], value)) {
        differences.push(path);
      }
    }
  }
  return differences;
}

/**
 * Return only the node's declared contract keys for merging over a START input.
 * Merge the nested `items` patch separately to preserve unrelated item metadata.
 * No types or limits are inferred for copying.
 */
export function workflowInputContractToCopy(nodeProperty: unknown): Record<string, unknown> {
  if (!isRecord(nodeProperty)) return {};
  const patch: Schema = {};
  for (const path of [INPUT_TYPE_MARK, ALLOWED_MARK, ...CONTRACT_LIMIT_PATHS, "description"]) {
    const { value, present } = getPath(nodeProperty, path, true);
    if (present) setPath(patch, path, value);
  }
  return patch;
}

// --- warnings -----------------------------------------------------------------------------------

function warn(code: WorkflowInputWarningCode, name: string, message: string): WorkflowInputWarning {
  return { code, input: name, message: `Input '${name}' ${message}` };
}

function inputTypeWarnings(name: string, schema: Schema): WorkflowInputWarning[] {
  const declared = schema[INPUT_TYPE_MARK];
  const declaredType = typeof declared === "string" && Object.hasOwn(TekkWorkflowInputTypeEnum, declared) ? (declared as TekkWorkflowInputType) : null;
  const inferred = inferredInputType(schema);
  if (declared !== undefined && declared !== null && declaredType === null) {
    return [warn("input_type_unknown", name, `x-input-type ${jsonText(declared)} is not one of ${INPUT_TYPE_NAMES.join(", ")}.`)];
  }
  if (declaredType === null) return inferred ? [warn("input_type_missing", name, `has no x-input-type; ${inferred} fits its schema.`)] : [];
  if (inferred !== null) {
    return inferred === declaredType
      ? []
      : [warn("input_type_mismatch", name, `x-input-type ${declaredType} does not match its schema, which reads as ${inferred}.`)];
  }
  if (untyped(schema)) return [];
  if (isNodeFile(schema)) {
    return [warn("input_type_mismatch", name, `x-input-type ${declaredType} does not fit a node file input (format 'file'), which is not an end-user input.`)];
  }
  return [warn("input_type_mismatch", name, `x-input-type ${declaredType} does not fit its schema, which has no end-user input type.`)];
}

function allowedWarnings(name: string, schema: Schema, inputType: TekkWorkflowInputType | null): WorkflowInputWarning[] {
  const allowed = schema[ALLOWED_MARK];
  if (!isRecord(allowed)) return [warn("allowed_not_object", name, "x-allowed must be an object of operator → value.")];
  const out: WorkflowInputWarning[] = [];
  const fitting = inputType ? allowedOperators(inputType) : [];
  for (const [operator, value] of Object.entries(allowed)) {
    if (!Object.hasOwn(WORKFLOW_INPUT_OPERATORS, operator)) {
      out.push(warn("allowed_unknown_operator", name, `x-allowed operator ${jsonText(operator)} is not one of ${OPERATOR_NAMES.join(", ")}.`));
      continue;
    }
    if (inputType === null) {
      out.push(warn("allowed_operator_not_fit", name, `x-allowed ${operator} does not fit an input that has no end-user input type.`));
      continue;
    }
    if (!fitting.includes(operator as TekkCheckOperator)) {
      out.push(warn("allowed_operator_not_fit", name, `x-allowed ${operator} does not fit a ${inputType} input; allowed: ${fitting.join(", ")}.`));
      continue;
    }
    const path = keywordPath(operator as TekkCheckOperator, inputType);
    const { value: actual, present } = getPath(schema, path);
    if (!present) {
      out.push(warn("allowed_disagrees", name, `x-allowed ${operator} ${jsonText(value)} disagrees with the schema: it has no ${path}.`));
    } else if (!jsonEqual(actual, value)) {
      out.push(warn("allowed_disagrees", name, `x-allowed ${operator} ${jsonText(value)} disagrees with the schema: ${path} is ${jsonText(actual)}.`));
    }
  }
  if (inputType !== null) {
    for (const operator of OPERATOR_NAMES as TekkCheckOperator[]) {
      if (operator in allowed || !fitting.includes(operator)) continue;
      const path = keywordPath(operator, inputType);
      const { value: actual, present } = getPath(schema, path);
      if (present) out.push(warn("allowed_missing", name, `schema ${path} ${jsonText(actual)} is not restated in x-allowed (${operator}).`));
    }
  }
  if ("GT" in allowed && "GTE" in allowed) {
    out.push(warn("allowed_duplicate_bound", name, "x-allowed states two lower bounds (GT and GTE); keep one."));
  }
  if ("LT" in allowed && "LTE" in allowed) {
    out.push(warn("allowed_duplicate_bound", name, "x-allowed states two upper bounds (LT and LTE); keep one."));
  }
  if ("EQ" in allowed && fitting.includes("EQ")) {
    out.push(warn("allowed_fixed_input", name, `x-allowed EQ ${jsonText(allowed.EQ)} fixes the input; a fixed input is not really an input.`));
  }
  return out;
}

function verdictFitWarnings(name: string, schema: Schema): WorkflowInputWarning[] {
  const mark = schema[VERDICT_MARK];
  if (!isRecord(mark) || !VERDICT_LIMIT_ROLES.has(String(mark.role))) return [];
  const operator = mark.operator;
  if (typeof operator !== "string" || !Object.hasOwn(WORKFLOW_INPUT_OPERATORS, operator)) return []; // the raising validator reports unknown operators
  const valueType = workflowInputVerdictTypeOf(schema);
  if (valueType === null) {
    return [warn("verdict_operator_not_fit", name, `x-verdict ${operator} needs a number, string, boolean or string-list input.`)];
  }
  const fitting = WORKFLOW_INPUT_VERDICT_OPERATORS[valueType] ?? [];
  if (!fitting.includes(operator as TekkCheckOperator)) {
    return [warn("verdict_operator_not_fit", name, `x-verdict ${operator} does not fit a ${valueType} input; allowed: ${fitting.join(", ")}.`)];
  }
  return [];
}

function isNumber(value: unknown): value is number {
  return typeof value === "number" && Number.isFinite(value);
}

function isInteger(value: unknown): boolean {
  return typeof value === "number" && Number.isInteger(value);
}

function isFileId(value: unknown): boolean {
  return typeof value === "number" || typeof value === "string";
}

/** Whether `value` cannot be a value of `inputType`. */
function wrongInputType(value: unknown, inputType: TekkWorkflowInputType): boolean {
  switch (inputType) {
    case "NUMBER":
      return !isNumber(value);
    case "INTEGER":
      return !isInteger(value);
    case "BOOLEAN":
      return typeof value !== "boolean";
    case "CHOICE":
    case "TEXT":
      return typeof value !== "string";
    case "TEXT_LIST":
      return !(Array.isArray(value) && value.every((item) => typeof item === "string"));
    case "FILE":
      return !isFileId(value);
    case "FILE_LIST":
      return !(Array.isArray(value) && value.every(isFileId));
  }
}

/** Whether `value` satisfies `operator bound`; null when they cannot be compared. */
function operatorHolds(operator: string, value: unknown, bound: unknown): boolean | null {
  if (operator === "GT" || operator === "GTE" || operator === "LT" || operator === "LTE") {
    if (!isNumber(value) || !isNumber(bound)) return null;
    return operator === "GT" ? value > bound : operator === "GTE" ? value >= bound : operator === "LT" ? value < bound : value <= bound;
  }
  if (operator === "EQ") return jsonEqual(value, bound);
  if (operator === "NE") return !jsonEqual(value, bound);
  if (!Array.isArray(bound)) return null;
  const member = (item: unknown): boolean => bound.some((option) => jsonEqual(item, option));
  const holds = Array.isArray(value) ? value.every(member) : member(value);
  return operator === "IN" ? holds : !holds;
}

function hasJsonType(value: unknown, name: unknown): boolean {
  switch (name) {
    case "number":
      return isNumber(value);
    case "integer":
      return isInteger(value);
    case "boolean":
      return typeof value === "boolean";
    case "string":
      return typeof value === "string";
    case "array":
      return Array.isArray(value);
    case "object":
      return isRecord(value);
    case "null":
      return value === null;
    default:
      return false;
  }
}

/** Draft 7 keywords checked against a default. The Python SDK checks the same keywords, and then Draft7Validator. */
const EVALUATED_KEYWORDS: ReadonlySet<string> = new Set([
  "type", "enum", "const", "minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum", "minLength", "maxLength",
  "pattern", "minItems", "maxItems", "uniqueItems", "items", "not",
]);

/** Length of a string in code points, as Draft 7 counts it (the Python SDK counts the same way). */
function textLength(value: string): number {
  return Array.from(value).length;
}

function unique(items: unknown[]): boolean {
  return items.every((item, index) => items.slice(0, index).every((previous) => !jsonEqual(item, previous)));
}

/** Why `value` fails the schema's evaluated keywords, in a fixed order, or null. */
function keywordProblem(schema: Schema, value: unknown): string | null {
  if ("type" in schema) {
    const names: unknown[] = Array.isArray(schema.type) ? schema.type : [schema.type];
    if (!names.some((name) => hasJsonType(value, name))) return `is not of type ${names.join(" or ")}`;
  }
  if (Array.isArray(schema.enum) && !schema.enum.some((option) => jsonEqual(value, option))) {
    return `is not one of ${jsonText(schema.enum)}`;
  }
  if ("const" in schema && !jsonEqual(value, schema.const)) return `is not ${jsonText(schema.const)}`;
  if (isNumber(value)) {
    if (isNumber(schema.minimum) && value < schema.minimum) return `is below the minimum ${jsonText(schema.minimum)}`;
    if (isNumber(schema.exclusiveMinimum) && value <= schema.exclusiveMinimum) {
      return `is at or below the exclusiveMinimum ${jsonText(schema.exclusiveMinimum)}`;
    }
    if (isNumber(schema.maximum) && value > schema.maximum) return `is above the maximum ${jsonText(schema.maximum)}`;
    if (isNumber(schema.exclusiveMaximum) && value >= schema.exclusiveMaximum) {
      return `is at or above the exclusiveMaximum ${jsonText(schema.exclusiveMaximum)}`;
    }
  }
  if (typeof value === "string") {
    if (typeof schema.minLength === "number" && textLength(value) < schema.minLength) {
      return `is shorter than minLength ${jsonText(schema.minLength)}`;
    }
    if (typeof schema.maxLength === "number" && textLength(value) > schema.maxLength) {
      return `is longer than maxLength ${jsonText(schema.maxLength)}`;
    }
    if (typeof schema.pattern === "string" && !new RegExp(schema.pattern).test(value)) {
      return `does not match the pattern ${jsonText(schema.pattern)}`;
    }
  }
  if (Array.isArray(value)) {
    if (typeof schema.minItems === "number" && value.length < schema.minItems) {
      return `has fewer than minItems ${jsonText(schema.minItems)} items`;
    }
    if (typeof schema.maxItems === "number" && value.length > schema.maxItems) {
      return `has more than maxItems ${jsonText(schema.maxItems)} items`;
    }
    if (schema.uniqueItems === true && !unique(value)) return "has duplicate items";
    const items = schema.items;
    if (isRecord(items)) {
      for (const [index, item] of value.entries()) {
        const problem = keywordProblem(items, item);
        if (problem !== null) return `item ${index + 1} ${problem}`;
      }
    }
  }
  const forbidden = schema.not;
  if (isRecord(forbidden) && Object.keys(forbidden).some((key) => EVALUATED_KEYWORDS.has(key))) {
    if (keywordProblem(forbidden, value) === null) {
      if ("const" in forbidden) return `is a forbidden value ${jsonText(forbidden.const)}`;
      if (Array.isArray(forbidden.enum)) return `is one of the forbidden values ${jsonText(forbidden.enum)}`;
      return "matches a forbidden value";
    }
  }
  return null;
}

/** Check `default` in order: the input type, then `x-allowed`, then the keywords. First failure wins. */
function defaultWarnings(name: string, schema: Schema, inputType: TekkWorkflowInputType | null): WorkflowInputWarning[] {
  const value = schema.default;
  if (value === null) {
    return nullable(schema) ? [] : [warn("default_wrong_type", name, 'default null, but the input cannot be empty (add "null" to its type).')];
  }
  if (inputType !== null) {
    if (!spec(inputType).default_allowed) {
      return [warn("default_not_allowed", name, `is a ${inputType} input and takes no default: file IDs belong to one project.`)];
    }
    if (wrongInputType(value, inputType)) {
      return [warn("default_wrong_type", name, `default ${jsonText(value)} is not a valid ${inputType} value (expected ${spec(inputType).value_help}).`)];
    }
  }
  const allowed = schema[ALLOWED_MARK];
  if (isRecord(allowed) && inputType !== null) {
    for (const [operator, bound] of Object.entries(allowed)) {
      if (Object.hasOwn(WORKFLOW_INPUT_OPERATORS, operator) && operatorHolds(operator, value, bound) === false) {
        const word = WORKFLOW_INPUT_OPERATORS[operator as TekkCheckOperator].word;
        return [warn("default_not_allowed_by", name, `default ${jsonText(value)} is not allowed: ${operator} ${jsonText(bound)} (${word} ${jsonText(bound)}).`)];
      }
    }
  }
  const problem = keywordProblem(effectiveSchema(schema), value);
  return problem === null ? [] : [warn("default_invalid", name, `default ${jsonText(value)} is invalid: ${problem}.`)];
}

function inputWarnings(name: string, schema: Schema): WorkflowInputWarning[] {
  try {
    const out: WorkflowInputWarning[] = [];
    const inputType = workflowInputTypeOf(schema);
    if (!isPlatformFilled(name, schema)) {
      out.push(...inputTypeWarnings(name, schema));
      if (ALLOWED_MARK in schema) out.push(...allowedWarnings(name, schema, inputType));
      out.push(...verdictFitWarnings(name, schema));
    }
    const description = schema.description;
    if (typeof description !== "string" || description.trim() === "") {
      out.push(warn("description_missing", name, "has no description; every input needs one a user can read."));
    }
    if ("default" in schema) {
      // A default is judged by what validators enforce: the shape. The declared type
      // only steps in when the shape cannot be inferred.
      out.push(...defaultWarnings(name, schema, inferredInputType(schema) ?? inputType));
    }
    return out;
  } catch (error) {
    const kind = error instanceof Error ? error.name : "Error";
    return [warn("check_failed", name, `could not be checked (${kind}).`)];
  }
}

/**
 * Every problem with the inputs declared in `inputSchema`. Never throws.
 *
 * Per input, in this order: `x-input-type` missing (when a type fits the schema),
 * unknown or not matching the shape; `x-allowed` that is not an object, names an unknown
 * operator, uses one that does not fit, disagrees with the standard keywords, leaves a
 * keyword unstated, states two lower or two upper bounds, or fixes the input with `EQ`;
 * an `x-verdict` operator that does not fit; a missing or empty `description`; an invalid
 * `default` (input type, then `x-allowed`, then the keywords).
 *
 * Platform-filled names and `x-engine-injected` inputs get only the description and
 * default checks. Node files and inputs with no end-user input type never get an
 * "x-input-type missing" warning.
 * Pass `{ start: true }` to also check cross-input rules on START's input schema.
 */
export function workflowInputWarnings(inputSchema: unknown, { start = false } = {}): WorkflowInputWarning[] {
  if (!isRecord(inputSchema)) return [];
  const out: WorkflowInputWarning[] = [];
  for (const [name, schema] of Object.entries(inputProperties(inputSchema))) {
    if (isRecord(schema)) out.push(...inputWarnings(name, schema));
  }
  if (start) out.push(...parseRequirements(inputSchema).warnings);
  return out;
}

// --- definition input warnings -------------------------------------------------------------------

/**
 * A spec node as the definition check reads it: the node's slug and its input schema.
 * Other keys are ignored.
 */
export interface WorkflowDefinitionNodeInputSchema {
  slug: string;
  input_schema?: unknown;
}

const START_NODE_SLUG = "__start__";
const END_NODE_SLUG = "__end__";
// Edges that carry no single START input into a single node input. These are the workflow
// engine's own rules (`definition_input_warnings`), moved here unchanged (#386).
const GENERIC_FROM_OUTPUTS: ReadonlySet<string> = new Set(["output", "default"]);
const GENERIC_TO_INPUTS: ReadonlySet<string> = new Set(["input", "default"]);
const LITERAL_FROM_OUTPUT_PREFIX = "literal:";

/** The value under `key` when the object declares it itself; undefined for an inherited member. */
function ownProperty(object: Schema, key: string): unknown {
  return Object.hasOwn(object, key) ? object[key] : undefined;
}

/**
 * Every input warning of a workflow definition. Never throws.
 *
 * The START input schema is linted first, with its cross-input requirements
 * (`workflowInputWarnings` with `{ start: true }`). Then every direct edge from START into a
 * node that carries one START input into one node input is compared with
 * `workflowInputContractDifferences`; declarations that differ give one `wired_input_mismatch`
 * per edge, in `edges` order. A wired warning names the START input in `input` and both sides
 * in its message.
 *
 * An edge is skipped when its source node's slug is not `__start__` or its target node's slug
 * is `__end__`; when `from_output` is `output` or `default`; when `to_input` is `input` or
 * `default`; when `from_output` starts with `literal:`; when either name contains a dot; or
 * when `edge_type` is `failure`. It is skipped as well when a node is missing from
 * `nodeInputSchemas` or maps to null, when the node declares no input schema, when either
 * input is not declared, or when the edge lacks four string endpoints. Edge structure is the
 * caller's to validate; this check reports input contract problems only.
 *
 * @param spec A workflow definition spec (`input_schema`, `nodes`, `edges`).
 * @param nodeInputSchemas Each spec node id mapped to its node's `slug` and `input_schema` as
 *   the registry resolved them, or null for a node that did not resolve. Other keys are
 *   ignored. Omit it to lint the START schema alone.
 * @returns One entry per problem: the START warnings, then the wired mismatches.
 */
export function workflowDefinitionInputWarnings<NodeSchema extends WorkflowDefinitionNodeInputSchema>(
  spec: unknown,
  nodeInputSchemas?: Readonly<Record<string, NodeSchema | null>> | null,
): WorkflowInputWarning[] {
  if (!isRecord(spec)) return [];
  const inputSchema = spec.input_schema;
  const warnings = workflowInputWarnings(inputSchema, { start: true });
  if (!isRecord(nodeInputSchemas) || !isRecord(inputSchema)) return warnings;
  const startProperties = inputSchema.properties;
  const edges = spec.edges;
  if (!isRecord(startProperties) || !Array.isArray(edges)) return warnings;
  for (const edge of edges) {
    if (!isRecord(edge)) continue;
    // Read the endpoints one by one. Renaming the snake_case keys while destructuring would
    // carry the name of a Node built-in module into the shipped script, which scripts/pack-test.sh refuses.
    const fromNode = edge.from_node;
    const toNode = edge.to_node;
    const startInput = edge.from_output;
    const nodeInput = edge.to_input;
    if (typeof fromNode !== "string" || typeof toNode !== "string" || typeof startInput !== "string" || typeof nodeInput !== "string") {
      continue;
    }
    const source = ownProperty(nodeInputSchemas, fromNode);
    const target = ownProperty(nodeInputSchemas, toNode);
    if (!isRecord(source) || source.slug !== START_NODE_SLUG || !isRecord(target) || target.slug === END_NODE_SLUG) continue;
    if (
      GENERIC_FROM_OUTPUTS.has(startInput) ||
      GENERIC_TO_INPUTS.has(nodeInput) ||
      startInput.startsWith(LITERAL_FROM_OUTPUT_PREFIX) ||
      startInput.includes(".") ||
      nodeInput.includes(".") ||
      edge.edge_type === "failure"
    ) {
      continue;
    }
    const targetSchema = target.input_schema;
    const targetProperties = isRecord(targetSchema) ? targetSchema.properties : undefined;
    const startProperty = ownProperty(startProperties, startInput);
    const targetProperty = isRecord(targetProperties) ? ownProperty(targetProperties, nodeInput) : undefined;
    if (!isRecord(startProperty) || !isRecord(targetProperty)) continue;
    const differing = workflowInputContractDifferences(startProperty, targetProperty);
    if (differing.length > 0) {
      warnings.push({
        code: "wired_input_mismatch",
        input: startInput,
        message: `Start input '${startInput}' differs from '${toNode}.${nodeInput}' in ${differing.join(", ")}.`,
      });
    }
  }
  return warnings;
}

// --- START cross-input requirements --------------------------------------------------------------

type ChoiceKeyword = "anyOf" | "oneOf";
type RequirementRule =
  | { keyword: ChoiceKeyword; groups: string[][]; trigger: null }
  | { keyword: "dependentRequired"; groups: [string[]]; trigger: string };

export interface WorkflowInputRequirementField {
  name: string;
  title: string;
}

export interface WorkflowInputRequirementGroup {
  required: WorkflowInputRequirementField[];
  missing: WorkflowInputRequirementField[];
}

export interface WorkflowInputRequirementRule {
  keyword: RequirementRule["keyword"];
  trigger: WorkflowInputRequirementField | null;
  groups: WorkflowInputRequirementGroup[];
  status: "met" | "missing" | "conflict" | "inactive";
}

export interface WorkflowInputRequirementRead {
  rules: WorkflowInputRequirementRule[];
  warnings: WorkflowInputWarning[];
}

export interface WorkflowInputRequirementValidation {
  valid: boolean;
  unmet: WorkflowInputRequirementRule[];
  warnings: WorkflowInputWarning[];
}

function inputProperties(schema: Schema): Schema {
  return isRecord(schema.properties) ? schema.properties : {};
}

function nameList(value: unknown): value is string[] {
  if (!Array.isArray(value)) return false;
  const names = new Set(value);
  return names.size === value.length && [...names].every((name) => typeof name === "string");
}

function requirementWarning(code: WorkflowInputWarningCode, path: string, message: string, input = ""): WorkflowInputWarning {
  return { code, input, message: `${path}: ${message}` };
}

function checkRequirementNames(names: string[], properties: Schema, path: string): WorkflowInputWarning[] {
  const warnings: WorkflowInputWarning[] = [];
  for (const name of new Set(names)) {
    if (!Object.hasOwn(properties, name)) {
      warnings.push(requirementWarning("requirement_unknown_input", path, `unknown input ${jsonText(name)}.`, name));
    } else if (isPlatformFilled(name, properties[name])) {
      warnings.push(requirementWarning("requirement_non_user_input", path, `input ${jsonText(name)} is filled by the platform or engine.`, name));
    }
  }
  return warnings;
}

function parseRequirements(schema: Schema): { rules: RequirementRule[]; warnings: WorkflowInputWarning[] } {
  const rules: RequirementRule[] = [];
  const warnings: WorkflowInputWarning[] = [];
  const properties = inputProperties(schema);
  for (const keyword of ["anyOf", "oneOf"] as const) {
    if (!Object.hasOwn(schema, keyword)) continue;
    const branches = schema[keyword];
    if (!Array.isArray(branches) || branches.length === 0) {
      warnings.push(requirementWarning("requirement_invalid", keyword, "expected a non-empty array of required groups."));
      continue;
    }
    const groups: string[][] = [];
    for (const [index, branch] of branches.entries()) {
      const path = `${keyword}[${index}]`;
      if (!isRecord(branch) || Object.keys(branch).length !== 1 || !Object.hasOwn(branch, "required") || !nameList(branch.required)) {
        warnings.push(requirementWarning("requirement_invalid", path, 'expected an object with only "required", an array of unique input names.'));
        continue;
      }
      const issues = checkRequirementNames(branch.required, properties, path);
      warnings.push(...issues);
      if (issues.length === 0) groups.push(branch.required);
    }
    if (groups.length === branches.length) rules.push({ keyword, trigger: null, groups });
  }
  if (Object.hasOwn(schema, "dependentRequired")) {
    const dependencies = schema.dependentRequired;
    if (!isRecord(dependencies)) {
      warnings.push(requirementWarning("requirement_invalid", "dependentRequired", "expected an object mapping input names to required groups."));
    } else {
      for (const trigger of Object.keys(dependencies).sort()) {
        const path = `dependentRequired[${jsonText(trigger)}]`;
        const group = dependencies[trigger];
        if (!nameList(group)) {
          warnings.push(requirementWarning("requirement_invalid", path, "expected an array of unique input names.", trigger));
          continue;
        }
        const issues = checkRequirementNames([trigger, ...group], properties, path);
        warnings.push(...issues);
        if (issues.length === 0) rules.push({ keyword: "dependentRequired", trigger, groups: [group] });
      }
    }
  }
  if (warnings.length === 0 && rules.length > 0) warnings.push(...satisfiabilityWarnings(schema, properties, rules));
  return { rules, warnings };
}

/** The only two presence classes the linter needs to infer from a property. */
function rejectsPresence(property: unknown, filled: boolean): boolean {
  if (property === false) return true;
  if (!isRecord(property)) return false;
  const types = Array.isArray(property.type) ? property.type : [property.type];
  const matches = (value: unknown): boolean => (value !== null) === filled;
  return (typeof property.type === "string" || Array.isArray(property.type)) && !types.some((type) => (type !== "null") === filled)
    || Object.hasOwn(property, "const") && !matches(property.const)
    || Array.isArray(property.enum) && !property.enum.some(matches);
}

function requirementClosure(seed: Iterable<string>, dependencies: ReadonlyMap<string, string[]>): Set<string> {
  const filled = new Set(seed);
  // A Set iterator visits appended names; each name expands once, even in cycles.
  for (const name of filled) for (const dependency of dependencies.get(name) ?? []) filled.add(dependency);
  return filled;
}

function satisfiabilityWarnings(schema: Schema, properties: Schema, rules: RequirementRule[]): WorkflowInputWarning[] {
  const any = rules.find((rule) => rule.keyword === "anyOf")?.groups ?? [[]];
  const one = rules.find((rule) => rule.keyword === "oneOf")?.groups;
  const dependencies = new Map<string, string[]>();
  const mentioned = new Set<string>();
  for (const rule of rules) {
    if (rule.trigger !== null) {
      dependencies.set(rule.trigger, rule.groups[0]);
      mentioned.add(rule.trigger);
    }
    for (const group of rule.groups) for (const name of group) mentioned.add(name);
  }
  const propertyOf = (name: string): unknown => properties[name];
  const required = nameList(schema.required)
    ? schema.required.filter((name) => mentioned.has(name) && rejectsPresence(propertyOf(name), false))
    : [];
  const impossible = new Set([...mentioned].filter((name) => rejectsPresence(propertyOf(name), true)));
  const meets = (group: string[], filled: Set<string>): boolean => group.every((name) => filled.has(name));
  const viable = (filled: Set<string>): boolean =>
    ![...filled].some((name) => impossible.has(name)) &&
    (one === undefined || one.filter((group) => meets(group, filled)).length === 1);

  // Every solution includes one group from each choice. The smallest such candidate
  // includes root requirements and transitive dependencies; adding more can only add matches.
  const witnesses: Set<string>[] = [];
  for (const alternative of any) {
    for (const exclusive of one ?? [[]]) {
      const filled = requirementClosure([...required, ...alternative, ...exclusive], dependencies);
      if (viable(filled)) witnesses.push(filled);
    }
  }
  if (witnesses.length === 0) {
    return [requirementWarning("requirement_unsatisfiable", "START input requirements", "no filled input set can satisfy all rules.")];
  }
  const warnings: WorkflowInputWarning[] = [];
  for (const rule of rules) {
    if (rule.trigger !== null) {
      const trigger = rule.trigger;
      const activated = requirementClosure([trigger], dependencies);
      if (!witnesses.some((filled) => viable(new Set([...filled, ...activated])))) {
        warnings.push(requirementWarning("requirement_unsatisfiable", `dependentRequired[${jsonText(trigger)}]`, "the trigger cannot be filled while satisfying all rules.", trigger));
      }
    } else {
      for (const [index, group] of rule.groups.entries()) {
        if (!witnesses.some((filled) => meets(group, filled))) {
          warnings.push(requirementWarning("requirement_unsatisfiable", `${rule.keyword}[${index}]`, "this group cannot be filled while satisfying all rules."));
        }
      }
    }
  }
  return warnings;
}

/**
 * Read the rules on START's `input_schema` for the supplied values. Missing, null and
 * undefined are empty; defaults are not applied. A oneOf conflict has multiple groups
 * with nothing missing. Check `warnings` before using rules from an invalid schema.
 */
export function readWorkflowInputRequirements(inputSchema: unknown, values: unknown): WorkflowInputRequirementRead {
  if (!isRecord(inputSchema)) return { rules: [], warnings: [] };
  const { rules, warnings } = parseRequirements(inputSchema);
  const properties = inputProperties(inputSchema);
  const filled = (name: string): boolean => isRecord(values) && Object.hasOwn(values, name) && values[name] != null;
  const field = (name: string): WorkflowInputRequirementField => {
    const property = properties[name];
    const title = isRecord(property) ? property.title : undefined;
    return { name, title: typeof title === "string" && title.trim() !== "" ? title : name };
  };
  return {
    warnings,
    rules: rules.map(({ keyword, groups, trigger }) => {
      const evaluated = groups.map((group) => {
        const required = group.map(field);
        return { required, missing: required.filter(({ name }) => !filled(name)) };
      });
      const matches = evaluated.filter((group) => group.missing.length === 0).length;
      let status: WorkflowInputRequirementRule["status"] = "met";
      if (trigger !== null && !filled(trigger)) status = "inactive";
      else if (matches === 0) status = "missing";
      else if (keyword === "oneOf" && matches > 1) status = "conflict";
      return { keyword, trigger: trigger === null ? null : field(trigger), groups: evaluated, status };
    }),
  };
}

/** Validate START's cross-input rules. Ordinary property and value validation is separate. */
export function validateWorkflowInputRequirements(inputSchema: unknown, values: unknown): WorkflowInputRequirementValidation {
  const { rules, warnings } = readWorkflowInputRequirements(inputSchema, values);
  const unmet = rules.filter(({ status }) => status === "missing" || status === "conflict");
  return { valid: warnings.length === 0 && unmet.length === 0, unmet, warnings };
}

// --- START input versioning ---------------------------------------------------------------------

export type WorkflowInputBump = "none" | "patch" | "minor" | "major";

/** An input change that determines the minimum bump. */
export interface WorkflowInputBumpReason {
  code: string;
  input: string;
  message: string;
}

/** The minimum bump and its reasons, in stable input order. */
export interface WorkflowInputMinimumBump {
  bump: WorkflowInputBump;
  reasons: WorkflowInputBumpReason[];
}

const BUMP_DISPLAY = ["title", "description", "examples", "$comment", "deprecated", "readOnly", "writeOnly"];
const BUMP_BEHAVIOR = ["default", INPUT_TYPE_MARK, ENGINE_INJECTED_MARK, VERDICT_MARK];
const BUMP_ANNOTATIONS = new Set([...BUMP_DISPLAY, ...BUMP_BEHAVIOR, ALLOWED_MARK, "$schema", "$id"]);
const BUMP_TYPE_ATOMS = new Set(["null", "integer", "fractional", "string", "boolean", "array", "object"]);
const BUMP_REQUIREMENTS = ["anyOf", "oneOf", "dependentRequired"];
const BUMP_SCALAR_KEYWORDS = new Set([
  "type", "enum", "const", "not", "minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum",
  "multipleOf", "minLength", "maxLength",
]);

function bumpSchema(value: unknown): Schema {
  if (isRecord(value)) return value;
  return value === false ? { type: [] } : {};
}

function bumpNullableBranch(schema: Schema): Schema {
  const branches = schema.anyOf;
  if (!Array.isArray(branches) || branches.length !== 2 ||
      Object.keys(schema).some((key) => key !== "anyOf" && !BUMP_ANNOTATIONS.has(key))) return schema;
  for (const index of [0, 1]) {
    const nullBranch: unknown = branches[index];
    const other: unknown = branches[1 - index];
    if ((!jsonEqual(nullBranch, { type: "null" }) && !jsonEqual(nullBranch, { type: ["null"] })) || !isRecord(other)) continue;
    const declared = other.type;
    if (typeof declared !== "string" || declared === "null" || declared === "fractional" ||
        (!BUMP_TYPE_ATOMS.has(declared) && declared !== "number")) continue;
    const extra = new Set(["pattern", "items", "minItems", "maxItems", "uniqueItems", "minProperties", "maxProperties"]);
    if (Object.keys(other).some((key) => !BUMP_ANNOTATIONS.has(key) && !BUMP_SCALAR_KEYWORDS.has(key) && !extra.has(key))) continue;
    const { anyOf: _branches, ...annotations } = schema;
    const flattened: Schema = { ...other, ...annotations, type: [declared, "null"] };
    // The null branch is valid independently of the other branch's choices.
    if (Array.isArray(other.enum)) flattened.enum = [...other.enum, null];
    if (Object.hasOwn(other, "const")) {
      flattened.enum = [...(bumpChoices(other) ?? []), null];
      delete flattened.const;
    }
    if (Object.hasOwn(other, "not")) {
      const forbidden = forbiddenChoices(other);
      if (forbidden === null) return schema;
      flattened.not = { enum: forbidden.filter((choice) => choice !== null) };
    }
    return flattened;
  }
  return schema;
}

function bumpTypes(schema: Schema): Set<string> {
  if (!Object.hasOwn(schema, "type")) return new Set(BUMP_TYPE_ATOMS);
  const parts: unknown[] = Array.isArray(schema.type) ? schema.type : [schema.type];
  const atoms = new Set(parts.filter((part): part is string => typeof part === "string"));
  if (atoms.delete("number")) {
    atoms.add("integer");
    atoms.add("fractional");
  }
  return atoms;
}

function bumpBound(schema: Schema, lower: boolean, integer: boolean): [number, boolean] {
  const inclusive = schema[lower ? "minimum" : "maximum"];
  const exclusive = schema[lower ? "exclusiveMinimum" : "exclusiveMaximum"];
  const sign = lower ? 1 : -1;
  const included = isNumber(inclusive) ? sign * inclusive : -Infinity;
  const excluded = isNumber(exclusive) ? sign * exclusive : -Infinity;
  const bound = Math.max(included, excluded);
  const strict = excluded >= included && Number.isFinite(excluded);
  return integer && Number.isFinite(bound) ? [strict ? Math.floor(bound) + 1 : Math.ceil(bound), false] : [bound, strict];
}

function bumpChoices(schema: Schema): unknown[] | null {
  const options: unknown[] | null = Array.isArray(schema.enum) ? schema.enum : null;
  if (!Object.hasOwn(schema, "const")) return options;
  const choice = schema.const;
  return options === null || options.some((item) => jsonEqual(item, choice)) ? [choice] : [];
}

function forbiddenChoices(schema: Schema): unknown[] | null {
  if (!Object.hasOwn(schema, "not")) return [];
  const rule = schema.not;
  if (!isRecord(rule)) return null;
  const keys = Object.keys(rule);
  return keys.length && keys.every((key) => key === "const" || key === "enum") ? bumpChoices(rule) : null;
}

function choiceLoss(previous: unknown[], following: unknown[]): boolean {
  return previous.some((value) => !following.some((other) => jsonEqual(value, other)));
}

function bumpAnnotationChanged(previous: Schema, following: Schema, keys: readonly string[]): boolean {
  return keys.some((key) => !jsonEqual(previous[key], following[key]))
    || (Object.hasOwn(previous, "items") && Object.hasOwn(following, "items")
      && bumpAnnotationChanged(bumpSchema(previous.items), bumpSchema(following.items), keys));
}

function allowsMultiple(previous: unknown, following: unknown): boolean {
  if (!isNumber(following) || following <= 0) return true;
  if (!isNumber(previous) || previous < 0) return false;
  // Use the decimal on the wire; floating-point division can make 0.3 / 0.1
  // look non-integral even though the constraints divide exactly.
  const parts = (value: number): [bigint, number] => {
    const [mantissa, exponent = "0"] = String(value).split("e");
    const [whole, fraction = ""] = mantissa.split(".");
    return [BigInt(whole + fraction), Number(exponent) - fraction.length];
  };
  const [oldCoefficient, oldExponent] = parts(previous);
  const [newCoefficient, newExponent] = parts(following);
  const power = oldExponent - newExponent;
  return power >= 0
    ? oldCoefficient * 10n ** BigInt(power) % newCoefficient === 0n
    : oldCoefficient % (newCoefficient * 10n ** BigInt(-power)) === 0n;
}

/** Name the first constraint in following that may reject a previous value. */
function bumpValueLoss(previous: Schema, following: Schema): string | null {
  const previousTypes = bumpTypes(previous);
  const nextTypes = bumpTypes(following);
  if (previousTypes.size === 0) return null;
  const choicesBefore = bumpChoices(previous);
  const choicesAfter = bumpChoices(following);
  const forbiddenBefore = forbiddenChoices(previous);
  const forbiddenAfter = forbiddenChoices(following);
  if (choicesBefore !== null && forbiddenBefore !== null && forbiddenAfter !== null
      && [...Object.keys(previous), ...Object.keys(following)].every((key) => BUMP_SCALAR_KEYWORDS.has(key) || BUMP_ANNOTATIONS.has(key))
      && choicesBefore.every((choice) => choice === null || typeof choice !== "object")) {
    const accepts = (schema: Schema, choice: unknown): boolean => {
      const { not: _forbidden, ...scalar } = schema;
      return keywordProblem(scalar, choice) === null
        && !(forbiddenChoices(schema) ?? []).some((value) => jsonEqual(choice, value))
        && (!isNumber(choice) || allowsMultiple(Math.abs(choice), schema.multipleOf));
    };
    return choicesBefore.some((choice) => accepts(previous, choice) && !accepts(following, choice)) ? "choices" : null;
  }
  if ([...previousTypes].some((type) => !nextTypes.has(type))) return "type";
  if (choicesAfter !== null && (choicesBefore === null || choiceLoss(choicesBefore, choicesAfter))) return "choices";
  if (forbiddenBefore !== null && forbiddenAfter !== null) {
    if (choiceLoss(forbiddenAfter, forbiddenBefore)) return "forbidden choices";
  } else if (!jsonEqual(previous.not, following.not)) return "not";

  const handled = new Set(["type", "enum", "const", "not", "minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum", "multipleOf"]);
  if (previousTypes.has("integer") || previousTypes.has("fractional")) {
    const integer = !previousTypes.has("fractional");
    for (const lower of [true, false]) {
      const [old, oldStrict] = bumpBound(previous, lower, integer);
      const [next, nextStrict] = bumpBound(following, lower, integer);
      if (next > old || (next === old && nextStrict && !oldStrict)) return lower ? "minimum" : "maximum";
    }
    if (!allowsMultiple(previous.multipleOf ?? (integer ? 1 : undefined), following.multipleOf)) return "multipleOf";
  }

  for (const [kind, suffix] of [["string", "Length"], ["array", "Items"], ["object", "Properties"]]) {
    const low = `min${suffix}`;
    const high = `max${suffix}`;
    handled.add(low);
    handled.add(high);
    if (previousTypes.has(kind)) {
      for (const [key, fallback, sign] of [[low, 0, 1], [high, Infinity, -1]] as const) {
        const old = previous[key];
        const next = following[key];
        if (sign * (isNumber(next) ? next : fallback) > sign * (isNumber(old) ? old : fallback)) return key;
      }
    }
  }
  if (previousTypes.has("string") && Object.hasOwn(following, "pattern") && !jsonEqual(previous.pattern, following.pattern)) return "pattern";
  if (previousTypes.has("array")) {
    if (following.uniqueItems === true && previous.uniqueItems !== true) return "uniqueItems";
    if (!Array.isArray(previous.items) && !Array.isArray(following.items)) {
      const oldItem = bumpNullableBranch(bumpSchema(previous.items));
      const nextItem = bumpNullableBranch(bumpSchema(following.items));
      const nested = jsonEqual(oldItem, nextItem) ? null : bumpValueLoss(oldItem, nextItem);
      if (nested) return `items.${nested}`;
    } else if (!jsonEqual(previous.items, following.items)) return "items";
  }
  if (previousTypes.has("object")) {
    const oldExtra = previous.additionalProperties ?? true;
    const newExtra = following.additionalProperties ?? true;
    if (newExtra !== true && oldExtra !== false && !jsonEqual(oldExtra, newExtra)) return "additionalProperties";
  }
  for (const key of ["pattern", "uniqueItems", "items", "additionalProperties"]) handled.add(key);
  const keys = [...new Set([...Object.keys(previous), ...Object.keys(following)])].sort();
  return keys.find((key) => !handled.has(key) && !BUMP_ANNOTATIONS.has(key) && !jsonEqual(previous[key], following[key])) ?? null;
}

function requirementLoss(schema: Schema, rules: RequirementRule[], target: RequirementRule): boolean {
  const properties = inputProperties(schema);
  const mandatory = nameList(schema.required)
    ? schema.required.filter((name) => Object.hasOwn(properties, name) && rejectsPresence(bumpNullableBranch(bumpSchema(properties[name])), false))
    : [];
  const dependencies = new Map(rules.flatMap((rule) => rule.trigger === null ? [] : [[rule.trigger, rule.groups[0]]] as const));
  const alternatives = rules.find((rule) => rule.keyword === "anyOf")?.groups ?? [[]];
  const exclusive = rules.find((rule) => rule.keyword === "oneOf")?.groups;
  const meets = (group: string[], filled: Set<string>): boolean => group.every((name) => filled.has(name));

  // A missing group stays missing in a minimal source witness. Seed two
  // groups to look for a conflict; filling more inputs cannot resolve it.
  const seeds: string[][] = [target.trigger === null ? [] : [target.trigger]];
  if (target.keyword === "oneOf") {
    for (const [index, left] of target.groups.entries()) {
      for (const right of target.groups.slice(index + 1)) seeds.push([...left, ...right]);
    }
  }
  for (const seed of seeds) {
    for (const alternative of alternatives) {
      for (const group of exclusive ?? [[]]) {
        const filled = requirementClosure([...mandatory, ...seed, ...alternative, ...group], dependencies);
        if ([...filled].some((name) => !Object.hasOwn(properties, name) || rejectsPresence(bumpNullableBranch(bumpSchema(properties[name])), true))) continue;
        if (exclusive && exclusive.filter((choice) => meets(choice, filled)).length !== 1) continue;
        const matches = target.groups.filter((choice) => meets(choice, filled)).length;
        if (matches === 0 || (target.keyword === "oneOf" && matches > 1)) return true;
      }
    }
  }
  return false;
}

/**
 * Compare two START input schemas and return the minimum compatible version bump.
 * Unsupported validation changes are treated as potentially breaking. Reasons name
 * the inputs that determine the highest bump. An absent schema has no inputs.
 */
export function workflowDefinitionMinimumBump(previousInputSchema: unknown, nextInputSchema: unknown): WorkflowInputMinimumBump {
  const previous = bumpSchema(previousInputSchema);
  const following = bumpSchema(nextInputSchema);
  const oldProperties = inputProperties(previous);
  const newProperties = inputProperties(following);
  const levels: Record<Exclude<WorkflowInputBump, "none">, WorkflowInputBumpReason[]> = { major: [], minor: [], patch: [] };
  const add = (level: keyof typeof levels, code: string, name: string, detail: string): void => {
    levels[level].push({ code, input: name, message: `Input ${jsonText(name)} ${detail}.` });
  };
  const oldRequired = new Set(nameList(previous.required) ? previous.required : []);
  const newRequired = new Set(nameList(following.required) ? following.required : []);
  const names = [...new Set([...Object.keys(oldProperties), ...Object.keys(newProperties), ...oldRequired, ...newRequired])].sort();
  if (names.length) {
    const ignored = new Set([...BUMP_ANNOTATIONS, ...BUMP_REQUIREMENTS, "properties", "required"]);
    const root = (schema: Schema): Schema => ({ type: "object", ...Object.fromEntries(Object.entries(schema).filter(([key]) => !ignored.has(key))) });
    const oldRoot = root(previous);
    const newRoot = root(following);
    const narrowing = bumpValueLoss(oldRoot, newRoot);
    if (narrowing) add("major", "input_object_narrowed", names[0], `belongs to a stricter START object (${narrowing})`);
    else {
      const widening = bumpValueLoss(newRoot, oldRoot);
      if (widening) add("minor", "input_object_widened", names[0], `belongs to a less restrictive START object (${widening})`);
    }
  }
  for (const name of names) {
    const wasDeclared = Object.hasOwn(oldProperties, name);
    const isDeclared = Object.hasOwn(newProperties, name);
    if (wasDeclared && !isDeclared) add("major", "input_removed", name, "was removed");
    else if (newRequired.has(name) && !oldRequired.has(name)) add("major", "input_required", name, "is now required");
    else if (!wasDeclared && isDeclared) add("minor", "input_added", name, "was added");
    else if (oldRequired.has(name) && !newRequired.has(name)) add("minor", "input_optional", name, "is now optional");
    if (!wasDeclared || !isDeclared) continue;
    const before = bumpNullableBranch(bumpSchema(oldProperties[name]));
    const after = bumpNullableBranch(bumpSchema(newProperties[name]));
    if (jsonEqual(before, after)) continue;
    const narrowing = bumpValueLoss(before, after);
    if (narrowing) {
      add("major", "input_values_rejected", name, `may reject previous values (${narrowing})`);
      continue;
    }
    const widening = bumpValueLoss(after, before);
    if (widening) add("minor", "input_values_accepted", name, `accepts more values (${widening})`);
    else if (bumpAnnotationChanged(before, after, BUMP_BEHAVIOR)) add("minor", "input_behavior_changed", name, "has a behavior change");
    else if (bumpAnnotationChanged(before, after, BUMP_DISPLAY)) add("patch", "input_display_changed", name, "has a display change");
  }

  if (bumpAnnotationChanged(previous, following, BUMP_REQUIREMENTS)) {
    const before = parseRequirements(previous);
    const after = parseRequirements(following);
    if ([...before.warnings, ...after.warnings].some((warning) => warning.code !== "requirement_unsatisfiable")) {
      if (names.length) add("major", "requirements_unclassified", names[0], "belongs to a changed schema with unsupported or invalid requirements");
    } else {
      for (const [schema, source, targets, level, code, detail] of [
        [previous, before.rules, after.rules, "major", "requirement_tightened", "is affected by a tighter"],
        [following, after.rules, before.rules, "minor", "requirement_relaxed", "is affected by a looser"],
      ] as const) {
        for (const target of targets) {
          if (!requirementLoss(schema, source, target)) continue;
          const affected = target.trigger === null ? [...new Set(target.groups.flat())].sort() : [target.trigger];
          for (const name of affected.length ? affected : names.slice(0, 1)) add(level, code, name, `${detail} ${target.keyword} requirement`);
        }
      }
    }
  }
  for (const bump of ["major", "minor", "patch"] as const) {
    const reasons = levels[bump];
    if (reasons.length) {
      reasons.sort((left, right) => left.input < right.input ? -1 : Number(left.input > right.input));
      return { bump, reasons };
    }
  }
  return { bump: "none", reasons: [] };
}

// --- helpers ------------------------------------------------------------------------------------

const HELPER_RESERVED: ReadonlySet<string> = new Set([
  "type", "format", "items", "enum", "const", "minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum", "not",
  INPUT_TYPE_MARK, ALLOWED_MARK, "description", "default",
]);

/** Options of a `WorkflowInputBuilder` helper: `allowed` (operator → value), `default`, `nullable`, then any other JSON Schema keyword. */
export interface WorkflowInputOptions {
  allowed?: Partial<Record<TekkCheckOperator, unknown>>;
  default?: unknown;
  nullable?: boolean;
  [keyword: string]: unknown;
}

function build(
  inputType: TekkWorkflowInputType,
  description: unknown,
  allowed: unknown,
  options: WorkflowInputOptions,
): Record<string, unknown> {
  if (typeof description !== "string" || description.trim() === "") {
    throw new Error("description is required: every input needs one a user can read");
  }
  if ("default" in options && !spec(inputType).default_allowed) {
    throw new Error(`a ${inputType} input takes no default: file IDs belong to one project`);
  }
  const passthrough = Object.keys(options).filter((key) => !["allowed", "default", "nullable"].includes(key));
  const refused = passthrough.filter((key) => HELPER_RESERVED.has(key)).sort();
  if (refused.length > 0) {
    throw new Error(`the helper writes ${refused.join(", ")}: state limits with allowed= and a default with default=`);
  }
  const schema: Schema = clone(spec(inputType).shape);
  if (options.nullable) schema.type = [schema.type, "null"];
  const xAllowed: Partial<Record<TekkCheckOperator, unknown>> = {};
  for (const [operator, value] of Object.entries((allowed ?? {}) as Record<string, unknown>)) {
    if (!Object.hasOwn(WORKFLOW_INPUT_OPERATORS, operator)) {
      throw new Error(`unknown operator '${operator}'; allowed: ${OPERATOR_NAMES.join(", ")}`);
    }
    const fitting = allowedOperators(inputType);
    if (!fitting.includes(operator as TekkCheckOperator)) {
      throw new Error(`${operator} does not fit a ${inputType} input; allowed: ${fitting.join(", ")}`);
    }
    setPath(schema, keywordPath(operator as TekkCheckOperator, inputType), clone(value));
    xAllowed[operator as TekkCheckOperator] = clone(value);
  }
  schema[ALLOWED_MARK] = xAllowed;
  if ("default" in options) schema.default = options.default;
  schema.description = description;
  schema[INPUT_TYPE_MARK] = inputType;
  for (const key of passthrough) schema[key] = clone(options[key]);
  return schema;
}

function buildSimple(inputType: TekkWorkflowInputType, helper: string, description: unknown, options: WorkflowInputOptions): Schema {
  if ("allowed" in options) throw new TypeError(`allowed is not a parameter of WorkflowInputBuilder.${helper}()`);
  return build(inputType, description, null, options);
}

/**
 * Write one input's schema with `x-input-type`, `x-allowed` and the standard keywords together.
 *
 * Every helper takes `description` first (required) and returns the property schema:
 *
 * ```ts
 * min_confidence: WorkflowInputBuilder.number("Smallest confidence a finding needs.", { allowed: { GT: 0, LTE: 1 }, default: 0.6 })
 * ```
 *
 * `allowed` maps an operator to its value; the helper writes both `x-allowed` and the
 * keyword it restates. `nullable: true` lets the input be empty (`[T, "null"]`). Other
 * keywords (`title`, `minLength`, ...) pass through. The keywords an operator restates,
 * `default` and `description` are refused: state them through the options.
 */
export const WorkflowInputBuilder = {
  /** A number input the user types, with or without decimals. */
  number: (description: string, options: WorkflowInputOptions = {}): Record<string, unknown> => build("NUMBER", description, options.allowed, options),
  /** A whole-number input the user types. */
  integer: (description: string, options: WorkflowInputOptions = {}): Record<string, unknown> => build("INTEGER", description, options.allowed, options),
  /** A yes or no switch. */
  boolean: (description: string, options: WorkflowInputOptions = {}): Record<string, unknown> => buildSimple("BOOLEAN", "boolean", description, options),
  /** One option from a fixed list; the list is written as `enum` and restated as `IN`. */
  choice: (description: string, options: WorkflowInputOptions & { choices: readonly string[] }): Record<string, unknown> => {
    const choices = options.choices;
    if (!Array.isArray(choices) || choices.length === 0 || !choices.every((choice) => typeof choice === "string")) {
      throw new Error("choices must be a non-empty list of strings");
    }
    const { choices: _choices, ...rest } = options;
    return build("CHOICE", description, { IN: choices }, rest);
  },
  /** A single line of text. */
  text: (description: string, options: WorkflowInputOptions = {}): Record<string, unknown> => build("TEXT", description, options.allowed, options),
  /** Several lines of text; `IN` lists the items allowed (`items.enum`). */
  textList: (description: string, options: WorkflowInputOptions = {}): Record<string, unknown> => build("TEXT_LIST", description, options.allowed, options),
  /** One CDS file the user picks, by its file ID. Takes no default: file IDs belong to one project. */
  file: (description: string, options: WorkflowInputOptions = {}): Record<string, unknown> => buildSimple("FILE", "file", description, options),
  /** Several CDS files the user picks, by their file IDs. Takes no default. */
  fileList: (description: string, options: WorkflowInputOptions = {}): Record<string, unknown> => buildSimple("FILE_LIST", "fileList", description, options),
} as const;
