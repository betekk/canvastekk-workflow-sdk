import { describe, it, expect, vi } from "vitest";
import request from "supertest";
import { createWorkflowNodeApp } from "../src/workflow-node-app.js";
import { writeFileSync } from "node:fs";
import { WorkflowNodeBase } from "../src/workflow-node-base.js";
import type { WorkflowNodeManifest, WorkflowNodeManifestContract } from "../src/workflow-node-manifest.js";
import type { NodeExecutionContext } from "../src/node-execution-context.js";
import { TekkNodeAuth } from "../src/auth.js";

function staticKeyFixture() {
  const warn = vi.spyOn(process, "emitWarning").mockImplementation(() => {});
  try {
    return TekkNodeAuth.apiKey();
  } finally {
    warn.mockRestore();
  }
}

class TestNode extends WorkflowNodeBase {
  manifest: WorkflowNodeManifest = {
    slug: "test-node",
    version: "1.0.0",
    name: "Test Node",
    description: "A test node",
    input_schema: {
      type: "object",
      properties: { message: { type: "string" } },
    },
    output_schema: {
      type: "object",
      properties: { result: { type: "string" } },
    },
  };

  execute(inputs: Record<string, unknown>, _context: NodeExecutionContext): Record<string, unknown> {
    return { result: `echo: ${inputs.message ?? ""}` };
  }
}

class HealthCheckNode extends WorkflowNodeBase {
  manifest: WorkflowNodeManifest = {
    slug: "health-node",
    version: "2.0.0",
    name: "Health Node",
    description: "Node with health checks",
    input_schema: { type: "object" },
    output_schema: { type: "object" },
  };

  execute(): Record<string, unknown> {
    return {};
  }

  healthCheck(): Record<string, boolean> {
    return { db: true, cache: false };
  }
}

/** Overrides hook(): its served contract keeps /hook, and POST /hook answers (#427). */
class HookedNode extends TestNode {
  override hook(payload: Record<string, unknown>): Record<string, unknown> {
    return { received: payload };
  }
}

const DECLARED_HOOK_CONTRACT: WorkflowNodeManifestContract = {
  transport: "http",
  routes: ["/execute", "/health", "/manifest", "/hook"],
  capabilities: { dry_run: false },
  openapi: "3.2",
};

/**
 * Declares a contract naming /hook and overrides nothing: the declaration is served as declared
 * (#427). Its manifest spreads a validated plain manifest, so every defaulted field is present.
 */
class DeclaredHookNode extends TestNode {
  manifest: WorkflowNodeManifest = {
    ...new TestNode().manifest,
    slug: "declared-hook-node",
    name: "Declared Hook Node",
    contract: DECLARED_HOOK_CONTRACT,
  };
}

