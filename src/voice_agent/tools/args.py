"""Small JSON-schema subset validator for tool arguments.

Supports exactly what the tool schemas need: object/string/integer/number/
boolean/array types, required, additionalProperties: false, enum, pattern
(anchored), min/max length, minimum/maximum and array items. Anything else
is ignored, so schemas stay boring and predictable.
"""
from __future__ import annotations

import re
from typing import Any

from ..errors import ToolError


def validate(schema: dict[str, Any], value: Any, path: str = "$") -> Any:
    """Check `value` against `schema`; returns the value or raises ToolError."""
    _check(schema, value, path)
    return value


def _fail(path: str, message: str) -> None:
    raise ToolError(f"invalid arguments at {path}: {message}")


def _check(schema: dict[str, Any], value: Any, path: str) -> None:
    expected = schema.get("type")
    if expected == "object":
        if not isinstance(value, dict):
            _fail(path, "expected an object")
        properties = schema.get("properties", {})
        for key in schema.get("required", []):
            if key not in value:
                _fail(path, f"missing required field {key!r}")
        if schema.get("additionalProperties", True) is False:
            extra = sorted(set(value) - set(properties))
            if extra:
                _fail(path, f"unexpected fields {extra}")
        for key, item in value.items():
            if key in properties:
                _check(properties[key], item, f"{path}.{key}")
    elif expected == "string":
        if not isinstance(value, str):
            _fail(path, "expected a string")
        if "enum" in schema and value not in schema["enum"]:
            _fail(path, f"must be one of {schema['enum']}")
        if "pattern" in schema and re.fullmatch(schema["pattern"], value) is None:
            _fail(path, f"does not match pattern {schema['pattern']!r}")
        if "minLength" in schema and len(value) < schema["minLength"]:
            _fail(path, f"shorter than {schema['minLength']} characters")
        if "maxLength" in schema and len(value) > schema["maxLength"]:
            _fail(path, f"longer than {schema['maxLength']} characters")
    elif expected == "integer":
        if not isinstance(value, int) or isinstance(value, bool):
            _fail(path, "expected an integer")
        _check_range(schema, value, path)
    elif expected == "number":
        if not isinstance(value, (int, float)) or isinstance(value, bool):
            _fail(path, "expected a number")
        _check_range(schema, value, path)
    elif expected == "boolean":
        if not isinstance(value, bool):
            _fail(path, "expected true or false")
    elif expected == "array":
        if not isinstance(value, list):
            _fail(path, "expected a list")
        if "minItems" in schema and len(value) < schema["minItems"]:
            _fail(path, f"needs at least {schema['minItems']} items")
        if "maxItems" in schema and len(value) > schema["maxItems"]:
            _fail(path, f"allows at most {schema['maxItems']} items")
        item_schema = schema.get("items")
        if isinstance(item_schema, dict):
            for index, item in enumerate(value):
                _check(item_schema, item, f"{path}[{index}]")


def _check_range(schema: dict[str, Any], value: int | float, path: str) -> None:
    if "minimum" in schema and value < schema["minimum"]:
        _fail(path, f"must be >= {schema['minimum']}")
    if "maximum" in schema and value > schema["maximum"]:
        _fail(path, f"must be <= {schema['maximum']}")
