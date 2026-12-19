import { afterEach, beforeEach, describe, it, expect, vi } from "vitest";
import { RedirectRefused } from "../src/url-policy.js";
import { startRedirectServers, type RedirectServers } from "./redirect-servers-fixture.js";
import {
  buildWorkflowNodeRegistryPayload,
  extractNodeData,
  registerNodeResultGet,
  registerNodeResultHas,
  registryAuthHeader,
  registerWorkflowNode,
  fetchPublishedWorkflowNodeManifest,
  invalidCtkReason,
  diffAgainstPublishedWorkflowNodeManifest,
} from "../src/workflow-node-registry.js";
import { WorkflowNodeRegistrationError } from "../src/exceptions.js";
import { VERSION } from "../src/version.js";
import { exportWorkflowNodeManifest } from "../src/workflow-node-registry.js";
import { readFileSync, rmSync } from "node:fs";
import * as path from "node:path";
import * as os from "node:os";
import type { WorkflowNodeManifest } from "../src/workflow-node-manifest.js";

const testDef: WorkflowNodeManifest = {
  slug: "echo",
  version: "1.0.0",
  name: "Echo Node",
  description: "Returns input",
  input_schema: { type: "object" },
  output_schema: { type: "object" },
  token_cost: 0,
  default_retry: { max_attempts: 1, initial_delay_ms: 1000, backoff_multiplier: 2.0, max_delay_ms: 30000 },
  category: "utility",
  timeout_seconds: 30,
  role: "operation",
  styles: null,
};

describe("buildWorkflowNodeRegistryPayload", () => {
  it("maps title to label", () => {
    const payload = buildWorkflowNodeRegistryPayload(testDef);
    expect(payload.label).toBe("Echo Node");
    expect(payload.name).toBe("echo");
  });

  it("omits id from payload", () => {
    const payload = buildWorkflowNodeRegistryPayload(testDef);
    expect(payload).not.toHaveProperty("id");
  });

  it("omits retry from request payload (DA-1955)", () => {
    const payload = buildWorkflowNodeRegistryPayload(testDef);
    expect(payload).not.toHaveProperty("retry");
    expect(payload).not.toHaveProperty("default_retry");
  });

  it("omits the host-side ceiling from the request payload (DA-3609)", () => {
    const payload = buildWorkflowNodeRegistryPayload(testDef);
    expect(payload).not.toHaveProperty("hard_max_runtime_seconds");
  });

  it("includes invoke_url when provided", () => {
    const payload = buildWorkflowNodeRegistryPayload(testDef, { invokeUrl: "https://example.com" });
    expect(payload.invoke_url).toBe("https://example.com");
  });

  it("omits invoke_url when not provided", () => {
    const payload = buildWorkflowNodeRegistryPayload(testDef);
    expect(payload).not.toHaveProperty("invoke_url");
  });

  it("defaults invoke_type to http", () => {
    const payload = buildWorkflowNodeRegistryPayload(testDef);
    expect(payload.invoke_type).toBe("http");
  });

  it("omits node_role from request payload (DA-1955)", () => {
    const payload = buildWorkflowNodeRegistryPayload(testDef);
    expect(payload).not.toHaveProperty("node_role");
    expect(payload).not.toHaveProperty("node_status");
  });

  it("omits deprecation when null (DA-1582)", () => {
    const payload = buildWorkflowNodeRegistryPayload(testDef);
    expect(payload).not.toHaveProperty("deprecation");
  });

  it("includes deprecation in request payload when set (DA-2312)", () => {
    const deprecated = {
      ...testDef,
      deprecation: {
        deprecated_at: "2026-08-01",
        sunset_date: "2027-01-01",
        replacement_slug: "echo-v2",
        migration_url: "https://example.com/migrate",
        notice: "use echo-v2",
      },
    };
    const payload = buildWorkflowNodeRegistryPayload(deprecated);
    expect(payload.deprecation).toEqual({
      deprecated_at: "2026-08-01",
      sunset_date: "2027-01-01",
      replacement_slug: "echo-v2",
      migration_url: "https://example.com/migrate",
      notice: "use echo-v2",
    });
  });

  it("merges manifest docs fields into constraints; version keys never emitted (#123)", () => {
    const def = {
      ...testDef,
      minimum_sdk_version: "0.22.0",
      maximum_sdk_version: "1.0.0",
      docs_url: "https://example.com/docs",
      changelog_url: "https://example.com/changelog",
    };
    const payload = buildWorkflowNodeRegistryPayload(def);
    expect(payload.constraints).toMatchObject({
      docs_url: "https://example.com/docs",
      changelog_url: "https://example.com/changelog",
    });
    expect(payload.constraints).not.toHaveProperty("minimum_sdk_version");
    expect(payload.constraints).not.toHaveProperty("maximum_sdk_version");
  });

  it("caller constraints win on key collision (DA-1955)", () => {
    const def = { ...testDef, docs_url: "https://example.com/docs" };
    const payload = buildWorkflowNodeRegistryPayload(def, {
      constraints: { minimum_sdk_version: "0.21.0", gpu_required: true },
    });
    const constraints = payload.constraints as Record<string, unknown>;
    expect(constraints.minimum_sdk_version).toBe("0.21.0");
    expect(constraints.gpu_required).toBe(true);
    expect(constraints.sdk_version).toBe(VERSION);
  });

  it("always carries the stamped provenance — the sole version key (#123)", () => {
    const payload = buildWorkflowNodeRegistryPayload({ ...testDef });
    const constraints = (payload.constraints ?? {}) as Record<string, unknown>;
    expect(constraints.sdk_version).toBeTruthy();
    expect(constraints.minimum_sdk_version).toBeUndefined();
  });

  it("payload keys are a subset of engine request fields (DA-1955)", () => {
    const def = {
      ...testDef,
      minimum_sdk_version: "0.22.0",
      docs_url: "https://example.com/docs",
      deprecation: { notice: "soon" },
    };
    const payload = buildWorkflowNodeRegistryPayload(def, {
      invokeUrl: "https://node.example.com",
      invokeConfig: { region: "us-east-1" },
      constraints: { gpu: true },
    });
    const engineRequestFields = new Set([
      "name", "version", "label", "description",
      "input_schema", "output_schema", "invoke_type", "invoke_url",
      "invoke_config", "category", "tags", "styles", "constraints",
      "token_cost", "timeout_seconds", "deprecation",
    ]);
    for (const key of Object.keys(payload)) {
      expect(engineRequestFields.has(key)).toBe(true);
    }
  });
});

