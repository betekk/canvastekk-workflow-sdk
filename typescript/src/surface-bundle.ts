/**
 * Surface bundle metadata schema 1.0.0 (#353).
 *
 * TypeScript mirror of the Python `surface_bundle` module: the schema itself
 * and the validator. The schema constant equals the canonical file under
 * `schemas/surface-bundle/` (a test pins that), the way `bundle.ts` embeds
 * the file bundle manifest schema.
 *
 * A surface bundle is the triangle set a deviation run measures against: the
 * ordered triangles with their positive side, produced once and read by the
 * shared measurement node. One bundle has one source: IFC element geometry
 * grouped into surfaces, or user-drawn surfaces split into triangles by
 * `splitIntoTriangles`. The big arrays (vertex coordinates, triangle vertex
 * indices, per-triangle surface index) stay node-owned files the metadata
 * describes; this module validates the metadata and never reads or writes the
 * arrays.
 */

import AjvModule from "ajv";
import type { ValidateFunction } from "ajv";

const Ajv = AjvModule.default ?? AjvModule;

/** Label of the surface bundle metadata (the `schemas/surface-bundle` folder). */
export const SURFACE_BUNDLE_SCHEMA = "surface-bundle";

/** First published metadata version. */
export const SURFACE_BUNDLE_SCHEMA_VERSION = "1.0.0";

/** Every metadata version this SDK ships. */
export const SURFACE_BUNDLE_SCHEMA_VERSIONS: readonly string[] = [SURFACE_BUNDLE_SCHEMA_VERSION];

/** `source` of a bundle built from IFC element geometry. */
export const SURFACE_BUNDLE_SOURCE_IFC = "ifc";

/** `source` of a bundle built from user-drawn surfaces. */
export const SURFACE_BUNDLE_SOURCE_USER = "user";

const IFC_GUID = { type: "string", pattern: "^[0-3][0-9A-Za-z_$]{21}$" };
const SOURCE_FILE_ID = {
  description: "Stored file ID the producer verified: a positive integer or a non-empty string.",
  oneOf: [{ type: "integer", minimum: 1 }, { type: "string", minLength: 1 }],
};
const ARRAY_FILE = {
  description: "Name of the file that holds the array, relative to the bundle; no directory part.",
  type: "string",
  minLength: 1,
  maxLength: 255,
  pattern: "^[^/\\\\]+$",
};
const SHAPE = { description: "Length of each dimension.", type: "array", minItems: 1, maxItems: 2, items: { type: "integer", minimum: 0 } };
const array = (dtype: string[]) => ({
  type: "object",
  required: ["file", "dtype", "shape"],
  additionalProperties: false,
  properties: { file: ARRAY_FILE, dtype: { enum: dtype }, shape: SHAPE },
});

