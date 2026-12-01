/**
 * `model_check.suggestion` result body schemas (#330).
 *
 * TypeScript mirror of the Python `model_check_suggestion` module: the label,
 * its two published body versions and the schemas themselves. Each constant
 * equals the canonical file under `schemas/result-body/model_check.suggestion/`
 * (a test pins that), the way `check-verdict.ts` embeds the `model_check.check`
 * body schemas.
 *
 * A `model_check.suggestion` result file carries remediation advice for the
 * failed checks of one check run. The ifc suggestion validator writes it; the
 * frontend result-file parser and the ifc report assembler read it. 0.2.0 is
 * the body as shipped. 0.3.0 is additive: it fixes the meaning of
 * `checks[].check` (a `body.checks[].check` key whose verdict is FAIL in the
 * advised run, a contract the schema cannot check) and adds the optional
 * `checks[].requirement` for the legacy requirement id.
 */

/** Result-file label of the suggestion body. */
export const MODEL_CHECK_SUGGESTION_SCHEMA = "model_check.suggestion";

/** Today's body as the suggestion validator ships it. */
export const MODEL_CHECK_SUGGESTION_SCHEMA_VERSION_0_2_0 = "0.2.0";

/** Additive: the meaning of `checks[].check` fixed, optional `checks[].requirement` added. */
export const MODEL_CHECK_SUGGESTION_SCHEMA_VERSION_0_3_0 = "0.3.0";

const source = {
  description: "The check run the advice belongs to.",
  type: "object",
  required: ["project_id", "report_id", "check_workflow_run_id", "check_workflow_definition_id"],
  additionalProperties: false,
  properties: {
    project_id: { type: "integer", minimum: 1 },
    report_id: { type: "integer", minimum: 1 },
    check_workflow_run_id: { type: "string", minLength: 1, maxLength: 128 },
    check_workflow_definition_id: { type: "string", minLength: 1, maxLength: 256 },
  },
};

const ai = {
  description: "The AI run that produced the advice.",
  type: "object",
  required: ["provider", "prompt_overridden"],
  additionalProperties: false,
  properties: {
    provider: {
      description: "The AI provider that produced the advice. Every shipped file carries cls.",
      type: "string",
      minLength: 1,
      maxLength: 64,
    },
    prompt_overridden: {
      description: "Whether the run used a custom prompt.",
      type: "boolean",
    },
  },
};

const suggestions = {
  description: "One to six suggestions for this check.",
  type: "array",
  minItems: 1,
  maxItems: 6,
  items: { $ref: "#/definitions/suggestion" },
};

const groupV02 = {
  type: "object",
  required: ["check", "suggestions"],
  additionalProperties: false,
  properties: {
    check: {
      description: "The key the advice is grouped by. 0.2.0 does not define what it refers to; shipped files carry a legacy requirement id.",
      type: "string",
      minLength: 1,
      maxLength: 128,
    },
    suggestions,
  },
};

const suggestion = {
  type: "object",
  required: ["text", "implication"],
  additionalProperties: false,
  properties: {
    text: {
      description: "A concrete remediation action.",
      type: "string",
      minLength: 1,
      maxLength: 400,
    },
    implication: {
      description: "What applying it may imply.",
      type: "string",
      minLength: 1,
      maxLength: 400,
    },
  },
};

const bodyV02 = {
  $schema: "http://json-schema.org/draft-07/schema#",
  $id: "urn:canvastekk:result-body:model_check.suggestion:0.2.0",
  title: "model_check.suggestion body 0.2.0",
  description:
    "Body of a model_check.suggestion 0.2.0 result file: remediation advice for the failed checks of one check run, written by the suggestion validator (ifc-model-check-ai-suggestion-validate). The file has no verdict. 0.2.0 does not define what checks[].check refers to: shipped files carry the key the suggestion agent grouped by, in practice a legacy requirement id. Read by the frontend result-file parser and the ifc report assembler; the check workflow engine allows the label as a run's result file. 0.3.0 defines the key and adds checks[].requirement.",
  type: "object",
  required: ["source", "workflow_definition_version", "ai", "checks"],
  additionalProperties: false,
  properties: {
    source: { $ref: "#/definitions/source" },
    workflow_definition_version: {
      description: "Version of the check run's workflow definition, as the suggestion run was grounded on it.",
      type: "string",
      minLength: 1,
      maxLength: 64,
    },
    ai: { $ref: "#/definitions/ai" },
    checks: {
      description: "One group per advised check, at least one. No upper bound: the validator caps suggestions per check, not the number of checks.",
      type: "array",
      minItems: 1,
      items: { $ref: "#/definitions/group" },
    },
  },
  definitions: { source, ai, group: groupV02, suggestion },
};

/** Published `model_check.suggestion` 0.2.0 contract: the body as shipped. */
export const MODEL_CHECK_SUGGESTION_BODY_SCHEMA_0_2_0: Readonly<Record<string, unknown>> = bodyV02;

const bodyV03 = {
  ...bodyV02,
  $id: "urn:canvastekk:result-body:model_check.suggestion:0.3.0",
  title: "model_check.suggestion body 0.3.0",
  description:
    "Body of a model_check.suggestion 0.3.0 result file: remediation advice for the failed checks of one check run, written by the suggestion validator (ifc-model-check-ai-suggestion-validate). The file has no verdict. 0.3.0 is 0.2.0 with the meaning of checks[].check fixed and the optional checks[].requirement added; every 0.2.0 body is a valid 0.3.0 body. Read by the frontend result-file parser and the ifc report assembler; the check workflow engine allows the label as a run's result file.",
  definitions: {
    ...bodyV02.definitions,
    group: {
      type: "object",
      required: ["check", "suggestions"],
      additionalProperties: false,
      properties: {
        check: {
          description:
            "A body.checks[].check key of the advised check run (source.check_workflow_run_id) whose verdict is FAIL in that run. A contract the schema cannot check: it would have to read the advised run's result file, so a wrong key still validates here.",
          type: "string",
          minLength: 1,
          maxLength: 128,
        },
        requirement: {
          description:
            "The legacy requirement id the advice is about, kept for display and audit. 0.2.0 files carry this id in check; 0.3.0 moves it here.",
          type: "string",
          minLength: 1,
          maxLength: 128,
        },
        suggestions,
      },
    },
  },
};

/** Published `model_check.suggestion` 0.3.0 contract: `check` defined, optional `requirement`. */
export const MODEL_CHECK_SUGGESTION_BODY_SCHEMA_0_3_0: Readonly<Record<string, unknown>> = bodyV03;
