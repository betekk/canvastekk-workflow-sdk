import { describe, it, expect } from "vitest";
import request from "supertest";
import { createWorkflowNodeApp } from "../src/workflow-node-app.js";
import { WorkflowNodeBase } from "../src/workflow-node-base.js";
import type { NodeExecutionContext } from "../src/node-execution-context.js";
import {
  WorkflowNodeManifestSchema,
  WorkflowNodeProfileSchema,
  type WorkflowNodeManifest,
  type WorkflowNodeProfile,
} from "../src/workflow-node-manifest.js";
import { RESULT_FILE_OUTPUT_FIELD, resultFileOutputSchema } from "../src/result-file.js";
import { buildWorkflowNodeRegistryPayload } from "../src/workflow-node-registry.js";
import * as root from "../src/index.js";

const PROFILES = ["check", "analysis", "merge", "advisory", "transform", "transfer"] as const;

const PLAIN_INPUTS = { type: "object" };
const PLAIN_OUTPUTS = { type: "object" };
const BEAM_INPUTS = {
  type: "object",
  properties: {
    beam_length_min: {
      type: "number",
      default: 1000,
      "x-verdict": { check: "beam_length", role: "LIMIT", operator: "GTE" },
    },
  },
};
const RESULT_OUTPUTS = {
  type: "object",
  properties: { [RESULT_FILE_OUTPUT_FIELD]: resultFileOutputSchema("The judged result.") },
};

// Every optional field, no profile.
const FULL = {
  slug: "ifc-beam-length",
  version: "1.2.0",
  name: "Beam length",
  description: "Measures each beam's length.",
  input_schema: BEAM_INPUTS,
  output_schema: RESULT_OUTPUTS,
  token_cost: 0.5,
  category: "inspection",
  timeout_seconds: 60,
  hard_max_runtime_seconds: 14400,
  styles: { icon: "Ruler", color: "sky-dark" },
  deprecation: { deprecated_at: "2026-08-01", notice: "use v2" },
  checks: { beam_length: { label: "Beam length", unit: "mm", resolution: { step: 1 } } },
  docs_url: "https://example.com/docs",
  changelog_url: "https://example.com/changelog",
  contract: { routes: ["/execute", "/health", "/manifest", "/hook"] },
};
const MINIMAL = {
  slug: "echo",
  version: "1.0.0",
  name: "Echo",
  description: "Returns input unchanged",
  input_schema: { type: "object", properties: { message: { type: "string" } } },
  output_schema: { type: "object", properties: { message: { type: "string" } } },
};

type Overrides = Record<string, unknown>;

const manifest = (base: Overrides = FULL, overrides: Overrides = {}): WorkflowNodeManifest =>
  WorkflowNodeManifestSchema.parse({ ...base, ...overrides });

const problemsOf = (raw: Overrides): string => {
  const result = WorkflowNodeManifestSchema.safeParse(raw);
  if (result.success) throw new Error("expected the manifest to be refused");
  return result.error.issues.map((issue) => issue.message).join("; ");
};