/** Published surface bundle metadata 1.0.0 contract. */
export const SURFACE_BUNDLE_SCHEMA_1_0_0: Readonly<Record<string, unknown>> = {
  $schema: "http://json-schema.org/draft-07/schema#",
  $id: "urn:canvastekk:surface-bundle:1.0.0",
  title: "Surface bundle metadata 1.0.0",
  description:
    "The metadata of a surface bundle: the ordered triangles a deviation run measures against, with their positive side, produced once and read by the shared measurement node. One bundle has one source: IFC element geometry (grouped into surfaces) or user-drawn surfaces split into triangles by the SDK. The big arrays (vertex coordinates, triangle vertex indices, per-triangle surface index) stay node-owned files described by arrays; the small tables and the provenance live here. The SDK validates this metadata and never reads or writes the arrays.",
  type: "object",
  required: ["bundle_version", "source", "coordinate_unit", "arrays", "surfaces"],
  additionalProperties: false,
  properties: {
    bundle_version: { const: "1.0.0" },
    source: {
      description:
        "ifc: triangles from IFC elements, grouped into surfaces; a point beyond an edge is measured to the nearest edge or corner. user: triangles of user-drawn surfaces; a point beyond an edge is not measured.",
      enum: ["ifc", "user"],
    },
    coordinate_unit: {
      description: "Unit of the vertex coordinates in the vertices array. area_m2 is always square metres and max_difference_mm millimetres.",
      enum: ["m", "mm"],
    },
    arrays: {
      description: "The three node-owned array files, in triangle order for the last two.",
      type: "object",
      required: ["vertices", "triangles", "triangle_surface_index"],
      additionalProperties: false,
      properties: {
        vertices: {
          description: "Vertex coordinates [x, y, z] in coordinate_unit; shape [n_vertices, 3].",
          ...array(["float32", "float64"]),
        },
        triangles: {
          description:
            "Vertex indices into vertices, three per triangle, anticlockwise seen from the triangle's positive side; shape [n_triangles, 3].",
          ...array(["uint16", "uint32", "int32"]),
        },
        triangle_surface_index: {
          description: "surfaces[].surface_index of each triangle, 1 or more; shape [n_triangles].",
          ...array(["uint16", "uint32", "int32"]),
        },
      },
    },
    elements: {
      description: "The element_index table (IFC source only): the elements that have triangles, in rising element_index.",
      type: "array",
      items: { $ref: "#/definitions/element" },
    },
    surfaces: {
      description: "The surface_index table, in rising surface_index. One row per IFC surface or user surface.",
      type: "array",
      minItems: 1,
      items: { $ref: "#/definitions/surface" },
    },
    skipped: {
      description: "IFC elements that could not be turned into triangles (IFC source only).",
      type: "array",
      items: { $ref: "#/definitions/skipped_element" },
    },
    duplicates_dropped: {
      description: "Exact duplicates dropped from the IFC set before surfaces were built (IFC source only).",
      type: "array",
      items: { $ref: "#/definitions/duplicate" },
    },
    ifc: { $ref: "#/definitions/ifc_provenance" },
  },
  allOf: [
    {
      description: "An IFC bundle names where its model came from and which elements it kept.",
      if: { type: "object", required: ["source"], properties: { source: { const: "ifc" } } },
      then: { type: "object", required: ["ifc", "elements"] },
    },
  ],
  definitions: {
    ifc_guid: IFC_GUID,
    source_file_id: SOURCE_FILE_ID,
    member_file: {
      description: "One member IFC file, as the consolidation step recorded it (ifc.consolidation body).",
      type: "object",
      required: ["file_id", "fingerprint"],
      additionalProperties: false,
      properties: { file_id: { type: "integer", minimum: 1 }, fingerprint: { type: "string", minLength: 1 } },
    },
    ifc_provenance: {
      description: "Which model the triangles came from (IFC source only).",
      type: "object",
      required: ["sha256", "member_files"],
      additionalProperties: false,
      properties: {
        sha256: {
          description: "SHA-256 of the consolidated IFC file the surfaces were built from.",
          type: "string",
          pattern: "^[0-9a-f]{64}$",
        },
        member_files: { type: "array", minItems: 1, items: { $ref: "#/definitions/member_file" } },
      },
    },
    element: {
      description:
        "One IFC element that has triangles; element_index is its value in the deviation.las element_index column.",
      type: "object",
      required: ["element_index", "element_id", "element_id_type", "geometry"],
      additionalProperties: false,
      properties: {
        element_index: { type: "integer", minimum: 1 },
        element_id: { $ref: "#/definitions/ifc_guid" },
        element_id_type: { const: "ifc_guid" },
        element_name: { type: "string" },
        ifc_type: { description: "IFC class name, for example IfcWall.", type: "string", minLength: 1 },
        element_id_source_file: { $ref: "#/definitions/source_file_id" },
        source_file_name: { type: "string", minLength: 1 },
        geometry: {
          description:
            "closed: the mesh is a closed solid, so its normals point outward. open: some faces are missing; the orientation was taken from the faces present.",
          enum: ["closed", "open"],
        },
      },
    },
    surface: {
      description:
        "One surface: an IFC element's face group (triangles joined across edges that are not the solid's real edges) or one user surface.",
      type: "object",
      required: ["surface_index", "triangle_count", "area_m2"],
      additionalProperties: false,
      properties: {
        surface_index: { type: "integer", minimum: 1 },
        element_index: { description: "The element that owns this surface (IFC source only).", type: "integer", minimum: 1 },
        name: { description: "The name the user gave the surface, when any (user source only).", type: "string", minLength: 1, maxLength: 255 },
        triangle_count: {
          description: "Triangles in this surface; the counts add up to the triangle array's length.",
          type: "integer",
          minimum: 1,
        },
        normal: {
          description: "Unit normal of a planar surface, pointing to its positive side. Absent for a curved surface.",
          type: "array",
          minItems: 3,
          maxItems: 3,
          items: { type: "number" },
        },
        area_m2: { description: "Surface area in square metres.", type: "number", minimum: 0 },
      },
    },
    reason: {
      type: "object",
      required: ["code"],
      additionalProperties: false,
      properties: { code: { type: "string", pattern: "^[A-Z][A-Z0-9_]*$" }, message: { type: "string" } },
    },
    skipped_element: {
      description: "An IFC element without triangles and why, for example GEOMETRY_UNREADABLE.",
      type: "object",
      required: ["element_id", "reason"],
      additionalProperties: false,
      properties: {
        element_id: { $ref: "#/definitions/ifc_guid" },
        element_id_type: { const: "ifc_guid" },
        element_name: { type: "string" },
        element_id_source_file: { $ref: "#/definitions/source_file_id" },
        reason: { $ref: "#/definitions/reason" },
      },
    },
    duplicate_copy: {
      type: "object",
      required: ["element_id", "element_id_source_file"],
      additionalProperties: false,
      properties: {
        element_id: { $ref: "#/definitions/ifc_guid" },
        element_id_type: { const: "ifc_guid" },
        element_id_source_file: { $ref: "#/definitions/source_file_id" },
        source_file_name: { type: "string", minLength: 1 },
      },
    },
    duplicate: {
      description:
        "One exact duplicate (same GlobalId, IFC class and world geometry within 1 mm) that was dropped; the first copy in merge order was kept.",
      type: "object",
      required: ["kept", "dropped", "max_difference_mm"],
      additionalProperties: false,
      properties: {
        kept: { $ref: "#/definitions/duplicate_copy" },
        dropped: { $ref: "#/definitions/duplicate_copy" },
        max_difference_mm: { type: "number", minimum: 0 },
      },
    },
  },
};

