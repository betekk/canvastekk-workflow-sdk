import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { createServer, type Server } from "node:http";
import { AddressInfo } from "node:net";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { NodeOutputS3PresignedUploader, type NodeOutputUploadTarget } from "../src/node-output-uploads.js";

interface SessionCall {
  method?: string;
  url?: string;
  body?: unknown;
}

async function startSessionServer() {
  const calls: SessionCall[] = [];
  const server: Server = createServer((req, res) => {
    let raw = "";
    req.on("data", (chunk: Buffer) => {
      raw += chunk.toString();
    });
    req.on("end", () => {
      let body: unknown;
      try {
        body = raw ? JSON.parse(raw) : undefined;
      } catch {
        body = undefined;
      }
      calls.push({ method: req.method, url: req.url, body });
      const url = req.url ?? "";
      if (url === "/initiate") {
        res.writeHead(200, { "Content-Type": "application/json" });
        const port = (server.address() as AddressInfo).port;
        res.end(
          JSON.stringify({
            upload_id: "up-9",
            part_size: 64,
            part_urls: [`http://127.0.0.1:${port}/part/1`],
          }),
        );
        return;
      }
      if (url.startsWith("/part/")) {
        res.writeHead(200, { ETag: '"e1"' });
        res.end();
        return;
      }
      if (url === "/complete" || url === "/abort" || url === "/status") {
        res.writeHead(200, { "Content-Type": "application/json" });
        res.end(JSON.stringify({ ok: true, uploaded_parts: [] }));
        return;
      }
      res.writeHead(404);
      res.end();
    });
  });
  await new Promise<void>((resolve) => server.listen(0, "127.0.0.1", resolve));
  const port = (server.address() as AddressInfo).port;
  return {
    calls,
    target: {
      kind: "multipart-upload-session",
      session_token: "t",
      initiate_url: `http://127.0.0.1:${port}/initiate`,
      complete_url: `http://127.0.0.1:${port}/complete`,
      abort_url: `http://127.0.0.1:${port}/abort`,
      status_url: `http://127.0.0.1:${port}/status`,
    } satisfies NodeOutputUploadTarget,
    close: () => new Promise<void>((resolve) => server.close(() => resolve())),
  };
}

const untouchedTarget = {
  kind: "multipart-upload-session",
  session_token: "t",
  initiate_url: "http://127.0.0.1:1/initiate",
  complete_url: "http://127.0.0.1:1/complete",
  abort_url: "http://127.0.0.1:1/abort",
  status_url: "http://127.0.0.1:1/status",
} satisfies NodeOutputUploadTarget;

