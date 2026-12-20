"""Keyboard injection tools.

Typing text and pressing keys act on whatever window has focus, which is
why both are MEDIUM risk and need a confirmation.
"""
from __future__ import annotations

from ...errors import ToolError
from ...risk import Risk
from ..base import ToolContext, ToolResult, ToolSpec

# Small fixed set: no "open terminal and press enter" style shortcuts.
_ALLOWED_KEY_COMBOS = {
    "enter", "escape", "tab",
    "ctrl+c", "ctrl+v", "ctrl+s", "ctrl+z", "ctrl+a", "ctrl+f",
    "alt+tab", "win+d",
}


def register(registry, config) -> None:
    registry.register(
        ToolSpec(
            name="type_text",
            description="Type text into the focused window.",
            schema={
                "type": "object",
                "properties": {"text": {"type": "string", "minLength": 1, "maxLength": 500}},
                "required": ["text"],
                "additionalProperties": False,
            },
            risk=Risk.MEDIUM,
            handler=_type_text,
        )
    )
    registry.register(
        ToolSpec(
            name="press_keys",
            description="Press an allowed key combination, e.g. ctrl+s.",
            schema={
                "type": "object",
                "properties": {
                    "keys": {"type": "string", "pattern": r"[a-z0-9+]{1,20}"}
                },
                "required": ["keys"],
                "additionalProperties": False,
            },
            risk=Risk.MEDIUM,
            handler=_press_keys,
        )
    )


def _type_text(ctx: ToolContext, args: dict) -> ToolResult:
    ctx.platform.type_text(args["text"])
    return ToolResult(ok=True, message="typed text")


def _press_keys(ctx: ToolContext, args: dict) -> ToolResult:
    keys = args["keys"].lower()
    if keys not in _ALLOWED_KEY_COMBOS:
        raise ToolError(
            f"key combo not allowed: {keys} (allowed: {', '.join(sorted(_ALLOWED_KEY_COMBOS))})"
        )
    ctx.platform.press_keys(keys)
    return ToolResult(ok=True, message=f"pressed {keys}")
