import pytest

from voice_agent.errors import ToolError
from voice_agent.risk import Risk
from voice_agent.tools.base import ToolResult, ToolSpec
from voice_agent.tools.registry import ToolRegistry


def make_spec(name="demo", schema=None):
    return ToolSpec(
        name=name,
        description="demo tool",
        schema=schema
        or {
            "type": "object",
            "properties": {"app": {"type": "string"}},
            "required": ["app"],
            "additionalProperties": False,
        },
        risk=Risk.LOW,
        handler=lambda ctx, args: ToolResult(ok=True, message="ran"),
    )


def test_register_and_get():
    registry = ToolRegistry()
    spec = make_spec()
    registry.register(spec)
    assert registry.get("demo") is spec
    assert registry.names() == ["demo"]


def test_duplicate_registration_fails():
    registry = ToolRegistry()
    registry.register(make_spec())
    with pytest.raises(ToolError, match="already registered"):
        registry.register(make_spec())


def test_unknown_tool_fails():
    with pytest.raises(ToolError, match="unknown tool"):
        ToolRegistry().get("nope")


def test_validate_good_args():
    registry = ToolRegistry()
    registry.register(make_spec())
    assert registry.validate("demo", {"app": "chrome"}) == {"app": "chrome"}


def test_validate_malformed_args():
    registry = ToolRegistry()
    registry.register(make_spec())
    with pytest.raises(ToolError):
        registry.validate("demo", {"app": 1})
    with pytest.raises(ToolError):
        registry.validate("demo", {"wrong": "x"})
    with pytest.raises(ToolError):
        registry.validate("demo", "not a dict")


def test_specs_are_sorted():
    registry = ToolRegistry()
    registry.register(make_spec("b"))
    registry.register(make_spec("a"))
    assert [spec.name for spec in registry.specs()] == ["a", "b"]
