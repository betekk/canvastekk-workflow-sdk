"""
Node Definition Models

These models define what a node is and how it should behave.
Every compliant node must provide a WorkflowNodeManifest.
"""

from __future__ import annotations

import enum
import json
import re
import warnings
from collections.abc import Callable, Mapping
from datetime import date
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

from pydantic import BaseModel, Field, PrivateAttr, computed_field, field_validator, model_serializer, model_validator

from canvastekk_workflow_sdk._version import __version__ as _sdk_version_stamp
from canvastekk_workflow_sdk.check_verdict import CheckSpec, marked_inputs, verdict_mark_errors
from canvastekk_workflow_sdk.exceptions import WorkflowNodeManifestValidationError
from canvastekk_workflow_sdk.result_file import RESULT_FILE_OUTPUT_FIELD, result_file_declaration_errors
from canvastekk_workflow_sdk.workflow_inputs import WorkflowInputWarning, workflow_input_warnings


def _stamped_sdk_version() -> str:
    """DA-3359 stamp factory — the installed SDK version (version leaf module)."""
    return _sdk_version_stamp


warnings.filterwarnings("default", category=DeprecationWarning, module=r"canvastekk_workflow_sdk\.workflow_node_manifest")

if TYPE_CHECKING:
    from canvastekk_workflow_sdk.workflow_node_registry import InvokeType

_SLUG_PATTERN = re.compile(r"^[a-z]([a-z0-9-]*[a-z0-9])?$")
_SEMVER_PATTERN = re.compile(r"^(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)$")

# Envelope-reserved output names (#257): the node protocol returns these on
# the NodeExecutionResponse envelope, never inside ``outputs`` — an
# ``output_schema`` requiring them can never be satisfied by a passing run.
ENVELOPE_RESERVED_OUTPUT_FIELDS = frozenset({"error", "error_type", "error_code"})


_LEGACY_DEPRECATION_MSG = (
    "NodeDefinition legacy construction (name=<slug>, title=<display>) is deprecated; "
    "use slug=<id> and name=<display>. The legacy mapping keeps working but will be removed "
    "in a future major version."
)

# fmt: off
WorkflowNodeColorPreset = Literal[
    "purple", "red", "gray", "cyan", "emerald", "orange", "amber",
    "sky", "violet", "teal", "indigo", "slate", "blue", "green",
    "pink", "yellow", "rose", "lime", "fuchsia",
    "emerald-light", "indigo-light", "slate-light",
    "red-dark", "sky-dark", "teal-dark", "emerald-dark",
]
"""Color preset for the node header gradient.

Pick a preset name and the frontend maps it to the correct Tailwind gradient.
Use the standard variant (e.g. ``"emerald"``) unless you need to distinguish
nodes within the same category, in which case use ``-light`` or ``-dark``.
"""
# fmt: on

WorkflowNodeProfile = Literal["check", "analysis", "merge", "advisory", "transform", "transfer"]
"""What kind of building block a node is (#371), declared as the manifest's optional ``profile``.

Separate from :class:`WorkflowNodeRole` (the graph role), from ``category`` (a display
grouping) and from result-schema labels. The same vocabulary in the TypeScript SDK is
``WorkflowNodeProfileSchema``.
"""


def _is_file_schema(schema: dict[str, Any]) -> bool:
    if schema.get("format") == "file":
        return True
    return (
        schema.get("type") == "array"
        and isinstance(schema.get("items"), dict)
        and schema["items"].get("format") == "file"
    )


