/**
 * Standard file bundle, format 1.0.0 (epic betekk/canvastekk-tracker#4378).
 *
 * TypeScript twin of `canvastekk_workflow_sdk.bundle`. A bundle is a plain ZIP,
 * stored (not compressed): `manifest.json` plus one member per entry, named
 * `m-N.ext`. Both runtimes write byte-identical bundles for the same input
 * (shared golden file in `schemas/bundle/golden/`). Entry keys are
 * `workflow_run:<workflow_run_id>` or
 * `workflow_definition_file:<workflow_definition_id>/<file_slug>`.
 *
 * Differences from Python: the whole bundle is held in memory (no streaming),
 * and ZIP64 (a member or archive of 4 GiB or more) is not supported; there is no
 * other total-size limit.
 */
import { createHash } from "node:crypto";
import { mkdirSync, readFileSync, renameSync, unlinkSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { crc32 } from "node:zlib";
import AjvModule from "ajv";
const Ajv = AjvModule.default ?? AjvModule;
import type { ValidateFunction } from "ajv";
import { NodeValidationError } from "./exceptions.js";

/** Bundle format written by this SDK. */
export const BUNDLE_VERSION = "1.0.0";
export const BUNDLE_MANIFEST_NAME = "manifest.json";
/** Most entries a bundle may hold. */
export const BUNDLE_MAX_ENTRIES = 10_000;
/** Largest manifest accepted, as compact UTF-8 JSON. */
export const BUNDLE_MANIFEST_MAX_BYTES = 4 * 1024 * 1024;

/** Manifest JSON Schema 1.0.0 - must equal `schemas/bundle/1.0.0.json` (test-enforced). */
export const BUNDLE_SCHEMA_1_0_0: Readonly<Record<string, unknown>> = {
  "$schema": "http://json-schema.org/draft-07/schema#",
  "$id": "urn:canvastekk:bundle:1.0.0",
  "title": "CanvasTEKK file bundle manifest, version 1.0.0",
  "description": "Manifest of a standard file bundle: one ZIP (stored, not compressed) holding manifest.json plus one member per entry, so a workflow can pass several files and their metadata between nodes as one input. Members are named m-N.ext by the writer; file_name is display metadata only. Each entry's sha256 and size_bytes describe its member and are verified on read. Entry keys: workflow_run:<workflow_run_id> or workflow_definition_file:<workflow_definition_id>/<file_slug>. Limits on entry count and manifest size are checked in code. There is no total-size limit.",
  "type": "object",
  "required": [
    "bundle_version",
    "scope",
    "entries"
  ],
  "additionalProperties": false,
  "properties": {
    "bundle_version": {
      "const": "1.0.0"
    },
    "scope": {
      "type": "object",
      "required": [
        "project_id",
        "report_id"
      ],
      "additionalProperties": false,
      "properties": {
        "project_id": {
          "type": "integer",
          "minimum": 1
        },
        "report_id": {
          "type": "integer",
          "minimum": 1
        }
      }
    },
    "entries": {
      "type": "object",
      "maxProperties": 10000,
      "propertyNames": {
        "pattern": "^(workflow_run:[A-Za-z0-9._~-]{1,128}|workflow_definition_file:[A-Za-z0-9._~-]{1,128}/[A-Za-z0-9._~-]{1,128})$"
      },
      "additionalProperties": {
        "$ref": "#/definitions/entry"
      }
    },
    "metadata": {
      "type": "object"
    }
  },
  "definitions": {
    "entry": {
      "type": "object",
      "required": [
        "file",
        "role",
        "file_name",
        "sha256",
        "size_bytes",
        "content_type"
      ],
      "properties": {
        "file": {
          "type": "string",
          "pattern": "^m-[0-9]{1,6}(\\.[a-z0-9]{1,10})?$"
        },
        "role": {
          "type": "string",
          "pattern": "^[a-z0-9_.-]{1,64}$"
        },
        "file_name": {
          "type": "string",
          "minLength": 1,
          "maxLength": 255,
          "pattern": "^[^/\\\\\\u0000]+$",
          "not": {
            "enum": [
              ".",
              ".."
            ]
          }
        },
        "sha256": {
          "type": "string",
          "pattern": "^[0-9a-f]{64}$"
        },
        "size_bytes": {
          "type": "integer",
          "minimum": 0
        },
        "content_type": {
          "type": "string",
          "minLength": 1,
          "maxLength": 127
        }
      },
      "additionalProperties": {
        "anyOf": [
          {
            "type": [
              "string",
              "number",
              "boolean",
              "null"
            ]
          },
          {
            "type": "array",
            "items": {
              "type": "string"
            }
          }
        ]
      }
    }
  }
};

const ZIP_MAX = 0xffff_ffff;
const DOS_DATE_1980 = 33;
const MEMBER = /^m-[0-9]{1,6}(\.[a-z0-9]{1,10})?$/;
const EXTENSION = /\.([A-Za-z0-9]{1,10})$/;
const ID = /^[A-Za-z0-9._~-]{1,128}$/;

/** A bundle (or the data meant for one) breaks the bundle format. */
export class BundleFormatError extends NodeValidationError {
  constructor(message: string) {
    super(message);
    this.name = "BundleFormatError";
  }
}

/** One file to put in a bundle. */
export interface BundleInput {
  key: string;
  fileName: string;
  role: string;
  contentType: string;
  content: Uint8Array;
  /** Optional extra entry fields (scalars or lists of strings), e.g. `label`, `page`. */
  extra?: Record<string, string | number | boolean | null | string[]>;
}

export interface BundleEntry {
  file: string;
  role: string;
  file_name: string;
  sha256: string;
  size_bytes: number;
  content_type: string;
  [extra: string]: unknown;
}

export interface BundleManifest {
  bundle_version: string;
  scope: { project_id: number; report_id: number };
  entries: Record<string, BundleEntry>;
  metadata?: Record<string, unknown>;
}

/** Entry key for a workflow run's result file. */
export function workflowRunKey(workflowRunId: string): string {
  if (!ID.test(workflowRunId)) throw new BundleFormatError(`Invalid workflow_run_id for a bundle key: ${JSON.stringify(workflowRunId)}`);
  return `workflow_run:${workflowRunId}`;
}

/** Entry key for one file of a workflow definition. */
export function workflowDefinitionFileKey(workflowDefinitionId: string, fileSlug: string): string {
  if (!ID.test(workflowDefinitionId) || !ID.test(fileSlug)) {
    throw new BundleFormatError(
      `Invalid workflow_definition_id or file_slug for a bundle key: ${JSON.stringify(workflowDefinitionId)}, ${JSON.stringify(fileSlug)}`,
    );
  }
  return `workflow_definition_file:${workflowDefinitionId}/${fileSlug}`;
}

let validator: ValidateFunction | undefined;

function checkManifest(manifest: unknown): asserts manifest is BundleManifest {
  if (!validator) {
    const schema = structuredClone(BUNDLE_SCHEMA_1_0_0) as Record<string, unknown>;
    delete schema.$id;
    validator = new Ajv({ allErrors: true, strict: false }).compile(schema);
  }
  if (!validator(manifest)) {
    const first = validator.errors?.[0];
    const where = first?.instancePath ? first.instancePath.slice(1) : "(manifest)";
    throw new BundleFormatError(`Invalid bundle manifest at ${where}: ${(first?.message ?? "invalid").slice(0, 200)}`);
  }
}

/** JSON with sorted keys, compact, UTF-8 - the same bytes Python's `sort_keys` writer produces. */
function canonical(value: unknown): Buffer {
  const text = JSON.stringify(sortKeys(value), (_key, v: unknown) => {
    if (typeof v === "number" && !Number.isFinite(v)) throw new BundleFormatError(`Bundle value is not valid JSON: ${String(v)}`);
    return v;
  });
  return Buffer.from(text, "utf8");
}

function sortKeys(value: unknown): unknown {
  if (Array.isArray(value)) return value.map(sortKeys);
  if (value !== null && typeof value === "object") {
    const record = value as Record<string, unknown>;
    return Object.fromEntries(
      Object.keys(record)
        // Python sorts by code point; JS default sorts by UTF-16 unit. They differ only above U+FFFF.
        .sort(compareCodePoints)
        .map((key) => [key, sortKeys(record[key])]),
    );
  }
  return value;
}

function compareCodePoints(a: string, b: string): number {
  const left = Array.from(a);
  const right = Array.from(b);
  const length = Math.min(left.length, right.length);
  for (let i = 0; i < length; i += 1) {
    const diff = (left[i] as string).codePointAt(0)! - (right[i] as string).codePointAt(0)!;
    if (diff !== 0) return diff;
  }
  return left.length - right.length;
}

function memberName(index: number, fileName: string): string {
  const match = EXTENSION.exec(fileName);
  return match ? `m-${index}.${(match[1] as string).toLowerCase()}` : `m-${index}`;
}

interface Member {
  name: string;
  data: Buffer;
}

/** Stored ZIP with the fixed fields Python's writer uses (version 20, Unix, 1980-01-01, mode 0600). */
function buildZip(members: Member[]): Buffer {
  const locals: Buffer[] = [];
  const centrals: Buffer[] = [];
  let offset = 0;
  for (const { name, data } of members) {
    const nameBytes = Buffer.from(name, "utf8");
    if (data.length >= ZIP_MAX) throw new BundleFormatError("ZIP64 is not supported: a member is 4 GiB or larger");
    const crc = crc32(data);
    const local = Buffer.alloc(30);
    local.writeUInt32LE(0x04034b50, 0);
    local.writeUInt16LE(20, 4); // version needed
    local.writeUInt16LE(0, 6); // flags
    local.writeUInt16LE(0, 8); // stored
    local.writeUInt16LE(0, 10); // time
    local.writeUInt16LE(DOS_DATE_1980, 12);
    local.writeUInt32LE(crc, 14);
    local.writeUInt32LE(data.length, 18);
    local.writeUInt32LE(data.length, 22);
    local.writeUInt16LE(nameBytes.length, 26);
    local.writeUInt16LE(0, 28);
    const central = Buffer.alloc(46);
    central.writeUInt32LE(0x02014b50, 0);
    central.writeUInt16LE((3 << 8) | 20, 4); // made by Unix, 2.0
    central.writeUInt16LE(20, 6);
    central.writeUInt16LE(0, 8);
    central.writeUInt16LE(0, 10);
    central.writeUInt16LE(0, 12);
    central.writeUInt16LE(DOS_DATE_1980, 14);
    central.writeUInt32LE(crc, 16);
    central.writeUInt32LE(data.length, 20);
    central.writeUInt32LE(data.length, 24);
    central.writeUInt16LE(nameBytes.length, 28);
    central.writeUInt32LE((0o600 << 16) >>> 0, 38);
    central.writeUInt32LE(offset, 42);
    locals.push(local, nameBytes, data);
    centrals.push(central, nameBytes);
    offset += 30 + nameBytes.length + data.length;
    if (offset >= ZIP_MAX) throw new BundleFormatError("ZIP64 is not supported: the bundle is 4 GiB or larger");
  }
  const directory = Buffer.concat(centrals);
  const end = Buffer.alloc(22);
  end.writeUInt32LE(0x06054b50, 0);
  end.writeUInt16LE(members.length, 8);
  end.writeUInt16LE(members.length, 10);
  end.writeUInt32LE(directory.length, 12);
  end.writeUInt32LE(offset, 16);
  return Buffer.concat([...locals, directory, end]);
}

/**
 * Build a bundle in memory and return its bytes and manifest.
 *
 * @throws {BundleFormatError} Invalid entries or manifest.
 */
export function buildBundle(
  entries: Iterable<BundleInput>,
  options: { scope: { project_id: number; report_id: number }; metadata?: Record<string, unknown> },
): { bytes: Buffer; manifest: BundleManifest } {
  const items = [...entries].sort((a, b) => compareCodePoints(a.key, b.key));
  if (items.length > BUNDLE_MAX_ENTRIES) throw new BundleFormatError(`A bundle holds at most ${BUNDLE_MAX_ENTRIES} entries`);
  if (new Set(items.map((item) => item.key)).size !== items.length) throw new BundleFormatError("Duplicate bundle entry key");
  const manifestEntries: Record<string, BundleEntry> = {};
  const members: Member[] = [];
  items.forEach((item, position) => {
    const data = Buffer.from(item.content);
    const file = memberName(position + 1, item.fileName);
    manifestEntries[item.key] = {
      ...(item.extra ?? {}),
      file,
      role: item.role,
      file_name: item.fileName,
      sha256: createHash("sha256").update(data).digest("hex"),
      size_bytes: data.length,
      content_type: item.contentType,
    };
    members.push({ name: file, data });
  });
  const manifest: BundleManifest = {
    bundle_version: BUNDLE_VERSION,
    scope: { ...options.scope },
    entries: manifestEntries,
    ...(options.metadata === undefined ? {} : { metadata: { ...options.metadata } }),
  };
  checkManifest(manifest);
  const manifestBytes = canonical(manifest);
  if (manifestBytes.length > BUNDLE_MANIFEST_MAX_BYTES) throw new BundleFormatError("The bundle manifest is too large");
  return { bytes: buildZip([{ name: BUNDLE_MANIFEST_NAME, data: manifestBytes }, ...members]), manifest };
}

/**
 * Write a bundle atomically and return its manifest.
 *
 * @throws {BundleFormatError} Invalid entries or manifest; nothing is written.
 */
export function writeBundle(
  destination: string,
  entries: Iterable<BundleInput>,
  options: { scope: { project_id: number; report_id: number }; metadata?: Record<string, unknown> },
): BundleManifest {
  const { bytes, manifest } = buildBundle(entries, options);
  const folder = destination.includes("/") ? destination.slice(0, destination.lastIndexOf("/")) : ".";
  mkdirSync(folder, { recursive: true });
  const temporary = `${destination}.${process.pid}.tmp`;
  try {
    writeFileSync(temporary, bytes);
    renameSync(temporary, destination);
  } catch (error) {
    try {
      unlinkSync(temporary);
    } catch {
      /* already gone */
    }
    throw error;
  }
  return manifest;
}

interface ZipMember {
  name: string;
  method: number;
  size: number;
  start: number;
}

function readZip(bytes: Buffer): Map<string, ZipMember> {
  let end = -1;
  for (let i = bytes.length - 22; i >= Math.max(0, bytes.length - 22 - 0xffff); i -= 1) {
    if (bytes.readUInt32LE(i) === 0x06054b50) {
      end = i;
      break;
    }
  }
  if (end < 0) throw new BundleFormatError("The bundle is not a readable ZIP: no end-of-archive record");
  const count = bytes.readUInt16LE(end + 10);
  let position = bytes.readUInt32LE(end + 16);
  if (count === 0xffff || position === ZIP_MAX) throw new BundleFormatError("ZIP64 bundles are not supported");
  const members: ZipMember[] = [];
  for (let n = 0; n < count; n += 1) {
    if (position + 46 > bytes.length || bytes.readUInt32LE(position) !== 0x02014b50) {
      throw new BundleFormatError("The bundle is not a readable ZIP: bad central directory");
    }
    const method = bytes.readUInt16LE(position + 10);
    const compressed = bytes.readUInt32LE(position + 20);
    const size = bytes.readUInt32LE(position + 24);
    const nameLength = bytes.readUInt16LE(position + 28);
    const extraLength = bytes.readUInt16LE(position + 30);
    const commentLength = bytes.readUInt16LE(position + 32);
    const offset = bytes.readUInt32LE(position + 42);
    if (compressed === ZIP_MAX || size === ZIP_MAX || offset === ZIP_MAX) throw new BundleFormatError("ZIP64 bundles are not supported");
    const name = bytes.toString("utf8", position + 46, position + 46 + nameLength);
    if (offset + 30 > bytes.length || bytes.readUInt32LE(offset) !== 0x04034b50) {
      throw new BundleFormatError("The bundle is not a readable ZIP: bad local header");
    }
    const start = offset + 30 + bytes.readUInt16LE(offset + 26) + bytes.readUInt16LE(offset + 28);
    if (method === 0 && (compressed !== size || start + size > bytes.length)) {
      throw new BundleFormatError(`Bundle member ${JSON.stringify(name)} is truncated`);
    }
    members.push({ name, method, size, start });
    position += 46 + nameLength + extraLength + commentLength;
  }
  const byName = new Map<string, ZipMember>();
  for (const member of members) {
    if (byName.has(member.name)) throw new BundleFormatError("The bundle has duplicate members");
    byName.set(member.name, member);
  }
  return byName;
}

/** An opened bundle: validated manifest plus verified access to each entry. */
export class Bundle {
  constructor(
    private readonly bytes: Buffer,
    private readonly members: Map<string, ZipMember>,
    readonly manifest: BundleManifest,
  ) {}

  get scope(): { project_id: number; report_id: number } {
    return { ...this.manifest.scope };
  }

  get metadata(): Record<string, unknown> {
    return { ...(this.manifest.metadata ?? {}) };
  }

  get entries(): Record<string, BundleEntry> {
    return this.manifest.entries;
  }

  entry(key: string): BundleEntry {
    const found = this.manifest.entries[key];
    if (found === undefined || !Object.hasOwn(this.manifest.entries, key)) throw new BundleFormatError(`The bundle has no entry ${JSON.stringify(key)}`);
    return found;
  }

  /** Read one entry, verifying its size and sha256. */
  readBytes(key: string): Buffer {
    const record = this.entry(key);
    const member = this.members.get(record.file) as ZipMember;
    const data = this.bytes.subarray(member.start, member.start + member.size);
    if (data.length !== record.size_bytes || createHash("sha256").update(data).digest("hex") !== record.sha256) {
      throw new BundleFormatError(`Bundle entry ${JSON.stringify(key)} does not match its declared size or sha256`);
    }
    return Buffer.from(data);
  }

  /** Write one verified entry to `directory/<file_name>` and return the path. */
  extract(key: string, directory: string): string {
    const data = this.readBytes(key);
    mkdirSync(directory, { recursive: true });
    const target = join(directory, this.entry(key).file_name);
    writeFileSync(target, data);
    return target;
  }

  /** Read every entry once and check its size and sha256. */
  verify(): void {
    for (const key of Object.keys(this.manifest.entries)) this.readBytes(key);
  }
}

/**
 * Open and validate a bundle from a path or bytes; entry content is verified when read.
 *
 * @throws {BundleFormatError} Not a ZIP, or the structure, manifest or limits are broken.
 */
export function readBundle(source: string | Uint8Array): Bundle {
  const bytes = typeof source === "string" ? readFileSync(source) : Buffer.from(source);
  const members = readZip(bytes);
  const manifestMember = members.get(BUNDLE_MANIFEST_NAME);
  if (!manifestMember) throw new BundleFormatError("The bundle has no manifest.json");
  for (const member of members.values()) {
    if (member.method !== 0) throw new BundleFormatError(`Bundle member ${JSON.stringify(member.name)} is compressed; only stored members are allowed`);
    if (member.name !== BUNDLE_MANIFEST_NAME && !MEMBER.test(member.name)) {
      throw new BundleFormatError(`Unexpected bundle member name ${JSON.stringify(member.name)}`);
    }
  }
  if (manifestMember.size > BUNDLE_MANIFEST_MAX_BYTES) throw new BundleFormatError("The bundle manifest is too large");
  let manifest: unknown;
  try {
    manifest = JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(bytes.subarray(manifestMember.start, manifestMember.start + manifestMember.size)));
  } catch (error) {
    throw new BundleFormatError(`The bundle manifest is not valid JSON: ${(error as Error).message}`);
  }
  checkManifest(manifest);
  const entries = Object.entries(manifest.entries);
  if (entries.length > BUNDLE_MAX_ENTRIES) throw new BundleFormatError(`A bundle holds at most ${BUNDLE_MAX_ENTRIES} entries`);
  const files = entries.map(([, record]) => record.file);
  if (new Set(files).size !== files.length) throw new BundleFormatError("Two bundle entries name the same member");
  const named = [...members.keys()].filter((name) => name !== BUNDLE_MANIFEST_NAME);
  if (named.length !== files.length || !files.every((file) => members.has(file))) {
    throw new BundleFormatError("The bundle members do not match its manifest entries");
  }
  for (const [key, record] of entries) {
    if ((members.get(record.file) as ZipMember).size !== record.size_bytes) {
      throw new BundleFormatError(`Bundle entry ${JSON.stringify(key)} does not match its declared size`);
    }
  }
  return new Bundle(bytes, members, manifest);
}