describe("NodeOutputS3PresignedUploader", () => {
  let tmpDir: string;

  beforeEach(() => {
    tmpDir = mkdtempSync(join(tmpdir(), "sdk-uploads-"));
  });

  afterEach(() => {
    rmSync(tmpDir, { recursive: true, force: true });
  });

  describe("legacy string targets (DA-3340)", () => {
    it("uploadFile throws NodeIOError with the upgrade-the-engine message", async () => {
      const filePath = join(tmpDir, "out.bin");
      writeFileSync(filePath, "data");

      await expect(
        new NodeOutputS3PresignedUploader().uploadFile(filePath, "http://127.0.0.1:1/presigned" as never),
      ).rejects.toMatchObject({
        name: "NodeIOError",
        message: "engine sent deprecated presigned target — upgrade the engine",
      });
    });

    it("uploadOutputs throws before any upload for a string target", async () => {
      const filePath = join(tmpDir, "out.bin");
      writeFileSync(filePath, "data");
      const response = {
        status: "pass",
        outputs: { out: filePath },
      } as Parameters<NodeOutputS3PresignedUploader["uploadOutputs"]>[0];

      await expect(
        new NodeOutputS3PresignedUploader().uploadOutputs(
          response,
          { out: "http://127.0.0.1:1/presigned" as never },
          ["out"],
        ),
      ).rejects.toThrow(/engine sent deprecated presigned target/);
    });
  });

  describe("array file outputs (tracker#3969)", () => {
    it("uploads each element with an indexed element ref on the wire", async () => {
      const srv = await startSessionServer();
      const dir = mkdtempSync(join(tmpdir(), "sdk-array-"));
      try {
        const files = ["a.las", "b.las", "c.zip"].map((name) => {
          const p = join(dir, name);
          writeFileSync(p, name);
          return p;
        });
        const response = {
          execution_id: "exec-1",
          status: "pass" as const,
          outputs: { buffers: files },
          duration_ms: 1,
        } as Parameters<NodeOutputS3PresignedUploader["uploadOutputs"]>[0];
        await new NodeOutputS3PresignedUploader().uploadOutputs(
          response,
          { buffers: { ...srv.target, array: true } },
          ["buffers"],
        );
        const initiates = srv.calls.filter((c) => c.url === "/initiate");
        expect(initiates).toHaveLength(3);
        expect(initiates.map((c) => (c.body as { element: { index: number } }).element.index)).toEqual([0, 1, 2]);
        expect(
          initiates.map((c) => (c.body as { element: { suffix: string } }).element.suffix),
        ).toEqual([".las", ".las", ".zip"]);
      } finally {
        rmSync(dir, { recursive: true, force: true });
        await srv.close();
      }
    });

    it("element that is not a local file fails naming field and index", async () => {
      const response = {
        execution_id: "exec-1",
        status: "pass" as const,
        outputs: { buffers: ["/nonexistent/a.las"] },
        duration_ms: 1,
      } as Parameters<NodeOutputS3PresignedUploader["uploadOutputs"]>[0];
      await expect(
        new NodeOutputS3PresignedUploader().uploadOutputs(
          response,
          { buffers: { ...untouchedTarget, array: true } },
          ["buffers"],
        ),
      ).rejects.toThrow(/element 0 is not a local file/);
    });

    it("list value on a non-array target fails", async () => {
      const dir = mkdtempSync(join(tmpdir(), "sdk-array2-"));
      try {
        const p = join(dir, "a.las");
        writeFileSync(p, "x");
        const response = {
          execution_id: "exec-1",
          status: "pass" as const,
          outputs: { buffers: [p] },
          duration_ms: 1,
        } as Parameters<NodeOutputS3PresignedUploader["uploadOutputs"]>[0];
        await expect(
          new NodeOutputS3PresignedUploader().uploadOutputs(response, { buffers: untouchedTarget }, ["buffers"]),
        ).rejects.toThrow(/not an array session/);
      } finally {
        rmSync(dir, { recursive: true, force: true });
      }
    });

    it("empty array is a no-op", async () => {
      const response = {
        execution_id: "exec-1",
        status: "pass" as const,
        outputs: { buffers: [] },
        duration_ms: 1,
      } as Parameters<NodeOutputS3PresignedUploader["uploadOutputs"]>[0];
      await new NodeOutputS3PresignedUploader().uploadOutputs(
        response,
        { buffers: { ...untouchedTarget, array: true } },
        ["buffers"],
      );
    });
  });

  describe("multi-format scalar outputs (engine#2100)", () => {
    const suffixes = [".las", ".laz"];
    const passResponse = (outputs: Record<string, string>) =>
      ({
        execution_id: "exec-1",
        status: "pass" as const,
        outputs,
        duration_ms: 1,
      }) as Parameters<NodeOutputS3PresignedUploader["uploadOutputs"]>[0];

    it.each(["multipart-upload-session", "multipart-upload-capability"] as const)(
      "a .laz file for an output advertised as [.las, .laz] names its suffix on the wire (%s)",
      async (kind) => {
        const srv = await startSessionServer();
        try {
          const file = join(tmpDir, "actual.laz");
          writeFileSync(file, "laz");
          await new NodeOutputS3PresignedUploader().uploadOutputs(
            passResponse({ scan: file }),
            { scan: { ...srv.target, kind, scalar_suffixes: suffixes } },
            ["scan"],
          );

          const initiate = srv.calls.find((c) => c.url === "/initiate");
          expect(initiate?.body).toEqual({ size: 3, content_type: "application/octet-stream", suffix: ".laz" });
          const complete = srv.calls.find((c) => c.url === "/complete");
          if (kind === "multipart-upload-capability") {
            expect((complete?.body as { suffix?: string }).suffix).toBe(".laz");
          } else {
            expect(complete?.body).not.toHaveProperty("suffix");
          }
        } finally {
          await srv.close();
        }
      },
    );

    it("keeps the wire unchanged without an advertised list, or for an unlisted extension", async () => {
      const srv = await startSessionServer();
      try {
        const laz = join(tmpDir, "scan.laz");
        writeFileSync(laz, "laz");
        const odd = join(tmpDir, "scan.xyz");
        writeFileSync(odd, "xyz");
        await new NodeOutputS3PresignedUploader().uploadOutputs(
          passResponse({ older_engine: laz, unlisted: odd }),
          {
            older_engine: srv.target,
            unlisted: { ...srv.target, scalar_suffixes: suffixes },
          },
          ["older_engine", "unlisted"],
        );

        const controlCalls = srv.calls.filter((c) => c.url === "/initiate" || c.url === "/complete");
        expect(controlCalls).toHaveLength(4);
        for (const call of controlCalls) {
          expect(call.body).not.toHaveProperty("suffix");
        }
      } finally {
        await srv.close();
      }
    });
  });

  describe("uploadOutputs fail-loud (DA-2337)", () => {
    it("throws when a present file-output value is not a string", async () => {
      const uploader = new NodeOutputS3PresignedUploader();
      const response = {
        success: true,
        outputs: { count: 123 },
      } as Parameters<NodeOutputS3PresignedUploader["uploadOutputs"]>[0];

      await expect(
        uploader.uploadOutputs(response, { count: untouchedTarget }, ["count"]),
      ).rejects.toThrow(/Output field 'count' value is not a string: number/);
    });

    it("throws when the value is not an existing local file", async () => {
      const uploader = new NodeOutputS3PresignedUploader();
      const response = {
        success: true,
        outputs: { frag_file: "/nonexistent/converted.frag" },
      } as Parameters<NodeOutputS3PresignedUploader["uploadOutputs"]>[0];

      const promise = uploader.uploadOutputs(response, { frag_file: untouchedTarget }, [
        "frag_file",
      ]);
      await expect(promise).rejects.toThrow(/Output field 'frag_file' value is not a local file/);
      await expect(promise).rejects.toMatchObject({
        name: "NodeIOError",
        path: "/nonexistent/converted.frag",
      });
    });

    it("throws when the value is a directory (not a regular file)", async () => {
      const uploader = new NodeOutputS3PresignedUploader();
      const response = {
        success: true,
        outputs: { frag_file: tmpDir },
      } as Parameters<NodeOutputS3PresignedUploader["uploadOutputs"]>[0];

      await expect(
        uploader.uploadOutputs(response, { frag_file: untouchedTarget }, ["frag_file"]),
      ).rejects.toThrow(/Output field 'frag_file' value is not a local file/);
    });

    it("skips fields absent from outputs (omission is legal)", async () => {
      const srv = await startSessionServer();
      try {
        const response = {
          success: true,
          outputs: { note: "done" },
        } as Parameters<NodeOutputS3PresignedUploader["uploadOutputs"]>[0];

        await new NodeOutputS3PresignedUploader().uploadOutputs(response, { frag_file: srv.target }, [
          "frag_file",
        ]);

        expect(srv.calls).toHaveLength(0);
      } finally {
        await srv.close();
      }
    });
  });

  describe("session targets (DA-2886/DA-3340)", () => {
    it("routes a descriptor target through the multipart flow via uploadOutputs", async () => {
      const srv = await startSessionServer();
      try {
        const filePath = join(tmpDir, "out.bin");
        writeFileSync(filePath, "session-bytes");

        await new NodeOutputS3PresignedUploader().uploadOutputs(
          { status: "pass", outputs: { out: filePath } } as never,
          { out: srv.target },
          ["out"],
        );

        expect(srv.calls.some((c) => c.url === "/initiate")).toBe(true);
        expect(srv.calls.some((c) => c.url === "/complete")).toBe(true);
      } finally {
        await srv.close();
      }
    });

    it("keeps the NodeIOError contract for descriptor targets with non-file values", async () => {
      await expect(
        new NodeOutputS3PresignedUploader().uploadOutputs(
          { status: "pass", outputs: { out: "/nonexistent/missing.bin" } } as never,
          { out: untouchedTarget },
          ["out"],
        ),
      ).rejects.toMatchObject({ name: "NodeIOError" });
    });

    it("uploads earlier valid fields before a bad later field throws", async () => {
      const srv = await startSessionServer();
      try {
        const goodPath = join(tmpDir, "good.frag");
        writeFileSync(goodPath, Buffer.from("frag-bytes"));

        const response = {
          success: true,
          outputs: { good_file: goodPath, bad_file: "/nonexistent/bad.frag" },
        } as Parameters<NodeOutputS3PresignedUploader["uploadOutputs"]>[0];

        await expect(
          new NodeOutputS3PresignedUploader().uploadOutputs(
            response,
            { good_file: srv.target, bad_file: untouchedTarget },
            ["good_file", "bad_file"],
          ),
        ).rejects.toThrow(/Output field 'bad_file' value is not a local file/);

        expect(srv.calls.some((c) => c.url === "/complete")).toBe(true);
      } finally {
        await srv.close();
      }
    });
  });
});
