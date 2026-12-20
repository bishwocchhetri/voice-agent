"""Volume, brightness and media keys."""
from __future__ import annotations

from ...risk import Risk
from ..base import ToolContext, ToolResult, ToolSpec

_VOLUME_KEYS = {"up": "volume_up", "down": "volume_down", "mute": "mute"}
_MEDIA_KEYS = {
    "play_pause": "play_pause",
    "next": "next",
    "previous": "previous",
    "stop": "stop",
}


def register(registry, config) -> None:
    registry.register(
        ToolSpec(
            name="volume",
            description="Turn the volume up or down, or mute it.",
            schema={
                "type": "object",
                "properties": {"action": {"type": "string", "enum": sorted(_VOLUME_KEYS)}},
                "required": ["action"],
                "additionalProperties": False,
            },
            risk=Risk.LOW,
            handler=_volume,
        )
    )
    registry.register(
        ToolSpec(
            name="brightness",
            description="Set the screen brightness from 0 to 100.",
            schema={
                "type": "object",
                "properties": {"level": {"type": "integer", "minimum": 0, "maximum": 100}},
                "required": ["level"],
                "additionalProperties": False,
            },
            risk=Risk.LOW,
            handler=_brightness,
        )
    )
    registry.register(
        ToolSpec(
            name="media_control",
            description="Control media playback.",
            schema={
                "type": "object",
                "properties": {"action": {"type": "string", "enum": sorted(_MEDIA_KEYS)}},
                "required": ["action"],
                "additionalProperties": False,
            },
            risk=Risk.LOW,
            handler=_media,
        )
    )


def _volume(ctx: ToolContext, args: dict) -> ToolResult:
    ctx.platform.media_key(_VOLUME_KEYS[args["action"]])
    return ToolResult(ok=True, message=f"volume {args['action']}")


def _brightness(ctx: ToolContext, args: dict) -> ToolResult:
    ctx.platform.set_brightness(int(args["level"]))
    return ToolResult(ok=True, message=f"brightness set to {args['level']}%")


def _media(ctx: ToolContext, args: dict) -> ToolResult:
    ctx.platform.media_key(_MEDIA_KEYS[args["action"]])
    return ToolResult(ok=True, message=f"media {args['action']}")