describe("extractNodeData", () => {
  it("extracts from node key", () => {
    const data = extractNodeData({ node: { name: "test" }, action: "created" });
    expect(data).toEqual({ name: "test" });
  });

  it("extracts from data key", () => {
    const data = extractNodeData({ data: { name: "test" } });
    expect(data).toEqual({ name: "test" });
  });

  it("returns payload as-is when no node/data key", () => {
    const payload = { name: "test", version: "1.0" };
    const data = extractNodeData(payload);
    expect(data).toEqual(payload);
  });

  it("prefers node over data", () => {
    const data = extractNodeData({ node: { name: "from-node" }, data: { name: "from-data" } });
    expect(data.name).toBe("from-node");
  });
});

describe("WorkflowNodeRegistrationResult dict-like access", () => {
  const result = {
    node: { name: "echo", version: "1.0.0" },
    action: "created" as const,
  };

  it("get returns value", () => {
    expect(registerNodeResultGet(result, "name")).toBe("echo");
  });

  it("get returns default for missing key", () => {
    expect(registerNodeResultGet(result, "missing", "default")).toBe("default");
  });

  it("has returns true for existing key", () => {
    expect(registerNodeResultHas(result, "name")).toBe(true);
  });

  it("has returns false for missing key", () => {
    expect(registerNodeResultHas(result, "missing")).toBe(false);
  });
});