def _node_profile_problems(
    profile: str,
    input_schema: Mapping[str, Any],
    output_schema: Mapping[str, Any],
    checks: Mapping[str, Any] | None,
) -> list[str]:
    """Return the rules a declared node profile breaks (empty = fine; #371, design §10.1).

    Only what a manifest can show is checked. Running alone from user-level
    inputs, self-describing outputs and the other behaviour rules of the design
    are proven by the node repository, not here.

    Args:
        profile: The declared profile.
        input_schema: The node's input JSON Schema.
        output_schema: The node's output JSON Schema.
        checks: The manifest ``checks`` map, or None.

    Returns:
        Human-readable problems.
    """
    output_properties = output_schema.get("properties")
    writes_result_file = isinstance(output_properties, Mapping) and RESULT_FILE_OUTPUT_FIELD in output_properties
    marked = bool(marked_inputs(input_schema))
    problems: list[str] = []
    if profile in ("check", "advisory") and not writes_result_file:
        problems.append("needs a 'result_file' output")
    if profile == "check" and not checks:
        problems.append("needs a non-empty 'checks' map")
    if profile == "analysis" and marked:
        problems.append("must not carry x-verdict marks")
    if profile == "analysis" and writes_result_file:
        problems.append("must not declare a 'result_file' output")
    if profile in ("merge", "advisory"):
        judging = [name for name, present in (("x-verdict marks", marked), ("a 'checks' map", bool(checks))) if present]
        if judging:
            problems.append(f"must not judge (found {' and '.join(judging)})")
    return problems


class WorkflowNodeStyles(BaseModel):
    """Presentation metadata consumed by the frontend."""

    icon: str | None = Field(
        default=None,
        description="Lucide icon name in PascalCase (e.g. 'Brain', 'GitBranch'). "
        "Any icon from the full Lucide set (1500+) is supported via dynamic imports. "
        "See https://lucide.dev/icons for the full list. "
        "Unknown names fall back to 'Box'.",
    )
    color: WorkflowNodeColorPreset | None = Field(
        default=None,
        description="Color preset for the node header gradient. "
        "See WorkflowNodeColorPreset type for all options (e.g. 'emerald', 'indigo-light').",
    )


class WorkflowNodeRetryConfig(BaseModel):
    """Retry configuration for node execution."""

    max_attempts: int = Field(
        default=1,
        ge=1,
        description="Total attempts (1 = no retry, 3 = 1 initial + 2 retries)",
    )
    initial_delay_ms: int = Field(
        default=1000,
        ge=0,
        description="Delay before first retry in milliseconds",
    )
    backoff_multiplier: float = Field(
        default=2.0,
        ge=1.0,
        description="Multiplier for exponential backoff",
    )
    max_delay_ms: int = Field(
        default=30000,
        ge=0,
        description="Maximum delay between retries in milliseconds",
    )


class WorkflowNodeRole(str, enum.Enum):  # noqa: UP042
    """Node role in the workflow system.

    Values:
        START: Workflow entry point.
        END: Workflow exit point.
        ERROR_GATE: Error handling node.
        OPERATION: Regular processing node.
    """

    START = "start"
    END = "end"
    ERROR_GATE = "error_gate"
    OPERATION = "operation"


class WorkflowNodeDeprecationInfo(BaseModel):
    """Advisory deprecation metadata for a node manifest.

    This is a *migration* signal, orthogonal to ``node_status`` (which is the
    operational routing lever — ``active | inactive | dead``). A deprecated node
    stays ``active`` until it is retired; ``deprecation`` only tells
    workflow-definition authors to move off the node. Mirrors RFC 9745
    (Deprecation) / RFC 8594 (Sunset) semantics at the data-model level.
    """

    deprecated_at: date | None = Field(
        default=None,
        description="Date deprecation took effect (RFC 9745 Deprecation). "
        "None = deprecated but the start date is unknown/not recorded.",
    )
    sunset_date: date | None = Field(
        default=None,
        description="Planned removal date (RFC 8594 Sunset). None = deprecated but no firm removal date yet.",
    )
    replacement_slug: str | None = Field(
        default=None,
        description="Slug of the node that replaces this one, if any. "
        "The engine resolves the slug to the node registry record.",
    )
    migration_url: str | None = Field(
        default=None,
        description="URL to migration documentation (RFC 9745 §3 "
        'Link rel="deprecation" / RFC 8594 §6 Link rel="sunset").',
    )
    notice: str = Field(
        description="Human-readable deprecation notice shown to workflow-definition authors.",
    )

    @model_validator(mode="after")
    def _validate_sunset_after_deprecation(self) -> WorkflowNodeDeprecationInfo:
        """Require ``sunset_date`` to fall on/after ``deprecated_at`` (DA-2305).

        Raises:
            ValueError: When both dates are set and the sunset precedes the
                deprecation start.
        """
        if self.sunset_date is not None and self.deprecated_at is not None and self.sunset_date < self.deprecated_at:
            raise ValueError(
                f"WorkflowNodeDeprecationInfo sunset_date {self.sunset_date} is before deprecated_at {self.deprecated_at}"
            )
        return self


