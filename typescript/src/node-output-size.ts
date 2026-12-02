import { NodeExecutionError } from "./exceptions.js";

/** Count bytes as Python's `json.dumps` would after decoding the wire JSON. */
function engineJsonBytes(json: string): number {
  let bytes = json.length;
  let inString = false;
  const numberToken = /-?\d+(?:\.\d+)?(?:e[+-]\d+)?/y;
  for (let offset = 0; offset < json.length; offset += 1) {
    const character = json[offset];
    if (inString) {
      if (character === "\\") {
        offset += 1; // A JSON escape is already ASCII.
      } else if (character === '"') {
        inString = false;
      } else if (json.charCodeAt(offset) > 126) {
        // Each non-ASCII UTF-16 code unit becomes a six-byte \uXXXX escape.
        bytes += 5;
      }
    } else if (character === '"') {
      inString = true;
    } else if (character === "," || character === ":") {
      // Python's default separators include a space.
      bytes += 1;
    } else if (character === "-" || (character >= "0" && character <= "9")) {
      numberToken.lastIndex = offset;
      const token = numberToken.exec(json)?.[0];
      if (!token) continue;
      offset += token.length - 1;
      if (token.includes("e") || (token.includes(".") && Math.abs(Number(token)) < 1e-4)) {
        // The engine prints small fractions in scientific notation and pads exponents.
        const sizeOnEngine = Number(token).toExponential().replace(
          /e([+-])(\d)$/,
          (_exponent, sign: string, digit: string) => `e${sign}0${digit}`,
        ).length;
        bytes += sizeOnEngine - token.length;
      }
    }
  }
  return bytes;
}

// The class name is the execution response's wire error_type.
class NodeOutputTooLarge extends NodeExecutionError {
  readonly category = "validation";

  constructor(total: number, limit: number, largest: { field: string; bytes: number }[]) {
    super(
      `Node outputs (${total} bytes) exceed engine per-node limit (${limit} bytes); largest fields: `
      + largest.map(({ field, bytes }) => `${field} ${bytes} bytes`).join(", ")
      + ". Route large payloads through file output fields (output_upload_url)",
      { errorCode: "OUTPUT_TOO_LARGE", details: { total_bytes: total, limit_bytes: limit, largest_fields: largest } },
    );
    this.name = "NodeOutputTooLarge";
  }
}

/** Check validated outputs before upload, only if the engine supplied a limit. */
export function assertOutputSize(outputs: Record<string, unknown>, limit: number | null | undefined): void {
  if (limit == null) return;
  const json = JSON.stringify(outputs);
  if (json === undefined) return;
  const total = engineJsonBytes(json);
  if (total <= limit) return;

  const decoded: unknown = JSON.parse(json);
  const entries = decoded !== null && typeof decoded === "object" ? Object.entries(decoded) : [];
  const largest = entries
    .map(([field, value]) => ({ field, bytes: engineJsonBytes(JSON.stringify(value)) }))
    .sort((a, b) => b.bytes - a.bytes)
    .slice(0, 3);
  throw new NodeOutputTooLarge(total, limit, largest);
}
