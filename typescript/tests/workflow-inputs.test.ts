/**
 * Tests for the workflow input contract (#357): the same vectors as the Python SDK, the
 * byte-identical JSON copies, the helpers and the root re-export.
 */
import { readFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";

import * as sdk from "../src/index.js";
import {
  ALLOWED_MARK,
  ENGINE_INJECTED_MARK,
  FILE_FORMAT,
  INPUT_TYPE_MARK,
  PLATFORM_FILLED_INPUTS,
  WORKFLOW_INPUT_OPERATORS,
  WORKFLOW_INPUT_TYPES,
  WORKFLOW_INPUT_TYPES_VERSION,
  WORKFLOW_INPUT_VERDICT_OPERATORS,
  WORKFLOW_INPUT_WARNING_CODES,
  TekkCheckOperatorEnum,
  TekkCheckRoleEnum,
  TekkWorkflowInputTypeEnum,
  WorkflowInputBuilder,
  type TekkWorkflowInputType,
  type TekkCheckRole,
  type WorkflowInputOptions,
  jsonText,
  VERDICT_MARK,
  workflowInputContractDifferences,
  workflowInputContractToCopy,
  workflowInputTypeOf,
  workflowInputVerdictTypeOf,
  workflowInputWarnings,
  workflowDefinitionInputWarnings,
} from "../src/workflow-inputs.js";
import contractJson from "../src/workflow-input-types.json" with { type: "json" };
import definitionVectorsJson from "../src/workflow-input-definition-vectors.json" with { type: "json" };
import requirementVectors from "../src/workflow-input-requirement-vectors.json" with { type: "json" };
import vectorsJson from "../src/workflow-input-vectors.json" with { type: "json" };
import { TekkCheckOperatorEnum as OperatorEnumFromCheckVerdict } from "../src/check-verdict.js";

const HERE = dirname(fileURLToPath(import.meta.url));
const TS = resolve(HERE, "..", "src");
const PY = resolve(HERE, "..", "..", "python", "canvastekk_workflow_sdk", "data", "schemas", "workflow-input-types");

interface VectorWarning {
  code: string;
  message: string;
}
interface VectorCase {
  name: string;
  input: string;
  schema: Record<string, unknown>;
  input_type: TekkWorkflowInputType | null;
  warnings: VectorWarning[];
  helper?: string;
  args?: Record<string, unknown>;
}
const cases = (vectorsJson as { cases: VectorCase[] }).cases;
const contract = contractJson as unknown as Record<string, unknown>;
const inputTypes = Object.values(TekkWorkflowInputTypeEnum) as TekkWorkflowInputType[];
const operators = Object.values(TekkCheckOperatorEnum);

interface DefinitionVectorWarning extends VectorWarning {
  input: string;
}
interface DefinitionVectorCase {
  name: string;
  covers: string[];
  expected: DefinitionVectorWarning[];
  /** Present alone (with `node_input_schemas`) when the case brings its own spec; otherwise `edges` over the shared schema. */
  spec?: unknown;
  edges?: unknown;
  input_schema?: unknown;
  node_input_schemas?: unknown;
}
const definition = definitionVectorsJson as unknown as {
  version: string;
  input_schema: unknown;
  node_input_schemas: unknown;
  cases: DefinitionVectorCase[];
};
type NodeInputSchemas = Parameters<typeof workflowDefinitionInputWarnings>[1];

/** A definition vector's spec and node input schemas: its own when it brings a spec, else its edges over the shared ones. */
function definitionCase(testCase: DefinitionVectorCase): { spec: unknown; nodeInputSchemas: unknown } {
  if (Object.hasOwn(testCase, "spec")) return { spec: testCase.spec, nodeInputSchemas: testCase.node_input_schemas };
  return {
    spec: { input_schema: Object.hasOwn(testCase, "input_schema") ? testCase.input_schema : definition.input_schema, edges: testCase.edges },
    nodeInputSchemas: Object.hasOwn(testCase, "node_input_schemas") ? testCase.node_input_schemas : definition.node_input_schemas,
  };
}

const SKIP_RULE_CASES = definition.cases.filter((testCase) => testCase.name.startsWith("skip_"));

type Helper = (description: string, options: WorkflowInputOptions & { choices?: readonly string[] }) => unknown;

function helperNamed(name: string): Helper {
  const key = name.replace(/_([a-z])/g, (_match, letter: string) => letter.toUpperCase());
  const helper = (WorkflowInputBuilder as unknown as Record<string, Helper>)[key];
  if (!helper) throw new Error(`no WorkflowInputBuilder.${key}`);
  return helper;
}

function runCase(testCase: VectorCase): { inputType: string | null; warnings: string[] } {
  let schema = testCase.schema;
  if (testCase.helper) {
    const { description, ...rest } = testCase.args as WorkflowInputOptions & { description: string };
    schema = helperNamed(testCase.helper)(description, rest) as Record<string, unknown>;
    expect(schema, testCase.name).toEqual(testCase.schema);
  }
  return {
    inputType: workflowInputTypeOf(schema),
    warnings: workflowInputWarnings({ type: "object", properties: { [testCase.input]: schema } }).map((w) => `${w.code}|${w.input}|${w.message}`),
  };
}

describe("workflow input vectors (shared with the Python SDK)", () => {
  it("has the expected shape", () => {
    expect(cases.length).toBeGreaterThanOrEqual(180);
    expect(new Set(cases.map((c) => c.name)).size).toBe(cases.length);
  });

  for (const testCase of cases) {
    it(testCase.name, () => {
      const { inputType, warnings } = runCase(testCase);
      expect(inputType).toBe(testCase.input_type);
      expect(warnings).toEqual(testCase.warnings.map((w) => `${w.code}|${testCase.input}|${w.message}`));
    });
  }
});

describe("byte-identical copies of the Python data files", () => {
  it("workflow-input-types.json equals the Python package's current contract", () => {
    expect(WORKFLOW_INPUT_TYPES_VERSION).toBe("1.2.0");
    const python = readFileSync(join(PY, `${WORKFLOW_INPUT_TYPES_VERSION}.json`));
    const copy = readFileSync(join(TS, "workflow-input-types.json"));
    expect(copy.equals(python)).toBe(true);
  });

  it("names the definition check since 1.2.0 and keeps every 1.1.0 table", () => {
    expect(contract.definition_input_warnings).toMatchObject({
      code: "wired_input_mismatch",
      start_node_slug: "__start__",
      end_node_slug: "__end__",
    });
    const previous = JSON.parse(readFileSync(join(PY, "1.1.0.json"), "utf8")) as Record<string, unknown>;
    expect(Object.keys(contract).filter((key) => !(key in previous))).toEqual(["definition_input_warnings"]);
    for (const key of Object.keys(previous).filter((name) => name !== "$id" && name !== "version")) {
      expect(contract[key], key).toEqual(previous[key]);
    }
  });

  it("workflow-input-vectors.json equals the Python package's vectors/1.0.0.json", () => {
    const python = readFileSync(join(PY, "vectors", "1.0.0.json"));
    const copy = readFileSync(join(TS, "workflow-input-vectors.json"));
    expect(copy.equals(python)).toBe(true);
  });

  it("workflow-input-requirement-vectors.json equals the Python package's vectors/1.1.0.json", () => {
    const python = readFileSync(join(PY, "vectors", "1.1.0.json"));
    const copy = readFileSync(join(TS, "workflow-input-requirement-vectors.json"));
    expect(copy.equals(python)).toBe(true);
  });

  it("workflow-input-definition-vectors.json equals the Python package's vectors/1.2.0.json", () => {
    const python = readFileSync(join(PY, "vectors", "1.2.0.json"));
    const copy = readFileSync(join(TS, "workflow-input-definition-vectors.json"));
    expect(copy.equals(python)).toBe(true);
    expect(definition.version).toBe("1.2.0");
  });

  it("the module's tables are the Python file's tables", () => {
    expect(WORKFLOW_INPUT_TYPES).toEqual(contract.input_types);
    expect(WORKFLOW_INPUT_OPERATORS).toEqual(contract.operators);
    expect(WORKFLOW_INPUT_VERDICT_OPERATORS).toEqual(contract.verdict_operators);
    expect([...PLATFORM_FILLED_INPUTS]).toEqual(contract.platform_filled_inputs);
    expect(WORKFLOW_INPUT_TYPES_VERSION).toBe(contract.version);
    const marks = contract.marks as Record<string, string>;
    expect([INPUT_TYPE_MARK, ALLOWED_MARK, ENGINE_INJECTED_MARK]).toEqual([marks.input_type, marks.allowed, marks.engine_injected]);
  });
});

describe("workflow input wiring", () => {
  it.each(vectorsJson.wiring)("$name", ({ start, node, differences, copy }) => {
    expect(jsonText(workflowInputContractDifferences(start, node))).toBe(jsonText(differences));
    expect(jsonText(workflowInputContractDifferences(node, start))).toBe(jsonText(differences));
    expect(jsonText(workflowInputContractToCopy(node))).toBe(jsonText(copy));
  });

  it("copies only own declarations", () => {
    const items: unknown = Object.create({ maxLength: 8 });
    const node: unknown = Object.assign(Object.create({ description: "inherited" }), { items });
    expect(workflowInputContractToCopy(node)).toEqual({});
  });

  it("re-exports the helpers from the root and verdict vocabulary from the subpath", () => {
    expect(sdk.workflowInputContractDifferences).toBe(workflowInputContractDifferences);
    expect(sdk.workflowInputContractToCopy).toBe(workflowInputContractToCopy);
    const role: TekkCheckRole = TekkCheckRoleEnum.LIMIT;
    expect(role).toBe("LIMIT");
    expect(TekkCheckRoleEnum).toBe(sdk.TekkCheckRoleEnum);
    expect(VERDICT_MARK).toBe(sdk.VERDICT_MARK);
  });
});

describe("workflow input definition vectors (shared with the Python SDK)", () => {
  const isObject = (value: unknown): value is Record<string, unknown> => typeof value === "object" && value !== null && !Array.isArray(value);

  it("has the expected shape", () => {
    const names = definition.cases.map((testCase) => testCase.name);
    expect(names.length).toBeGreaterThanOrEqual(29);
    expect(new Set(names).size).toBe(names.length);
  });

  it("accepts registry entries typed as an interface without an index signature", () => {
    interface RegistryEntry {
      slug: string;
      input_schema: Record<string, unknown>;
      version: string;
    }
    const registry: Record<string, RegistryEntry> = {
      start: { slug: "__start__", input_schema: {}, version: "1.0.0" },
    };
    expect(workflowDefinitionInputWarnings({}, registry)).toEqual([]);
  });

  for (const testCase of definition.cases) {
    it(testCase.name, () => {
      const { spec, nodeInputSchemas } = definitionCase(testCase);
      expect(jsonText(workflowDefinitionInputWarnings(spec, nodeInputSchemas as NodeInputSchemas))).toBe(jsonText(testCase.expected));
    });
  }

  it("differs from the engine's rule only by the cross-input warnings", () => {
    // The engine lints START without `{ start: true }`: the requirement codes are the only warnings it does not return.
    for (const testCase of definition.cases) {
      const { spec } = definitionCase(testCase);
      const engineRule = [
        ...workflowInputWarnings(isObject(spec) ? spec.input_schema : undefined),
        ...testCase.expected.filter((warning) => warning.code === "wired_input_mismatch"),
      ];
      expect(testCase.expected.filter((warning) => !warning.code.startsWith("requirement_")), testCase.name).toEqual(engineRule);
    }
  });

  it("covers every rule the ticket lists, and every skip rule keeps a twin edge reporting", () => {
    const byName = new Map(definition.cases.map((testCase) => [testCase.name, testCase]));
    for (const name of [
      "cwe_one_sided_input_type",
      "cwe_different_allowed_values",
      "cwe_different_descriptions",
      "cwe_pcc_absolute_deviation_seed_is_clean",
      "clean_definition",
      "start_lint_and_cross_input_warnings_precede_wired_mismatches",
      "cross_input_requirement_warning_without_wired_mismatch",
      "mismatched_wired_inputs_report_in_edge_order",
      "skip_generic_from_output",
      "skip_generic_to_input",
      "skip_literal_from_output_prefix",
      "skip_dotted_paths",
      "skip_failure_edge",
      "skip_edges_not_from_start",
      "skip_edges_into_end",
      "missing_node_schemas_lints_start_only",
      "unresolved_node_skips_only_its_edges",
      "malformed_edges_are_skipped_and_later_edges_still_report",
    ]) {
      expect(byName.has(name), name).toBe(true);
    }
    expect(new Set(definition.cases.flatMap((testCase) => testCase.covers))).toEqual(
      new Set([
        "clean_spec", "start_lint", "cross_input_requirement_warnings", "cwe_case", "matching_wired_inputs",
        "mismatched_wired_inputs", "missing_node_schemas", "malformed_spec", "skip_generic_from_output", "skip_generic_to_input",
        "skip_literal_from_output", "skip_dotted_path", "skip_failure_edge", "skip_edge_not_from_start", "skip_edge_into_end",
      ]),
    );
    expect(SKIP_RULE_CASES).toHaveLength(7);
    for (const testCase of SKIP_RULE_CASES) {
      expect(testCase.expected.map(({ code, input }) => [code, input]), testCase.name).toEqual([["wired_input_mismatch", "limit"]]);
    }
  });
});

describe("the contract", () => {
  it("names every input type and operator in the data's order", () => {
    expect(inputTypes).toEqual(Object.keys(contract.input_types as object));
    expect(operators).toEqual(Object.keys(contract.operators as object));
    expect(WORKFLOW_INPUT_WARNING_CODES).toContain("check_failed");
    const exercised = [
      ...cases.flatMap((c) => c.warnings.map((w) => w.code)),
      ...requirementVectors.cases.flatMap((c) => c.warnings.map((w) => w.code)),
      ...definition.cases.flatMap((c) => c.expected.map((w) => w.code)),
    ];
    expect(new Set(exercised)).toEqual(new Set(WORKFLOW_INPUT_WARNING_CODES.filter((code) => code !== "check_failed")));
  });

  it.each(inputTypes)("%s's shape infers to itself", (inputType) => {
    expect(workflowInputTypeOf(WORKFLOW_INPUT_TYPES[inputType].shape)).toBe(inputType);
    expect(WORKFLOW_INPUT_TYPES[inputType].default_allowed).toBe(inputType !== "FILE" && inputType !== "FILE_LIST");
  });

  it("keeps TekkCheckOperatorEnum the one exported by check-verdict", () => {
    expect(TekkCheckOperatorEnum).toBe(OperatorEnumFromCheckVerdict);
  });

  it("classifies for x-verdict by shape only", () => {
    expect(workflowInputVerdictTypeOf({ type: "number", "x-input-type": "TEXT" })).toBe("number");
    expect(workflowInputVerdictTypeOf({ type: "integer", format: "cds-file-id" })).toBe("number");
    expect(workflowInputVerdictTypeOf({ type: "array", items: { type: "string" } })).toBe("string_list");
    expect(workflowInputVerdictTypeOf({ type: "array", items: { type: "integer", format: "cds-file-id" } })).toBeNull();
    expect(workflowInputVerdictTypeOf({ anyOf: [{ type: "string" }, { type: "null" }] })).toBeNull();
    expect(workflowInputVerdictTypeOf({ type: ["number", "integer"] })).toBe("number");
  });

  it.each([
    [1500.0, "1500"],
    [2e-7, "2e-7"],
    [1e-6, "0.000001"],
    [1e21, "1e+21"],
    [1.2345678901234568e20, "123456789012345680000"],
    [-0, "0"],
    [Number.POSITIVE_INFINITY, "null"],
    [Number.NaN, "null"],
    ["a\"b", '"a\\"b"'],
    [["a", 1, null, false], '["a",1,null,false]'],
  ])("jsonText(%j) is %s (the Python SDK prints the same)", (value, expected) => {
    expect(jsonText(value)).toBe(expected);
  });
});

describe("WorkflowInputBuilder", () => {
  it("writes the type, the operators and the keywords together", () => {
    expect(WorkflowInputBuilder.number("Smallest confidence.", { allowed: { GT: 0, LTE: 1 }, default: 0.6 })).toEqual({
      type: "number",
      exclusiveMinimum: 0,
      maximum: 1,
      default: 0.6,
      description: "Smallest confidence.",
      [INPUT_TYPE_MARK]: "NUMBER",
      [ALLOWED_MARK]: { GT: 0, LTE: 1 },
    });
    expect(WorkflowInputBuilder.textList("Tags.", { allowed: { IN: ["a"] } }).items).toEqual({ type: "string", enum: ["a"] });
    expect(WorkflowInputBuilder.fileList("The models.")).toMatchObject({ [INPUT_TYPE_MARK]: "FILE_LIST", items: { type: "integer", format: FILE_FORMAT } });
  });

  it.each(Object.keys(WorkflowInputBuilder))("%s requires a description", (name) => {
    const helper = helperNamed(name);
    expect(() => (helper as (description?: string) => unknown)()).toThrow();
    for (const blank of ["", "   ", undefined, 5]) {
      expect(() => helperNamed(name)(blank as string, { choices: ["a"] })).toThrow(/description is required/);
    }
  });

  it.each(Object.keys(WorkflowInputBuilder))("%s produces zero warnings", (name) => {
    const options = name === "choice" ? { choices: ["a", "b"] } : name === "textList" ? { allowed: { IN: ["a"] } } : {};
    const schema = helperNamed(name)("Described.", options);
    expect(workflowInputWarnings({ type: "object", properties: { x: schema } })).toEqual([]);
    expect(workflowInputTypeOf(schema)).not.toBeNull();
  });

  it("refuses what it writes, unknown operators and unfitting operators", () => {
    for (const refused of ["type", "format", "items", "enum", "const", "minimum", "exclusiveMaximum", "not", INPUT_TYPE_MARK, ALLOWED_MARK]) {
      expect(() => WorkflowInputBuilder.number("D.", { [refused]: 1 })).toThrow(/the helper writes/);
    }
    expect(() => WorkflowInputBuilder.number("D.", { allowed: { OVER: 1 } as never })).toThrow(/unknown operator/);
    expect(() => WorkflowInputBuilder.text("D.", { allowed: { GT: 1 } })).toThrow(/GT does not fit a TEXT input/);
    expect(() => WorkflowInputBuilder.number("D.", { allowed: { IN: [1] } })).toThrow(/IN does not fit a NUMBER input/);
    expect(() => WorkflowInputBuilder.file("D.", { default: 7 })).toThrow(/takes no default/);
    expect(() => WorkflowInputBuilder.choice("D.", { choices: [] })).toThrow(/non-empty list of strings/);
    expect(() => WorkflowInputBuilder.boolean("D.", { allowed: { EQ: true } })).toThrow(TypeError);
  });

  it("passes other keywords through and supports nullable", () => {
    const schema = WorkflowInputBuilder.text("A code.", { nullable: true, pattern: "^\\d+$", title: "Code" });
    expect(schema.type).toEqual(["string", "null"]);
    expect(schema.pattern).toBe("^\\d+$");
    expect(workflowInputWarnings({ type: "object", properties: { code: { ...schema, default: null } } })).toEqual([]);
  });
});

describe("workflowInputWarnings", () => {
  it.each([null, {}, { type: "object" }, { type: "object", properties: "nope" }, { type: "object", properties: { x: 5 } }])(
    "tolerates %j",
    (inputSchema) => {
      expect(workflowInputWarnings(inputSchema)).toEqual([]);
    },
  );

  it("reports a broken pattern as check_failed instead of throwing", () => {
    expect(workflowInputWarnings({ type: "object", properties: { x: { type: "string", pattern: "(", default: "a", description: "d" } } })).toEqual([
      { code: "check_failed", input: "x", message: "Input 'x' could not be checked (SyntaxError)." },
    ]);
  });

  it("is re-exported from the package root", () => {
    expect(sdk.workflowInputWarnings).toBe(workflowInputWarnings);
    expect(sdk.workflowInputTypeOf).toBe(workflowInputTypeOf);
    expect(sdk.workflowDefinitionInputWarnings).toBe(workflowDefinitionInputWarnings);
    expect(sdk.TekkWorkflowInputTypeEnum).toBe(TekkWorkflowInputTypeEnum);
    expect(sdk.WorkflowInputBuilder).toBe(WorkflowInputBuilder);
  });
});
