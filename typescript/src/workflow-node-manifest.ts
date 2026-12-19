import { CheckSpecSchema, VERDICT_MARK, type CheckSpec } from "./check-verdict.js";
import { z } from "zod";
import { VERSION } from "./version.js";
import { WorkflowNodeManifestValidationError } from "./exceptions.js";
import { RESULT_FILE_OUTPUT_FIELD, resultFileDeclarationErrors } from "./result-file.js";

const SLUG_PATTERN = /^[a-z]([a-z0-9-]*[a-z0-9])?$/;
const AMBIGUOUS_NAME_SENTINEL = "__ambiguous_name__";
const SEMVER_PATTERN = /^(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)$/;

export const WorkflowNodeColorPresetSchema = z.union([
  z.literal("purple"),
  z.literal("red"),
  z.literal("gray"),
  z.literal("cyan"),
  z.literal("emerald"),
  z.literal("orange"),
  z.literal("amber"),
  z.literal("sky"),
  z.literal("violet"),
  z.literal("teal"),
  z.literal("indigo"),
  z.literal("slate"),
  z.literal("blue"),
  z.literal("green"),
  z.literal("pink"),
  z.literal("yellow"),
  z.literal("rose"),
  z.literal("lime"),
  z.literal("fuchsia"),
  z.literal("emerald-light"),
  z.literal("indigo-light"),
  z.literal("slate-light"),
  z.literal("red-dark"),
  z.literal("sky-dark"),
  z.literal("teal-dark"),
  z.literal("emerald-dark"),
]);

/** Color preset for node UI styling. */
export type WorkflowNodeColorPreset = z.infer<typeof WorkflowNodeColorPresetSchema>;

export const WorkflowNodeStylesSchema = z.object({
  icon: z.string().nullable().default(null),
  color: WorkflowNodeColorPresetSchema.nullable().default(null),
});

export type WorkflowNodeStyles = z.infer<typeof WorkflowNodeStylesSchema>;

export const WorkflowNodeRetryConfigSchema = z.object({
  max_attempts: z.number().int().min(1).default(1),
  initial_delay_ms: z.number().int().min(0).default(1000),
  backoff_multiplier: z.number().min(1.0).default(2.0),
  max_delay_ms: z.number().int().min(0).default(30000),
});

/** Retry configuration with exponential backoff. */
export type WorkflowNodeRetryConfig = z.infer<typeof WorkflowNodeRetryConfigSchema>;

export const WorkflowNodeRoleSchema = z.enum(["start", "end", "error_gate", "operation"]).default("operation");

export type WorkflowNodeRole = z.infer<typeof WorkflowNodeRoleSchema>;

/**
 * What kind of building block a node is (#371; mirror of Python `WorkflowNodeProfile`).
 *
 * Distinct from `role` (the graph role), from `category` (a display grouping) and
 * from result-schema labels.
 */
export const WorkflowNodeProfileSchema = z.enum([
  "check",
  "analysis",
  "merge",
  "advisory",
  "transform",
  "transfer",
]);

export type WorkflowNodeProfile = z.infer<typeof WorkflowNodeProfileSchema>;

/**
 * Advisory deprecation metadata for a node manifest (DA-1582).
 *
 * Migration signal, orthogonal to `node_status` (the operational routing
 * lever). Mirrors RFC 9745 (Deprecation) / RFC 8594 (Sunset) semantics at the
 * data-model level. Dates are ISO 8601 strings (not `Date`) to stay
 * JSON-round-trip compatible with the Python SDK and the engine wire format.
 */
export const WorkflowNodeDeprecationInfoSchema = z
  .object({
    deprecated_at: z.iso.date().nullable().default(null),
    sunset_date: z.iso.date().nullable().default(null),
    replacement_slug: z.string().nullable().default(null),
    migration_url: z.string().nullable().default(null),
    notice: z.string(),
  })
  .superRefine((dep, ctx) => {
    if (
      dep.deprecated_at !== null &&
      dep.sunset_date !== null &&
      dep.sunset_date < dep.deprecated_at
    ) {
      ctx.addIssue({
        code: z.ZodIssueCode.custom,
        message: `WorkflowNodeDeprecationInfo sunset_date ${dep.sunset_date} is before deprecated_at ${dep.deprecated_at}`,
      });
    }
  });

