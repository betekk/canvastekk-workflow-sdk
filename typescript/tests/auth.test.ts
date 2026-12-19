import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { sign } from "jsonwebtoken";
import { NODE_TOKEN_PREFIX, isNodeToken } from "../src/node-token.js";
import { TekkNodeAuth } from "../src/auth.js";
import type { AuthRequest, AuthMiddleware } from "../src/auth.js";
import { startRedirectServers } from "./redirect-servers-fixture.js";

function makeReq(key?: string): AuthRequest {
  const headers: Record<string, string> = {};
  if (key !== undefined) headers["x-api-key"] = key;
  return { headers };
}

interface RunResult {
  statusCode: number;
  body: unknown;
}

/**
 * Runs middleware to completion — settles when next() fires OR when a
 * status+json response is written (a 401/503 path never calls next()).
 */
async function run(middleware: AuthMiddleware, req: AuthRequest): Promise<RunResult> {
  const result: RunResult = { statusCode: 0, body: undefined };
  await new Promise<void>((resolve) => {
    let settled = false;
    const done = () => {
      if (!settled) {
        settled = true;
        resolve();
      }
    };
    const res = {
      status(code: number) {
        return {
          json(payload: unknown) {
            result.statusCode = code;
            result.body = payload;
            done();
            return undefined;
          },
        };
      },
    };
    middleware(req, res, done);
  });
  return result;
}

const VALID_TOKEN = `${NODE_TOKEN_PREFIX}cGF5bG9hZA.c2lnbmF0dXJl`;

describe("isNodeToken", () => {
  it("accepts prefix + two non-empty segments", () => {
    expect(isNodeToken(VALID_TOKEN)).toBe(true);
  });

  it("rejects plain keys, empty strings, and bare prefixes", () => {
    expect(isNodeToken("legacy-static-key")).toBe(false);
    expect(isNodeToken("")).toBe(false);
    expect(isNodeToken(NODE_TOKEN_PREFIX)).toBe(false);
  });

  it("rejects wrong segment counts", () => {
    expect(isNodeToken(`${NODE_TOKEN_PREFIX}a.b.c`)).toBe(false);
    expect(isNodeToken(`${NODE_TOKEN_PREFIX}onlyone`)).toBe(false);
  });
});