CONTRACT_ROUTE_VOCABULARY: frozenset[str] = frozenset(
    {"/execute", "/health", "/manifest", "/hook", "/metrics", "/live", "/ready", "/openapi"}
)

MINIMUM_CONTRACT_ROUTES: frozenset[str] = frozenset({"/execute", "/health", "/manifest"})

WORKFLOW_NODE_MANIFEST_CONTRACT_ROUTES: tuple[str, ...] = (
    "/execute",
    "/health",
    "/manifest",
    "/hook",
    "/metrics",
    "/live",
    "/ready",
)


class WorkflowNodeContractCapabilities(BaseModel):
    """Optional execution capabilities a node declares (D10 declares, #111 implements)."""

    dry_run: bool = Field(
        default=False,
        description="The node accepts dry_run=true on /execute: full input "
        "validation, zero side effects, token_cost 0, ids namespaced dryrun-*. "
        "Semantics land in #111; this flag is the declaration the engine "
        "pre-flight (#662) and verifier (#112) key off.",
    )


class WorkflowNodeManifestContract(BaseModel):
    """How a node serves: transport, routes, capabilities, document dialect.

    The declared contract is ADVISORY until the engine's registration gate
    (#658) probes the live node — declaration never substitutes for
    verification. SDK-served nodes get the effective default stamped by the
    adapters (``effective_contract``); self-hosted authors declare what they
    actually serve.
    """

    transport: Literal["http"] = Field(
        default="http",
        description="Serving transport. Only HTTP today (D8); the vocabulary widens when a second transport earns it.",
    )
    routes: list[str] = Field(
        description="Route paths the node serves. Closed vocabulary: "
        f"{sorted(CONTRACT_ROUTE_VOCABULARY)}. Must include the minimum set "
        f"{sorted(MINIMUM_CONTRACT_ROUTES)}.",
    )
    capabilities: WorkflowNodeContractCapabilities = Field(
        default_factory=WorkflowNodeContractCapabilities,
        description="Declared execution capabilities (dry_run).",
    )
    openapi: Literal["3.2"] = Field(
        default="3.2",
        description="OpenAPI dialect the node's interface documents target "
        "(emission lands in #113; this is the manifest's dialect stamp).",
    )

    @model_validator(mode="after")
    def _validate_routes(self) -> WorkflowNodeManifestContract:
        """Closed vocabulary, minimum set, no duplicates — named errors (AC2)."""
        seen: set[str] = set()
        for route in self.routes:
            if route not in CONTRACT_ROUTE_VOCABULARY:
                raise ValueError(
                    f"WorkflowNodeManifestContract.routes: '{route}' is outside the closed vocabulary "
                    f"{sorted(CONTRACT_ROUTE_VOCABULARY)}"
                )
            if route in seen:
                raise ValueError(f"WorkflowNodeManifestContract.routes: duplicate route '{route}'")
            seen.add(route)
        missing = MINIMUM_CONTRACT_ROUTES - seen
        if missing:
            raise ValueError(
                f"WorkflowNodeManifestContract.routes: missing required route(s) {sorted(missing)} "
                "(every conforming node serves /execute, /health, /manifest)"
            )
        return self