/** Deprecation metadata for a node manifest. */
export type WorkflowNodeDeprecationInfo = z.infer<typeof WorkflowNodeDeprecationInfoSchema>;

/**
 * Validates that file fields in a schema have the correct format.
 *
 * @param schema - JSON Schema object to validate
 * @throws {Error} If a field uses the deprecated 'binary' format or 'file' format without string type
 */
function validateFileFieldFormats(
  schema: Record<string, unknown>,
  schemaName: "input_schema" | "output_schema",
): void {
  const properties = (schema.properties ?? {}) as Record<
    string,
    Record<string, unknown>
  >;
  for (const [name, propSchema] of Object.entries(properties)) {
    const fieldFormat = propSchema.format as string | undefined;
    const fieldType = propSchema.type as string | undefined;

    if (fieldFormat === "binary") {
      throw new Error(
        `Field '${name}' uses format 'binary' which is no longer supported. Use format 'file' instead. (See DA-894 migration guide.)`,
      );
    }

    const items = propSchema.items as Record<string, unknown> | undefined;
    if (fieldType === "array" && items?.format === "file") {
      if (items.type !== undefined && items.type !== "string") {
        throw new Error(
          `Field '${name}' is an array whose items have format 'file' but items type is '${items.type}' (expected 'string').`,
        );
      }
    }

    if (fieldFormat === "file" && fieldType !== "string") {
      throw new Error(
        `Field '${name}' has format 'file' but type is '${fieldType}'. File fields must have type 'string'.`,
      );
    }
  }

  // Result-file convention (#278): `result_file` is a reserved single JSON
  // file output carrying the x-result-file marker.
  const problems = resultFileDeclarationErrors(properties, schemaName);
  if (problems.length > 0) {
    throw new Error(problems.join(" "));
  }
}

/**
 * Envelope-reserved output names (#257): the node protocol returns these on
 * the NodeExecutionResponse envelope, never inside `outputs` — an
 * output_schema requiring them can never be satisfied by a passing run.
 */
export const ENVELOPE_RESERVED_OUTPUT_FIELDS: ReadonlySet<string> = new Set([
  "error",
  "error_type",
  "error_code",
]);

/**
 * Reject envelope-reserved fields listed in output_schema `required` (#257).
 *
 * `outputs` is populated only on `status: "pass"` and is validated against
 * output_schema; error/error_type/error_code travel on the response envelope.
 * Optional properties with these names remain legal (the check-node
 * contract's nullable `error` property, populated by the engine's
 * ErrorOutputNode error-append rewrite).
 *
 * @param schema - Output JSON Schema object to validate
 * @throws {Error} If `required` lists an envelope-reserved field
 */
export function validateOutputSchemaRequiredFields(
  schema: Record<string, unknown>,
): void {
  const required = schema.required;
  if (!Array.isArray(required)) return;
  const offending = required.filter((name) => ENVELOPE_RESERVED_OUTPUT_FIELDS.has(String(name)));
  if (offending.length > 0) {
    throw new Error(
      `output_schema must not list envelope field(s) [${offending.join(", ")}] in 'required' — ` +
        "the node protocol returns error/error_type/error_code on the response envelope, " +
        "never in outputs; remove them from 'required' (optional properties are fine). " +
        "See docs/EXTERNAL-AUTHOR-GUIDE.md (#257)",
    );
  }
}

/**
 * Enforce a declared node profile's must and must-not rules (#371; the Python
 * manifest validator's rules and messages).
 *
 * Only what a manifest can show is checked. `check` needs a non-empty `checks`
 * map and a `result_file` output; `analysis` must not carry `x-verdict` marks or
 * declare a `result_file` output; `merge` and `advisory` must not judge
 * (`x-verdict` marks or a `checks` map); `advisory` needs a `result_file` output;
 * `transform` and `transfer` add no rule. The other half of `check` (subclass
 * `CheckNodeBase`) is Python-only: TypeScript has no check base class.
 *
 * @param profile - The declared profile.
 * @param inputSchema - The node's input JSON Schema.
 * @param outputSchema - The node's output JSON Schema.
 * @param checks - The manifest `checks` map, or null.
 * @throws {Error} One message naming the profile and every broken rule.
 */
