// Type fixture (#371): a manifest literal typed `WorkflowNodeManifest` must compile without
// `profile`, like before the field existed. Checked by `npm run typecheck:tests`
// (tsconfig.tests.json); vitest does not type-check test files.
import type { WorkflowNodeManifest, WorkflowNodeProfile } from "../src/index.js";

const withoutProfile: WorkflowNodeManifest = {
  slug: "echo",
  version: "1.0.0",
  name: "Echo",
  description: "Returns input unchanged",
  input_schema: { type: "object" },
  output_schema: { type: "object" },
  token_cost: 0,
  default_retry: { max_attempts: 1, initial_delay_ms: 1000, backoff_multiplier: 2, max_delay_ms: 30000 },
  category: "utility",
  timeout_seconds: 30,
  hard_max_runtime_seconds: 7200,
  role: "operation",
  styles: null,
  deprecation: null,
  sdk_version: "0.0.0",
  docs_url: null,
  changelog_url: null,
  contract: null,
  checks: null,
};

const withProfile: WorkflowNodeManifest = { ...withoutProfile, profile: "merge" };
const declared: WorkflowNodeProfile | undefined = withProfile.profile;
const unset: WorkflowNodeProfile | undefined = withoutProfile.profile;

// @ts-expect-error — the profile vocabulary is closed
const unknownProfile: WorkflowNodeManifest = { ...withoutProfile, profile: "judge" };

void declared;
void unset;
void unknownProfile;