describe("Express endpoints", () => {
  const node = new TestNode();
  const app = createWorkflowNodeApp(node);

  describe("POST /execute", () => {
    it("executes successfully", async () => {
      const resp = await request(app)
        .post("/execute")
        .send({ run_id: "run-1", node_id: "test-1", inputs: { message: "hello" } });

      expect(resp.status).toBe(200);
      expect(resp.body.status).toBe("pass");
      expect(resp.body.outputs.result).toBe("echo: hello");
      expect(resp.body.execution_id).toBeDefined();
      expect(resp.body.duration_ms).toBeGreaterThanOrEqual(0);
    });

    it("returns 400 for missing required fields", async () => {
      const resp = await request(app)
        .post("/execute")
        .send({});

      expect(resp.status).toBe(400);
      expect(resp.body.detail).toBeDefined();
    });

    it("enforces the effective runtime bound, not the raw timeout_seconds (DA-3609)", async () => {
      class SlowNode extends TestNode {
        manifest: WorkflowNodeManifest = {
          ...this.manifest,
          slug: "slow-node",
          name: "Slow Node",
          timeout_seconds: 5,
          hard_max_runtime_seconds: 1,
        };

        override async execute(): Promise<Record<string, unknown>> {
          await new Promise((resolve) => setTimeout(resolve, 3000));
          return { result: "too late" };
        }
      }
      const slowApp = createWorkflowNodeApp(new SlowNode());

      const started = Date.now();
      const resp = await request(slowApp)
        .post("/execute")
        .send({ run_id: "run-1", node_id: "slow-1", inputs: {} });

      expect(resp.status).toBe(408);
      expect(Date.now() - started).toBeLessThan(2500);
      expect(resp.body.detail).toContain("after 1s");
    });
  });

  describe("GET /health", () => {
    it("returns healthy when no checks", async () => {
      const resp = await request(app).get("/health");
      expect(resp.status).toBe(200);
      expect(resp.body.status).toBe("healthy");
      expect(resp.body.node_id).toBe("test-node-v1.0.0");
      expect(resp.body.version).toBe("1.0.0");
    });

    it("returns degraded when some checks fail", async () => {
      const healthNode = new HealthCheckNode();
      const healthApp = createWorkflowNodeApp(healthNode);
      const resp = await request(healthApp).get("/health");
      expect(resp.body.status).toBe("degraded");
      expect(resp.body.checks).toEqual({ db: true, cache: false });
    });
  });

  describe("GET /manifest", () => {
    it("returns node definition with sdk_version and mode", async () => {
      const resp = await request(app).get("/manifest");
      expect(resp.status).toBe(200);
      expect(resp.body.slug).toBe("test-node");
      expect(resp.body.version).toBe("1.0.0");
      expect(resp.body.sdk_version).toBeDefined();
      expect(resp.body.mode).toBeDefined();
    });

    it("stamps the effective serving contract without the unimplemented /hook (D8 #110, #427)", async () => {
      const resp = await request(app).get("/manifest");
      expect(resp.body.contract.transport).toBe("http");
      expect(resp.body.contract.routes).toEqual([
        "/execute", "/health", "/manifest", "/metrics", "/live", "/ready",
      ]);
      expect(resp.body.contract.capabilities).toEqual({ dry_run: false });
      expect(resp.body.contract.openapi).toBe("3.2");
    });

    it("retains hard_max_runtime_seconds through parse and serve (DA-3609)", async () => {
      const resp = await request(app).get("/manifest");
      expect(resp.body.hard_max_runtime_seconds).toBe(7200);
    });
  });

  describe("POST /hook", () => {
    it("returns 501 when not implemented", async () => {
      const resp = await request(app)
        .post("/hook")
        .send({ event: "test" });

      expect(resp.status).toBe(501);
      expect(resp.body.detail).toContain("not implemented");
    });
  });

  describe("the served contract follows hook() (#427, mirrors python TestManifestContractStamping)", () => {
    it("lists /hook, and POST /hook answers, once hook() is overridden", async () => {
      const hooked = createWorkflowNodeApp(new HookedNode());
      const manifest = await request(hooked).get("/manifest");
      expect(manifest.body.contract.routes).toEqual([
        "/execute", "/health", "/manifest", "/hook", "/metrics", "/live", "/ready",
      ]);

      const hook = await request(hooked).post("/hook").send({ event: "test" });
      expect(hook.status).not.toBe(501);
      expect(hook.status).toBe(200);
      expect(hook.body).toEqual({ received: { event: "test" } });
    });

    it("serves an explicitly declared contract unchanged", async () => {
      const declared = createWorkflowNodeApp(new DeclaredHookNode());
      const manifest = await request(declared).get("/manifest");
      expect(manifest.body.contract).toEqual(DECLARED_HOOK_CONTRACT);
    });

    it("follows hook() across two copies of the SDK modules, as the bundled entries hold them", async () => {
      vi.resetModules();
      const secondApp = await import("../src/workflow-node-app.js");
      const secondBase = await import("../src/workflow-node-base.js");
      expect(secondBase.WorkflowNodeBase).not.toBe(WorkflowNodeBase);

      const resp = await request(secondApp.createWorkflowNodeApp(new TestNode())).get("/manifest");
      expect(resp.body.contract.routes).not.toContain("/hook");
    });
  });

  describe("GET /metrics", () => {
    it("returns metrics summary", async () => {
      const resp = await request(app).get("/metrics");
      expect(resp.status).toBe(200);
      expect(resp.body.total_executions).toBeDefined();
    });
  });

  describe("GET /live", () => {
    it("returns alive", async () => {
      const resp = await request(app).get("/live");
      expect(resp.status).toBe(200);
      expect(resp.body.status).toBe("alive");
    });
  });

  describe("GET /ready", () => {
    it("returns ready when checks pass", async () => {
      const resp = await request(app).get("/ready");
      expect(resp.status).toBe(200);
      expect(resp.body.status).toBe("ready");
    });

    it("returns 503 when checks fail", async () => {
      const healthNode = new HealthCheckNode();
      const healthApp = createWorkflowNodeApp(healthNode);
      const resp = await request(healthApp).get("/ready");
      expect(resp.status).toBe(503);
      expect(resp.body.status).toBe("not_ready");
    });
  });
});

