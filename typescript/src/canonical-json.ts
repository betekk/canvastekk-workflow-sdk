/**
 * Canonical JSON: the one form two outputs are compared as (#372, epic betekk/canvastekk-tracker#4429).
 *
 * Federation nodes hand files to each other and must give the same result with or without a hand-off
 * and in any language, so "same output" is defined on a canonical form (design D18), not on what each
 * runtime happens to print. JavaScript's own behaviour is the canonical one; the Python SDK's
 * `canonical_json` reproduces it, so the same document gives identical bytes from both writers.
 *
 * The writer does this, and only this:
 *
 * - Object keys are sorted by UTF-16 code unit, the order `Array.prototype.sort()` uses.
 * - Every array named `units` is sorted by its items' `unit_id`, in that same order (design §5.4).
 * - A number under a key ending in `mm`, `m`, `m2` or `m3` is rounded to the nearest 0.1 mm, or to the
 *   area or volume precision that matches it (`UNIT_ROUNDING_STEPS`). Rounding happens here and only
 *   here: the document handed in is not changed, so computation keeps float64 and a verdict is
 *   computed before writing (design O18).
 * - Numbers, strings and whitespace print as `JSON.stringify` prints them.
 *
 * Nothing is coerced. A value that is not JSON (a non-finite number, `undefined`, an object that is not
 * a plain record, any other type) throws `CanonicalJsonError` naming the path, and the Python writer
 * refuses the same values at the same paths.
 */

import { writeFileSync } from "node:fs";

/**
 * JSON data the writer accepts: plain records, arrays and scalars. The functions take `unknown` and
 * check it at run time, so inferred shapes (an array of two object shapes, for one) need no cast.
 */
export type CanonicalValue =
  | null
  | boolean
  | number
  | string
  | readonly CanonicalValue[]
  | { readonly [key: string]: CanonicalValue };

/** Rounding step of a key's unit suffix: 0.1 mm, and the area and volume precision that matches it. */
export const UNIT_ROUNDING_STEPS: Readonly<Record<string, number>> = Object.freeze({
  mm: 0.1,
  m: 0.0001,
  m2: 1e-8,
  m3: 1e-12,
});

/** Name of the array the writer sorts by `unit_id`. */
export const UNITS_KEY = "units";

/** Member of a unit record that names its unit of work. */
export const UNIT_ID_KEY = "unit_id";

/** A value cannot be written as canonical JSON; `path` names where, `null` for the whole document. */
export class CanonicalJsonError extends Error {
  readonly path: string | null;

  constructor(message: string, path: string | null = null) {
    super(message);
    this.name = "CanonicalJsonError";
    this.path = path;
  }
}

type RecordValue = Record<string, unknown>;

function isRecord(value: unknown): value is RecordValue {
  if (typeof value !== "object" || value === null || Array.isArray(value)) return false;
  const prototype = Object.getPrototypeOf(value) as unknown;
  return prototype === Object.prototype || prototype === null;
}

/** |value| as an integer digit string and a power of ten: |value| === digits * 10 ** exponent. */
function decimalParts(value: number): { negative: boolean; digits: bigint; exponent: number } {
  const [mantissa, exponentText] = Math.abs(value).toString().split("e");
  const [whole, fraction = ""] = mantissa.split(".");
  return {
    negative: value < 0,
    digits: BigInt(whole + fraction),
    exponent: (exponentText ? Number(exponentText) : 0) - fraction.length,
  };
}

/** Decimal places of a step that is a power of ten: 4 for 0.0001 and 8 for 1e-8. */
function powerOfTenPlaces(step: number): number {
  let { digits, exponent } = decimalParts(step);
  while (digits % 10n === 0n) {
    digits /= 10n;
    exponent += 1;
  }
  if (digits !== 1n) throw new Error(`a rounding step is a power of ten, not ${step}`);
  return -exponent;
}

const DECIMAL_PLACES: Readonly<Record<string, number>> = Object.freeze(
  Object.fromEntries(Object.entries(UNIT_ROUNDING_STEPS).map(([suffix, step]) => [suffix, powerOfTenPlaces(step)])),
);