export function validateNodeProfile(
  profile: WorkflowNodeProfile,
  inputSchema: Record<string, unknown>,
  outputSchema: Record<string, unknown>,
  checks: Record<string, CheckSpec> | null,
): void {
  const isObject = (value: unknown): value is Record<string, unknown> => typeof value === "object" && value !== null;
  const properties = (schema: Record<string, unknown>): Record<string, unknown> =>
    isObject(schema.properties) ? schema.properties : {};
  const inputProperties = properties(inputSchema);
  const writesResultFile = RESULT_FILE_OUTPUT_FIELD in properties(outputSchema);
  const marked = Object.values(inputProperties).some((prop) => isObject(prop) && prop[VERDICT_MARK] != null);
  const hasChecks = checks !== null && Object.keys(checks).length > 0;

  const problems: string[] = [];
  if ((profile === "check" || profile === "advisory") && !writesResultFile) {
    problems.push("needs a 'result_file' output");
  }
  if (profile === "check" && !hasChecks) {
    problems.push("needs a non-empty 'checks' map");
  }
  if (profile === "analysis" && marked) {
    problems.push("must not carry x-verdict marks");
  }
  if (profile === "analysis" && writesResultFile) {
    problems.push("must not declare a 'result_file' output");
  }
  if (profile === "merge" || profile === "advisory") {
    const judging = [marked && "x-verdict marks", hasChecks && "a 'checks' map"].filter(Boolean);
    if (judging.length > 0) {
      problems.push(`must not judge (found ${judging.join(" and ")})`);
    }
  }
  if (problems.length > 0) {
    throw new Error(`Node profile '${profile}' is invalid: ${problems.join("; ")}`);
  }
}

export const CONTRACT_ROUTE_VOCABULARY = [
  "/execute",
  "/health",
  "/manifest",
  "/hook",
  "/metrics",
  "/live",
  "/ready",
  "/openapi",
] as const;

export type ContractRoute = (typeof CONTRACT_ROUTE_VOCABULARY)[number];

const MINIMUM_CONTRACT_ROUTES: readonly string[] = ["/execute", "/health", "/manifest"];

export const ContractCapabilitiesSchema = z.object({
  dry_run: z.boolean().default(false),
});

export type WorkflowNodeContractCapabilities = z.infer<typeof ContractCapabilitiesSchema>;

export const NodeContractSchema = z
  .object({
    transport: z.literal("http").default("http"),
    routes: z.array(z.string()),
    capabilities: ContractCapabilitiesSchema.default(ContractCapabilitiesSchema.parse({})),
    openapi: z.literal("3.2").default("3.2"),
  })
  .superRefine((contract, ctx) => {
    const seen = new Set<string>();
    for (const route of contract.routes) {
      if (!(CONTRACT_ROUTE_VOCABULARY as readonly string[]).includes(route)) {
        ctx.addIssue({
          code: z.ZodIssueCode.custom,
          path: ["routes"],
          message: `WorkflowNodeManifestContract.routes: '${route}' is outside the closed vocabulary ${[...CONTRACT_ROUTE_VOCABULARY].sort()}`,
        });
        continue;
      }
      if (seen.has(route)) {
        ctx.addIssue({
          code: z.ZodIssueCode.custom,
          path: ["routes"],
          message: `WorkflowNodeManifestContract.routes: duplicate route '${route}'`,
        });
        continue;
      }
      seen.add(route);
    }
    const missing = MINIMUM_CONTRACT_ROUTES.filter((r) => !seen.has(r));
    if (missing.length > 0) {
      ctx.addIssue({
        code: z.ZodIssueCode.custom,
        path: ["routes"],
        message: `WorkflowNodeManifestContract.routes: missing required route(s) ${missing.sort()} (every conforming node serves /execute, /health, /manifest)`,
      });
    }
  });

export type WorkflowNodeManifestContract = z.infer<typeof NodeContractSchema>;

/** What the SDK-served adapters actually mount (ordered; mirrors python SDK_SERVED_CONTRACT_ROUTES). */
export const SDK_SERVED_CONTRACT_ROUTES: readonly string[] = [
  "/execute",
  "/health",
  "/manifest",
  "/hook",
  "/metrics",
  "/live",
  "/ready",
];

