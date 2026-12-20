"""Tool registry: the only way an action can reach the operating system.

Nothing outside a tool handler touches the OS, and the registry refuses
unknown tools and malformed arguments before the policy engine even runs.
"""
from __future__ import annotations

from typing import Any

from ..errors import ToolError
from . import args as args_validator
from .base import ToolSpec


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, ToolSpec] = {}

    def register(self, spec: ToolSpec) -> None:
        if spec.name in self._tools:
            raise ToolError(f"tool already registered: {spec.name}")
        self._tools[spec.name] = spec

    def get(self, name: str) -> ToolSpec:
        try:
            return self._tools[name]
        except KeyError:
            raise ToolError(f"unknown tool: {name}") from None

    def names(self) -> list[str]:
        # Sorted so prompts and logs are deterministic.
        return sorted(self._tools)

    def specs(self) -> list[ToolSpec]:
        return [self._tools[name] for name in self.names()]

    def validate(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        """Return arguments unchanged if they fit the tool's schema."""
        spec = self.get(name)
        if not isinstance(arguments, dict):
            raise ToolError(f"{name}: arguments must be an object")
        return args_validator.validate(spec.schema, arguments)
