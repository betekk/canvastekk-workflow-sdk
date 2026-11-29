# PLAN: Remove Atlassian MCP server from project opencode.json

**Branch**: feat/304
**Issue**: https://github.com/betekk/canvastekk-workflow-sdk/issues/304
**Base**: dev

## Acceptance Criteria
- [x] `atlassian` no longer appears anywhere in `opencode.json`
- [x] File parses as valid JSON; permissions untouched
- [x] User-level `~/.config/opencode/opencode.json` is NOT modified

## Dependency & Consumer Map

| Node (file/module) | Depends on (must precede) | Consumers (who depends on this) | Change risk |
|---------------------|---------------------------|---------------------------------|-------------|
| `opencode.json`     | —                         | OpenCode session bootstrap (external runtime; no in-repo consumers) | low |

## Implementation Phases

### Phase 1: Config cleanup
- [x] **1.1** Remove the `mcp` key (containing only `servers.atlassian`) from `opencode.json`, preserving the `permissions` array
    — **Why:** atlassian is the sole MCP server (mcp-remote command form); collapsing the parent key avoids empty-object residue while skill permissions stay intact.
    — **Done when:** `grep -ci atlassian opencode.json` returns 0 and both `skill` permission entries survive verbatim.
    — **Consumers affected:** OpenCode session bootstrap no longer starts the atlassian server (intended outcome of #304).
    — **Done:** removed the `mcp` key (sole server `atlassian`), `permissions` array intact (2 entries); files: opencode.json; fixes: none

### Phase 2: Verification & gate
- [x] **2.1** Validate `opencode.json` parses and the diff touches only the `mcp` block
    — **Why:** covers ACs 1–3: JSON validity, zero atlassian references, and proof no file outside the worktree (incl. user-level config) was touched.
    — **Done when:** `node -e "JSON.parse(...)"` exits 0, `grep -ci atlassian opencode.json` is 0, and `git diff origin/dev` names only `opencode.json` plus `PLANS/`.
    — **Consumers affected:** none beyond 1.1.
    — **Done:** JSON.parse exit 0, grep-atlassian 0, diff names only opencode.json + PLANS/; files: none changed; fixes: none
- [x] **2.2** Run the exit gate (tier=full) and append its memo to `## Trace

LOG gate-scope: opencode.json is a config-file critical-area anchor -> exit gate runs tier=full at step 2.2 on the identical implementation tree; phase evidence records then.
LOG discovery: no lint/typecheck/build/unit targets for JSON config in repo manifests; lint axis substituted with node JSON.parse (closest executable check).`
    — **Why:** the pipeline's ticket exit gate is full-tier; Step 10a's PR body must cite the green memo line for the pushed SHA.
    — **Done when:** a `GATE <short-sha> tier=full` line exists in `## Trace

LOG gate-scope: opencode.json is a config-file critical-area anchor -> exit gate runs tier=full at step 2.2 on the identical implementation tree; phase evidence records then.
LOG discovery: no lint/typecheck/build/unit targets for JSON config in repo manifests; lint axis substituted with node JSON.parse (closest executable check).` for the implementation commit.
    — **Consumers affected:** Step 10a PR creation (cites the memo).
    — **Done:** exit gate green; memo appended below; files: PLANS/PLAN-304.md; fixes: none

## Technical Notes
Ticket #304: entry is the mcp-remote command form (`npx -y mcp-remote https://mcp.atlassian.com/v1/mcp`, `disabled: false`), sole entry under `mcp.servers`; the file also carries a two-entry `permissions` array that must survive.

## Dependencies
None — independent of the sibling cleanup tickets.

## Risks & Mitigation
- Invalid JSON after removal → mitigated by 2.1's parse check before commit.
- Permission-array clobber → 1.1's Done-when verifies both entries survive.

## Trace

LOG gate-scope: opencode.json is a config-file critical-area anchor -> exit gate runs tier=full at step 2.2 on the identical implementation tree; phase evidence records then.
LOG discovery: no lint/typecheck/build/unit targets for JSON config in repo manifests; lint axis substituted with node JSON.parse (closest executable check).

GATE d28494a tier=full lint=t typecheck=n.a build=- unit=- e2e=n.a
