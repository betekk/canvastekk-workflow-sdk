## CanvasTEKK Node Development

This project uses the CanvasTEKK Workflow SDK. When a user asks to create, scaffold, or build a workflow node, follow these routing rules:

### Skill Routing

| User Request Pattern | Skill to Load | When |
|----------------------|---------------|------|
| "Create a workflow node" / "Build a CanvasTEKK node" / "Scaffold a node" / "create a node using FastAPI" | `canvastekk-workflow-sdk-assistant` → `canvastekk-node-patterns` | Assistant first — contract gate + dependency decision; then patterns for the code and test examples |
| "Create a point cloud segmentation node" | `canvastekk-workflow-sdk-assistant` + `canvastekk-node-patterns` | Assistant gates the contract; patterns for the domain example |
| "How do I use InstanceSet/MeasurementSet/PlaneSet?" | `canvastekk-node-patterns` | Load for domain-specific patterns and examples |
| "How do I declare an input?" / input types / `x-allowed` operators / a default that fails at run time | `canvastekk-node-patterns` | "Declaring inputs": the `WorkflowInputBuilder` helpers, the operator table, the default and description rules |
| "Add auth/middleware/webhooks to my node" | `canvastekk-node-patterns` | Load for advanced integration patterns |
| "Review my node" / "Audit my dependencies" / "What changed between versions" / "Am I on the latest SDK" | `canvastekk-workflow-sdk-assistant` | Audit mode — version, deps, change classification, conformance (PASS/FAIL report) |
| Any other "how do I … with the SDK" question | `canvastekk-workflow-sdk-assistant` | Quick reference; loads sibling skills only for depth |

### Node Creation Conventions

When creating CanvasTEKK workflow nodes, always follow these rules:

1. **Use `canvastekk-workflow-sdk` from GitHub Packages or GitHub Releases**: `pip install canvastekk-workflow-sdk --index-url https://USERNAME:TOKEN@pypi.pkg.github.com/betekk/` (requires PAT with `read:packages` scope), OR download the wheel directly from [GitHub Releases](https://github.com/betekk/canvastekk-workflow-sdk/releases)
2. **File fields use `format: "file"` with `type: "string"`**: Never use `format: "binary"` or `type: "object"` on file fields — the SDK's model_validator rejects them
3. **Include `x-accept` and `x-maxSizeBytes`** on every file input field — the SDK auto-validates downloaded files against these constraints
4. **File inputs are auto-downloaded by the SDK**: The SDK downloads presigned URL file inputs to `context.downloads_dir` before calling `execute()`. Node authors receive local file paths, not URLs. Manual download with `httpx.stream()` is only needed for non-file URLs or opt-out scenarios.
5. **Write outputs to `context.output_path(filename)`**: Never hardcode paths; return them as `str(output_path)`
6. **The manifest is both a module-level variable AND the class attribute**: In Python name it `manifest` on both (`manifest = manifest`; `WorkflowNodeBase.__init_subclass__` requires `manifest` and the CLI validates `handler:manifest`); in TypeScript use `static override definition`
7. **Node IDs follow `{name}-v{version}` format**: e.g., `segment-v1.0.0`
8. **Report progress with `context.report_progress()`**: At key stages (process, save)
9. **Always generate Dockerfile + pyproject.toml + tests**: A complete node project includes all four files
10. **Declare every user-filled input with a `WorkflowInputBuilder` helper** (`canvastekk_workflow_sdk.workflow_inputs`): it writes `x-input-type`, `x-allowed` and the standard keywords together, and `description` is required. `FILE`/`FILE_LIST` take no default; pass `nullable=True` for an input that can be empty. `manifest.input_warnings` must be empty and `python -m canvastekk_workflow_sdk validate` prints no `Input '…'` warnings. Adopting the keys changes manifest data: bump the node version