describe("TekkNodeAuth.central", () => {
  const VALID_BODY = {
    valid: true,
    run_id: "run-7",
    node_id: "node-a",
    exp: 9_999_999_999,
  };
  let fetchMock: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    delete process.env.CANVASTEKK_DEV_MODE;
    delete process.env.CANVASTEKK_API_KEY;
    delete process.env.CANVASTEKK_API_KEY_NEXT;
    process.env.CWE_API_BASE_URL = "http://engine.example";
    fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    delete process.env.CWE_API_BASE_URL;
  });

  it("accepts a valid token and caches the verdict", async () => {
    fetchMock.mockResolvedValue(
      new Response(JSON.stringify(VALID_BODY), { status: 200 }),
    );
    const middleware = TekkNodeAuth.central();
    const first = await run(middleware, makeReq(VALID_TOKEN));
    const second = await run(middleware, makeReq(VALID_TOKEN));
    expect(first.statusCode).toBe(0);
    expect(second.statusCode).toBe(0);
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(fetchMock.mock.calls[0][0]).toBe("http://engine.example/api/nodes/verify-token");
  });

  it("rejects a definitive invalid verdict with 401 (cached)", async () => {
    fetchMock.mockResolvedValue(
      new Response(JSON.stringify({ valid: false }), { status: 200 }),
    );
    const middleware = TekkNodeAuth.central();
    const first = await run(middleware, makeReq(VALID_TOKEN));
    const second = await run(middleware, makeReq(VALID_TOKEN));
    expect(first.statusCode).toBe(401);
    expect(second.statusCode).toBe(401);
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("fails closed with 503 when the verify endpoint is unreachable (not cached)", async () => {
    fetchMock.mockRejectedValueOnce(new Error("network down"));
    fetchMock.mockResolvedValueOnce(
      new Response(JSON.stringify(VALID_BODY), { status: 200 }),
    );
    const middleware = TekkNodeAuth.central();
    const first = await run(middleware, makeReq(VALID_TOKEN));
    const second = await run(middleware, makeReq(VALID_TOKEN));
    expect(first.statusCode).toBe(503);
    expect(second.statusCode).toBe(0);
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it("answers 503 on malformed verify responses", async () => {
    fetchMock.mockResolvedValue(new Response("<not-json>", { status: 200 }));
    const middleware = TekkNodeAuth.central();
    const res = await run(middleware, makeReq(VALID_TOKEN));
    expect(res.statusCode).toBe(503);
  });

  it("answers 401 when no engine URL is configured", async () => {
    delete process.env.CWE_API_BASE_URL;
    const middleware = TekkNodeAuth.central();
    const res = await run(middleware, makeReq(VALID_TOKEN));
    expect(res.statusCode).toBe(401);
    expect((res.body as { detail: string }).detail).toBe("Authentication not configured");
  });

  it("answers 401 when the header is missing", async () => {
    const middleware = TekkNodeAuth.central();
    const res = await run(middleware, makeReq());
    expect(res.statusCode).toBe(401);
  });

  it.each(["CANVASTEKK_API_KEY", "CANVASTEKK_API_KEY_NEXT"])(
    "rejects a matching static key from %s",
    async (envVar) => {
      process.env[envVar] = "legacy-secret";
      fetchMock.mockResolvedValue(Response.json({ valid: false }));
      const middleware = TekkNodeAuth.central();
      const res = await run(middleware, makeReq("legacy-secret"));
      expect(res.statusCode).toBe(401);
      expect(fetchMock).toHaveBeenCalledTimes(1);
    },
  );

  it("dev mode bypasses everything", async () => {
    process.env.CANVASTEKK_DEV_MODE = "true";
    const middleware = TekkNodeAuth.central();
    const res = await run(middleware, makeReq("anything"));
    expect(res.statusCode).toBe(0);
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("warns only when the legacy option is non-null", () => {
    const warn = vi.spyOn(process, "emitWarning").mockImplementation(() => {});
    try {
      TekkNodeAuth.central();
      TekkNodeAuth.central({ legacyKeyEnvVar: null });
      expect(warn).not.toHaveBeenCalled();

      TekkNodeAuth.central({ legacyKeyEnvVar: "" });
      expect(warn).toHaveBeenCalledExactlyOnceWith(
        expect.stringContaining("legacyKeyEnvVar is deprecated and ignored"),
        "DeprecationWarning",
        TekkNodeAuth.central,
      );
    } finally {
      warn.mockRestore();
    }
  });
});

describe("TekkNodeAuth.apiKey (regression)", () => {
  beforeEach(() => {
    delete process.env.CANVASTEKK_DEV_MODE;
    process.env.CANVASTEKK_API_KEY = "static-key";
  });

  afterEach(() => {
    delete process.env.CANVASTEKK_API_KEY;
  });

  it("warns once on selection and still accepts the configured static key", async () => {
    const warn = vi.spyOn(process, "emitWarning").mockImplementation(() => {});
    try {
      const middleware = TekkNodeAuth.apiKey();
      const res = await run(middleware, makeReq("static-key"));
      expect(res.statusCode).toBe(0);
      expect(warn).toHaveBeenCalledExactlyOnceWith(
        expect.stringContaining("TekkNodeAuth.central()"),
        "DeprecationWarning",
        TekkNodeAuth.apiKey,
      );
    } finally {
      warn.mockRestore();
    }
  });

  it("still rejects a wrong key with 401", async () => {
    const warn = vi.spyOn(process, "emitWarning").mockImplementation(() => {});
    try {
      const middleware = TekkNodeAuth.apiKey();
      const res = await run(middleware, makeReq("wrong"));
      expect(res.statusCode).toBe(401);
    } finally {
      warn.mockRestore();
    }
  });
});

describe("TekkNodeAuth.jwt (regression)", () => {
  beforeEach(() => {
    delete process.env.CANVASTEKK_DEV_MODE;
    process.env.CANVASTEKK_JWT_SECRET = "static-secret";
  });

  afterEach(() => {
    delete process.env.CANVASTEKK_JWT_SECRET;
  });

  const bearer = (token: string): AuthRequest => ({ headers: { authorization: `Bearer ${token}` } });

  it("warns once on selection and still rejects a request without a Bearer token", async () => {
    const warn = vi.spyOn(process, "emitWarning").mockImplementation(() => {});
    try {
      const middleware = TekkNodeAuth.jwt();
      const res = await run(middleware, { headers: { authorization: "Basic abc" } });
      expect(res.statusCode).toBe(401);
      expect((res.body as { detail: string }).detail).toBe("Missing Bearer token");
      expect(warn).toHaveBeenCalledExactlyOnceWith(
        expect.stringContaining("TekkNodeAuth.central()"),
        "DeprecationWarning",
        TekkNodeAuth.jwt,
      );
    } finally {
      warn.mockRestore();
    }
  });

  it("warns for the selection and not per request, and still validates signatures", async () => {
    const warn = vi.spyOn(process, "emitWarning").mockImplementation(() => {});
    try {
      const middleware = TekkNodeAuth.jwt();
      const accepted = await run(middleware, bearer(sign({ sub: "engine" }, "static-secret")));
      expect(accepted.statusCode).toBe(0);
      const rejected = await run(middleware, bearer(sign({ sub: "engine" }, "other-secret")));
      expect(rejected.statusCode).toBe(401);
      expect(warn).toHaveBeenCalledTimes(1);
    } finally {
      warn.mockRestore();
    }
  });
});

describe("TekkNodeAuth factories (#225; NodeAuth alias removed in 1.0.0, #272)", () => {
  it("keeps the auth factories", () => {
    expect(typeof TekkNodeAuth.apiKey).toBe("function");
    expect(typeof TekkNodeAuth.central).toBe("function");
    expect(typeof TekkNodeAuth.jwt).toBe("function");
    expect(typeof TekkNodeAuth.keycloak).toBe("function");
  });
});

describe("TekkNodeAuth.central over a real server (#424)", () => {
  beforeEach(() => {
    delete process.env.CANVASTEKK_DEV_MODE;
    delete process.env.CANVASTEKK_API_KEY;
    delete process.env.CANVASTEKK_API_KEY_NEXT;
  });
  afterEach(() => {
    delete process.env.CWE_API_BASE_URL;
  });

  it("a redirected verify answer fails closed and the token is never resent", async () => {
    const servers = await startRedirectServers();
    try {
      servers.redirect(307);
      process.env.CWE_API_BASE_URL = servers.originBase;

      const result = await run(TekkNodeAuth.central(), makeReq(VALID_TOKEN));

      expect(servers.originRequests).toHaveLength(1);
      expect(servers.originRequests[0]?.body).toContain(VALID_TOKEN);
      expect(servers.targetRequests).toEqual([]);
      expect(result.statusCode).toBe(503);
    } finally {
      await servers.close();
    }
  });
});