/** The bundle metadata or version is not valid; `path` names the first problem ("" is the root). */
export class SurfaceBundleError extends Error {
  readonly path: string | null;

  constructor(message: string, path: string | null = null) {
    super(message);
    this.name = "SurfaceBundleError";
    this.path = path;
  }
}

let validator: ValidateFunction | undefined;

function compiled(version: string): ValidateFunction {
  if (!SURFACE_BUNDLE_SCHEMA_VERSIONS.includes(version)) {
    throw new SurfaceBundleError(`Unsupported surface bundle metadata version '${version}'`);
  }
  if (!validator) {
    const schema = structuredClone(SURFACE_BUNDLE_SCHEMA_1_0_0) as Record<string, unknown>;
    delete schema.$id;
    validator = new Ajv({ allErrors: true, strict: false }).compile(schema);
  }
  return validator;
}

/** The location a schema error is about, with an unexpected or missing key named as its own last step. */
function errorPath(error: { instancePath: string; keyword: string; params: Record<string, unknown> }): string {
  const steps = error.instancePath.split("/").filter((step) => step !== "");
  if (error.keyword === "additionalProperties") steps.push(String(error.params.additionalProperty));
  if (error.keyword === "required") steps.push(String(error.params.missingProperty));
  return steps.join("/");
}

function comparePaths(a: string, b: string): number {
  return a < b ? -1 : a > b ? 1 : 0;
}

function refuse(path: string, message: string): SurfaceBundleError {
  return new SurfaceBundleError(`surface bundle metadata is invalid at ${path}: ${message}`, path);
}

function rising(values: number[], table: string, key: string): void {
  for (let index = 1; index < values.length; index += 1) {
    if (values[index]! <= values[index - 1]!) {
      throw refuse(`${table}/${index}/${key}`, `${key} values rise from row to row; got ${values[index]} after ${values[index - 1]}`);
    }
  }
}

function unique(values: unknown[], table: string, key: string): void {
  const seen = new Set<unknown>();
  values.forEach((value, index) => {
    if (seen.has(value)) throw refuse(`${table}/${index}/${key}`, `${key} '${String(value)}' is listed twice`);
    seen.add(value);
  });
}

interface ElementRow {
  element_index: number;
  element_id: string;
  element_id_source_file?: number | string;
}

interface SurfaceRow {
  surface_index: number;
  element_index?: number;
  triangle_count: number;
}

interface Copy {
  element_id: string;
  element_id_source_file: number | string;
}

interface Metadata {
  source: string;
  arrays: Record<"vertices" | "triangles" | "triangle_surface_index", { file: string; shape: number[] }>;
  elements?: ElementRow[];
  surfaces: SurfaceRow[];
  skipped?: (ElementRow & { reason: unknown })[];
  duplicates_dropped?: { kept: Copy; dropped: Copy; max_difference_mm: number }[];
  ifc?: { sha256: string; member_files: { file_id: number; fingerprint: string }[] };
}

function checkArrays(metadata: Metadata): void {
  const { arrays } = metadata;
  const files: [string, string][] = ["vertices", "triangles", "triangle_surface_index"].map((name) => [name, arrays[name as "vertices"].file]);
  for (const name of ["triangles", "triangle_surface_index"]) {
    for (const other of ["vertices", "triangles"]) {
      if (other !== name && files.find(([key]) => key === name)?.[1] === files.find(([key]) => key === other)?.[1]) {
        throw refuse(`arrays/${name}/file`, "each array is its own file");
      }
    }
  }
  const vertices = arrays.vertices.shape;
  const triangles = arrays.triangles.shape;
  const owners = arrays.triangle_surface_index.shape;
  if (vertices.length !== 2 || vertices[1] !== 3) {
    throw refuse("arrays/vertices/shape", "vertices are [x, y, z] rows: shape is [n_vertices, 3]");
  }
  if (triangles.length !== 2 || triangles[1] !== 3) {
    throw refuse("arrays/triangles/shape", "triangles are three vertex indices each: shape is [n_triangles, 3]");
  }
  const count = triangles[0]!;
  if (owners.length !== 1 || owners[0] !== count) {
    throw refuse("arrays/triangle_surface_index/shape", `one surface index per triangle: shape is [${count}]`);
  }
  const declared = metadata.surfaces.reduce((sum, surface) => sum + surface.triangle_count, 0);
  if (declared !== count) {
    throw refuse("arrays/triangles/shape", `surfaces[].triangle_count adds up to ${declared} but the array holds ${count} triangles`);
  }
}

