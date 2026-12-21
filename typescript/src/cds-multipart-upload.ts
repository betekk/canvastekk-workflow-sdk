import { statSync } from "node:fs";
import { open as fsOpen } from "node:fs/promises";
import { request as httpRequest } from "node:http";
import { request as httpsRequest } from "node:https";
import type { NodeOutputUploadSessionDescriptor } from "./node-output-uploads.js";
import { NodeExecutionError, NodeIOError } from "./exceptions.js";

/**
 * Multipart upload client for engine upload descriptors (DA-2886; dual
 * contract #196: legacy session or stateless capability) — TypeScript port
 * of the python SDK's `cds_multipart_upload.py`. Redeems an engine-provided
 * descriptor:
 *
 *   1. Lazy initiate: POST `initiate_url` with the file size → the engine
 *      creates the S3 multipart upload and mints exactly
 *      `ceil(size / part_size)` presigned part URLs.
 *   2. Bounded parallel part PUTs (default 4), chunks pre-read per batch —
 *      the memory ceiling is `parallel_parts × part_size` buffered bytes,
 *      clamped to MAX_BUFFERED_BYTES (the engine bounds part_size only from
 *      below: default 100 MB, minimum 5 MB, no maximum).
 *   3. Per-part retry: 3 attempts, backoffs (1.0s, 2.0s), ANY per-attempt
 *      error retried (python `_put_one_part` parity — includes 4xx; a
 *      documented divergence from the legacy single-PUT path's
 *      transient-only rule).
 *   4. One reconcile-resume round: on a post-retry part failure, GET
 *      `status_url` (server truth of uploaded parts) and re-attempt only
 *      the unconfirmed parts. Capabilities send `upload_id` in that query,
 *      with array element coordinates or the suffix of a scalar upload
 *      (engine#2100); legacy sends the bare GET.
 *   5. POST `complete_url` with all etags sorted by part number;
 *      capability arrays carry their element ref, and a capability scalar
 *      upload the suffix it initiated with. Resolves to the response's
 *      `s3_uri` when the engine sends one.
 *   6. Abort (best-effort) on part/resume/local-I/O failure — never on
 *      complete failure (parts are already valid in S3; complete is
 *      idempotent). Capability arrays carry their element ref on abort, and
 *      a capability scalar upload its suffix.
 */

const CONTROL_TIMEOUT_MS = 30_000;
const PART_PUT_TIMEOUT_MS = 600_000;
const DEFAULT_RETRY_ATTEMPTS = 3;
const DEFAULT_RETRY_BACKOFFS_MS = [1_000, 2_000] as const;
const DEFAULT_RESUME_ATTEMPTS = 1;
const DEFAULT_MAX_PARALLEL_PARTS = 4;
const MAX_BUFFERED_BYTES = 512 * 1024 * 1024;

export interface MultipartUploadOptions {
  contentType?: string;
  retryAttempts?: number;
  retryBackoffsMs?: readonly number[];
  resumeAttempts?: number;
  maxParallelParts?: number;
}

interface InitiateBundle {
  upload_id: string;
  part_size: number;
  part_urls: string[];
}

interface CompletedPart {
  part_number: number;
  etag: string;
}

/** tracker#3969 / #196: array-element coordinates carried on control calls. */
interface ElementRef {
  index: number;
  suffix: string;
}

function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function requestFor(url: string): typeof httpRequest | typeof httpsRequest {
  return new URL(url).protocol === "http:" ? httpRequest : httpsRequest;
}

/**
 * Normalizes an S3 ETag the way python's `_parse_etag` does: strips the
 * surrounding quotes and any `W/` weak prefix; empty results are an error.
 */
