import { randomUUID } from "node:crypto";
import { existsSync, mkdirSync, mkdtempSync, readFileSync, realpathSync, rmSync, symlinkSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import request from "supertest";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { NodeExecutionContext } from "../src/node-execution-context.js";
import type { NodeExecutionRequest } from "../src/node-execution-request.js";
import { getDefaultNodeOutputUploader } from "../src/node-output-uploads.js";
import { NodeExecutionRequestSchema } from "../src/node-execution-request.js";
import { ServerOutput } from "../src/output-storage.js";
import { createWorkflowNodeApp } from "../src/workflow-node-app.js";
import { WorkflowNodeBase } from "../src/workflow-node-base.js";

class FilesNode extends WorkflowNodeBase {
  constructor(timeoutSeconds = 30) {
    super();
    Object.defineProperty(this, "manifest", {
      value: {
        slug: "files",
        version: "1.0.0",
        name: "Files",
        description: "Writes input and output files",
        timeout_seconds: timeoutSeconds,
        input_schema: { type: "object" },
        output_schema: { type: "object", properties: { result: { type: "string", format: "file" } } },
      },
    });
  }

  execute(inputs: Record<string, unknown>, context: NodeExecutionContext): Record<string, unknown> | Promise<Record<string, unknown>> {
    const download = join(context.downloadsDir, "input");
    writeFileSync(download, "input");
    const output = context.outputPath("result");
    writeFileSync(output, "output");
    if (inputs.fail) throw new Error("execution failed");
    return { result: inputs.passThrough ? download : output };
  }
}

let base: string;
beforeEach(() => {
  base = realpathSync(mkdtempSync(join(tmpdir(), "sdk-cleanup-")));
  vi.stubEnv("CANVASTEKK_OUTPUT_DIR", base);
});

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllEnvs();
  rmSync(base, { recursive: true, force: true });
});

const body = (inputs = {}, runId = "run", nodeId = "node") => ({ run_id: runId, node_id: nodeId, inputs });

it.each([
  { custom: true, fail: false },
  { custom: true, fail: true },
  { custom: false, fail: false },
  { custom: false, fail: true },
])("cleans downloads and keeps outputs ($custom, $fail)", async ({ custom, fail }) => {
  const runId = `sdk-cleanup-${randomUUID()}`;
  const runDir = join(custom ? base : "/tmp", runId);
  if (!custom) vi.stubEnv("CANVASTEKK_OUTPUT_DIR", undefined);
  mkdirSync(join(base, "models"));
  const sentinel = join(base, "models/cache");
  writeFileSync(sentinel, "shared");
  try {
    let cleanAtResponse = false;
    const app = createWorkflowNodeApp(new FilesNode(), {
      dependencies: [(_req, res, next) => {
        const send = res.json.bind(res);
        res.json = (value) => {
          cleanAtResponse = !existsSync(join(runDir, "node/downloads"));
          return send(value);
        };
        next();
      }],
    });
    const response = await request(app).post("/execute").send(body({ fail }, runId));
    expect(response.body.status).toBe(fail ? "fail" : "pass");
    expect(cleanAtResponse).toBe(true);
    expect(existsSync(join(runDir, "node/downloads"))).toBe(false);
    expect(readFileSync(join(runDir, "node/result"), "utf8")).toBe("output");
    expect(readFileSync(sentinel, "utf8")).toBe("shared");
  } finally {
    rmSync(runDir, { recursive: true, force: true });
  }
});

it.each([false, true])("retains pass-through downloads unless uploaded (%s)", async (uploaded) => {
  const upload = vi.spyOn(getDefaultNodeOutputUploader(), "uploadOutputs").mockImplementation(async (response) => {
    expect(readFileSync(String(response.outputs?.result), "utf8")).toBe("input");
  });
  const app = request(createWorkflowNodeApp(new FilesNode()));
  const response = await app.post("/execute").send({
    ...body({ passThrough: true }),
    ...(uploaded ? { output_upload_url: { result: "mocked upload target" } } : {}),
  });
  expect(response.body.status).toBe("pass");
  expect(upload).toHaveBeenCalledTimes(uploaded ? 1 : 0);
  expect(existsSync(response.body.outputs.result)).toBe(!uploaded);
  expect(join(response.body.outputs.result, "../..")).toBe(join(base, "run/node/downloads"));
  expect((await app.post("/execute").send(body())).body.status).toBe("pass");
  expect(existsSync(response.body.outputs.result)).toBe(!uploaded);
});

it("cleans a raised execution with a separately loaded adapter", async () => {
  vi.resetModules();
  const { createWorkflowNodeApp: separateAdapter } = await import("../src/workflow-node-app.js");
  class RaisingNode extends FilesNode {
    override async run(execRequest: NodeExecutionRequest): ReturnType<WorkflowNodeBase["run"]> {
      const context = new NodeExecutionContext({ request: execRequest });
      writeFileSync(join(context.downloadsDir, "input"), "input");
      throw new Error("escaped run");
    }
  }
  expect((await request(separateAdapter(new RaisingNode())).post("/execute").send(body())).status).toBe(500);
  expect(existsSync(join(base, "run"))).toBe(false);
  expect(existsSync(base)).toBe(true);
});

it("leaves an explicit output directory untouched", async () => {
  class ExplicitNode extends FilesNode {
    override async run(execRequest: NodeExecutionRequest): ReturnType<WorkflowNodeBase["run"]> {
      const context = new NodeExecutionContext({ request: execRequest, outputDir: join(base, "run/node") });
      writeFileSync(join(context.downloadsDir, "input"), "caller-owned");
      throw new Error("escaped run");
    }
  }
  expect((await request(createWorkflowNodeApp(new ExplicitNode())).post("/execute").send(body())).status).toBe(500);
  expect(readFileSync(join(base, "run/node/downloads/input"), "utf8")).toBe("caller-owned");
});