describe("WorkflowNodeRegistrationError enrichment (DA-1955)", () => {
  it("extracts changed fields from node_version_immutable detail", () => {
    const detail = JSON.stringify({
      slug: "test-node",
      version: "1.0.0",
      changed_fields: [
        { field: "input_schema", expected: {}, actual: { type: "object" } },
        { field: "invoke_url", expected: "http://old", actual: "http://new" },
      ],
    });
    const error = new WorkflowNodeRegistrationError(409, { error: "node_version_immutable", detail });

    expect(error.code).toBe("node_version_immutable");
    expect(error.guidance).toContain("input_schema");
    expect(error.guidance).toContain("invoke_url");
    expect(error.guidance).toContain("Bump");
  });

  it("maps other 409 to publish-higher guidance", () => {
    const error = new WorkflowNodeRegistrationError(409, { error: "resource_conflict", detail: "1.2.0 is newer" });

    expect(error.code).toBe("resource_conflict");
    expect(error.guidance).toContain("higher");
  });

  it("surfaces FastAPI 422 detail list", () => {
    const error = new WorkflowNodeRegistrationError(422, {
      detail: [{ loc: ["body", "name"], msg: "Field required", type: "missing" }],
    });

    expect(error.statusCode).toBe(422);
    expect(error.guidance).toContain("name");
    expect(error.guidance).toContain("Field required");
  });

  it("surfaces canonical 400 errors[] messages", () => {
    const error = new WorkflowNodeRegistrationError(400, {
      error: "bad_request",
      errors: [{ field: "version", message: "invalid semver" }],
    });

    expect(error.code).toBe("bad_request");
    expect(error.guidance).toContain("invalid semver");
  });

  it("unmapped codes get null guidance", () => {
    const error = new WorkflowNodeRegistrationError(418, { error: "teapot", detail: "short and stout" });

    expect(error.code).toBe("teapot");
    expect(error.guidance).toBeNull();
  });

  it("plain-text bodies keep null code", () => {
    const error = new WorkflowNodeRegistrationError(500, { detail: "Internal Server Error" });

    expect(error.code).toBeNull();
    expect(error.guidance).toBeNull();
  });
});

describe("exportWorkflowNodeManifest full manifest shape (DA-1955 review fix)", () => {
  it("re-adds node_role retry node_status and deprecation for /manifest format", () => {
    const deprecation = {
      deprecated_at: "2026-08-24",
      notice: "Use echo-v2",
    };
    const def: WorkflowNodeManifest = {
      ...testDef,
      deprecation,
    } as WorkflowNodeManifest;
    const outPath = path.join(os.tmpdir(), `sdk-export-test-${Date.now()}.json`);
    try {
      exportWorkflowNodeManifest(def, outPath);
      const exported = JSON.parse(readFileSync(outPath, "utf8")) as Record<string, unknown>;
      expect(exported["node_role"]).toBe("operation");
      expect(exported["retry"]).toEqual(testDef.default_retry);
      expect(exported["node_status"]).toBe("active");
      expect(exported["deprecation"]).toEqual({
        deprecated_at: "2026-08-24",
        sunset_date: null,
        replacement_slug: null,
        migration_url: null,
        notice: "Use echo-v2",
      });
    } finally {
      rmSync(outPath, { force: true });
    }
  });

  it("omits deprecation when unset", () => {
    const outPath = path.join(os.tmpdir(), `sdk-export-test-${Date.now()}.json`);
    try {
      exportWorkflowNodeManifest(testDef, outPath);
      const exported = JSON.parse(readFileSync(outPath, "utf8")) as Record<string, unknown>;
      expect(exported["deprecation"]).toBeUndefined();
      expect(exported["node_status"]).toBe("active");
    } finally {
      rmSync(outPath, { force: true });
    }
  });
});

describe("stamped provenance — dual-write dead (#123)", () => {
  it("payload carries sdk_version ONLY; no legacy minimum_sdk_version", () => {
    const payload = buildWorkflowNodeRegistryPayload({ ...testDef });
    const constraints = (payload.constraints ?? {}) as Record<string, unknown>;
    expect(constraints.sdk_version).toBe(VERSION);
    expect(constraints).not.toHaveProperty("minimum_sdk_version");
  });

  it("caller constraints are caller data (passthrough); the stamp is forced", () => {
    const payload = buildWorkflowNodeRegistryPayload(
      { ...testDef, sdk_version: "0.40.0" },
      { constraints: { minimum_sdk_version: "0.23.1" } },
    );
    const constraints = (payload.constraints ?? {}) as Record<string, unknown>;
    expect(constraints.minimum_sdk_version).toBe("0.23.1");
    expect(constraints.sdk_version).toBe(VERSION);
  });
});

const CTK = "ctk_" + "a".repeat(43);

