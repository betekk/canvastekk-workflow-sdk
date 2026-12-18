/**
 * Synthetic TypeScript node for SDK release verification (#339).
 *
 * Runs inside a throwaway install directory that has the candidate or
 * baseline npm tarball installed (plus its optional peer `express`) — it
 * imports only the installed `@betekk/canvastekk-workflow-sdk` (never a
 * source checkout) and serves one synthetic node kind over loopback HTTP
 * on an ephemeral port.
 *
 * The boot handshake writes `{port, kind, module_origin}` to the port
 * file; the runner asserts `module_origin` resolves inside the install
 * directory's node_modules (mirrors the Python artifact-origin proof,
 * docs/decisions.md "A release-verification leg proves it imported the
 * installed artifact, not the source tree"; #303).
 *
 * Node kinds mirror `release-verify/nodes/python_handler.py` exactly:
 * echo, dryrun, failing, hooked, filecat, progress. All inputs, keys, and
 * payloads are safe synthetic values.
 */
import { readFileSync, statSync, writeFileSync } from "node:fs";
import { pathToFileURL } from "node:url";
import { WorkflowNodeBase, TekkNodeAuth } from "@betekk/canvastekk-workflow-sdk";
import { createWorkflowNodeApp } from "@betekk/canvastekk-workflow-sdk/express";

const KINDS = ["echo", "dryrun", "failing", "hooked", "filecat", "progress"];
const ROUTES_WITHOUT_HOOK = ["/execute", "/health", "/manifest", "/metrics", "/live", "/ready"];
const ECHO_INPUT = { type: "object", properties: { message: { type: "string" } } };
const ECHO_OUTPUT = { type: "object", properties: { message: { type: "string" } } };

function manifest(slug, inputSchema, outputSchema, extra = {}) {
  return {
    slug,
    version: "1.0.0",
    name: slug,
    description: "release-verify synthetic node",
    input_schema: inputSchema,
    output_schema: outputSchema,
    ...extra,
  };
}

class EchoNode extends WorkflowNodeBase {
  manifest = manifest("release-verify-echo", ECHO_INPUT, ECHO_OUTPUT);
  execute(inputs) {
    return { message: inputs.message };
  }
}

class DryrunNode extends WorkflowNodeBase {
  manifest = manifest("release-verify-dryrun", ECHO_INPUT, ECHO_OUTPUT, {
    contract: { routes: ROUTES_WITHOUT_HOOK, capabilities: { dry_run: true } },
  });
  execute(inputs) {
    return { message: inputs.message };
  }
}

class FailingNode extends WorkflowNodeBase {
  manifest = manifest("release-verify-failing", ECHO_INPUT, ECHO_OUTPUT);
  execute() {
    throw new Error("synthetic node failure");
  }
}

class HookedNode extends WorkflowNodeBase {
  manifest = manifest("release-verify-hooked", ECHO_INPUT, ECHO_OUTPUT);
  execute(inputs) {
    return { message: inputs.message };
  }
  hook(payload) {
    return { received: true, handled: true };
  }
}

class FilecatNode extends WorkflowNodeBase {
  manifest = manifest(
    "release-verify-filecat",
    { type: "object", properties: { file: { type: "string", format: "file" } } },
    { type: "object", properties: { content: { type: "string" }, bytes: { type: "integer" } } },
  );
  execute(inputs) {
    const content = readFileSync(inputs.file, "utf-8");
    return { content, bytes: statSync(inputs.file).size };
  }
}

class ProgressNode extends WorkflowNodeBase {
  manifest = manifest("release-verify-progress", { type: "object", properties: {} }, { type: "object", properties: {} });
  execute(inputs, ctx) {
    ctx.reportProgress(0.5, "halfway");
    return {};
  }
}

const BUILDERS = {
  echo: EchoNode,
  dryrun: DryrunNode,
  failing: FailingNode,
  hooked: HookedNode,
  filecat: FilecatNode,
  progress: ProgressNode,
};

function parseArgs() {
  const args = process.argv.slice(2);
  const out = { portFile: null, kind: null, auth: "none" };
  for (let i = 0; i < args.length; i++) {
    if (args[i] === "--port-file") out.portFile = args[++i];
    else if (args[i] === "--kind") out.kind = args[++i];
    else if (args[i] === "--auth") out.auth = args[++i];
  }
  if (!out.portFile || !out.kind || !KINDS.includes(out.kind)) {
    process.stderr.write(`usage: node ts_handler.mjs --port-file <f> --kind <${KINDS.join("|")}> [--auth central|none]\n`);
    process.exit(2);
  }
  return out;
}

const { portFile, kind, auth } = parseArgs();
const node = new BUILDERS[kind]();
const app = createWorkflowNodeApp(
  node,
  auth === "central" ? { dependencies: [TekkNodeAuth.central()] } : {},
);

const server = app.listen(0, "127.0.0.1", () => {
  const { port } = server.address();
  const moduleOrigin = import.meta.resolve("@betekk/canvastekk-workflow-sdk/express");
  const expectedPrefix = process.env.RV_EXPECTED_NODE_MODULES_PREFIX
    ? pathToFileURL(process.env.RV_EXPECTED_NODE_MODULES_PREFIX).href
    : null;
  const originOk = expectedPrefix ? moduleOrigin.startsWith(expectedPrefix) : true;
  writeFileSync(
    portFile,
    JSON.stringify({ port, kind, module_origin: moduleOrigin, module_origin_ok: originOk }),
  );
  if (!originOk) {
    process.stderr.write(
      `module origin outside install (${moduleOrigin} not under ${expectedPrefix}) — ` +
        "the leg would test the source tree, not the artifact\n",
    );
    process.exit(3);
  }
});

process.on("SIGTERM", () => server.close(() => process.exit(0)));
