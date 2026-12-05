// #380: the deployed application's version in the node health response.
//
// `GET /health` carries `app_version` only when the deployer supplied
// CANVASTEKK_APP_VERSION. Without it the body is byte-identical to the response
// that predates the field, and nothing else about health changes.
import { describe, it, expect, beforeEach, afterAll } from "vitest";
import request from "supertest";
import { createMultiWorkflowNodeApp, createWorkflowNodeApp } from "../src/workflow-node-app.js";
import { WorkflowNodeBase } from "../src/workflow-node-base.js";
import type { WorkflowNodeManifest } from "../src/workflow-node-manifest.js";
import { WorkflowNodeHealthResponseSchema } from "../src/node-execution-response.js";

const ENV_VAR = "CANVASTEKK_APP_VERSION";

const UNCONFIGURED_KEYS = ["status", "node_id", "version", "checks"];
const UNCONFIGURED_BODY = '{"status":"healthy","node_id":"app-version-v1.0.0","version":"1.0.0","checks":{}}';
const CONFIGURED_BODY =
  '{"status":"healthy","node_id":"app-version-v1.0.0","version":"1.0.0","app_version":"1.19.0","checks":{}}';

class AppVersionNode extends WorkflowNodeBase {
  manifest: WorkflowNodeManifest = {
    slug: "app-version",
    version: "1.0.0",
    name: "App version",
    description: "Health response probe",
    input_schema: { type: "object" },
    output_schema: { type: "object" },
  };

  healthResults: Record<string, boolean> = {};

  execute(): Record<string, unknown> {
    return {};
  }

  healthCheck(): Record<string, boolean> {
    return { ...this.healthResults };
  }
}

const original = process.env[ENV_VAR];

describe("GET /health app_version (#380)", () => {
  beforeEach(() => {
    // Whatever the developer's shell holds, each case starts unsupplied.
    delete process.env[ENV_VAR];
  });

  afterAll(() => {
    if (original === undefined) {
      delete process.env[ENV_VAR];
    } else {
      process.env[ENV_VAR] = original;
    }
  });

  it("keeps the unconfigured shape when no app version was supplied", async () => {
    const resp = await request(createWorkflowNodeApp(new AppVersionNode())).get("/health");

    expect(resp.status).toBe(200);
    expect(Object.keys(resp.body)).toEqual(UNCONFIGURED_KEYS);
    expect(resp.text).toBe(UNCONFIGURED_BODY);
  });

  it("serves a supplied app version after the node version", async () => {
    process.env[ENV_VAR] = "1.19.0";

    const resp = await request(createWorkflowNodeApp(new AppVersionNode())).get("/health");

    expect(Object.keys(resp.body)).toEqual(["status", "node_id", "version", "app_version", "checks"]);
    expect(resp.text).toBe(CONFIGURED_BODY);
  });

  it.each([
    ["empty", ""],
    ["spaces", "   "],
    ["tab-newline", "\t\n"],
  ])("treats a blank value (%s) as not supplied", async (_label, value) => {
    process.env[ENV_VAR] = value;

    const resp = await request(createWorkflowNodeApp(new AppVersionNode())).get("/health");

    expect(resp.text).toBe(UNCONFIGURED_BODY);
  });

  it("trims the supplied app version", async () => {
    process.env[ENV_VAR] = "  1.19.0 \n";

    const resp = await request(createWorkflowNodeApp(new AppVersionNode())).get("/health");

    expect(resp.body.app_version).toBe("1.19.0");
  });

  it("reads the app version on each request", async () => {
    const app = createWorkflowNodeApp(new AppVersionNode());

    const before = (await request(app).get("/health")).text;
    process.env[ENV_VAR] = "1.19.0";
    const supplied = (await request(app).get("/health")).text;
    delete process.env[ENV_VAR];
    const after = (await request(app).get("/health")).text;

    expect(before).toBe(UNCONFIGURED_BODY);
    expect(supplied).toBe(CONFIGURED_BODY);
    expect(after).toBe(UNCONFIGURED_BODY);
  });

  it.each([
    ["degraded", { primary: true, secondary: false }],
    ["unhealthy", { primary: false }],
    ["healthy", { primary: true }],
  ])("does not change the %s status rule", async (expected, checks) => {
    const node = new AppVersionNode();
    node.healthResults = checks;
    const app = createWorkflowNodeApp(node);

    const without = (await request(app).get("/health")).body;
    process.env[ENV_VAR] = "1.19.0";
    const withVersion = (await request(app).get("/health")).body;

    expect(without.status).toBe(expected);
    expect(withVersion.status).toBe(expected);
    expect(withVersion.checks).toEqual(without.checks);
    const { app_version: _served, ...rest } = withVersion;
    expect(rest).toEqual(without);
  });

  it("leaves /live, /ready and /manifest byte-identical", async () => {
    const app = createWorkflowNodeApp(new AppVersionNode());
    const routes = ["/live", "/ready", "/manifest"];
    const before: Record<string, string> = {};
    for (const route of routes) {
      before[route] = (await request(app).get(route)).text;
    }
    process.env[ENV_VAR] = "1.19.0";

    for (const route of routes) {
      expect((await request(app).get(route)).text, route).toBe(before[route]);
    }
  });

  it("lets the schema parse both shapes without adding or dropping the key", () => {
    const unconfigured = { status: "healthy" as const, node_id: "n-v1", version: "1.0.0" };

    expect("app_version" in WorkflowNodeHealthResponseSchema.parse(unconfigured)).toBe(false);
    expect(WorkflowNodeHealthResponseSchema.parse({ ...unconfigured, app_version: "1.19.0" })).toEqual({
      status: "healthy",
      node_id: "n-v1",
      version: "1.0.0",
      app_version: "1.19.0",
      checks: {},
    });
  });

  it("serves it on a mounted node while the multi-node root health does not change", async () => {
    process.env[ENV_VAR] = "1.19.0";
    const app = createMultiWorkflowNodeApp({ echo: new AppVersionNode() });

    expect((await request(app).get("/echo/health")).body.app_version).toBe("1.19.0");
    expect((await request(app).get("/health")).text).toBe('{"status":"healthy","nodes":["echo"]}');
  });
});
