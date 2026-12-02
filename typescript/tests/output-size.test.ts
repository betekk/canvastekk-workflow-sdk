import { readFileSync } from "node:fs";
import request from "supertest";
import { describe, expect, it, vi } from "vitest";
import { NodeExecutionRequestSchema } from "../src/node-execution-request.js";
import { createWorkflowNodeApp } from "../src/workflow-node-app.js";
import { WorkflowNodeBase } from "../src/workflow-node-base.js";
import type { WorkflowNodeManifest } from "../src/workflow-node-manifest.js";

interface OutputCase {
  name: string;
  outputs: Record<string, unknown>;
  wire_bytes: number;
}

const cases = JSON.parse(
  readFileSync(new URL("../../schemas/node-manifest/vectors/output-size.json", import.meta.url), "utf8"),
) as OutputCase[];

class SizedNode extends WorkflowNodeBase {
  manifest: WorkflowNodeManifest = {
    slug: "sized",
    name: "Sized",
    version: "1.0.0",
    description: "Returns outputs of known size",
    input_schema: { type: "object" },
    output_schema: { type: "object" },
    contract: {
      transport: "http",
      routes: ["/execute", "/health", "/manifest"],
      capabilities: { dry_run: true },
      openapi: "3.2",
    },
  };

  constructor(private readonly outputs: Record<string, unknown>) {
    super();
  }

  execute(): Record<string, unknown> {
    return this.outputs;
  }
}

const ids = { run_id: "size-test", node_id: "sized" };

describe.each(cases)("$name", ({ outputs, wire_bytes: wireBytes }) => {
  it.each([
    ["no supplied limit", undefined],
    ["under the limit", wireBytes + 1],
    ["at the limit", wireBytes],
  ])("passes with %s", async (_case, limit) => {
    const payload = NodeExecutionRequestSchema.parse({
      ...ids,
      ...(limit === undefined ? {} : { limits: { node_output_max_bytes: limit } }),
    });
    const result = await new SizedNode(outputs).run(payload);
    expect(result).toMatchObject({ status: "pass", outputs });
  });

  it("fails one byte over the limit", async () => {
    const payload = NodeExecutionRequestSchema.parse({
      ...ids,
      limits: { node_output_max_bytes: wireBytes - 1 },
    });
    const result = await new SizedNode(outputs).run(payload);
    expect(result).toMatchObject({
      status: "fail",
      outputs: null,
      error_type: "NodeOutputTooLarge",
      error_code: "OUTPUT_TOO_LARGE",
    });
    expect(result.error).toContain(`(${wireBytes} bytes)`);
  });
});

it("returns the protocol 2 failure over HTTP", async () => {
  const app = createWorkflowNodeApp(new SizedNode({ text: "é", note: "x" }));
  const response = await request(app).post("/execute").set("X-Node-Protocol", "2").send({
    ...ids,
    limits: { node_output_max_bytes: 10 },
  });
  expect(response.status).toBe(200);
  expect(response.body).toMatchObject({
    status: "FAILED", outputs: null, error_type: "NodeOutputTooLarge", error_code: "OUTPUT_TOO_LARGE",
  });
  expect(response.body.error).toContain("text 8 bytes, note 3 bytes");
});

it("reports the size of a large inline string without exhausting the scanner", async () => {
  const node = new SizedNode({ blob: "x".repeat(16_000_000) });
  const result = await node.run(NodeExecutionRequestSchema.parse({
    ...ids,
    limits: { node_output_max_bytes: 1_000_000 },
  }));
  expect(result.error_code).toBe("OUTPUT_TOO_LARGE");
  expect(result.error).toContain("blob 16000002 bytes");
});

it("skips the handler on dry-run even with a zero limit", async () => {
  const node = new SizedNode({ text: "would be over" });
  const execute = vi.spyOn(node, "execute");
  const result = await node.run(NodeExecutionRequestSchema.parse({
    ...ids,
    dry_run: true,
    limits: { node_output_max_bytes: 0 },
  }));
  expect(execute).not.toHaveBeenCalled();
  expect(result).toMatchObject({ status: "pass", dry_run: true, token_usage: 0, outputs: {} });
});
