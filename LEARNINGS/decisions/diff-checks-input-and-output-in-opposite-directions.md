# Manifest inputs and outputs have opposite compatibility directions

Compare old accepted requests against the new input contract and new possible results against the old output contract. A narrower enum or bound can be safe for output and breaking for input.
SDK #338 uses shared Python/TypeScript fixtures for both directions and ignores the generated `sdk_version` stamp for node version checks.
