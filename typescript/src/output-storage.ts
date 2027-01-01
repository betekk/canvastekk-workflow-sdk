// Bare fs import for tsup's declaration build (R5).
import { lstatSync, mkdirSync, mkdtempSync, promises as fs, realpathSync } from "fs";
import { dirname, isAbsolute, join, relative, resolve, sep } from "node:path";
import type { NodeExecutionRequest } from "./node-execution-request.js";
import type { NodeExecutionResponse } from "./node-execution-response.js";

export const DOWNLOADS = "downloads";
// The core and Express CommonJS entries can carry different copies of this module.
export const SERVER_OUTPUT = Symbol.for("canvastekk.workflow-sdk.server-output");
export type ManagedRequest = NodeExecutionRequest & { [SERVER_OUTPUT]?: ServerOutput };

export function resolveOutputLocation(runId: string, nodeId: string, server = false) {
  if (server && [runId, nodeId].some((id) => !/^[A-Za-z0-9._-]+$/.test(id) || id.includes("..") || id === ".")) {
    throw new Error("Unsafe execution directory identifier");
  }
  const base = process.env.CANVASTEKK_OUTPUT_DIR || "/tmp";
  return { base, nodeDir: join(base, runId, nodeId) };
}

function isInside(parent: string, path: string): boolean {
  const child = relative(parent, path);
  return child !== ".." && !child.startsWith(`..${sep}`) && !isAbsolute(child);
}

function checkParents(base: string, path: string): void {
  if (base === path || !isInside(base, path)) throw new Error("Unsafe execution directory");
  for (let parent = path; parent !== base; parent = dirname(parent)) {
    if (lstatSync(parent, { throwIfNoEntry: false })?.isSymbolicLink()) {
      throw new Error("Unsafe execution directory");
    }
  }
}

export class ServerOutput {
  private readonly location: ReturnType<typeof resolveOutputLocation>;
  private base?: string;
  private nodeDir?: string;
  private attemptDir?: string;

  constructor(request: NodeExecutionRequest) {
    this.location = resolveOutputLocation(request.run_id, request.node_id, true);
  }

  prepareNodeDir(): string {
    if (this.nodeDir === undefined) {
      mkdirSync(this.location.base, { recursive: true });
      const base = realpathSync(this.location.base);
      this.base = base;
      this.nodeDir = join(base, relative(this.location.base, this.location.nodeDir));
    }
    // Even an output-only node keeps its parent occupied until it finishes.
    this.downloadsDir();
    return this.location.nodeDir;
  }

  downloadsDir(): string {
    if (this.attemptDir !== undefined) return this.attemptDir;
    if (!this.base || !this.nodeDir) throw new Error("Execution directory not prepared");
    const parent = join(this.nodeDir, DOWNLOADS);
    for (let retry = 0; ; retry++) {
      checkParents(this.base, parent);
      try {
        mkdirSync(parent, { recursive: true });
        this.attemptDir = mkdtempSync(join(parent, "attempt-"));
        return this.attemptDir;
      } catch (error) {
        // Another attempt may prune the empty parent just before mkdtemp.
        if ((error as NodeJS.ErrnoException).code !== "ENOENT" || retry === 2) throw error;
      }
    }
  }

  async cleanup(response?: NodeExecutionResponse, fileFields: string[] = [], uploaded: Record<string, unknown> = {}): Promise<void> {
    const attempt = this.attemptDir;
    if (!attempt || !this.nodeDir) return;
    try {
      if (response?.status === "pass") {
        for (const field of fileFields) {
          if (Object.hasOwn(uploaded, field)) continue;
          const value = response.outputs?.[field];
          for (const path of Array.isArray(value) ? value : [value]) {
            if (typeof path === "string" && (isInside(attempt, resolve(path)) ||
                isInside(attempt, await fs.realpath(path).catch(() => resolve(path))))) return;
          }
        }
      }
      if (await fs.realpath(attempt) === attempt) await fs.rm(attempt, { recursive: true, force: true });
    } catch {
      // Best-effort cleanup, including when a directory has disappeared.
    }
    for (const parent of [join(this.nodeDir, DOWNLOADS), this.nodeDir, dirname(this.nodeDir)]) {
      try {
        if (await fs.realpath(parent) === parent) await fs.rmdir(parent);
      } catch {
        // Other attempts or retained outputs may still occupy the directory.
      }
    }
  }
}
