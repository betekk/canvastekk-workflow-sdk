"""Loader and validator for the ``model_check.suggestion`` result body (#330).

A ``model_check.suggestion`` result file carries remediation advice for the
failed checks of one check run, grouped by check. The ifc suggestion
validator writes it; the frontend result-file parser and the ifc report
assembler read it. The SDK neither writes nor reads it in a node: it
publishes the body schema so a reader can validate a file against what the
validator writes, the same way it ships the ``model_check.check`` and
``ifc.consolidation`` body schemas.

0.2.0 is the body as shipped. 0.3.0 is additive: it fixes the meaning of
``checks[].check`` (a ``body.checks[].check`` key whose verdict is FAIL in
the advised run, a contract the schema cannot check) and adds the optional
``checks[].requirement`` for the legacy requirement id.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from functools import cache
from importlib import resources
from typing import Any

from jsonschema import Draft7Validator

MODEL_CHECK_SUGGESTION_SCHEMA = "model_check.suggestion"
MODEL_CHECK_SUGGESTION_SCHEMA_VERSION_0_2_0 = "0.2.0"
MODEL_CHECK_SUGGESTION_SCHEMA_VERSION_0_3_0 = "0.3.0"
MODEL_CHECK_SUGGESTION_SCHEMA_VERSIONS = (
    MODEL_CHECK_SUGGESTION_SCHEMA_VERSION_0_2_0,
    MODEL_CHECK_SUGGESTION_SCHEMA_VERSION_0_3_0,
)
# The default is the latest version: every 0.2.0 body is a 0.3.0 body, so the default never
# refuses a shipped file, while a 0.2.0 default would refuse ``requirement``.
MODEL_CHECK_SUGGESTION_SCHEMA_VERSION = MODEL_CHECK_SUGGESTION_SCHEMA_VERSION_0_3_0


class ModelCheckSuggestionError(ValueError):
    """The ``model_check.suggestion`` body or version is not valid."""


@cache
def load_model_check_suggestion_schema(
    version: str = MODEL_CHECK_SUGGESTION_SCHEMA_VERSION,
) -> dict[str, Any]:
    """Return a shipped ``model_check.suggestion`` schema; never substitute another version.

    Raises:
        ModelCheckSuggestionError: If the version has no packaged schema resource.
    """
    if version not in MODEL_CHECK_SUGGESTION_SCHEMA_VERSIONS:
        raise ModelCheckSuggestionError(f"Unsupported model_check.suggestion body version {version!r}")
    root = resources.files("canvastekk_workflow_sdk").joinpath(
        "data", "schemas", "result-body", MODEL_CHECK_SUGGESTION_SCHEMA
    )
    try:
        return json.loads(root.joinpath(f"{version}.json").read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ModelCheckSuggestionError(f"Unsupported model_check.suggestion body version {version!r}") from exc


@cache
def _validator(version: str) -> Draft7Validator:
    return Draft7Validator(load_model_check_suggestion_schema(version))


def validate_model_check_suggestion_body(
    body: Mapping[str, Any], version: str = MODEL_CHECK_SUGGESTION_SCHEMA_VERSION
) -> None:
    """Check a body against its schema and name the first problem found.

    The schema states every rule the SDK can check. That ``checks[].check``
    names a failed check of the advised run (0.3.0) is a contract with the
    producer, not something this validator can see.

    Raises:
        ModelCheckSuggestionError: Naming the first problem found, by path.
    """
    errors = sorted(_validator(version).iter_errors(body), key=lambda e: list(e.absolute_path))
    if errors:
        first = errors[0]
        where = "/".join(str(p) for p in first.absolute_path) or "(root)"
        raise ModelCheckSuggestionError(f"model_check.suggestion body is invalid at {where}: {first.message}")


__all__ = [
    "MODEL_CHECK_SUGGESTION_SCHEMA",
    "MODEL_CHECK_SUGGESTION_SCHEMA_VERSION",
    "MODEL_CHECK_SUGGESTION_SCHEMA_VERSION_0_2_0",
    "MODEL_CHECK_SUGGESTION_SCHEMA_VERSION_0_3_0",
    "MODEL_CHECK_SUGGESTION_SCHEMA_VERSIONS",
    "ModelCheckSuggestionError",
    "load_model_check_suggestion_schema",
    "validate_model_check_suggestion_body",
]
