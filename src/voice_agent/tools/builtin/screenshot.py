"""Screenshot tool."""
from __future__ import annotations

from datetime import datetime

from ...errors import ToolError
from ...risk import Risk
from ..base import ToolContext, ToolResult, ToolSpec


def register(registry, config) -> None:
    registry.register(
        ToolSpec(
            name="take_screenshot",
            description="Capture the screen and save it to the screenshots folder.",
            schema={"type": "object", "additionalProperties": False},
            risk=Risk.LOW,
            handler=_take_screenshot,
        )
    )


def _take_screenshot(ctx: ToolContext, args: dict) -> ToolResult:
    folder = ctx.config.screenshots_folder
    if folder is None:
        raise ToolError("no screenshots folder configured")
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"shot-{datetime.now().strftime('%Y%m%d-%H%M%S')}.png"
    try:
        saved = ctx.platform.take_screenshot(target)
    except OSError as exc:
        raise ToolError(f"screenshot failed: {exc}") from exc
    return ToolResult(ok=True, message=f"screenshot saved to {saved}")