describe("node profile (#371)", () => {
  it("leaves a manifest without a profile without a profile key in any serialized form (AC1)", async () => {
    for (const base of [FULL, MINIMAL]) {
      const def = manifest(base);
      expect(def.profile).toBeUndefined();
      expect("profile" in def).toBe(false);
      expect(JSON.stringify(def)).not.toContain('"profile"');
      expect(JSON.stringify(buildWorkflowNodeRegistryPayload(def))).not.toContain("profile");
    }

    class PlainNode extends WorkflowNodeBase {
      manifest: WorkflowNodeManifest = manifest(FULL, { input_schema: PLAIN_INPUTS, checks: null });

      execute(_inputs: Record<string, unknown>, _context: NodeExecutionContext): Record<string, unknown> {
        return {};
      }
    }
    const resp = await request(createWorkflowNodeApp(new PlainNode())).get("/manifest");
    expect(resp.status).toBe(200);
    expect(resp.body).not.toHaveProperty("profile");
  });

  it.each([
    { profile: "check", overrides: { checks: null, input_schema: PLAIN_INPUTS }, broken: "needs a non-empty 'checks' map" },
    { profile: "check", overrides: { output_schema: PLAIN_OUTPUTS }, broken: "needs a 'result_file' output" },
    {
      profile: "analysis",
      overrides: {},
      broken: "must not carry x-verdict marks; must not declare a 'result_file' output",
    },
    { profile: "analysis", overrides: { input_schema: PLAIN_INPUTS }, broken: "must not declare a 'result_file' output" },
    { profile: "analysis", overrides: { output_schema: PLAIN_OUTPUTS }, broken: "must not carry x-verdict marks" },
    { profile: "merge", overrides: {}, broken: "must not judge (found x-verdict marks and a 'checks' map)" },
    { profile: "merge", overrides: { input_schema: PLAIN_INPUTS }, broken: "must not judge (found a 'checks' map)" },
    { profile: "merge", overrides: { checks: null }, broken: "must not judge (found x-verdict marks)" },
    {
      profile: "advisory",
      overrides: { output_schema: PLAIN_OUTPUTS },
      broken: "needs a 'result_file' output; must not judge (found x-verdict marks and a 'checks' map)",
    },
    { profile: "advisory", overrides: {}, broken: "must not judge (found x-verdict marks and a 'checks' map)" },
  ])<{ profile: string; overrides: Overrides; broken: string }>(
    "refuses a manifest at build: $profile $broken (AC2)",
    ({ profile, overrides, broken }) => {
      expect(problemsOf({ ...FULL, profile, ...overrides })).toContain(`Node profile '${profile}' is invalid: ${broken}`);
    },
  );

  it.each([
    { profile: "check", overrides: {} },
    { profile: "analysis", overrides: { checks: null, input_schema: PLAIN_INPUTS, output_schema: PLAIN_OUTPUTS } },
    { profile: "merge", overrides: { checks: null, input_schema: PLAIN_INPUTS } },
    { profile: "advisory", overrides: { checks: null, input_schema: PLAIN_INPUTS } },
    { profile: "transform", overrides: { checks: null, input_schema: PLAIN_INPUTS } },
    { profile: "transfer", overrides: {} },
  ])<{ profile: WorkflowNodeProfile; overrides: Overrides }>("builds each profile with a conforming manifest: $profile (AC2)", ({ profile, overrides }) => {
    expect(manifest(FULL, { profile, ...overrides }).profile).toBe(profile);
  });

  it("leaves manifests without a profile alone, even where a declared one would break a rule (AC2)", () => {
    expect(manifest(FULL, { output_schema: PLAIN_OUTPUTS }).profile).toBeUndefined();
    expect(manifest(FULL, { input_schema: PLAIN_INPUTS, checks: null }).profile).toBeUndefined();
  });

  it("carries a declared profile on every wire and inside constraints at registration (AC3)", async () => {
    expect(WorkflowNodeProfileSchema.options).toEqual(PROFILES);
    expect(root.WorkflowNodeProfileSchema).toBe(WorkflowNodeProfileSchema);
    expect(problemsOf({ ...FULL, profile: "judge" })).toMatch(/Invalid option/);

    const def = manifest(FULL, { profile: "check" });
    expect(def.profile).toBe("check");
    expect(manifest(FULL, { profile: null }).profile).toBeUndefined(); // Python's None
    const payload = buildWorkflowNodeRegistryPayload(def);
    expect(payload).not.toHaveProperty("profile");
    expect(payload.constraints).toMatchObject({ profile: "check" });
    expect(buildWorkflowNodeRegistryPayload(def, { constraints: { profile: "caller" } }).constraints).toMatchObject({
      profile: "caller",
    });

    class BeamNode extends WorkflowNodeBase {
      manifest: WorkflowNodeManifest = def;

      execute(_inputs: Record<string, unknown>, _context: NodeExecutionContext): Record<string, unknown> {
        return {};
      }
    }
    const resp = await request(createWorkflowNodeApp(new BeamNode())).get("/manifest");
    expect(resp.status).toBe(200);
    expect(resp.body.profile).toBe("check");
  });
});
