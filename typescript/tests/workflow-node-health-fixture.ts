// Type fixture (#380): a health-response literal typed `WorkflowNodeHealthResponse` must compile
// without `app_version`, like before the field existed, and with it. Checked by
// `tsc -p tsconfig.tests.json`; vitest does not type-check test files.
import type { WorkflowNodeHealthResponse } from "../src/index.js";

const unconfigured: WorkflowNodeHealthResponse = {
  status: "healthy",
  node_id: "app-version-v1.0.0",
  version: "1.0.0",
  checks: {},
};

const supplied: WorkflowNodeHealthResponse = { ...unconfigured, app_version: "1.19.0" };
const declared: string | undefined = supplied.app_version;
const unset: string | undefined = unconfigured.app_version;

// @ts-expect-error — the status vocabulary is closed
const broken: WorkflowNodeHealthResponse = { ...unconfigured, status: "ok" };

void declared;
void unset;
void broken;