/** Round a number to `places` decimals on its shortest decimal digits; a tie goes away from zero. */
function rounded(value: number, places: number): number {
  const { negative, digits, exponent } = decimalParts(value);
  const shift = exponent + places;
  if (shift >= 0) return value; // already a multiple of the step
  const divisor = 10n ** BigInt(-shift);
  const remainder = digits % divisor;
  let units = digits / divisor;
  if (2n * remainder >= divisor) units += 1n;
  if (units === 0n) return 0;
  return Number(`${negative ? "-" : ""}${units}e-${places}`);
}

function compareText(left: string, right: string): number {
  return left < right ? -1 : left > right ? 1 : 0; // UTF-16 code unit order
}

function unitSuffix(key: string): string {
  const index = key.lastIndexOf("_");
  return index === -1 ? "" : key.slice(index + 1);
}

function describe(value: unknown): string {
  if (value === null) return "null";
  if (typeof value !== "object" && typeof value !== "function") return typeof value;
  const constructor = (value as { constructor?: { name?: string } }).constructor;
  return constructor?.name ?? "object";
}

function refuse(path: string, message: string): CanonicalJsonError {
  return new CanonicalJsonError(`${path || "(root)"} ${message}`, path || null);
}

/** Return the units sorted by `unit_id`; every item must name its unit. */
function sortedUnits(units: readonly unknown[], path: string): RecordValue[] {
  const records = units.map((unit, index) => {
    if (!isRecord(unit) || typeof unit[UNIT_ID_KEY] !== "string") {
      throw refuse(`${path}/${index}/${UNIT_ID_KEY}`, "every item of units names its unit with a string unit_id");
    }
    return unit;
  });
  return records.sort((left, right) => compareText(left[UNIT_ID_KEY] as string, right[UNIT_ID_KEY] as string));
}

function writeObject(value: RecordValue, path: string, out: string[]): void {
  out.push("{");
  Object.keys(value)
    .sort()
    .forEach((key, index) => {
      if (index) out.push(",");
      const memberPath = path ? `${path}/${key}` : key;
      out.push(`${JSON.stringify(key)}:`);
      const member: unknown = value[key];
      if (member === undefined) throw refuse(memberPath, "is not a JSON value: undefined");
      const sorted = key === UNITS_KEY && Array.isArray(member) ? sortedUnits(member, memberPath) : member;
      const places = DECIMAL_PLACES[unitSuffix(key)];
      write(sorted, memberPath, out, places === undefined ? null : places);
    });
  out.push("}");
}

function write(value: unknown, path: string, out: string[], places: number | null): void {
  if (value === null) out.push("null");
  else if (value === true) out.push("true");
  else if (value === false) out.push("false");
  else if (typeof value === "number") {
    if (!Number.isFinite(value)) throw refuse(path, "is not a finite number");
    out.push(String(places === null ? value : rounded(value, places)));
  } else if (typeof value === "string") out.push(JSON.stringify(value));
  else if (Array.isArray(value)) {
    out.push("[");
    // By index, not forEach: forEach steps over the holes of a sparse array, which would shorten the output.
    for (let index = 0; index < value.length; index += 1) {
      if (index) out.push(",");
      // A hole reads as undefined and is refused.
      write(value[index], path ? `${path}/${index}` : String(index), out, places);
    }
    out.push("]");
  } else if (isRecord(value)) writeObject(value, path, out);
  else throw refuse(path, `is not a JSON value: ${describe(value)}`);
}

/**
 * Return `document` as canonical JSON text: no spaces, no trailing newline.
 *
 * The same document gives the same bytes from the Python writer.
 *
 * @throws {CanonicalJsonError} If a value is not JSON, a number is not finite or a `units` item has no
 *   `unit_id`. `path` names the member.
 */
export function canonicalJson(document: unknown): string {
  const out: string[] = [];
  write(document, "", out, null);
  return out.join("");
}

/**
 * Write `document` to `path` as canonical JSON (UTF-8, no trailing newline). The document is not
 * changed; the parent directory must exist. `path` is what Node's `PathLike` allows: a path, a
 * `Buffer` or a `URL` (spelled out because the declaration build cannot import the type).
 *
 * @throws {CanonicalJsonError} As `canonicalJson`. Nothing is written.
 */
export function writeCanonicalJson(path: string | Buffer | URL, document: unknown): void {
  const text = canonicalJson(document);
  writeFileSync(path, text, "utf8");
}