describe("registryAuthHeader wire form (#239: ctk_ only)", () => {
  it("ctk_ credentials ride Authorization: Bearer", () => {
    expect(registryAuthHeader(CTK)).toEqual(["Authorization", `Bearer ${CTK}`]);
  });

  it("legacy service tokens throw the rotation message locally", () => {
    expect(() => registryAuthHeader("svs_legacy")).toThrow(/ask ops to rotate/);
  });

  it("malformed ctk_ keys throw the DA-1948 truncation hint", () => {
    expect(() => registryAuthHeader("ctk_short")).toThrow(/truncated or mistyped/);
    expect(() => registryAuthHeader("ctk_" + "a".repeat(42))).toThrow(/truncated/);
    expect(() => registryAuthHeader("ctk_" + "a".repeat(42) + "0")).toThrow(/truncated/);
  });

  it("invalidCtkReason mirrors the python helper (null = valid)", () => {
    expect(invalidCtkReason(CTK)).toBeNull();
    expect(invalidCtkReason("svs_legacy")).toMatch(/rotate/);
  });
});

describe("registerWorkflowNode credential wire form (#239: ctk_ only)", () => {
  const captureHeaders = (): { headers: Record<string, string> } => {
    const state = { headers: {} as Record<string, string> };
    const realFetch = globalThis.fetch;
    globalThis.fetch = vi.fn(async (_input: unknown, init?: RequestInit) => {
      state.headers = (init?.headers ?? {}) as Record<string, string>;
      return new Response(JSON.stringify({ id: "123", name: "echo" }), { status: 200 });
    }) as unknown as typeof fetch;
    return {
      get headers() {
        return state.headers;
      },
      restore() {
        globalThis.fetch = realFetch;
      },
    };
  };

  it("sends Authorization: Bearer for ctk_ keys — no legacy headers", async () => {
    const cap = captureHeaders();
    try {
      await registerWorkflowNode(
        { definition: testDef },
        "https://engine.example.com/api/workflows/nodes/",
        { serviceToken: CTK },
      ).catch(() => undefined);
    } finally {
      cap.restore();
    }
    expect(cap.headers["Authorization"]).toBe(`Bearer ${CTK}`);
    expect(cap.headers["X-Service-Token"]).toBeUndefined();
    expect(cap.headers["X-API-Key"]).toBeUndefined();
  });

  it("legacy service tokens throw the rotation message before any fetch", async () => {
    const cap = captureHeaders();
    try {
      await expect(
        registerWorkflowNode({ definition: testDef }, "https://engine.example.com/api/workflows/nodes/", {
          serviceToken: "svs_legacy",
        }),
      ).rejects.toThrow(/ask ops to rotate/);
    } finally {
      cap.restore();
    }
    expect(cap.headers["Authorization"]).toBeUndefined();
  });

  it("missing serviceToken throws naming it (apiKey registry leg removed)", async () => {
    await expect(
      registerWorkflowNode({ definition: testDef }, "https://engine.example.com/api/workflows/nodes/"),
    ).rejects.toThrow(/serviceToken/);
  });

  it("parses the definition before payload build — raw literal with required-error outputs rejected before any fetch (#257)", async () => {
    let fetched = false;
    const realFetch = globalThis.fetch;
    globalThis.fetch = vi.fn(async () => {
      fetched = true;
      return new Response("{}", { status: 200 });
    }) as unknown as typeof fetch;
    try {
      await expect(
        registerWorkflowNode(
          {
            manifest: {
              ...testDef,
              output_schema: {
                type: "object",
                properties: { error: { type: "string" } },
                required: ["error"],
              },
            } as unknown as WorkflowNodeManifest,
          },
          "https://engine.example.com/api/workflows/nodes/",
          { serviceToken: CTK },
        ),
      ).rejects.toThrow(/envelope field/);
    } finally {
      globalThis.fetch = realFetch;
    }
    expect(fetched).toBe(false);
  });
});

