"""Tools for starting and stopping allowlisted applications."""
from __future__ import annotations

from ...config import normalize_app_name
from ...errors import ToolError
from ...risk import Risk
from ..base import ToolContext, ToolResult, ToolSpec


def register(registry, config) -> None:
    registry.register(
        ToolSpec(
            name="open_app",
            description="Open an allowlisted application, e.g. chrome or notepad.",
            schema={
                "type": "object",
                "properties": {"app": {"type": "string", "minLength": 1, "maxLength": 60}},
                "required": ["app"],
                "additionalProperties": False,
            },
            risk=Risk.LOW,
            handler=_open_app,
        )
    )
    registry.register(
        ToolSpec(
            name="close_app",
            description="Close a running allowlisted application.",
            schema={
                "type": "object",
                "properties": {"app": {"type": "string", "minLength": 1, "maxLength": 60}},
                "required": ["app"],
                "additionalProperties": False,
            },
            # Closing can discard unsaved work, so it is not LOW.
            risk=Risk.MEDIUM,
            handler=_close_app,
        )
    )


def _allowed_entry(ctx: ToolContext, raw_name: str):
    name = normalize_app_name(raw_name)
    entry = ctx.config.apps.get(name)
    if entry is None:
        available = ", ".join(sorted(ctx.config.apps)) or "none configured"
        raise ToolError(f"app not allowlisted: {name} (allowed: {available})")
    return name, entry


def _open_app(ctx: ToolContext, args: dict) -> ToolResult:
    name, entry = _allowed_entry(ctx, args["app"])
    try:
        ctx.platform.open_process(list(entry.command))
    except OSError as exc:
        raise ToolError(f"could not open {name}: {exc}") from exc
    return ToolResult(ok=True, message=f"opened {name}")


def _close_app(ctx: ToolContext, args: dict) -> ToolResult:
    name, entry = _allowed_entry(ctx, args["app"])
    exe = entry.exe_name
    if not exe:
        raise ToolError(f"no executable name for {name}")
    try:
        ctx.platform.close_process(exe)
    except OSError as exc:
        raise ToolError(f"could not close {name}: {exc}") from exc
    return ToolResult(ok=True, message=f"closed {name} ({exe})")