describe("X-SDK-Version header", () => {
  it("is present on all responses", async () => {
    const node = new TestNode();
    const app = createWorkflowNodeApp(node);
    const resp = await request(app).get("/health");
    expect(resp.headers["x-sdk-version"]).toBeDefined();
  });
});

describe("Auth middleware", () => {
  it("rejects requests without API key", async () => {
    const node = new TestNode();
    process.env.CANVASTEKK_API_KEY = "test-secret-key";
    delete process.env.CANVASTEKK_DEV_MODE;
    const auth = staticKeyFixture();
    const app = createWorkflowNodeApp(node, { dependencies: [auth] });

    const resp = await request(app)
      .get("/health");

    expect(resp.status).toBe(401);
    delete process.env.CANVASTEKK_API_KEY;
  });

  it("accepts requests with valid API key", async () => {
    const node = new TestNode();
    process.env.CANVASTEKK_API_KEY = "test-secret-key";
    delete process.env.CANVASTEKK_DEV_MODE;
    const auth = staticKeyFixture();
    const app = createWorkflowNodeApp(node, { dependencies: [auth] });

    const resp = await request(app)
      .get("/health")
      .set("X-API-Key", "test-secret-key");

    expect(resp.status).toBe(200);
    delete process.env.CANVASTEKK_API_KEY;
  });

  it("accepts the rotation NEXT key alongside the current key", async () => {
    const node = new TestNode();
    process.env.CANVASTEKK_API_KEY = "current-key";
    process.env.CANVASTEKK_API_KEY_NEXT = "new-key";
    delete process.env.CANVASTEKK_DEV_MODE;
    const auth = staticKeyFixture();
    const app = createWorkflowNodeApp(node, { dependencies: [auth] });

    const resp = await request(app)
      .get("/health")
      .set("X-API-Key", "new-key");

    expect(resp.status).toBe(200);
    delete process.env.CANVASTEKK_API_KEY;
    delete process.env.CANVASTEKK_API_KEY_NEXT;
  });

  it("ignores an empty NEXT key", async () => {
    const node = new TestNode();
    process.env.CANVASTEKK_API_KEY = "current-key";
    process.env.CANVASTEKK_API_KEY_NEXT = "";
    delete process.env.CANVASTEKK_DEV_MODE;
    const auth = staticKeyFixture();
    const app = createWorkflowNodeApp(node, { dependencies: [auth] });

    const resp = await request(app)
      .get("/health")
      .set("X-API-Key", "current-key");

    expect(resp.status).toBe(200);
    delete process.env.CANVASTEKK_API_KEY;
    delete process.env.CANVASTEKK_API_KEY_NEXT;
  });

  it("bypasses auth in dev mode", async () => {
    const node = new TestNode();
    process.env.CANVASTEKK_API_KEY = "test-secret-key";
    process.env.CANVASTEKK_DEV_MODE = "true";
    const auth = staticKeyFixture();
    const app = createWorkflowNodeApp(node, { dependencies: [auth] });

    const resp = await request(app)
      .get("/health");

    expect(resp.status).toBe(200);
    delete process.env.CANVASTEKK_API_KEY;
    delete process.env.CANVASTEKK_DEV_MODE;
  });
});

