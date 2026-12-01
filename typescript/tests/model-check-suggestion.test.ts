import { describe, it, expect } from "vitest";
import { readFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import AjvModule, { type ValidateFunction } from "ajv";
import {
  MODEL_CHECK_SUGGESTION_SCHEMA,
  MODEL_CHECK_SUGGESTION_SCHEMA_VERSION_0_2_0,
  MODEL_CHECK_SUGGESTION_SCHEMA_VERSION_0_3_0,
  MODEL_CHECK_SUGGESTION_BODY_SCHEMA_0_2_0,
  MODEL_CHECK_SUGGESTION_BODY_SCHEMA_0_3_0,
} from "../src/model-check-suggestion.js";
import * as sdk from "../src/index.js";

const Ajv = AjvModule.default ?? AjvModule;
const REPO = resolve(dirname(fileURLToPath(import.meta.url)), "..", "..");
const CANONICAL = join(REPO, "schemas", "result-body", "model_check.suggestion");

/** The part of a suggestion body the vectors touch; every other key is free. */
interface Suggestion {
  text: string;
  implication: string;
  clause_ref?: string;
}
interface Group {
  check: string;
  requirement?: string;
  suggestions: Suggestion[];
  clause_ref?: string;
}
interface Body {
  source: { project_id: number; check_workflow_run_id: string; check_workflow_definition_id: string; workflow_run_id?: string };
  workflow_definition_version: string;
  ai: { provider: string; prompt_overridden: boolean | string };
  checks: Group[];
  verdict?: string;
}
/** The part of a schema the additive check reads. */
interface SchemaView {
  $id: string;
  title: string;
  description: string;
  properties: Record<string, unknown>;
  definitions: {
    source: unknown;
    ai: unknown;
    suggestion: unknown;
    group: { required: string[]; properties: Record<string, Record<string, unknown>> };
  };
}
type Patch = (body: Body) => void;

const load = <T>(...parts: string[]): T => JSON.parse(readFileSync(join(CANONICAL, ...parts), "utf8")) as T;
const example02 = (): Body => load<Body>("examples", "two-failed-checks-0.2.0.json");
const example03 = (): Body => load<Body>("examples", "with-requirement-0.3.0.json");

const validateV02: ValidateFunction = new Ajv().compile(MODEL_CHECK_SUGGESTION_BODY_SCHEMA_0_2_0);
const validateV03: ValidateFunction = new Ajv().compile(MODEL_CHECK_SUGGESTION_BODY_SCHEMA_0_3_0);

describe("model_check.suggestion embedded schemas (#330)", () => {
  it("equal the canonical files", () => {
    expect(MODEL_CHECK_SUGGESTION_BODY_SCHEMA_0_2_0).toEqual(load("0.2.0.json"));
    expect(MODEL_CHECK_SUGGESTION_BODY_SCHEMA_0_3_0).toEqual(load("0.3.0.json"));
  });

  it("are well-formed draft-07 schemas with distinct ids", () => {
    const ajv = new Ajv();
    expect(ajv.validateSchema(MODEL_CHECK_SUGGESTION_BODY_SCHEMA_0_2_0)).toBe(true);
    expect(ajv.validateSchema(MODEL_CHECK_SUGGESTION_BODY_SCHEMA_0_3_0)).toBe(true);
    expect(MODEL_CHECK_SUGGESTION_BODY_SCHEMA_0_2_0.$id).toBe("urn:canvastekk:result-body:model_check.suggestion:0.2.0");
    expect(MODEL_CHECK_SUGGESTION_BODY_SCHEMA_0_3_0.$id).toBe("urn:canvastekk:result-body:model_check.suggestion:0.3.0");
  });

  it("are exported from the package root", () => {
    expect(sdk.MODEL_CHECK_SUGGESTION_SCHEMA).toBe(MODEL_CHECK_SUGGESTION_SCHEMA);
    expect(sdk.MODEL_CHECK_SUGGESTION_SCHEMA).toBe("model_check.suggestion");
    expect(sdk.MODEL_CHECK_SUGGESTION_SCHEMA_VERSION_0_2_0).toBe(MODEL_CHECK_SUGGESTION_SCHEMA_VERSION_0_2_0);
    expect(MODEL_CHECK_SUGGESTION_SCHEMA_VERSION_0_2_0).toBe("0.2.0");
    expect(sdk.MODEL_CHECK_SUGGESTION_SCHEMA_VERSION_0_3_0).toBe(MODEL_CHECK_SUGGESTION_SCHEMA_VERSION_0_3_0);
    expect(MODEL_CHECK_SUGGESTION_SCHEMA_VERSION_0_3_0).toBe("0.3.0");
    expect(sdk.MODEL_CHECK_SUGGESTION_BODY_SCHEMA_0_2_0).toBe(MODEL_CHECK_SUGGESTION_BODY_SCHEMA_0_2_0);
    expect(sdk.MODEL_CHECK_SUGGESTION_BODY_SCHEMA_0_3_0).toBe(MODEL_CHECK_SUGGESTION_BODY_SCHEMA_0_3_0);
  });

  it("0.3.0 differs from 0.2.0 only by the check description and the optional requirement", () => {
    const a = load<SchemaView>("0.2.0.json");
    const b = load<SchemaView>("0.3.0.json");
    expect(b.$id).not.toBe(a.$id);
    expect(b.properties).toEqual(a.properties);
    expect(b.definitions.source).toEqual(a.definitions.source);
    expect(b.definitions.ai).toEqual(a.definitions.ai);
    expect(b.definitions.suggestion).toEqual(a.definitions.suggestion);
    expect(b.definitions.group.required).toEqual(a.definitions.group.required);
    const { check: checkA, ...restA } = a.definitions.group.properties;
    const { check: checkB, requirement, ...restB } = b.definitions.group.properties;
    expect(restB).toEqual(restA);
    expect(checkB).toEqual({ ...checkA, description: checkB.description });
    expect(requirement).toEqual({ description: expect.any(String), type: "string", minLength: 1, maxLength: 128 });
  });
});

describe("model_check.suggestion examples validate the same way in both SDKs", () => {
  it("accepts the 0.2.0 example under both versions", () => {
    expect(validateV02(example02())).toBe(true);
    expect(validateV03(example02())).toBe(true);
  });

  it("accepts the 0.3.0 example with requirement under 0.3.0 only", () => {
    const example = example03();
    expect(example.checks[0].requirement).toBe("cubicle_width_min_900mm");
    expect(validateV03(example)).toBe(true);
    expect(validateV02(example)).toBe(false);
    const where = (validateV02.errors ?? []).map((e) => [e.instancePath, e.keyword]);
    expect(where).toEqual([["/checks/0", "additionalProperties"]]);
  });

  it("treats requirement as optional in 0.3.0", () => {
    const example = example03();
    delete example.checks[0].requirement;
    expect(validateV03(example)).toBe(true);
  });

  it.each([
    ["0.2.0", validateV02],
    ["0.3.0", validateV03],
  ] as const)("refuses an unknown top-level key under %s", (_label, validate) => {
    expect(validate({ ...example02(), verdict: "FAIL" })).toBe(false);
    expect(validate.errors?.[0]?.instancePath).toBe("");
  });

  it("cannot check what check refers to under 0.3.0", () => {
    const example = example03();
    example.checks[0].check = "no_such_check_in_any_run";
    expect(validateV03(example)).toBe(true);
  });

  const REFUSED: [string, Patch][] = [
    ["no checks", (b) => void (b.checks = [])],
    ["seven suggestions", (b) => void (b.checks[0].suggestions = Array.from({ length: 7 }, () => b.checks[0].suggestions[0]))],
    ["no suggestions", (b) => void (b.checks[0].suggestions = [])],
    ["a 401-character text", (b) => void (b.checks[0].suggestions[0].text = "t".repeat(401))],
    ["an empty implication", (b) => void (b.checks[0].suggestions[0].implication = "")],
    ["an unknown suggestion key", (b) => void (b.checks[0].suggestions[0].clause_ref = "2.6.1")],
    ["a 129-character check", (b) => void (b.checks[0].check = "c".repeat(129))],
    ["an unknown group key", (b) => void (b.checks[0].clause_ref = "2.6.1")],
    ["project_id below one", (b) => void (b.source.project_id = 0)],
    ["a 257-character definition id", (b) => void (b.source.check_workflow_definition_id = "d".repeat(257))],
    ["an unknown source key", (b) => void (b.source.workflow_run_id = "r")],
    ["a 65-character version", (b) => void (b.workflow_definition_version = "v".repeat(65))],
    ["a 65-character provider", (b) => void (b.ai.provider = "p".repeat(65))],
    ["a string prompt_overridden", (b) => void (b.ai.prompt_overridden = "false")],
    ["a missing ai", (b) => void delete (b as Partial<Body>).ai],
    ["checks not a list", (b) => void (b.checks = {} as unknown as Group[])],
  ];
  it.each(REFUSED)("refuses %s under both versions", (_label, patch) => {
    const a = example02();
    patch(a);
    expect(validateV02(a)).toBe(false);
    const b = example02();
    patch(b);
    expect(validateV03(b)).toBe(false);
  });

  it("accepts every field at its limit under both versions", () => {
    const body = example02();
    body.workflow_definition_version = "v".repeat(64);
    body.source.check_workflow_run_id = "r".repeat(128);
    body.source.check_workflow_definition_id = "d".repeat(256);
    body.ai.provider = "p".repeat(64);
    body.checks[0].check = "c".repeat(128);
    body.checks[0].suggestions = Array.from({ length: 6 }, () => ({ text: "t".repeat(400), implication: "i".repeat(400) }));
    expect(validateV02(body)).toBe(true);
    expect(validateV03(body)).toBe(true);
  });
});