/**
 * The contract a node serves: declared, or the SDK-served default (D8/#110).
 * Derived helper — `stampedContract` builds on it for the adapter's /manifest;
 * the author's declared subset always wins.
 */
export function effectiveContract(manifest: Pick<WorkflowNodeManifest, "contract">): WorkflowNodeManifestContract {
  return manifest.contract ?? NodeContractSchema.parse({ routes: [...SDK_SERVED_CONTRACT_ROUTES] });
}

/**
 * Marks the SDK's default `hook()`, so an adapter can tell an override from the stub (#427): a
 * node that did not override `hook()` answers `POST /hook` with 501, and the engine's registration
 * gate refuses a declared route that answers 5xx.
 *
 * A registry symbol on purpose. tsup bundles each entry on its own for CommonJS, so a node
 * extends one copy of `WorkflowNodeBase` (the root entry) while the express adapter runs another
 * (`./express`), and each bundle holds its own copy of this constant. The brand sits on the
 * function the node inherited and reads the same through every copy; an identity check against an
 * imported `WorkflowNodeBase.prototype.hook` is false for every CommonJS node.
 */
export const DEFAULT_HOOK_BRAND = Symbol.for("betekk.canvastekk-workflow-sdk.defaultHook");

/** True when `hook` is the SDK's default stub: the node did not override `hook()`. */
function isDefaultHook(hook: unknown): boolean {
  return typeof hook === "function" && (hook as unknown as Record<symbol, unknown>)[DEFAULT_HOOK_BRAND] === true;
}

/**
 * The contract the adapter stamps on `GET /manifest` (#427): `effectiveContract`, minus `/hook`
 * when the node rides the SDK default and still serves the base's `hook()` stub. A declared
 * contract is served as declared, and the route stays mounted, answering 501. Mirrors the
 * serving-time stamp in `workflow_node_app.py`.
 */
export function stampedContract(
  manifest: Pick<WorkflowNodeManifest, "contract">,
  hook: unknown,
): WorkflowNodeManifestContract {
  const contract = effectiveContract(manifest);
  if (manifest.contract != null || !isDefaultHook(hook)) {
    return contract;
  }
  return { ...contract, routes: contract.routes.filter((route) => route !== "/hook") };
}

const WorkflowNodeManifestObjectSchema = z
  .object({
    id: z.unknown().optional(),
    slug: z.string().superRefine((v, ctx) => {
      if (v === AMBIGUOUS_NAME_SENTINEL) {
        ctx.addIssue({
          code: z.ZodIssueCode.custom,
          path: ["slug"],
          message:
            `Node manifest received name without slug or title — ambiguous. ` +
            "Identity goes in slug=; display goes in name=. " +
            "(Legacy name=<slug>+title=<display> construction still works.)",
        });
        return;
      }
      if (!SLUG_PATTERN.test(v)) {
        ctx.addIssue({
          code: z.ZodIssueCode.custom,
          path: ["slug"],
          message: `Node slug must be a lowercase slug (alphanumeric and hyphens only, no leading/trailing hyphens). Got: '${v}'`,
        });
      }
    }),
    version: z.string().refine((v) => SEMVER_PATTERN.test(v), {
      error: (iss) => `Node version must be semantic version (X.Y.Z). Got: '${iss.input}'`,
    }),
    name: z.string(),
    description: z.string(),
    input_schema: z.record(z.string(), z.unknown()),
    output_schema: z.record(z.string(), z.unknown()),
    token_cost: z.number().min(0.0).default(0.0),
    default_retry: WorkflowNodeRetryConfigSchema.default(WorkflowNodeRetryConfigSchema.parse({})),
    category: z.string().default("utility").describe(
      "Engine-accepted category: control, utility, io, conversion, measurement, geometry, inspection, ai, custom.",
    ),
    timeout_seconds: z.number().int().min(1).default(30),
    hard_max_runtime_seconds: z.number().int().min(1).default(7200),
    role: WorkflowNodeRoleSchema,
    styles: WorkflowNodeStylesSchema.nullable().default(null),
    deprecation: WorkflowNodeDeprecationInfoSchema.nullable().default(null),
    sdk_version: z
      .string()
      .default(VERSION)
      .readonly(),
    docs_url: z
      .string()
      .refine((v) => v.startsWith("http://") || v.startsWith("https://"), {
        error: (iss) => `docs_url must be an http(s) URL. Got: '${iss.input}'`,
      })
      .nullable()
      .default(null),
    changelog_url: z
      .string()
      .refine((v) => v.startsWith("http://") || v.startsWith("https://"), {
        error: (iss) => `changelog_url must be an http(s) URL. Got: '${iss.input}'`,
      })
      .nullable()
      .default(null),
    contract: NodeContractSchema.nullable().default(null),
    /** Check nodes only (#283): one entry per check key; marked inputs name these keys. */
    checks: z.record(z.string(), CheckSpecSchema).nullable().default(null),
    /**
     * Node profile (#371), or absent. Unset (or `null`, Python's `None`) leaves no key at
     * all, so every serialization of a parsed manifest is byte-identical to before the
     * field existed. The trailing `optional()` keeps the key optional in the inferred
     * type; a transformed field alone makes it required (`tests/workflow-node-profile-fixture.ts`).
     */
    profile: WorkflowNodeProfileSchema.nullish()
      .transform((value) => value ?? undefined)
      .optional(),
  })
  .transform((data, ctx) => {
    const { id: _id, ...rest } = data;

    try {
      validateFileFieldFormats(rest.input_schema as Record<string, unknown>, "input_schema");
      validateFileFieldFormats(rest.output_schema as Record<string, unknown>, "output_schema");
      validateOutputSchemaRequiredFields(rest.output_schema as Record<string, unknown>);
      if (rest.profile !== undefined) {
        validateNodeProfile(
          rest.profile,
          rest.input_schema as Record<string, unknown>,
          rest.output_schema as Record<string, unknown>,
          rest.checks,
        );
      }
    } catch (e) {
      ctx.addIssue({
        code: z.ZodIssueCode.custom,
        message: (e as Error).message,
      });
      return z.NEVER;
    }

    return rest;
  });

