import pytest

from voice_agent.errors import ToolError
from voice_agent.tools.args import validate

SCHEMA = {
    "type": "object",
    "properties": {
        "name": {"type": "string", "minLength": 1, "maxLength": 5},
        "count": {"type": "integer", "minimum": 1, "maximum": 5},
        "action": {"type": "string", "enum": ["up", "down"]},
        "keys": {"type": "string", "pattern": r"[a-z+]{1,10}"},
        "tags": {"type": "array", "items": {"type": "string"}, "maxItems": 2},
    },
    "required": ["name"],
    "additionalProperties": False,
}


def test_valid_arguments_pass_through():
    value = {"name": "x", "count": 3, "action": "up", "keys": "ctrl+s", "tags": ["a"]}
    assert validate(SCHEMA, value) is value


def test_missing_required():
    with pytest.raises(ToolError, match="name"):
        validate(SCHEMA, {"count": 2})


def test_unexpected_field():
    with pytest.raises(ToolError, match="unexpected"):
        validate(SCHEMA, {"name": "x", "evil": "rm -rf"})


def test_wrong_type():
    with pytest.raises(ToolError, match="string"):
        validate(SCHEMA, {"name": 5})


def test_bool_is_not_an_integer():
    with pytest.raises(ToolError, match="integer"):
        validate(SCHEMA, {"name": "x", "count": True})


def test_enum():
    with pytest.raises(ToolError, match="one of"):
        validate(SCHEMA, {"name": "x", "action": "sideways"})


def test_numeric_range():
    with pytest.raises(ToolError, match=">="):
        validate(SCHEMA, {"name": "x", "count": 0})
    with pytest.raises(ToolError, match="<="):
        validate(SCHEMA, {"name": "x", "count": 6})


def test_string_length():
    with pytest.raises(ToolError, match="shorter"):
        validate(SCHEMA, {"name": ""})
    with pytest.raises(ToolError, match="longer"):
        validate(SCHEMA, {"name": "toolong"})


def test_pattern_is_anchored():
    with pytest.raises(ToolError, match="pattern"):
        validate(SCHEMA, {"name": "x", "keys": "ctrl+s; rm"})
    with pytest.raises(ToolError, match="pattern"):
        validate(SCHEMA, {"name": "x", "keys": "ctrl+s\nrm"})


def test_top_level_must_be_object():
    with pytest.raises(ToolError, match="object"):
        validate(SCHEMA, "volume up")


def test_array_items_are_validated():
    with pytest.raises(ToolError, match="tags"):
        validate(SCHEMA, {"name": "x", "tags": [1]})
    with pytest.raises(ToolError, match="at most"):
        validate(SCHEMA, {"name": "x", "tags": ["a", "b", "c"]})
