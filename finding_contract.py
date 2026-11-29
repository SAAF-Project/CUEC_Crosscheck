"""Validate the pinned SAAF finding contract offline, without a model or network.

This is a fixed-schema profile, not a general JSON Schema implementation. Only
the exact reviewed schema and its supported vocabulary may be used. Updating
the schema requires reviewing the validator and tests, then updating its hash.
"""
import datetime
import hashlib
import json
from pathlib import Path
import re

SCHEMA_PATH = Path(__file__).with_name("schemas") / "finding-schema.json"
SCHEMA_SHA256 = "3f471e7efcc10131c4e297ca9ea2ad0752be849e7421a0ce1840faf50977712e"
_KEYWORDS = {"$schema", "$id", "title", "description", "default", "type", "required",
             "properties", "additionalProperties", "pattern", "maxLength", "enum", "items", "format"}


class ContractError(ValueError):
    """The local contract is unavailable or is not the reviewed schema."""


def _check_profile(schema):
    if not isinstance(schema, dict) or set(schema) - _KEYWORDS:
        raise ContractError("unsupported schema vocabulary")
    if schema.get("type") not in {"object", "array", "string", "boolean"}:
        raise ContractError("unsupported schema type")
    if "format" in schema and schema["format"] != "date":
        raise ContractError("unsupported schema format")
    for child in schema.get("properties", {}).values():
        _check_profile(child)
    if "items" in schema:
        _check_profile(schema["items"])


def load_schema():
    try:
        raw = SCHEMA_PATH.read_bytes()
        if hashlib.sha256(raw).hexdigest() != SCHEMA_SHA256:
            raise ContractError("schema differs from the reviewed version")
        schema = json.loads(raw)
        _check_profile(schema)
        return schema
    except (OSError, ValueError, TypeError) as exc:
        raise ContractError("finding contract unavailable or not reviewed") from exc


def _validate(value, schema, path):
    expected = {"object": dict, "array": list, "string": str, "boolean": bool}[schema["type"]]
    if type(value) is not expected:
        return [path + ": expected " + schema["type"]]
    problems = []
    if "enum" in schema and value not in schema["enum"]:
        problems.append(path + ": value outside allowed set")
    if isinstance(value, dict):
        properties = schema.get("properties", {})
        for key in schema.get("required", []):
            if key not in value:
                problems.append(path + "." + key + ": required field missing")
        for key, child in value.items():
            if key in properties:
                problems += _validate(child, properties[key], path + "." + key)
            elif schema.get("additionalProperties") is False:
                problems.append(path + ": unexpected field")
    elif isinstance(value, list):
        for index, child in enumerate(value):
            problems += _validate(child, schema["items"], path + "[%d]" % index)
    elif isinstance(value, str):
        if "maxLength" in schema and len(value) > schema["maxLength"]:
            problems.append(path + ": text exceeds maximum length")
        if "pattern" in schema and re.search(schema["pattern"], value) is None:
            problems.append(path + ": invalid identifier format")
        if schema.get("format") == "date":
            try:
                if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value) is None:
                    raise ValueError("not a full date")
                datetime.date.fromisoformat(value)
            except ValueError:
                problems.append(path + ": invalid YYYY-MM-DD date")
    return problems


def validate_findings(findings):
    """All declared fields are checked; contract failure is never a pass."""
    schema = load_schema()
    if not isinstance(findings, list):
        return ["gap findings: expected an array"]
    problems = []
    for index, finding in enumerate(findings):
        problems += _validate(finding, schema, "gap_findings[%d]" % index)
        if isinstance(finding, dict):
            for field in ("title", "observation", "recommendation"):
                if isinstance(finding.get(field), str) and not finding[field].strip():
                    problems.append("gap_findings[%d].%s: empty draft text" % (index, field))
    return problems
