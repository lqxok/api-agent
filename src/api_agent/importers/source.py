"""Choose a supported spec format before applying the common security policy."""

from dataclasses import replace
from typing import Any

from api_agent.execution.security import URLPolicy
from api_agent.importers.openapi import fingerprint, prepare_source
from api_agent.importers.swagger2 import convert_swagger2
from api_agent.registry.models import Source


async def prepare_document(
    spec: dict[str, Any], source_id: str, policy: URLPolicy, **options: Any,
) -> Source:
    """Prepare OpenAPI 3.x or translate a Swagger 2.0 document before discovery."""
    if spec.get("swagger") != "2.0":
        return await prepare_source(spec, source_id, policy, **options)
    converted = await prepare_source(convert_swagger2(spec), source_id, policy, **options)
    original_hash = fingerprint(spec)
    return replace(
        converted, document_hash=original_hash,
        revision=fingerprint({"converted": converted.revision, "original": original_hash}),
        warnings=("Swagger 2.0 converted using the JSON-only adapter.",),
    )
