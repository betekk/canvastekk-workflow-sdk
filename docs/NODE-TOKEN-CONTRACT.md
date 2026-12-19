# Node Token Contract (engine → node authentication)

Status: **v1 — normative** (tracker #3825). The normative
implementation is `python/canvastekk_workflow_sdk/node_token.py`
(mint/verify) and `TekkCentralAuth` in
`python/canvastekk_workflow_sdk/auth/core.py` (node-side validation); the
TypeScript mirror is `typescript/src/node-token.ts` + `TekkNodeAuth.central()`.
The workflow engine (#3826) implements the issuer and verify endpoint
against this document.

## Purpose

Replaces the fleet-shared static `CANVASTEKK_NODE_API_KEY` ("secretless
nodes"): nodes hold **zero platform credential material**. The engine
mints a run-scoped token per dispatch and presents it in the existing
`X-API-Key` header slot — wire-compatible, semantics changed. Nodes
delegate verification to the engine's verify endpoint (central
validation), cached briefly, fail-closed.

## Token format

```
cwnt_v1.<b64url(payload_json)>.<b64url(hmac_sha256)>
```

- `payload_json` claims: `run_id` (string), `node_id` (string), `iat`
  (epoch seconds), `exp` (epoch seconds).
- The HMAC-SHA256 signature is computed over the ASCII bytes of
  `"cwnt_v1." + <payload_segment>` (domain separation), with the engine's
  signing key (`/canvastekk/platform/{env}/cwe-node-token-signing-key`,
  random ≥ 32 bytes, devops #3827).
- `exp` = run deadline + grace. Retries re-dispatch and **mint a fresh
  token**; tokens are never extended.
- b64url segments are unpadded (`=`-stripped).

Responsibilities:

| Party | Duty |
|---|---|
| Engine (mint) | `mint_node_token(run_id, node_id, signing_key, ttl_seconds)` at dispatch; inject as `X-API-Key` |
| Engine (verify endpoint) | `verify_node_token(token, signing_key)` locally; answer the HTTP protocol below |
| Node | Delegate to the verify endpoint, cache the verdict, fail closed |

## Verify protocol (node → engine)

```
POST {CWE_API_BASE_URL}/api/nodes/verify-token
Content-Type: application/json

{"token": "cwnt_v1...."}
```

Responses:

| Status | Body | Meaning | Node behavior |
|---|---|---|---|
| 200 | `{"valid": true, "run_id": "...", "node_id": "...", "exp": 123}` | Definitive valid | accept; cache |
| 200 | `{"valid": false}` | Definitive invalid (tampered/expired/wrong key) | **401**; cache |
| any other (5xx, timeout, unreachable, malformed body) | — | No verdict | **503 fail-closed**; never cache |

The endpoint is unauthenticated by design: it reveals only the validity
of the presented token (tokens are unguessable without the signing key),
and the token itself is the credential under test.

## Node-side caching law

- Verdict cache keyed `sha256(token)`, TTL 60s default.
- A **valid** verdict is cached no longer than the token's own `exp`.
- **Transport errors are never cached** (a recovered engine must
  immediately serve verdicts again).
- Cache is bounded (cleared on overflow; per-token LRU if eviction storms
  are ever observed).

## Fail-closed law (DA-1949)

Missing header → 401. Definitive invalid → 401. No verdict available
(engine unreachable, timeout, protocol violation) → **503**. There is no
path where an unverifiable request is accepted.

## Canonical bootstrap (sdk#220)

`create_authed_workflow_node_app` is the blessed factory wrapping `create_workflow_node_app` +
`NodeAuth.central()`.
Dual-purpose services mount the node under a prefix on their own app via
`mount_workflow_node`; lambda-hosted services dispatch dual events via
`create_workflow_node_lambda_handler` (python-only — parity exception). Layered layout
standard and engine-contract decisions (serverless health, long-run
execution): [`NODE-SERVICE-LAYOUT.md`](NODE-SERVICE-LAYOUT.md). Python and
TypeScript ship the factory + mount in the same change.

## Migrating off the static-key fallback

Central auth no longer accepts static keys. Drop `legacy_key_env_var`
(Python) or `legacyKeyEnvVar` (TypeScript) from the central-auth and bootstrap
calls. The option is still accepted for compatibility; any non-null value
emits `DeprecationWarning` and has no effect.

The separate standalone static-key login is also deprecated. For engine
dispatch, migrate to `NodeAuth.central()` or `create_authed_workflow_node_app`
in Python and `TekkNodeAuth.central()` in TypeScript.

The shared-secret JWT login is deprecated as well: `NodeAuth.jwt()`,
`TekkJwtAuth` and `TekkNodeAuth.jwt()` warn when selected. The engine
dispatches with minted run tokens only, so a node on that login rejects every
dispatch. Migrate as above.

### Offline authenticated probes

Keep central auth on the candidate app. Run the verifier on `127.0.0.1` in
the same container, including under Docker `--network none`, and set
`CWE_API_BASE_URL` to that loopback URL before starting the app. The probe
can mint a short-lived token with a disposable signing key. Only the probe
verifier needs that key; the app validates the token through the ordinary
HTTP protocol. Leave `CANVASTEKK_DEV_MODE` off so the anonymous check still
proves that authentication is enforced.

For example, run this verifier in the probe process, then start or import
the candidate app and send the request under test:

```python
import json
import os
import secrets
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

from canvastekk_workflow_sdk.node_token import mint_node_token, verify_node_token

signing_key = secrets.token_hex(32)

class ProbeVerifier(BaseHTTPRequestHandler):
    def do_POST(self):
        if self.path != "/api/nodes/verify-token":
            self.send_error(404)
            return
        payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        claims = verify_node_token(payload["token"], signing_key)
        verdict = {"valid": False} if claims is None else {
            "valid": True, "run_id": claims.run_id, "node_id": claims.node_id, "exp": claims.exp,
        }
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(verdict).encode())

with ThreadingHTTPServer(("127.0.0.1", 0), ProbeVerifier) as verifier:
    thread = Thread(target=verifier.serve_forever, daemon=True)
    thread.start()
    try:
        os.environ["CWE_API_BASE_URL"] = f"http://127.0.0.1:{verifier.server_port}"
        headers = {"X-API-Key": mint_node_token("image-probe", "example-node", signing_key, 60)}
        # Start the candidate with this environment. Assert /health is 401
        # without headers and 200 with headers, then check app_version.
    finally:
        verifier.shutdown()
        thread.join()
```

The Express SDK uses the same URL and protocol. A Node-only test can serve
the verify endpoint with `node:http` and return a valid verdict only for a
designated fixture token. For a unit test, inject the verifier response at
the HTTP client boundary; make the fixture token valid and an unknown
credential invalid. Keep checks for anonymous 401 and authenticated success.

## Local development, CI, and external authors

- For local checks that exercise authentication, use the
  [offline verifier](#offline-authenticated-probes).
- `CANVASTEKK_DEV_MODE` bypasses all layers as before — never in
  production.
- External node authors use central mode for engine dispatch. Registration stays on per-repo `ctk_`
  keys (CDS-validated) and is unaffected by this contract.

## Upgrade path (documented, deliberately not chosen)

Asymmetric local verification (engine signs with a private key, nodes
verify offline with the public key; revocation via short exp only) would
remove the verify round-trip. Chosen design keeps revocation power
central (verify endpoint sees every token) at the cost of one cached
call per token-minute. Revisit if verify-endpoint load or engine
availability becomes a constraint.