describe("POST /execute upload failure (DA-1711 parity)", () => {
  class FileOutputNode extends WorkflowNodeBase {
    manifest: WorkflowNodeManifest = {
      slug: "file-out-node",
      version: "1.0.0",
      name: "File Out",
      description: "Produces a file output",
      input_schema: { type: "object" },
      output_schema: {
        type: "object",
        properties: { out_file: { type: "string", format: "file" } },
      },
    };

    execute(_inputs: Record<string, unknown>, context: NodeExecutionContext): Record<string, unknown> {
      const p = context.outputPath("result.txt");
      writeFileSync(p, "data");
      return { out_file: p };
    }
  }

  it("fails execution with UPLOAD_FAILED when upload PUT fails", async () => {
    const node = new FileOutputNode();
    const app = createWorkflowNodeApp(node);
    const server = app.listen(0);
    const port = (server.address() as { port: number }).port;

    const originalFetch = globalThis.fetch;
    globalThis.fetch = (async (input: RequestInfo | URL, init?: RequestInit) => {
      if (init?.method === "PUT") {
        return new Response("boom", { status: 500 });
      }
      return originalFetch(input as RequestInfo, init);
    }) as typeof fetch;

    try {
      const resp = await fetch(`http://127.0.0.1:${port}/execute`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          run_id: "r1",
          node_id: "n1",
          inputs: {},
          output_upload_url: { out_file: "https://s3.example.com/put" },
        }),
      });
      const data = (await resp.json()) as { status: string; error_code?: string };
      expect(data.status).toBe("fail");
      expect(data.error_code).toBe("UPLOAD_FAILED");
    } finally {
      globalThis.fetch = originalFetch;
      server.close();
    }
  });
});

describe("GET /manifest null-key stripping (DA-1955)", () => {
  it("omits null optional keys instead of leaking explicit nulls", async () => {
    class NullOptionalsNode extends WorkflowNodeBase {
      manifest: WorkflowNodeManifest = {
        slug: "null-opt-node",
        version: "1.0.0",
        name: "Null Optionals",
        description: "Definition carrying explicit null optionals",
        input_schema: { type: "object" },
        output_schema: { type: "object" },
        deprecation: null,
        minimum_sdk_version: null,
        maximum_sdk_version: null,
        docs_url: null,
        changelog_url: null,
      } as unknown as WorkflowNodeManifest;

      execute(): Record<string, unknown> {
        return {};
      }
    }
    const app = createWorkflowNodeApp(new NullOptionalsNode());
    const resp = await request(app).get("/manifest");
    expect(resp.status).toBe(200);
    expect(resp.body).not.toHaveProperty("deprecation");
    expect(resp.body).not.toHaveProperty("minimum_sdk_version");
    expect(resp.body).not.toHaveProperty("maximum_sdk_version");
    expect(resp.body).not.toHaveProperty("docs_url");
    expect(resp.body).not.toHaveProperty("changelog_url");
    expect(resp.body.slug).toBe("null-opt-node");
  });
});

describe("auth middleware detection (DA-1955 review fix)", () => {
  it("tags TekkNodeAuth middleware with the detection marker", async () => {
    const { CANVASTEKK_AUTH_MARKER } = await import("../src/auth.js");
    const mw = staticKeyFixture() as unknown as Record<string, unknown>;
    expect(mw[CANVASTEKK_AUTH_MARKER]).toBe(true);
  });

  it("plain middleware is not tagged as auth", () => {
    const plain = (req: unknown, res: unknown, next: () => void) => next();
    expect((plain as unknown as Record<string, unknown>)["_canvastekkAuth"]).toBeUndefined();
  });
});

describe("manifest code_digest (DA-2603)", () => {
  it("serves a 64-hex digest of the handler module source (this test file)", async () => {
    const { createHash } = await import("node:crypto");
    const { readFileSync } = await import("node:fs");
    const node = new (class extends WorkflowNodeBase {
      manifest = {
        slug: "digest-node",
        version: "1.0.0",
        name: "Digest",
        description: "digest probe",
        input_schema: { type: "object" },
        output_schema: { type: "object" },
        role: "operation",
      } as unknown as WorkflowNodeManifest;
      async execute(_inputs: Record<string, unknown>) {
        return {};
      }
    })();
    const app = createWorkflowNodeApp(node);
    const res = await request(app).get("/manifest");
    expect(res.status).toBe(200);
    const digest = res.body.code_digest as string;
    expect(digest).toMatch(/^[0-9a-f]{64}$/);
    const testFile = new URL(import.meta.url).pathname;
    expect(digest).toBe(createHash("sha256").update(readFileSync(testFile)).digest("hex"));
  });
});

