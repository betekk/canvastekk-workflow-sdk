import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import request from "supertest";
import express from "express";
import { createAuthedWorkflowNodeApp, mountWorkflowNode } from "../src/bootstrap.js";
import { WorkflowNodeBase } from "../src/workflow-node-base.js";
import { WorkflowNodeManifestSchema } from "../src/workflow-node-manifest.js";
import type { NodeExecutionContext } from "../src/node-execution-context.js";

const NODE_TOKEN = "cwnt_v1.test.signature";

beforeEach(() => {
  vi.stubEnv("CANVASTEKK_DEV_MODE", "false");
  vi.stubEnv("CWE_API_BASE_URL", "http://engine.example");
  vi.stubGlobal("fetch", async (_input: RequestInfo | URL, init: RequestInit) => {
    return Response.json(init.body === JSON.stringify({ token: NODE_TOKEN })
      ? { valid: true, run_id: "r1", node_id: "n1", exp: 9_999_999_999 }
      : { valid: false });
  });
});

afterEach(() => {
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

class TestNode extends WorkflowNodeBase {
  constructor() {
    super();
    Object.defineProperty(this, "manifest", {
      value: WorkflowNodeManifestSchema.parse({
        slug: "bootstrap-test-node",
        version: "1.0.0",
        name: "Bootstrap Test Node",
        description: "Parity test node",
        input_schema: {
          type: "object",
          properties: { message: { type: "string" } },
        },
        output_schema: {
          type: "object",
          properties: { result: { type: "string" } },
        },
      }),
    });
  }

  execute(inputs: Record<string, unknown>, _context: NodeExecutionContext): Record<string, unknown> {
    return { result: `echo: ${inputs.message ?? ""}` };
  }
}

describe("createAuthedWorkflowNodeApp", () => {
  it("fails closed when the verify endpoint is not configured", async () => {
    vi.stubEnv("CWE_API_BASE_URL", undefined);
    const app = createAuthedWorkflowNodeApp(new TestNode());
    const res = await request(app)
      .post("/execute")
      .set("X-API-Key", "static-key-1")
      .send({ run_id: "r1", node_id: "n1", inputs: { message: "hi" } });
    expect(res.status).toBe(401);
  });

  it("rejects the static key even when legacyKeyEnvVar is set", async () => {
    vi.stubEnv("BOOTSTRAP_TEST_KEY", "static-key-1");
    const warn = vi.spyOn(process, "emitWarning").mockImplementation(() => {});
    const app = createAuthedWorkflowNodeApp(new TestNode(), { legacyKeyEnvVar: "BOOTSTRAP_TEST_KEY" });
    const res = await request(app)
      .post("/execute")
      .set("X-API-Key", "static-key-1")
      .send({ run_id: "r1", node_id: "n1", inputs: { message: "hi" } });
    expect(res.status).toBe(401);
    expect(warn).toHaveBeenCalledWith(
      expect.stringContaining("legacyKeyEnvVar is deprecated and ignored"),
      "DeprecationWarning",
      expect.any(Function),
    );
  });

  it("APPENDS auth to caller-supplied dependencies (never drops them)", async () => {
    const seen: string[] = [];
    const app = createAuthedWorkflowNodeApp(new TestNode(), {
      dependencies: [
        (_req, _res, next) => {
          seen.push("caller-dep");
          next();
        },
      ],
    });
    const res = await request(app)
      .post("/execute")
      .set("X-API-Key", NODE_TOKEN)
      .send({ run_id: "r1", node_id: "n1", inputs: { message: "hi" } });
    expect(res.status).toBe(200);
    expect(seen).toEqual(["caller-dep"]); // caller middleware ran alongside auth
  });

  it("rejects extraRoutes (mounted without the auth middleware)", () => {
    expect(() => createAuthedWorkflowNodeApp(new TestNode(), { extraRoutes: [express.Router()] })).toThrow(
      /extraRoutes/,
    );
  });
});

describe("mountWorkflowNode", () => {
  it("dual-purpose: root routes open, node sub-app behind central auth", async () => {
    const root = express();
    root.get("/ping", (_req, res) => {
      res.json({ ping: "pong" });
    });
    mountWorkflowNode(root, new TestNode());

    expect((await request(root).get("/ping")).status).toBe(200);

    const denied = await request(root)
      .post("/node/execute")
      .send({ run_id: "r1", node_id: "n1", inputs: {} });
    expect(denied.status).toBe(401);

    const ok = await request(root)
      .post("/node/execute")
      .set("X-API-Key", NODE_TOKEN)
      .send({ run_id: "r1", node_id: "n1", inputs: { message: "hi" } });
    expect(ok.status).toBe(200);
  });

  it("honors a custom prefix", async () => {
    const root = express();
    mountWorkflowNode(root, new TestNode(), { prefix: "/cw" });
    const ok = await request(root)
      .post("/cw/execute")
      .set("X-API-Key", NODE_TOKEN)
      .send({ run_id: "r1", node_id: "n1", inputs: { message: "hi" } });
    expect(ok.status).toBe(200);
  });
});
