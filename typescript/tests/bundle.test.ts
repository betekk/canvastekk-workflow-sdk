import { mkdtempSync, readFileSync, existsSync, readdirSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import {
  BUNDLE_MANIFEST_MAX_BYTES,
  BUNDLE_MAX_ENTRIES,
  BUNDLE_SCHEMA_1_0_0,
  BundleFormatError,
  buildBundle,
  readBundle,
  workflowDefinitionFileKey,
  workflowRunKey,
  writeBundle,
} from "../src/bundle.js";
import type { BundleInput } from "../src/bundle.js";

const HERE = dirname(fileURLToPath(import.meta.url));
const CANONICAL = join(HERE, "..", "..", "schemas", "bundle");
const SCOPE = { project_id: 7, report_id: 42 };

function inputs(): BundleInput[] {
  return [
    {
      key: workflowRunKey("run-1"),
      fileName: "result.json",
      role: "result_file",
      contentType: "application/json",
      content: Buffer.from('{"ok":true}\n'),
    },
    {
      key: workflowDefinitionFileKey("def-1", "fig-1"),
      fileName: "Figure 1.PNG",
      role: "guideline_figure",
      contentType: "image/png",
      content: Buffer.from("\x89PNG-bytes", "latin1"),
      extra: { label: "Basin plan", page: 4 },
    },
  ];
}

/** Rebuild a bundle's ZIP from `members` (stored), optionally as given names. */
function zipOf(members: Record<string, Buffer>): Buffer {
  // Reuse the writer's ZIP layer through a throwaway bundle is not possible for hostile names,
  // so assemble a minimal stored ZIP here.
  const locals: Buffer[] = [];
  const centrals: Buffer[] = [];
  let offset = 0;
  for (const [name, data] of Object.entries(members)) {
    const nameBytes = Buffer.from(name);
    const local = Buffer.alloc(30);
    local.writeUInt32LE(0x04034b50, 0);
    local.writeUInt16LE(20, 4);
    local.writeUInt32LE(data.length, 18);
    local.writeUInt32LE(data.length, 22);
    local.writeUInt16LE(nameBytes.length, 26);
    const central = Buffer.alloc(46);
    central.writeUInt32LE(0x02014b50, 0);
    central.writeUInt16LE(20, 6);
    central.writeUInt32LE(data.length, 20);
    central.writeUInt32LE(data.length, 24);
    central.writeUInt16LE(nameBytes.length, 28);
    central.writeUInt32LE(offset, 42);
    locals.push(local, nameBytes, data);
    centrals.push(central, nameBytes);
    offset += 30 + nameBytes.length + data.length;
  }
  const directory = Buffer.concat(centrals);
  const end = Buffer.alloc(22);
  end.writeUInt32LE(0x06054b50, 0);
  end.writeUInt16LE(Object.keys(members).length, 8);
  end.writeUInt16LE(Object.keys(members).length, 10);
  end.writeUInt32LE(directory.length, 12);
  end.writeUInt32LE(offset, 16);
  return Buffer.concat([...locals, directory, end]);
}

function membersOf(bytes: Buffer): Record<string, Buffer> {
  const bundle = readBundle(bytes);
  const out: Record<string, Buffer> = { "manifest.json": Buffer.from(JSON.stringify(bundle.manifest)) };
  for (const record of Object.values(bundle.entries)) out[record.file] = bundle.readBytes(Object.keys(bundle.entries).find((k) => bundle.entries[k] === record) as string);
  return out;
}

describe("schema", () => {
  it("equals schemas/bundle/1.0.0.json", () => {
    expect(BUNDLE_SCHEMA_1_0_0).toEqual(JSON.parse(readFileSync(join(CANONICAL, "1.0.0.json"), "utf8")));
  });
});

describe("round trip", () => {
  it("reads back every entry verified", () => {
    const { bytes } = buildBundle(inputs(), { scope: SCOPE, metadata: { workflow_runs: [{ workflow_run_id: "run-1" }] } });
    const bundle = readBundle(bytes);
    expect(bundle.manifest.bundle_version).toBe("1.0.0");
    expect(bundle.scope).toEqual(SCOPE);
    expect(bundle.metadata).toEqual({ workflow_runs: [{ workflow_run_id: "run-1" }] });
    expect(Object.keys(bundle.entries).sort()).toEqual(["workflow_definition_file:def-1/fig-1", "workflow_run:run-1"]);
    expect(bundle.readBytes("workflow_run:run-1").toString()).toBe('{"ok":true}\n');
    expect(bundle.entry("workflow_definition_file:def-1/fig-1")).toMatchObject({ file: "m-1.png", label: "Basin plan", page: 4 });
    expect(bundle.entry("workflow_run:run-1").file).toBe("m-2.json");
    bundle.verify();
  });

  it("writes atomically to disk and extracts to the display name", () => {
    const dir = mkdtempSync(join(tmpdir(), "bundle-"));
    const path = join(dir, "sub", "bundle.zip");
    writeBundle(path, inputs(), { scope: SCOPE });
    const extracted = readBundle(path).extract("workflow_run:run-1", join(dir, "out"));
    expect(extracted).toBe(join(dir, "out", "result.json"));
    expect(readFileSync(extracted, "utf8")).toBe('{"ok":true}\n');
    expect(readdirSync(join(dir, "sub"))).toEqual(["bundle.zip"]);
  });

  it("is byte-identical and ignores input order", () => {
    const first = buildBundle(inputs(), { scope: SCOPE }).bytes;
    const second = buildBundle([...inputs()].reverse(), { scope: SCOPE }).bytes;
    expect(first.equals(second)).toBe(true);
  });

  it("writes nothing when the manifest is invalid", () => {
    const dir = mkdtempSync(join(tmpdir(), "bundle-"));
    const path = join(dir, "bundle.zip");
    expect(() => writeBundle(path, inputs(), { scope: { project_id: 0, report_id: 1 } })).toThrow(BundleFormatError);
    expect(existsSync(path)).toBe(false);
  });
});

describe("writer limits", () => {
  it.each([
    ["workflow_run:", "a"],
    ["run-1", "a"],
    ["workflow_run:ok", "../escape"],
    ["workflow_run:ok", "dir/name"],
    ["workflow_run:ok", ".."],
    ["workflow_run:ok", ""],
  ])("rejects key %j with file name %j", (key, fileName) => {
    expect(() =>
      buildBundle([{ key, fileName, role: "result_file", contentType: "text/plain", content: Buffer.from("x") }], { scope: SCOPE }),
    ).toThrow(BundleFormatError);
  });

  it("rejects duplicate keys, too many entries and an oversized manifest", () => {
    const one = inputs()[0] as BundleInput;
    expect(() => buildBundle([one, one], { scope: SCOPE })).toThrow(/Duplicate/);
    const many = Array.from({ length: BUNDLE_MAX_ENTRIES + 1 }, (_v, i) => ({ ...one, key: workflowRunKey(`r${i}`) }));
    expect(() => buildBundle(many, { scope: SCOPE })).toThrow(/at most/);
    expect(() => buildBundle([one], { scope: SCOPE, metadata: { blob: "x".repeat(BUNDLE_MANIFEST_MAX_BYTES + 1) } })).toThrow(/too large/);
  });

  it("rejects ids that would break the key form", () => {
    expect(() => workflowRunKey("a/b")).toThrow(BundleFormatError);
    expect(() => workflowDefinitionFileKey("def", "a b")).toThrow(BundleFormatError);
  });
});

describe("reader rejects tampered or hostile bundles", () => {
  const good = (): Buffer => buildBundle(inputs(), { scope: SCOPE }).bytes;

  it("fails the sha256 of altered content of the same size", () => {
    const members = membersOf(good());
    members["m-2.json"] = Buffer.from('{"ok":nope}\n');
    const bundle = readBundle(zipOf(members));
    expect(() => bundle.readBytes("workflow_run:run-1")).toThrow(/size or sha256/);
  });

  it("catches a changed size when opening", () => {
    const members = membersOf(good());
    members["m-2.json"] = Buffer.from("short");
    expect(() => readBundle(zipOf(members))).toThrow(/declared size/);
  });

  it.each(["../evil", "/abs", "dir/m-9", "m-9.TXT", "other.json", "m-.json"])("rejects member name %j", (name) => {
    const members = { ...membersOf(good()), [name]: Buffer.from("x") };
    expect(() => readBundle(zipOf(members))).toThrow(/Unexpected bundle member name/);
  });

  it("rejects an unreferenced and a missing member", () => {
    expect(() => readBundle(zipOf({ ...membersOf(good()), "m-99.txt": Buffer.from("x") }))).toThrow(/do not match/);
    const members = membersOf(good());
    delete members["m-2.json"];
    expect(() => readBundle(zipOf(members))).toThrow(/do not match/);
  });

  it("rejects a missing, invalid or wrong-version manifest", () => {
    const members = membersOf(good());
    const { ["manifest.json"]: _drop, ...noManifest } = members;
    expect(() => readBundle(zipOf(noManifest))).toThrow(/no manifest/);
    expect(() => readBundle(zipOf({ ...members, "manifest.json": Buffer.from("{nope") }))).toThrow(/not valid JSON/);
    expect(() => readBundle(zipOf({ ...members, "manifest.json": Buffer.from('{"bundle_version":"9.9.9"}') }))).toThrow(/Invalid bundle manifest/);
  });

  it("rejects non-ZIP bytes", () => {
    expect(() => readBundle(Buffer.from("not a zip"))).toThrow(/not a readable ZIP/);
  });
});

describe("golden parity with the Python writer", () => {
  it("reproduces schemas/bundle/golden/expected.zip byte for byte", () => {
    const spec = JSON.parse(readFileSync(join(CANONICAL, "golden", "input.json"), "utf8"));
    const entries: BundleInput[] = spec.entries.map((item: Record<string, unknown>) => ({
      key: item.key,
      fileName: item.file_name,
      role: item.role,
      contentType: item.content_type,
      content: item.content_base64 !== undefined ? Buffer.from(item.content_base64 as string, "base64") : Buffer.from(item.content_utf8 as string, "utf8"),
      extra: item.extra,
    }));
    const { bytes } = buildBundle(entries, { scope: spec.scope, metadata: spec.metadata });
    const expected = readFileSync(join(CANONICAL, "golden", "expected.zip"));
    expect(bytes.equals(expected)).toBe(true);
    readBundle(expected).verify();
  });
});
