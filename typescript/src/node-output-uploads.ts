import { statSync } from "node:fs";
import { z } from "zod";
import type { NodeExecutionResponse } from "./node-execution-response.js";
import { uploadViaCdsMultipartSession } from "./cds-multipart-upload.js";
import { NodeIOError } from "./exceptions.js";

/**
 * Engine-provided multipart upload descriptor: legacy session or
 * stateless capability (#196).
 *
 * Shared wire contract (snake_case):
 * - `initiate`  POST `{"size", "content_type"}` → `{"upload_id", "part_size", "part_urls": [...]}`
 *   (array uploads add `element: {index, suffix}` on both contracts; a multi-format
 *   scalar output adds `suffix` when its descriptor advertises `scalar_suffixes`)
 * - `complete`  POST `{"upload_id", "parts": [...]}`; capability arrays add `element`
 *   and a capability scalar upload adds `suffix`
 * - `abort`     POST `{"upload_id"}`; capability arrays add `element`, a capability
 *   scalar upload adds `suffix` (best-effort)
 * - `status`    GET `?upload_id=...` for capabilities (arrays add `index`/`suffix`, a
 *   scalar upload adds `suffix`); legacy sessions keep the bare GET
 *
 * Mirrors the python SDK's `UploadSession` model (uploads.py).
 */
export const NodeOutputUploadSessionDescriptorSchema = z.object({
  kind: z
    .enum(["multipart-upload-session", "multipart-upload-capability"])
    .default("multipart-upload-session"),
  session_token: z.string(),
  initiate_url: z.string().url(),
  complete_url: z.string().url(),
  abort_url: z.string().url(),
  status_url: z.string().url(),
  expires_at: z.string().optional(),
  /** tracker#3969: prefix-scoped session for array-declared file outputs. */
  array: z.boolean().optional(),
  /**
   * engine#2100: the dot-prefixed, lowercase extensions a multi-format scalar
   * output may be stored under. When present, the SDK names the file's real
   * suffix at initiation if the descriptor lists it. Absent for a single-format
   * output and on an engine that predates the contract.
   */
  scalar_suffixes: z.array(z.string()).optional(),
});

export type NodeOutputUploadSessionDescriptor = z.infer<typeof NodeOutputUploadSessionDescriptorSchema>;

/**
 * An upload target. Session-only since SDK 0.36.0 (DA-3340): the legacy
 * presigned-PUT `string` member was removed; a string target reaching the
 * upload seam throws {@link NodeIOError}.
 */
export type NodeOutputUploadTarget = NodeOutputUploadSessionDescriptor;

/**
 * Interface for uploading node output files.
 */
export interface NodeOutputUploader {
  /**
   * Uploads one file to one target. Since SDK 0.36.0 (DA-3340) the target
   * is a session descriptor only; a legacy presigned-PUT string fails
   * loudly with {@link NodeIOError} — the engine must be upgraded.
   */
  uploadFile(filePath: string, target: NodeOutputUploadTarget): Promise<void>;
  /**
   * Implementations MUST throw (not skip) when a file-output field that is
   * present in `response.outputs` and has an upload target holds a value
   * that is not an existing local file — silently skipping would report
   * success while the engine stamps a storage URI for the missing object,
   * corrupting downstream consumers (DA-2337).
   */
  uploadOutputs(
    response: NodeExecutionResponse,
    uploadUrls: Record<string, NodeOutputUploadTarget>,
    fileOutputFields: string[],
  ): Promise<void>;
}

/**
 * tracker#3969: the element's extension — must match the engine's
 * redemption/stamping contract ^(.\.[A-Za-z0-9_-]{1,15})?$ exactly;
 * anything else redeems and stamps suffix-less (both sides agree).
 */
const ELEMENT_SUFFIX_RE = /^(\.[A-Za-z0-9_-]{1,15})?$/;

function elementSuffix(filePath: string): string {
  const dot = filePath.lastIndexOf(".");
  const slash = Math.max(filePath.lastIndexOf("/"), filePath.lastIndexOf("\\"));
  const ext = dot > slash ? filePath.slice(dot) : "";
  return ELEMENT_SUFFIX_RE.test(ext) ? ext : "";
}

/**
 * engine#2100: the suffix a multi-format scalar output declares, or `undefined`.
 *
 * Sent only when the descriptor advertises `scalar_suffixes` and the file's
 * lowercased extension is one of them. The engine answers 400 to any other
 * suffix, so a file with another extension uploads as it always did, to the
 * key minted before the run.
 */
function scalarSuffix(filePath: string, target: NodeOutputUploadSessionDescriptor): string | undefined {
  if (!target.scalar_suffixes || target.array) return undefined;
  const suffix = elementSuffix(filePath).toLowerCase();
  return suffix && target.scalar_suffixes.includes(suffix) ? suffix : undefined;
}

/** Exact fail-loud message for a legacy presigned-PUT string target (DA-3340). */
const LEGACY_TARGET_MESSAGE = "engine sent deprecated presigned target — upgrade the engine";

