"""System status tool."""
from __future__ import annotations

from ...errors import ToolError
from ...risk import Risk
from ..base import ToolContext, ToolResult, ToolSpec


def register(registry, config) -> None:
    registry.register(
        ToolSpec(
            name="system_info",
            description="Battery, wifi, disk, memory and uptime.",
            schema={"type": "object", "additionalProperties": False},
            risk=Risk.LOW,
            handler=_system_info,
        )
    )


def _system_info(ctx: ToolContext, args: dict) -> ToolResult:
    try:
        info = ctx.platform.system_info()
    except OSError as exc:
        raise ToolError(f"could not read system info: {exc}") from exc
    lines = [f"{key}: {value}" for key, value in info.items()]
    return ToolResult(ok=True, message="\n".join(lines), data=info)