describe("dry-run upload guard (D10 #111)", () => {
  it.each([
    ["1", "pass"],
    ["2", "SUCCEEDED"],
  ])("validates inputs without uploading on protocol %s", async (protocol, expectedStatus) => {
    class DryFileNode extends WorkflowNodeBase {
      manifest: WorkflowNodeManifest = {
        slug: "dry-file-node",
        version: "1.0.0",
        name: "Dry File Node",
        description: "Declares dry_run; writes a file output when really executed",
        input_schema: {
          type: "object",
          properties: { message: { type: "string" } },
          required: ["message"],
        },
        output_schema: {
          type: "object",
          properties: { out_file: { type: "string", format: "file" } },
          required: ["out_file"],
        },
        contract: {
          transport: "http",
          routes: ["/execute", "/health", "/manifest"],
          capabilities: { dry_run: true },
          openapi: "3.2",
        },
      };

      execute(_inputs: Record<string, unknown>, context: NodeExecutionContext): Record<string, unknown> {
        const p = context.outputPath("out.txt");
        writeFileSync(p, "data");
        return { out_file: p };
      }
    }

    const app = createWorkflowNodeApp(new DryFileNode());
    const server = app.listen(0);
    const port = (server.address() as { port: number }).port;

    const originalFetch = globalThis.fetch;
    let putCalls = 0;
    globalThis.fetch = (async (input: RequestInfo | URL, init?: RequestInit) => {
      if (init?.method === "PUT") {
        putCalls += 1;
        return new Response("ok", { status: 200 });
      }
      return originalFetch(input as RequestInfo, init);
    }) as typeof fetch;

    try {
      const resp = await fetch(`http://127.0.0.1:${port}/execute`, {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-Node-Protocol": protocol },
        body: JSON.stringify({
          run_id: "r-dry",
          node_id: "n1",
          inputs: { message: "" },
          dry_run: true,
          output_upload_url: { out_file: "https://s3.example.com/put" },
        }),
      });
      expect(resp.status).toBe(200);
      expect(await resp.json()).toMatchObject({
        status: expectedStatus,
        dry_run: true,
        execution_id: expect.stringMatching(/^dryrun-.+/),
        token_usage: 0,
      });
      expect(putCalls).toBe(0);
    } finally {
      globalThis.fetch = originalFetch;
      server.close();
    }
  });
});

describe("capability passthrough + version stamp (S.4, SDK#161)", () => {
  class CapabilityCaptureNode extends WorkflowNodeBase {
    manifest: WorkflowNodeManifest = {
      slug: "cap-node",
      version: "1.0.0",
      name: "Cap Node",
      description: "Captures context.capability",
      input_schema: { type: "object" },
      output_schema: { type: "object" },
    };
    static captured: string | null | undefined;
    execute(_inputs: Record<string, unknown>, context: NodeExecutionContext): Record<string, unknown> {
      CapabilityCaptureNode.captured = context.capability;
      return {};
    }
  }

  it("header reaches the execution context", async () => {
    const node = new CapabilityCaptureNode();
    const app = createWorkflowNodeApp(node);
    const resp = await request(app)
      .post("/execute")
      .send({ run_id: "r-cap", node_id: "n-cap", inputs: {} })
      .set("X-Node-Capability", "cap-token-123");
    expect(resp.status).toBe(200);
    expect(CapabilityCaptureNode.captured).toBe("cap-token-123");
  });

  it("body-supplied capability is stripped", async () => {
    const node = new CapabilityCaptureNode();
    const app = createWorkflowNodeApp(node);
    const resp = await request(app)
      .post("/execute")
      .send({
        run_id: "r-cap2",
        node_id: "n-cap2",
        inputs: {},
        capability: "forged-token",
      });
    expect(resp.status).toBe(200);
    expect(CapabilityCaptureNode.captured).toBeNull();
  });

  it("absent header → null", async () => {
    const node = new CapabilityCaptureNode();
    const app = createWorkflowNodeApp(node);
    await request(app)
      .post("/execute")
      .send({ run_id: "r-cap3", node_id: "n-cap3", inputs: {} });
    expect(CapabilityCaptureNode.captured).toBeNull();
  });

  it("X-SDK-Version stamped on responses", async () => {
    const node = new CapabilityCaptureNode();
    const app = createWorkflowNodeApp(node);
    const resp = await request(app).get("/health");
    expect(resp.headers["x-sdk-version"]).toBeTruthy();
  });
});