class WorkflowNodeManifest(BaseModel):
    """
    Standard definition that every node must provide.

    This is the SDK's registry-level node type definition. In the engine's
    terminology, it maps to a ``WorkflowNode`` (the registered node type in
    the node registry), **not** a ``WorkflowDefinitionNode`` (which represents
    a node instance within a specific workflow definition).

    Returned by the /manifest endpoint and used by:
    - Registry to store node metadata (via ``register_workflow_node()``)
    - Frontend to render properties panel from input_schema
    - Orchestrator to validate inputs before execution

    Versioning:
        The ``version`` field is a semantic version string (e.g., ``"1.2.0"``)
        that is validated against the semver pattern (X.Y.Z) at definition time.
        The engine uses this version directly for registry storage and enforces
        immutability: re-registering with the same version and changed data
        is rejected — node authors must bump the version for schema changes.
    """

    slug: str = Field(description="Slug for routing and identity (e.g., 'segmentation')")
    version: str = Field(
        description="Semantic version string (e.g., '1.2.0'). Must follow X.Y.Z format. "
        "The engine uses this version directly. Re-registering with the same version "
        "and changed data is rejected — bump the version for any schema changes."
    )
    name: str = Field(description="Human-readable display name (e.g., 'Point Cloud Segmentation')")
    description: str = Field(description="What this node does")

    input_schema: dict[str, Any] = Field(
        description="JSON Schema for expected inputs",
    )
    output_schema: dict[str, Any] = Field(
        description="JSON Schema for expected outputs",
    )

    token_cost: float = Field(
        default=0.0,
        ge=0.0,
        description="Cost per execution (0.0 for free nodes)",
    )

    default_retry: WorkflowNodeRetryConfig = Field(
        default_factory=WorkflowNodeRetryConfig,
        description="Default retry policy for this node type",
    )

    category: str = Field(
        default="utility",
        description="Engine-accepted category: control, utility, io, conversion, measurement, geometry, inspection, ai, custom.",
    )
    timeout_seconds: int = Field(
        default=30,
        ge=1,
        description="Maximum execution time in seconds",
    )
    hard_max_runtime_seconds: int = Field(
        default=7200,
        ge=1,
        description=(
            "Host-enforced runtime ceiling bounding timeout_seconds. Hosts enforce "
            "min(timeout_seconds, hard_max_runtime_seconds); a declared budget above "
            "the ceiling fails registration unless the node explicitly overrides the "
            "ceiling. Default: 7200 (2 hours). Host-side contract — not sent in the "
            "engine registration request."
        ),
    )
    role: WorkflowNodeRole = Field(
        default=WorkflowNodeRole.OPERATION,
        description="Node role in the workflow system",
    )

    styles: WorkflowNodeStyles | None = Field(
        default=None,
        description="Icon and color for the workflow builder UI",
    )

    deprecation: WorkflowNodeDeprecationInfo | None = Field(
        default=None,
        description="If set, this node is deprecated. Surfaced to workflow-definition "
        "authors as a migration signal; orthogonal to node_status (a deprecated node "
        "stays active until retired).",
    )

    checks: dict[str, CheckSpec] | None = Field(
        default=None,
        description="Check nodes only (#283): one entry per check key the node judges — label, unit, "
        "resolution and optional statement templates. Inputs marked with x-verdict name these keys. "
        "Omitted entirely when unset (legacy-identical serialization).",
    )

    _sdk_version: str = PrivateAttr(default_factory=lambda: _stamped_sdk_version())

    @computed_field  # type: ignore[prop-decorator]
    @property
    def sdk_version(self) -> str:
        """Stamped SDK provenance (DA-3359): auto-filled from the installed
        SDK version, read-only. Exported in register payload constraints as
        the sole version key (the legacy ``minimum_sdk_version`` dual-write
        and manifest range fields were removed in #123/D16 — versions are
        provenance, never admission gates)."""
        return self._sdk_version

    @property
    def effective_runtime_seconds(self) -> int:
        """Runtime bound every HOST enforces: the declared budget capped by
        the hard ceiling. Hosts (inline ``app.py`` wait, external task
        runners) must derive their runtime bound from this, never from the
        raw ``timeout_seconds``. Internal SDK deadlines (e.g. the
        cooperative download deadline) transition to this bound with
        #3498."""
        return min(self.timeout_seconds, self.hard_max_runtime_seconds)

    @property
    def effective_contract(self) -> WorkflowNodeManifestContract:
        """The contract this node serves: declared, or the SDK-served default.

        D8/#110: a plain derived property (not a computed field — derived
        bounds never serialize as authored data, per the
        effective_runtime_seconds precedent). The SDK adapters mount exactly
        ``WORKFLOW_NODE_MANIFEST_CONTRACT_ROUTES``, so when the author declares nothing
        the adapter-served truth IS that default. A declared subset wins:
        the author said what they serve.
        """
        if self.contract is not None:
            return self.contract
        return WorkflowNodeManifestContract(routes=list(WORKFLOW_NODE_MANIFEST_CONTRACT_ROUTES))

    docs_url: str | None = Field(
        default=None,
        description="HTTP(S) URL to this node's documentation.",
    )
    changelog_url: str | None = Field(
        default=None,
        description="HTTP(S) URL to this node's changelog.",
    )

    contract: WorkflowNodeManifestContract | None = Field(
        default=None,
        description="Serving contract: transport, routes (closed vocabulary, "
        "minimum /execute + /health + /manifest), capabilities, openapi "
        "dialect. Advisory until the engine gate probes the live node. "
        "Omitted entirely when unset (legacy-identical serialization).",
    )
    profile: WorkflowNodeProfile | None = Field(
        default=None,
        description="What kind of building block the node is (#371): check, analysis, merge, advisory, "
        "transform or transfer. Its must and must-not rules are validated when the manifest is built. "
        "Omitted entirely when unset (legacy-identical serialization).",
    )

    @model_serializer(mode="wrap")
    def _drop_optional_when_none(self, handler: Callable[[WorkflowNodeManifest], dict[str, Any]]) -> dict[str, Any]:
        """Serialize the manifest, omitting optional keys when they are None.

        Covers ``deprecation`` plus the optional fields
        (``docs_url``/``changelog_url``). Nodes that do not set them serialize
        byte-identically to the pre-DA-1955 shape, which protects the
        ``/manifest`` endpoint and contract/stability consumers that compare
        serialized output. Covers every instance-serialization path
        (``to_dict`` / ``model_dump``); does not affect ``model_json_schema``.
        """
        data = handler(self)
        for optional_key in (
            "deprecation",
            "docs_url",
            "changelog_url",
            "contract",
            "checks",
            "profile",
        ):
            if data.get(optional_key) is None:
                data.pop(optional_key, None)
        return data

    @computed_field  # type: ignore[misc]
    @property
    def id(self) -> str:
        """Return the node identifier in the format 'slug-vversion'."""
        return f"{self.slug}-v{self.version}"

    @model_validator(mode="before")
    @classmethod
    def _map_legacy_vocabulary(cls, data: Any) -> Any:
        """Resolve the legacy ``name``/``title`` construction vocabulary (DA-2627).

        The manifest's identity field is ``slug`` and its display field is ``name``.
        Because ``name`` changed meaning, compatibility is resolved here — at
        construction, deterministically — never on the wire:

        - ``slug`` absent AND both ``name`` and ``title`` present (legacy call):
          ``slug = name``, display ``name = title``, with a DeprecationWarning.
        - ``name`` only (no ``slug``, no ``title``): error — ambiguous in both
          vocabularies; the message disambiguates.
        - ``slug`` present AND ``title`` present: ``title`` is ignored with a
          warning (display comes from ``name``).
        - A ``slug ?? name`` fallback is deliberately NOT implemented: it would
          silently map a lowercase display name into identity.

        Raises:
            ValueError: On the ambiguous name-only construction.
        """
        if not isinstance(data, dict):
            return data

        has_slug = "slug" in data
        has_name = "name" in data
        has_title = "title" in data

        if not has_slug and has_name and has_title:
            warnings.warn(
                _LEGACY_DEPRECATION_MSG,
                DeprecationWarning,
                stacklevel=2,
            )
            data = dict(data)
            data["slug"] = data.pop("name")
            data["name"] = data.pop("title")
        elif not has_slug and has_name and not has_title:
            raise ValueError(
                f"Node manifest received name={data['name']!r} without slug or title — ambiguous. "
                "Identity goes in slug=; display goes in name=. "
                "(Legacy name=<slug>+title=<display> construction still works.)"
            )
        elif has_slug and has_title:
            warnings.warn(
                "NodeDefinition received both slug= and title=; title is ignored (display name comes from name=).",
                DeprecationWarning,
                stacklevel=2,
            )
            data = dict(data)
            data.pop("title", None)

        return data

    @field_validator("slug")
    @classmethod
    def _validate_slug(cls, v: str) -> str:
        if not _SLUG_PATTERN.fullmatch(v):
            raise ValueError(
                f"Node slug must be a lowercase slug (alphanumeric and hyphens only, no leading/trailing hyphens). Got: '{v}'"
            )
        return v

    @field_validator("version")
    @classmethod
    def _validate_version(cls, v: str) -> str:
        if not _SEMVER_PATTERN.fullmatch(v):
            raise ValueError(f"Node version must be semantic version (X.Y.Z). Got: '{v}'")
        return v

    @field_validator("docs_url", "changelog_url")
    @classmethod
    def _validate_http_urls(cls, v: str | None) -> str | None:
        if v is None:
            return v
        if not (v.startswith("http://") or v.startswith("https://")):
            raise ValueError(f"URL must use http(s) scheme. Got: '{v}'")
        return v

    @property
    def input_warnings(self) -> list[WorkflowInputWarning]:
        """Problems with the declared inputs (#357): a missing or mismatching ``x-input-type``,
        ``x-allowed`` that disagrees with the standard keywords, a missing ``description`` or
        an invalid ``default``.

        Read-only and derived. A plain property on purpose, never a computed field, so it
        stays out of ``model_dump``, the ``/manifest`` endpoint and the registration payload.
        Never raises: SDK 1.x warns, it does not reject, so registration and
        ``model_validate`` behave exactly as before.
        """
        return workflow_input_warnings(self.input_schema)

    @property
    def file_input_fields(self) -> list[str]:
        """Return list of input field names that accept file uploads.

        A field is considered a file input if it has `format: "file"` in the input_schema properties.
        """
        properties = self.input_schema.get("properties", {})
        return [name for name, schema in properties.items() if _is_file_schema(schema)]

    @property
    def has_file_inputs(self) -> bool:
        """Return True if any input field accepts file uploads."""
        return len(self.file_input_fields) > 0

    @property
    def file_output_fields(self) -> list[str]:
        """Return list of output field names that produce files.

        A field is considered a file output if it has `format: "file"` in the output_schema properties.
        """
        properties = self.output_schema.get("properties", {})
        return [name for name, schema in properties.items() if _is_file_schema(schema)]

    def validate_file_input(self, field_name: str, file_path: Path) -> None:
        """Validate a downloaded file against x-* extensions on the schema.

        Call this after downloading a file input to validate constraints.

        Args:
            field_name: Name of the input field in input_schema.
            file_path: Path to the downloaded file.

        Raises:
            WorkflowNodeManifestValidationError: If the file fails validation.
        """
        properties = self.input_schema.get("properties", {})
        schema = properties.get(field_name, {})
        if schema.get("type") == "array":
            schema = schema.get("items", {})

        x_accept = schema.get("x-accept")
        if x_accept and file_path.suffix:
            if file_path.suffix.lower() not in [ext.lower() for ext in x_accept]:
                raise WorkflowNodeManifestValidationError(
                    f"File extension '{file_path.suffix}' is not allowed for field '{field_name}'. "
                    f"Allowed extensions: {x_accept}"
                )

        x_max_size = schema.get("x-maxSizeBytes")
        if x_max_size is not None:
            file_size = file_path.stat().st_size
            if file_size > x_max_size:
                raise WorkflowNodeManifestValidationError(
                    f"File size ({file_size} bytes) exceeds maximum size ({x_max_size} bytes) for field '{field_name}'"
                )

    @model_validator(mode="after")
    def _validate_file_field_formats(self) -> WorkflowNodeManifest:
        """Validate that file fields use format: "file" and type: "string"."""
        schemas_to_check = [
            ("input_schema", self.input_schema),
            ("output_schema", self.output_schema),
        ]

        for schema_name, schema in schemas_to_check:
            properties = schema.get("properties", {})
            for name, prop_schema in properties.items():
                field_format = prop_schema.get("format")
                field_type = prop_schema.get("type")

                if field_format == "binary":
                    raise ValueError(
                        f"Field '{name}' uses format 'binary' which is no longer supported. "
                        f"Use format 'file' instead. (See DA-894 migration guide.)"
                    )

                items = prop_schema.get("items")
                if field_type == "array" and isinstance(items, dict) and items.get("format") == "file":
                    if items.get("type") not in (None, "string"):
                        raise ValueError(
                            f"Field '{name}' is an array whose items have format 'file' "
                            f"but items type is '{items.get('type')}' (expected 'string')."
                        )
                if field_format == "file" and field_type != "string":
                    raise ValueError(
                        f"Field '{name}' has format 'file' but type is '{field_type}'. "
                        f"File fields must have type 'string'."
                    )

            # Result-file convention (#278): `result_file` is a reserved single
            # JSON file output carrying the x-result-file marker.
            problems = result_file_declaration_errors(properties, schema_name=schema_name)
            if problems:
                raise ValueError(" ".join(problems))

        return self

    @model_validator(mode="after")
    def _validate_profile(self) -> WorkflowNodeManifest:
        """Enforce the declared ``profile``'s must and must-not rules (#371).

        Fires only when a profile is declared, so every existing manifest
        validates exactly as before. Runs before the verdict-mark validator so
        a marked input on an ``analysis`` node is reported as the profile
        problem it is.

        Raises:
            ValueError: One message naming the profile and every broken rule.
        """
        if self.profile is None:
            return self
        problems = _node_profile_problems(self.profile, self.input_schema, self.output_schema, self.checks)
        if problems:
            raise ValueError(f"Node profile '{self.profile}' is invalid: " + "; ".join(problems))
        return self

    @model_validator(mode="after")
    def _validate_verdict_marks(self) -> WorkflowNodeManifest:
        """Validate ``x-verdict`` marks against the ``checks`` map (#283, D85/D88).

        Fires only when a mark or a ``checks`` map exists, so existing
        manifests are untouched.

        Raises:
            ValueError: One message listing every problem.
        """
        if not self.checks and not marked_inputs(self.input_schema):
            return self
        problems = verdict_mark_errors(self.input_schema, self.checks)
        if problems:
            raise ValueError("Invalid verdict marks: " + " ".join(problems) + " See docs/CHECK-VERDICT.md.")
        return self

    @model_validator(mode="after")
    def _validate_output_schema_required_fields(self) -> WorkflowNodeManifest:
        """Reject envelope-reserved fields required in ``output_schema`` (#257).

        ``outputs`` is populated only on ``status="pass"`` and is validated
        against ``output_schema``; ``error`` / ``error_type`` / ``error_code``
        travel on the response envelope. A schema requiring an envelope field
        can never be satisfied by a passing run, so construction fails here
        (definition time — node authors see it at app startup / CLI validate,
        and such manifests can no longer reach the registry). Optional
        properties with these names remain legal: e.g. the check-node
        contract's nullable ``error`` property, which the engine's
        ErrorOutputNode error-append rewrite populates.

        Raises:
            ValueError: When ``output_schema["required"]`` lists an
                envelope-reserved field.
        """
        required = self.output_schema.get("required")
        if isinstance(required, list):
            offending = sorted(set(required) & ENVELOPE_RESERVED_OUTPUT_FIELDS)
            if offending:
                raise ValueError(
                    f"output_schema must not list envelope field(s) {offending} in 'required' — "
                    "the node protocol returns error/error_type/error_code on the response "
                    "envelope, never in outputs; remove them from 'required' (optional "
                    "properties are fine). See docs/EXTERNAL-AUTHOR-GUIDE.md (#257)"
                )
        return self

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for JSON serialization."""
        return self.model_dump(mode="json")

    def to_openapi(self) -> dict[str, Any]:
        """Emit an OpenAPI 3.2.0 document describing this node's HTTP interface.

        The manifest is the contract of record (see docs/EXTERNAL-AUTHOR-GUIDE.md
        "OpenAPI reconciliation"): gateways and the engine read THIS document,
        not a framework-served one. Operations are derived per contract-route
        family — presence-level detail by design; framework introspection is
        the served doc's job, not the manifest's.
        """
        contract = self.effective_contract
        paths: dict[str, Any] = {}
        for route in contract.routes:
            if route == "/execute":
                paths[route] = {
                    "post": {
                        "summary": f"Execute {self.name}",
                        "requestBody": {
                            "required": True,
                            "content": {"application/json": {"schema": self.input_schema}},
                        },
                        "responses": {
                            "200": {
                                "description": "Execution result",
                                "content": {"application/json": {"schema": self.output_schema}},
                            },
                            "422": {"description": "Input validation failure"},
                        },
                    }
                }
            elif route == "/manifest":
                paths[route] = {
                    "get": {
                        "summary": f"Manifest for {self.name}",
                        "responses": {"200": {"description": "This node's WorkflowNodeManifest"}},
                    }
                }
            elif route == "/hook":
                paths[route] = {
                    "post": {
                        "summary": f"POST {route} ({self.name})",
                        "responses": {"200": {"description": "Accepted"}},
                    }
                }
            else:
                paths[route] = {
                    "get": {
                        "summary": f"GET {route} ({self.name})",
                        "responses": {"200": {"description": "OK"}},
                    }
                }
        return {
            "openapi": "3.2.0",
            "info": {
                "title": self.name,
                "version": self.version,
                "description": self.description,
            },
            "paths": paths,
        }


def export_workflow_node_manifest(
    definition: WorkflowNodeManifest,
    output_path: str | Path,
    *,
    invoke_type: InvokeType = "http",
    invoke_url: str | None = None,
    node_status: str = "active",
    tags: list[str] | None = None,
    styles: dict[str, Any] | None = None,
    constraints: dict[str, Any] | None = None,
) -> Path:
    """
    Export a WorkflowNodeManifest as a full node-manifest JSON file.

    DA-1955: the output is the FULL manifest shape (includes ``node_role``,
    ``retry``, ``node_status``) consumed by the node's ``/manifest``
    endpoint and the engine's SDKNodeDefinition model. It is NOT a valid
    body for ``POST /api/workflows/nodes/`` (that request schema is
    ``extra="forbid"`` without those fields) — use ``register_workflow_node()`` for the
    HTTP registration path, which emits the aligned payload. ``deprecation``
    is the one overlap: it is an accepted engine register field (DA-2305) and
    is emitted by ``build_workflow_node_registry_payload`` itself, so it needs no re-adding
    here.

    Maps SDK WorkflowNodeManifest fields to the registry schema and writes the result
    as a clean JSON file.

    Field mapping:
        WorkflowNodeManifest.name (display) -> label
        WorkflowNodeManifest.slug -> registry identity (via build_workflow_node_registry_payload)
        WorkflowNodeManifest.default_retry -> retry
        WorkflowNodeManifest.id (computed, slug-derived) -> intentionally omitted; registry derives its own identifier
        WorkflowNodeManifest.version -> included as the node's semantic version; same version + changed data is rejected by the engine

    Args:
        definition: The SDK WorkflowNodeManifest to export.
        output_path: File path to write the JSON output.
        invoke_type: Invocation type (http, sagemaker, in-process) —
            "lambda" is rejected (#131: not platform policy; use "http"
            with a Function URL / gateway).
        invoke_url: URL/ARN for invoking the node. None for in-process nodes.
        node_status: Registry status (active, inactive, dead).
        tags: Searchable tags for the registry.
        styles: Presentation metadata (icon, color). Overrides definition.styles if provided.
        constraints: Resource/compatibility constraints (placeholder).

    Returns:
        The resolved Path where the file was written.
    """
    from canvastekk_workflow_sdk.workflow_node_registry import build_workflow_node_registry_payload

    output_path = Path(output_path)

    registry_dict = build_workflow_node_registry_payload(
        definition,
        invoke_type=invoke_type,
        invoke_url=invoke_url,
        tags=tags,
        constraints=constraints,
        node_status=node_status,
    )

    registry_dict["node_role"] = definition.role.value
    registry_dict["retry"] = definition.default_retry.model_dump(mode="json")
    registry_dict["node_status"] = node_status
    registry_dict["hard_max_runtime_seconds"] = definition.hard_max_runtime_seconds

    if styles is not None:
        registry_dict["styles"] = styles

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(registry_dict, indent=2) + "\n")
    return output_path
