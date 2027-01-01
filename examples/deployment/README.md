# Deployment Examples

Reference templates for deploying CanvasTEKK Workflow SDK nodes. These are **not** part of the SDK — they are examples that deployers (DevOps / platform teams) can adapt.

> **Note:** The SDK does not install or manage these manifests. They are provided as starting points only. For SDK documentation, see the [root README](../../README.md).

## Contents

| File | Description |
|------|-------------|
| `kubernetes-node.yaml` | Kubernetes Deployment with health probes, env vars, and volume mounts |

## Usage

Copy the relevant template and adapt values for your environment:

```bash
cp kubernetes-node.yaml my-node-deployment.yaml
# Edit image, env vars, secrets, volumes as needed
kubectl apply -f my-node-deployment.yaml
```

## Environment Variables

These are deployment-level env vars that the **deployer** sets — node authors do not interact with them directly.

### Core

| Variable | Description |
|----------|-------------|
| `CANVASTEKK_OUTPUT_DIR` | Base for `{run_id}/{node_id}/`; defaults to `/tmp`. Set it to a mounted volume to retain outputs. The deployer must clear retained outputs. |
| `CANVASTEKK_NODE_ENV` | Node environment mode (`dev`/`uat`/`production`). |
| `CANVASTEKK_APP_VERSION` | Version of the deployed application (the release tag or build stamp). Served as `app_version` by each node's `GET /health` when set; omitted when unset or blank. |
| `CANVASTEKK_LOG_LEVEL` | SDK log level (`DEBUG`/`INFO`/`WARNING`/`ERROR`/`CRITICAL`). |
| `CANVASTEKK_LOG_FORMAT` | Defaults to human-readable `console`. `text` is a legacy alias; set `json` to opt into one JSON object per line. |

### File retention

- Each HTTP attempt downloads inputs under `downloads/<random token>/`. The
  server removes that folder after execution and uploads finish, then prunes
  empty parents. A timeout returns immediately; cleanup waits for the worker.
  Nodes must use `context.downloads_dir` (Python) or `context.downloadsDir`
  (TypeScript) rather than building the path from the output directory.
- With a custom `CANVASTEKK_OUTPUT_DIR`, deployers clear retained outputs
  whether uploaded or not, including successful unuploaded pass-through files.
  TypeScript uses the same policy on all bases.
- On a base that resolves to `/tmp`, Python still removes the whole node
  folder on normal completion or failure; after a timeout it removes only
  that attempt's downloads. Shared sibling folders and explicit local-runner
  output directories are outside server cleanup.

### Authentication

| Variable | Description |
|----------|-------------|
| `CWE_API_BASE_URL` | Workflow engine URL for [central node-token verification](../../docs/NODE-TOKEN-CONTRACT.md). |
| `CANVASTEKK_KEYCLOAK_SERVER_URL` | Keycloak base URL (e.g., `https://keycloak.example.com`). |
| `CANVASTEKK_KEYCLOAK_REALM` | Keycloak realm name. |
| `CANVASTEKK_KEYCLOAK_AUDIENCE` | Expected `aud` claim in JWT tokens. Optional. |
