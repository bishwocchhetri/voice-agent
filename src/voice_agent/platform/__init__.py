"""Platform layer: all OS-specific code lives here."""
from __future__ import annotations

import sys

from ..errors import VoiceAgentError
from .base import Platform


def get_platform() -> Platform:
    """Return the platform implementation for this OS."""
    if sys.platform == "win32":
        from .windows import WindowsPlatform

        return WindowsPlatform()
    raise VoiceAgentError(
        f"the platform layer supports Windows for now (running on {sys.platform}); "
        "implement Platform in platform/base.py to add another OS"
    )


__all__ = ["Platform", "get_platform"]