export const WorkflowNodeManifestSchema = z.preprocess(mapLegacyVocabulary, WorkflowNodeManifestObjectSchema);

/** Complete node manifest including metadata, schemas, and configuration. */
export type WorkflowNodeManifest = z.infer<typeof WorkflowNodeManifestSchema>;

/**
 * Runtime bound every HOST enforces: the declared budget capped by the hard
 * ceiling (DA-3499). Hosts (the inline execute AbortController, external task
 * runners) must derive their runtime bound from this, never from the raw
 * `timeout_seconds`. Mirrors python's `effective_runtime_seconds` property.
 */
export function effectiveRuntimeSeconds(
  def: Pick<WorkflowNodeManifest, "timeout_seconds" | "hard_max_runtime_seconds">,
): number {
  return Math.min(def.timeout_seconds, def.hard_max_runtime_seconds);
}

/**
 * Resolves the legacy `name`/`title` construction vocabulary (DA-2627).
 *
 * The manifest's identity field is `slug` and its display field is `name`.
 * Because `name` changed meaning, compatibility is resolved here — at
 * construction, deterministically — never on the wire:
 *
 * - `slug` absent AND both `name` and `title` present (legacy call):
 *   `slug = name`, display `name = title`, with a console warning.
 * - `name` only (no `slug`, no `title`): error — ambiguous in both
 *   vocabularies; the message disambiguates.
 * - `slug` present AND `title` present: `title` is ignored with a warning
 *   (display comes from `name`).
 * - A `slug ?? name` fallback is deliberately NOT implemented: it would
 *   silently map a lowercase display name into identity.
 */
function mapLegacyVocabulary(data: unknown): unknown {
  if (typeof data !== "object" || data === null || Array.isArray(data)) {
    return data;
  }
  const d = { ...(data as Record<string, unknown>) };
  const hasSlug = "slug" in d;
  const hasName = "name" in d;
  const hasTitle = "title" in d;

  if (!hasSlug && hasName && hasTitle) {
    console.warn(
      "[canvastekk-workflow-sdk] NodeDefinition legacy construction (name=<slug>, title=<display>) is deprecated; " +
        "use slug=<id> and name=<display>. The legacy mapping keeps working but will be removed in a future major version.",
    );
    d.slug = d.name;
    d.name = d.title;
    delete d.title;
  } else if (!hasSlug && hasName && !hasTitle) {
    d.slug = AMBIGUOUS_NAME_SENTINEL;
  } else if (hasSlug && hasTitle) {
    console.warn(
      "[canvastekk-workflow-sdk] NodeDefinition received both slug= and title=; title is ignored (display name comes from name=).",
    );
    delete d.title;
  }

  return d;
}