function checkIfc(metadata: Metadata, elements: ElementRow[], surfaces: SurfaceRow[]): void {
  const known = new Set(elements.map((element) => element.element_index));
  const owners = new Set<number>();
  surfaces.forEach((surface, index) => {
    if (surface.element_index === undefined) {
      throw refuse(`surfaces/${index}/element_index`, "an IFC surface names the element that owns it");
    }
    if (!known.has(surface.element_index)) {
      throw refuse(`surfaces/${index}/element_index`, "names an element that is not in elements");
    }
    owners.add(surface.element_index);
  });
  elements.forEach((element, index) => {
    if (!owners.has(element.element_index)) {
      throw refuse(`elements/${index}/element_index`, "an element with triangles has at least one surface");
    }
  });
  const memberFiles = metadata.ifc!.member_files;
  unique(memberFiles.map((member) => member.file_id), "ifc/member_files", "file_id");
  const members = new Set(memberFiles.map((member) => member.file_id));
  const rows: [string, ElementRow | Copy][] = [];
  elements.forEach((element, index) => rows.push([`elements/${index}`, element]));
  (metadata.skipped ?? []).forEach((row, index) => rows.push([`skipped/${index}`, row]));
  (metadata.duplicates_dropped ?? []).forEach((row, index) => {
    rows.push([`duplicates_dropped/${index}/kept`, row.kept]);
    rows.push([`duplicates_dropped/${index}/dropped`, row.dropped]);
  });
  for (const [where, row] of rows) {
    const fileId = row.element_id_source_file;
    if (typeof fileId === "number" && !members.has(fileId)) {
      throw refuse(`${where}/element_id_source_file`, "names a file that is not in ifc.member_files");
    }
  }
  (metadata.duplicates_dropped ?? []).forEach((row, index) => {
    if (row.kept.element_id !== row.dropped.element_id) {
      throw refuse(`duplicates_dropped/${index}/dropped/element_id`, "a dropped copy has the kept copy's GlobalId");
    }
  });
}

/**
 * Check bundle metadata against its schema, then the rules a schema cannot state.
 *
 * The extra rules: the three arrays describe the same triangle count and a three-wide vertex and
 * triangle table, each in its own file; `elements` and `surfaces` rise by index with no repeated
 * element; the surface triangle counts add up to the triangle array; an IFC bundle's surfaces name
 * known elements, every element has a surface, and every integer source file is a member file; a
 * user bundle carries nothing of the IFC side and its surfaces have no element.
 *
 * @throws {SurfaceBundleError} Naming the first problem found, by path
 */
export function validateSurfaceBundleMetadata(metadata: unknown, version: string = SURFACE_BUNDLE_SCHEMA_VERSION): void {
  const validate = compiled(version);
  if (!validate(metadata)) {
    // An "if" error only repeats that its "then" branch failed; the branch's own errors name the problem.
    const errors = (validate.errors ?? []).filter((error) => error.keyword !== "if");
    const first = errors.sort((a, b) => comparePaths(errorPath(a), errorPath(b)))[0];
    if (!first) throw new SurfaceBundleError("surface bundle metadata is invalid");
    const path = errorPath(first);
    throw new SurfaceBundleError(`surface bundle metadata is invalid at ${path || "(root)"}: ${first.message}`, path);
  }
  const typed = metadata as Metadata;
  checkArrays(typed);
  const elements = typed.elements ?? [];
  rising(
    elements.map((element) => element.element_index),
    "elements",
    "element_index",
  );
  rising(
    typed.surfaces.map((surface) => surface.surface_index),
    "surfaces",
    "surface_index",
  );
  unique(
    elements.map((element) => element.element_id),
    "elements",
    "element_id",
  );
  if (typed.source === SURFACE_BUNDLE_SOURCE_IFC) {
    checkIfc(typed, elements, typed.surfaces);
    return;
  }
  for (const key of ["ifc", "elements", "skipped", "duplicates_dropped"]) {
    if (key in typed) throw refuse(key, `a user bundle carries no ${key}`);
  }
  typed.surfaces.forEach((surface, index) => {
    if (surface.element_index !== undefined) {
      throw refuse(`surfaces/${index}/element_index`, "a user surface is not owned by an IFC element");
    }
  });
}
