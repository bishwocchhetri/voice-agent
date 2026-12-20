"""The platform layer: every piece of OS-specific code lives here.

Tool handlers do schema and allowlist validation first; platform methods
receive already-validated arguments and only talk to the operating system.
Adding another OS means implementing this interface, nothing else.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any


class Platform(ABC):
    name: str = "unknown"

    @abstractmethod
    def open_process(self, argv: list[str]) -> None:
        """Start a program from an argv list (never a shell string)."""

    @abstractmethod
    def close_process(self, image_name: str) -> None:
        """Terminate a process by its image name, e.g. `notepad.exe`."""

    @abstractmethod
    def open_url(self, url: str) -> None:
        """Open an already-validated http(s) URL in the default browser."""

    @abstractmethod
    def open_path(self, path: Path) -> None:
        """Open an already-validated file with its default application."""

    @abstractmethod
    def type_text(self, text: str) -> None:
        """Type text into the focused window."""

    @abstractmethod
    def press_keys(self, keys: str) -> None:
        """Press a key combo like `ctrl+s`."""

    @abstractmethod
    def media_key(self, key: str) -> None:
        """Press a media key: volume_up, volume_down, mute, play_pause, ..."""

    @abstractmethod
    def set_brightness(self, percent: int) -> None:
        """Set display brightness (0-100) where the OS supports it."""

    @abstractmethod
    def take_screenshot(self, target: Path) -> Path:
        """Capture the primary screen to `target` and return the path."""

    @abstractmethod
    def system_info(self) -> dict[str, Any]:
        """Battery, network, disk and memory summary."""