/**
 * Generates a node ID from slug and version.
 * @param def - Object containing node slug and version
 * @returns Node ID in format "slug-vX.Y.Z"
 */
export function getWorkflowNodeManifestId(def: Pick<WorkflowNodeManifest, "slug" | "version">): string {
  return `${def.slug}-v${def.version}`;
}

/**
 * Extracts the names of file input fields from a node's input schema.
 *
 * File fields are identified by `format: "file"` in their JSON Schema definition.
 *
 * @param def - Node definition to inspect
 * @returns Array of field names that have `format: "file"`
 */
export function getFileInputFields(def: WorkflowNodeManifest): string[] {
  const properties = ((def.input_schema as Record<string, unknown>)?.properties ?? {}) as Record<
    string,
    Record<string, unknown>
  >;
  const isFileField = (schema: Record<string, unknown>): boolean => {
    if (schema.format === "file") return true;
    const items = schema.items as Record<string, unknown> | undefined;
    return schema.type === "array" && items !== undefined && items.format === "file";
  };
  return Object.entries(properties)
    .filter(([, schema]) => isFileField(schema))
    .map(([name]) => name);
}

/**
 * Extracts the names of file output fields from a node's output schema.
 *
 * File fields are identified by `format: "file"` in their JSON Schema definition.
 *
 * @param def - Node definition to inspect
 * @returns Array of field names that have `format: "file"`
 */
export function getFileOutputFields(def: WorkflowNodeManifest): string[] {
  const properties = ((def.output_schema as Record<string, unknown>)?.properties ?? {}) as Record<
    string,
    Record<string, unknown>
  >;
  const isFileField = (schema: Record<string, unknown>): boolean => {
    if (schema.format === "file") return true;
    const items = schema.items as Record<string, unknown> | undefined;
    return schema.type === "array" && items !== undefined && items.format === "file";
  };
  return Object.entries(properties)
    .filter(([, schema]) => isFileField(schema))
    .map(([name]) => name);
}

/**
 * Validates a downloaded file against schema constraints.
 *
 * Checks the file extension against `x-accept` (allowed extensions)
 * and the file size against `x-maxSizeBytes` (maximum size in bytes).
 *
 * @param def - Node definition containing the input schema
 * @param fieldName - Name of the file input field
 * @param filePath - Local path to the downloaded file
 * @param fileSize - Size of the downloaded file in bytes
 * @throws {WorkflowNodeManifestValidationError} If file extension or size violates constraints
 */
export function validateFileInput(
  def: WorkflowNodeManifest,
  fieldName: string,
  filePath: string,
  fileSize?: number,
): void {
  const properties = ((def.input_schema as Record<string, unknown>)?.properties ?? {}) as Record<
    string,
    Record<string, unknown>
  >;
  const propSchema = properties[fieldName] ?? {};
  const schema =
    propSchema.type === "array"
      ? ((propSchema.items as Record<string, unknown>) ?? {})
      : propSchema;

  const xAccept = schema["x-accept"] as string[] | undefined;
  if (xAccept) {
    const ext = filePath.substring(filePath.lastIndexOf(".")).toLowerCase();
    const allowed = xAccept.map((e: string) => e.toLowerCase());
    if (!allowed.includes(ext)) {
      throw new WorkflowNodeManifestValidationError(
        `File extension '${ext}' is not allowed for field '${fieldName}'. Allowed extensions: ${JSON.stringify(xAccept)}`,
      );
    }
  }

  const xMaxSizeBytes = schema["x-maxSizeBytes"] as number | undefined;
  if (xMaxSizeBytes !== undefined && fileSize !== undefined) {
    if (fileSize > xMaxSizeBytes) {
      throw new WorkflowNodeManifestValidationError(
        `File size ${fileSize} bytes exceeds maximum allowed size ${xMaxSizeBytes} bytes for field '${fieldName}'`,
      );
    }
  }
}