/**
 * Uploads output files via engine-provided upload sessions.
 */
export class NodeOutputS3PresignedUploader implements NodeOutputUploader {
  /**
   * Uploads a single file via an upload target.
   *
   * Session-only since SDK 0.36.0 (DA-3340): a session descriptor takes
   * the multipart client (`uploadViaCdsMultipartSession` — lazy initiate → bounded
   * parallel part PUTs → complete; per-part retry; status reconcile;
   * abort on failure). A legacy presigned-PUT string throws
   * {@link NodeIOError} — fail-loud compliance, never a silent fallback;
   * the engine must be upgraded (DA-3338), not the node.
   *
   * @param filePath - Local file path
   * @param target - Multipart upload-session descriptor
   * @throws NodeIOError when a legacy string target is received, or on a
   * part-PUT/local I/O failure after retries/resume/abort
   * @throws NodeExecutionError on control-plane failure
   *
   * A scalar target that advertises `scalar_suffixes` names the file's suffix
   * at initiation when the descriptor lists it (engine#2100); node code needs
   * no change.
   */
  async uploadFile(
    filePath: string,
    target: NodeOutputUploadTarget,
    elementIndex?: number,
  ): Promise<void> {
    if (typeof target === "string") {
      throw new NodeIOError(LEGACY_TARGET_MESSAGE);
    }
    if (elementIndex !== undefined && target.array) {
      await uploadViaCdsMultipartSession(target, filePath, {
        element: { index: elementIndex, suffix: elementSuffix(filePath) },
      });
      return;
    }
    // The call keeps its earlier shape unless a suffix is declared.
    const suffix = scalarSuffix(filePath, target);
    await (suffix === undefined
      ? uploadViaCdsMultipartSession(target, filePath)
      : uploadViaCdsMultipartSession(target, filePath, { suffix }));
  }

  /**
   * Uploads all file outputs from a node response.
   *
   * Upload failures PROPAGATE so the caller can fail the execution —
   * silently reporting success with local-only paths would strand
   * downstream consumers (DA-1711 4.1).
   *
   * A declared file-output field that HAS an upload target but whose value
   * is not a string referencing an existing regular file THROWS — the
   * engine stamps an `s3://` URI for every present output field on pass,
   * so skipping the upload would report success while corrupting every
   * downstream consumer (DA-2337). Fields ABSENT from the response are
   * skipped (omission is legal — the engine never stamps them).
   *
   * @param response - Node execution response
   * @param uploadUrls - Mapping of field names to upload targets
   * @param fileOutputFields - Names of file output fields
   * @throws NodeIOError when a present file-output field is not a string,
   * not an existing local file, or its target is a legacy presigned-PUT
   * string (DA-3340)
   */
  async uploadOutputs(
    response: NodeExecutionResponse,
    uploadUrls: Record<string, NodeOutputUploadTarget>,
    fileOutputFields: string[],
  ): Promise<void> {
    if (!response.outputs) return;

    for (const fieldName of fileOutputFields) {
      if (!(fieldName in uploadUrls)) continue;

      if (!Object.hasOwn(response.outputs, fieldName)) {
        continue;
      }

      const value = response.outputs[fieldName];
      const target = uploadUrls[fieldName];

      if (Array.isArray(value)) {
        if (!target.array) {
          throw new NodeIOError(
            `Output field '${fieldName}' value is a list but its target is not an array session`,
          );
        }
        for (let index = 0; index < value.length; index++) {
          const element = value[index];
          if (typeof element !== "string") {
            throw new NodeIOError(
              `Output field '${fieldName}' element ${index} is not a string: ${typeof element}`,
            );
          }
          let isRegularFile: boolean;
          try {
            isRegularFile = statSync(element).isFile();
          } catch {
            isRegularFile = false;
          }
          if (!isRegularFile) {
            throw new NodeIOError(
              `Output field '${fieldName}' element ${index} is not a local file: ${element}`,
              { path: element },
            );
          }
          await this.uploadFile(element, target, index);
        }
        continue;
      }

      if (typeof value !== "string") {
        throw new NodeIOError(
          `Output field '${fieldName}' value is not a string: ${typeof value}`,
        );
      }

      let isRegularFile: boolean;
      try {
        isRegularFile = statSync(value).isFile();
      } catch {
        isRegularFile = false;
      }

      if (!isRegularFile) {
        throw new NodeIOError(
          `Output field '${fieldName}' value is not a local file: ${value}`,
          { path: value },
        );
      }

      await this.uploadFile(value, target);
      const size = statSync(value).size;
      console.info(`Uploaded output '${fieldName}' to S3 (${size} bytes)`);
    }
  }
}

let _defaultUploader: NodeOutputS3PresignedUploader | null = null;

/**
 * Gets the default S3 uploader instance (singleton).
 * @returns Default S3 presigned uploader
 */
export function getDefaultNodeOutputUploader(): NodeOutputS3PresignedUploader {
  if (!_defaultUploader) {
    _defaultUploader = new NodeOutputS3PresignedUploader();
  }
  return _defaultUploader;
}