it.each([false, true])("preserves the execution outcome when cleanup rejects (%s)", async (fail) => {
  const cleanup = vi.spyOn(ServerOutput.prototype, "cleanup").mockRejectedValue(new Error("cleanup failed"));
  class Node extends FilesNode {
    override async run(execRequest: NodeExecutionRequest) {
      if (fail) throw new TypeError("original execution error");
      return super.run(execRequest);
    }
  }
  const response = await request(createWorkflowNodeApp(new Node())).post("/execute").send(body());
  expect(response.status).toBe(fail ? 500 : 200);
  if (fail) expect(response.body.error_type).toBe("TypeError");
  else expect(response.body.status).toBe("pass");
  expect(cleanup).toHaveBeenCalledOnce();
});

it.each(["", ".", "..", "/tmp", "a/b", "a\\b"])("preserves id validation for %j", async (badId) => {
  const app = request(createWorkflowNodeApp(new FilesNode()));
  expect((await app.post("/execute").send(body({}, badId))).status).toBe(400);
  expect((await app.post("/execute").send(body({}, "run", badId))).status).toBe(400);
});

it.skipIf(process.platform === "win32")("cleans a new base under a symlink and preserves accepted dot-prefixed ids", async () => {
  const real = join(base, "real");
  const alias = join(base, "alias");
  mkdirSync(real);
  symlinkSync(real, alias, "dir");
  vi.stubEnv("CANVASTEKK_OUTPUT_DIR", join(alias, "new"));
  class LinkedNode extends FilesNode {
    override execute(inputs: Record<string, unknown>, context: NodeExecutionContext) {
      symlinkSync(real, join(context.downloadsDir, "link"), "dir");
      return super.execute(inputs, context);
    }
  }
  const response = await request(createWorkflowNodeApp(new LinkedNode())).post("/execute").send(body({}, ".run"));
  expect(response.body.status).toBe("pass");
  expect(response.body.outputs.result).toBe(join(alias, "new/.run/node/result"));
  expect(existsSync(join(real, "new/.run/node/downloads"))).toBe(false);
  expect(readFileSync(join(real, "new/.run/node/result"), "utf8")).toBe("output");
});

it("leaves an overlapping output-only attempt's directory in place", async () => {
  const first = new ServerOutput(NodeExecutionRequestSchema.parse(body()));
  const second = new ServerOutput(NodeExecutionRequestSchema.parse(body()));
  first.prepareNodeDir();
  const outputDir = second.prepareNodeDir();
  await first.cleanup();
  expect(existsSync(outputDir)).toBe(true);
  await second.cleanup();
  expect(existsSync(outputDir)).toBe(false);
});

it.skipIf(process.platform === "win32").each(["run", "run/node", "run/node/downloads"])(
  "does not clean through the %s symlink", async (link) => {
    const external = mkdtempSync(join(tmpdir(), "sdk-cleanup-external-"));
    const sentinel = join(external, "keep");
    writeFileSync(sentinel, "outside");
    try {
      mkdirSync(join(base, link, ".."), { recursive: true });
      symlinkSync(external, join(base, link), "dir");
      const response = await request(createWorkflowNodeApp(new FilesNode())).post("/execute").send(body());
      expect(response.status === 500 || response.body.status === "fail").toBe(true);
      expect(readFileSync(sentinel, "utf8")).toBe("outside");
    } finally {
      rmSync(external, { recursive: true, force: true });
    }
  },
);

it.each([
  { timeout: true, oldFirst: true },
  { timeout: true, oldFirst: false },
  { timeout: false, oldFirst: true },
  { timeout: false, oldFirst: false },
])("cleans each overlapping attempt ($timeout, $oldFirst)", async ({ timeout, oldFirst }) => {
  const oldReady = Promise.withResolvers<string>();
  const retryReady = Promise.withResolvers<string>();
  const releaseOld = Promise.withResolvers<void>();
  const releaseRetry = Promise.withResolvers<void>();
  class SlowNode extends FilesNode {
    override async execute(inputs: Record<string, unknown>, context: NodeExecutionContext) {
      const result = await super.execute(inputs, context);
      const old = inputs.attempt === "old";
      const path = join(context.downloadsDir, "input");
      (old ? oldReady : retryReady).resolve(path);
      await (old ? releaseOld : releaseRetry).promise;
      expect(readFileSync(path, "utf8")).toBe("input");
      return result;
    }
  }
  const app = request(createWorkflowNodeApp(new SlowNode(timeout ? 1 : 30)));
  try {
    const oldResponse = app.post("/execute").send(body({ attempt: "old" })).then((response) => response);
    const oldPath = await oldReady.promise;
    if (timeout) expect((await oldResponse).status).toBe(408);
    const retryResponse = app.post("/execute").send(body({ attempt: "retry" })).then((response) => response);
    const retryPath = await retryReady.promise;
    expect(oldPath).not.toBe(retryPath);
    if (oldFirst) {
      releaseOld.resolve();
      await vi.waitFor(() => expect(existsSync(oldPath)).toBe(false));
      expect(existsSync(retryPath)).toBe(true);
    }
    releaseRetry.resolve();
    expect((await retryResponse).body.status).toBe("pass");
    expect(existsSync(retryPath)).toBe(false);
    if (!oldFirst) expect(existsSync(oldPath)).toBe(true);
    releaseOld.resolve();
    expect((await oldResponse).status).toBe(timeout ? 408 : 200);
    await vi.waitFor(() => expect(existsSync(oldPath)).toBe(false));
  } finally {
    releaseOld.resolve();
    releaseRetry.resolve();
  }
});