function parseEtag(raw: string | undefined | null): string {
  const cleaned = (raw ?? "").trim().replace(/^W\//i, "").replace(/^"|"$/g, "");
  if (!cleaned) {
    throw new NodeExecutionError("part PUT returned an empty ETag");
  }
  return cleaned;
}

function readBody(res: import("node:http").IncomingMessage, timeoutMs: number): Promise<string> {
  return new Promise((resolve, reject) => {
    const chunks: Buffer[] = [];
    const timer = setTimeout(() => {
      res.destroy();
      reject(
        Object.assign(new Error(`response timed out after ${timeoutMs} ms`), { code: "ETIMEDOUT" }),
      );
    }, timeoutMs);
    res.on("data", (c) => chunks.push(c as Buffer));
    res.on("end", () => {
      clearTimeout(timer);
      resolve(Buffer.concat(chunks).toString("utf8"));
    });
    res.on("error", (err) => {
      clearTimeout(timer);
      reject(err);
    });
  });
}

/** Control-plane request (initiate/complete/abort/status) with a 30 s timeout. */
async function controlRequest(
  method: "POST" | "GET",
  url: string,
  body?: unknown,
): Promise<unknown> {
  const target = new URL(url);
  const payload = body === undefined ? undefined : JSON.stringify(body);
  return new Promise((resolve, reject) => {
    const req = requestFor(url)(
      target,
      {
        method,
        headers: {
          ...(payload !== undefined
            ? {
                "Content-Type": "application/json",
                "Content-Length": String(Buffer.byteLength(payload)),
              }
            : {}),
        },
        timeout: CONTROL_TIMEOUT_MS,
      },
      (res) => {
        const code = res.statusCode ?? 0;
        readBody(res, CONTROL_TIMEOUT_MS)
          .then((text) => {
            if (code >= 200 && code < 300) {
              try {
                resolve(text ? JSON.parse(text) : {});
              } catch {
                reject(new NodeExecutionError(`malformed JSON from ${url}: ${text.slice(0, 200)}`));
              }
              return;
            }
            reject(
              new NodeExecutionError(
                `control-plane ${method} failed: HTTP ${code} ${text.slice(0, 200).trim()}`,
              ),
            );
          })
          .catch(reject);
      },
    );
    req.on("timeout", () => {
      req.destroy(Object.assign(new Error(`control-plane timed out after ${CONTROL_TIMEOUT_MS} ms`), { code: "ETIMEDOUT" }));
    });
    req.on("error", reject);
    if (payload !== undefined) req.write(payload);
    req.end();
  });
}

/** PUTs one buffered chunk to one presigned part URL with a 600 s timeout. */
async function putPartChunk(
  url: string,
  chunk: Buffer,
  contentType: string,
): Promise<string> {
  return new Promise<string>((resolve, reject) => {
    const req = requestFor(url)(
      new URL(url),
      {
        method: "PUT",
        headers: {
          "Content-Type": contentType,
          "Content-Length": String(chunk.length),
        },
        timeout: PART_PUT_TIMEOUT_MS,
      },
      (res) => {
        const code = res.statusCode ?? 0;
        readBody(res, PART_PUT_TIMEOUT_MS)
          .then((text) => {
            if (code >= 200 && code < 300) {
              resolve(parseEtag(res.headers.etag as string | undefined));
              return;
            }
            reject(
              new NodeExecutionError(
                `part PUT failed: HTTP ${code} ${text.slice(0, 200).trim()}`,
              ),
            );
          })
          .catch(reject);
      },
    );
    req.on("timeout", () => {
      req.destroy(Object.assign(new Error(`part PUT timed out after ${PART_PUT_TIMEOUT_MS} ms`), { code: "ETIMEDOUT" }));
    });
    req.on("error", reject);
    req.end(chunk);
  });
}

async function initiate(
  session: NodeOutputUploadSessionDescriptor,
  size: number,
  contentType: string,
  element?: ElementRef,
  suffix?: string,
): Promise<InitiateBundle> {
  const raw = await controlRequest("POST", session.initiate_url, {
    size,
    content_type: contentType,
    ...(element ? { element } : {}),
    ...(suffix ? { suffix } : {}),
  });
  const bundle = raw as Partial<InitiateBundle>;
  if (
    !bundle ||
    typeof bundle.upload_id !== "string" ||
    typeof bundle.part_size !== "number" ||
    !Array.isArray(bundle.part_urls) ||
    bundle.part_urls.length === 0
  ) {
    throw new NodeExecutionError(
      `malformed initiate bundle for multipart session (missing upload_id/part_size/part_urls)`,
    );
  }
  return bundle as InitiateBundle;
}

async function abortSession(
  session: NodeOutputUploadSessionDescriptor,
  uploadId: string,
  element?: ElementRef,
  suffix?: string,
): Promise<void> {
  try {
    await controlRequest("POST", session.abort_url, {
      upload_id: uploadId,
      ...(element ? { element } : {}),
      ...(suffix ? { suffix } : {}),
    });
  } catch (err) {
    console.warn(
      `multipart abort failed (best-effort): ${err instanceof Error ? err.message : String(err)}`,
    );
  }
}

/**
 * Runs the complete session-based multipart upload. Throws `NodeIOError` /
 * `NodeExecutionError` on failure (after the best-effort abort); complete
 * failures do NOT abort (see module docstring).
 *
 * Resolves to the `s3_uri` of the completion response when the engine sends
 * one, else `undefined`. For a negotiated suffix it is the key the engine
 * stored the file under.
 */
export async function uploadViaCdsMultipartSession(
  session: NodeOutputUploadSessionDescriptor,
  filePath: string,
  options: MultipartUploadOptions & {
    /** tracker#3969 / #196: element ref for array redemption (capability control calls). */
    element?: ElementRef;
    /**
     * engine#2100: the dot-prefixed extension of a multi-format scalar output, sent
     * when the descriptor advertises it in `scalar_suffixes`. Rides the initiate
     * body on both contracts; a capability repeats it on complete, abort and status.
     */
    suffix?: string;
  } = {},
): Promise<string | undefined> {
  const contentType = options.contentType ?? "application/octet-stream";
  const retryAttempts = options.retryAttempts ?? DEFAULT_RETRY_ATTEMPTS;
  const backoffs = options.retryBackoffsMs ?? DEFAULT_RETRY_BACKOFFS_MS;
  const resumeAttempts = options.resumeAttempts ?? DEFAULT_RESUME_ATTEMPTS;

  const size = statSync(filePath).size;
  const bundle = await initiate(session, size, contentType, options.element, options.suffix);
  const capability = session.kind === "multipart-upload-capability";
  const controlElement = capability ? options.element : undefined;
  // A capability has no session binding, so the suffix chosen at initiation
  // travels with every control call; a session bound it at initiate.
  const controlSuffix = capability && !options.element ? options.suffix : undefined;
  const statusUrl = new URL(session.status_url);
  if (capability) {
    statusUrl.searchParams.set("upload_id", bundle.upload_id);
    if (controlElement) {
      statusUrl.searchParams.set("index", String(controlElement.index));
      statusUrl.searchParams.set("suffix", controlElement.suffix);
    } else if (controlSuffix) {
      statusUrl.searchParams.set("suffix", controlSuffix);
    }
  }
  const partUrls = bundle.part_urls;
  const partSize = bundle.part_size;
  const totalParts = partUrls.length;
  console.info(
    `Starting multipart session upload file=${filePath} size=${size} parts=${totalParts} part_size=${partSize}`,
  );

  const maxParallel = Math.max(
    1,
    Math.min(
      options.maxParallelParts ?? DEFAULT_MAX_PARALLEL_PARTS,
      Math.floor(MAX_BUFFERED_BYTES / Math.max(1, partSize)),
    ),
  );

  const etags = new Map<number, string>();
  let remaining: number[] = Array.from({ length: totalParts }, (_, i) => i + 1);

  const fileHandle = await fsOpen(filePath, "r");
  try {
    for (let round = 0; round <= resumeAttempts; round++) {
      let failed = false;
      for (let start = 0; start < remaining.length; start += maxParallel) {
        const batch = remaining.slice(start, start + maxParallel);
        const chunks: Buffer[] = [];
        for (const partNumber of batch) {
          const length = Math.min(partSize, size - (partNumber - 1) * partSize);
          const chunk = Buffer.alloc(length);
          const { bytesRead } = await fileHandle.read(chunk, 0, length, (partNumber - 1) * partSize);
          if (bytesRead !== length) {
            throw new NodeIOError(
              `short read for part ${partNumber} of ${filePath}: ${bytesRead}/${length}`,
            );
          }
          chunks.push(chunk);
        }

        const results = await Promise.allSettled(
          batch.map(async (partNumber, i) => {
            const chunk = chunks[i];
            let lastError: unknown;
            for (let attempt = 1; attempt <= retryAttempts; attempt++) {
              try {
                const etag = await putPartChunk(partUrls[partNumber - 1], chunk, contentType);
                return { part_number: partNumber, etag } satisfies CompletedPart;
              } catch (err) {
                lastError = err;
                if (attempt === retryAttempts) break;
                const backoffMs = backoffs[Math.min(attempt - 1, backoffs.length - 1)];
                console.warn(
                  `part ${partNumber} attempt ${attempt}/${retryAttempts} failed (${err instanceof Error ? err.message : String(err)}); retrying in ${backoffMs} ms`,
                );
                await sleep(backoffMs);
              }
            }
            throw lastError;
          }),
        );

        for (let i = 0; i < results.length; i++) {
          const outcome = results[i];
          if (outcome.status === "fulfilled") {
            etags.set(outcome.value.part_number, outcome.value.etag);
          } else {
            failed = true;
            console.error(
              `part ${batch[i]} failed after ${retryAttempts} attempts: ${outcome.reason instanceof Error ? outcome.reason.message : String(outcome.reason)}`,
            );
          }
        }
      }

      if (!failed) {
        remaining = [];
        break;
      }
      if (round === resumeAttempts) break;

      const statusRaw = await controlRequest("GET", statusUrl.toString());
      const uploaded = new Set(
        ((statusRaw as { uploaded_parts?: Array<{ part_number?: number }> })?.uploaded_parts ?? [])
          .map((p) => p?.part_number)
          .filter((n): n is number => typeof n === "number"),
      );
      remaining = remaining.filter((n) => !uploaded.has(n) || !etags.has(n));
      if (remaining.length > 0) {
        console.warn(`resume round: ${remaining.length}/${totalParts} part(s) still unconfirmed`);
      }
    }

      if (remaining.length > 0 || etags.size !== totalParts) {
        await abortSession(session, bundle.upload_id, controlElement, controlSuffix);
        throw new NodeIOError(
          `multipart upload incomplete for ${filePath}: ${etags.size}/${totalParts} parts confirmed after retries + resume`,
        );
      }
    } catch (err) {
      await abortSession(session, bundle.upload_id, controlElement, controlSuffix);
      throw err;
    } finally {
      await fileHandle.close();
    }

    const parts: CompletedPart[] = [...etags.entries()]
      .map(([part_number, etag]) => ({ part_number, etag }))
      .sort((a, b) => a.part_number - b.part_number);
    const ack = (await controlRequest("POST", session.complete_url, {
      upload_id: bundle.upload_id,
      parts,
      ...(controlElement ? { element: controlElement } : {}),
      ...(controlSuffix ? { suffix: controlSuffix } : {}),
    })) as { s3_uri?: unknown } | null;
    console.info(`Multipart session upload complete file=${filePath} parts=${totalParts}`);
    const s3Uri = ack?.s3_uri;
    return typeof s3Uri === "string" && s3Uri ? s3Uri : undefined;
}
