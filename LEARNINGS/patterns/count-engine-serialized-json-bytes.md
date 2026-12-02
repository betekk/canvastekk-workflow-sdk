# Measure the JSON bytes the engine actually checks

For an engine-stated output limit, match the engine's default `json.dumps` representation, including separator spaces, escaped Unicode and exponent formatting. An exact-boundary fixture catches `JSON.stringify` byte counts that are too small.
SDK #340 uses the same fixtures in both runtimes and scans multi-megabyte strings without a whole-string regular expression.
