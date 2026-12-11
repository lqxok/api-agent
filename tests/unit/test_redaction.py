import json

from api_agent.observability.redaction import redact


def test_nested_fields_and_credential_text_are_redacted():
    clean = redact({
        "Authorization": "fixture-header", "nested": [
            {"access_token": "fixture-token", "lookup_id": "safe"},
            "Bearer fixture-bearer", "api_key=fixture-query&other=safe",
            "quoted secret explicit-value",
        ],
    }, secrets=("explicit-value",))
    encoded = json.dumps(clean)
    for value in ("fixture-header", "fixture-token", "fixture-bearer", "fixture-query", "explicit-value"):
        assert value not in encoded
    assert clean["nested"][0]["lookup_id"] == "safe"