describe("fetchPublishedWorkflowNodeManifest (#233)", () => {
  const realFetch = globalThis.fetch;
  afterEach(() => {
    globalThis.fetch = realFetch;
  });

  it("200 returns the parsed definition with ctk_ Bearer auth", async () => {
    const fetchMock = vi.fn(async () =>
      new Response(JSON.stringify({ name: "echo", version: "1.9.1", timeout_seconds: 7200 }), { status: 200 }),
    ) as unknown as typeof fetch;
    globalThis.fetch = fetchMock;
    const node = await fetchPublishedWorkflowNodeManifest("https://cwe.example.com", "echo", { token: CTK });
    expect(node).toEqual({ name: "echo", version: "1.9.1", timeout_seconds: 7200 });
    const [url, init] = (fetchMock as unknown as { mock: { calls: unknown[][] } }).mock.calls[0] as [
      string,
      RequestInit,
    ];
    expect(url).toBe("https://cwe.example.com/api/workflows/nodes/by-name/echo");
    expect((init.headers as Record<string, string>)["Authorization"]).toBe(`Bearer ${CTK}`);
  });

  it("404 returns null (new node)", async () => {
    globalThis.fetch = vi.fn(async () => new Response("{}", { status: 404 })) as unknown as typeof fetch;
    expect(await fetchPublishedWorkflowNodeManifest("https://cwe.example.com", "never-published")).toBeNull();
  });

  it("register-style full-endpoint URLs are normalized", async () => {
    const fetchMock = vi.fn(async () => new Response("{}", { status: 200 })) as unknown as typeof fetch;
    globalThis.fetch = fetchMock;
    await fetchPublishedWorkflowNodeManifest("https://cwe.example.com/api/workflows/nodes/", "echo");
    const [url] = (fetchMock as unknown as { mock: { calls: unknown[][] } }).mock.calls[0] as [string];
    expect(url).toBe("https://cwe.example.com/api/workflows/nodes/by-name/echo");
  });
});

describe("diffAgainstPublishedWorkflowNodeManifest (#233)", () => {
  const local = {
    name: "echo",
    version: "1.9.1",
    timeout_seconds: 7200,
    description: "Test",
    input_schema: { type: "object", properties: { a: { type: "string" } } },
  };

  it("reports changed fields, deep-comparing schemas", () => {
    expect(diffAgainstPublishedWorkflowNodeManifest(local, { ...local, timeout_seconds: 3600 })).toEqual(["timeout_seconds"]);
    const reordered = { ...local, input_schema: { properties: { a: { type: "string" } }, type: "object" } };
    expect(diffAgainstPublishedWorkflowNodeManifest(local, reordered)).toEqual([]);
  });

  it("ignores engine-assigned fields and local-only keys", () => {
    expect(diffAgainstPublishedWorkflowNodeManifest(local, { ...local, id: "u", owner: "o", node_status: "inactive" })).toEqual([]);
    expect(diffAgainstPublishedWorkflowNodeManifest({ ...local, future_field: "x" }, local)).toEqual([]);
  });

  it("version drift is reported as a field", () => {
    expect(diffAgainstPublishedWorkflowNodeManifest(local, { ...local, version: "1.9.0" })).toEqual(["version"]);
  });
});

describe("redirect answers are refused (#424)", () => {
  let servers: RedirectServers;

  beforeEach(async () => {
    servers = await startRedirectServers();
  });
  afterEach(async () => {
    await servers.close();
  });

  it("registerWorkflowNode: a 307 rejects naming the Location and forwards no credential", async () => {
    servers.redirect(307);

    const refusal = await registerWorkflowNode(
      { definition: testDef },
      servers.originBase + "/api/workflows/nodes/",
      { serviceToken: CTK },
    ).then(
      () => null,
      (error: unknown) => error,
    );

    expect(refusal).toBeInstanceOf(WorkflowNodeRegistrationError);
    const error = refusal as WorkflowNodeRegistrationError;
    expect(error.statusCode).toBe(307);
    expect(error.message).toContain(servers.targetUrl("/api/workflows/nodes/"));
    expect(error.message).not.toContain(CTK);
    expect(servers.targetRequests).toEqual([]);
    expect(servers.originRequests).toHaveLength(1);
  });

  it("fetchPublishedWorkflowNodeManifest: a 307 rejects with RedirectRefused naming the Location", async () => {
    servers.redirect(307);

    const refusal = await fetchPublishedWorkflowNodeManifest(servers.originBase, "echo", { token: CTK }).then(
      () => null,
      (error: unknown) => error,
    );

    expect(refusal).toBeInstanceOf(RedirectRefused);
    expect((refusal as RedirectRefused).location).toBe(servers.targetUrl("/api/workflows/nodes/by-name/echo"));
    expect(servers.targetRequests).toEqual([]);
  });
});
