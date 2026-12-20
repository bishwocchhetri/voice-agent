"""Global hotkey for the kill switch (Windows RegisterHotKey).

Runs a message loop on a background thread: when the OS reports the hotkey,
the callback (usually KillSwitch.trigger) fires from that thread.
"""
from __future__ import annotations

import ctypes
import sys
import threading
from ctypes import wintypes

from ..errors import VoiceAgentError

_MODIFIERS = {"alt": 0x0001, "ctrl": 0x0002, "control": 0x0002, "shift": 0x0004, "win": 0x0008}
_MOD_NOREPEAT = 0x4000
_WM_HOTKEY = 0x0312
_WM_QUIT = 0x0012
_HOTKEY_ID = 1


def parse_hotkey(combo: str) -> tuple[int, int]:
    """'ctrl+alt+k' -> (modifier flags, virtual-key code)."""
    parts = [part.strip().lower() for part in combo.split("+") if part.strip()]
    if not parts:
        raise VoiceAgentError("empty hotkey")
    key = parts[-1]
    modifiers = 0
    for part in parts[:-1]:
        if part not in _MODIFIERS:
            raise VoiceAgentError(f"unknown hotkey modifier: {part}")
        modifiers |= _MODIFIERS[part]
    if len(key) == 1 and key.isalnum():
        virtual_key = ord(key.upper())
    elif key.startswith("f") and key[1:].isdigit() and 1 <= int(key[1:]) <= 12:
        virtual_key = 0x6F + int(key[1:])
    else:
        raise VoiceAgentError(f"unsupported hotkey key: {key}")
    return modifiers | _MOD_NOREPEAT, virtual_key


class HotkeyListener(threading.Thread):
    """Registers one global hotkey and calls `callback` when it is pressed."""

    def __init__(self, combo: str, callback) -> None:
        super().__init__(daemon=True, name="hotkey-listener")
        self._modifiers, self._virtual_key = parse_hotkey(combo)
        self._callback = callback
        self._ready = threading.Event()
        self._thread_id: int | None = None
        self._error: Exception | None = None

    def start_listening(self) -> None:
        self.start()
        self._ready.wait(timeout=3)
        if self._error is not None:
            raise VoiceAgentError(f"could not register hotkey: {self._error}")

    def run(self) -> None:
        if sys.platform != "win32":
            self._error = VoiceAgentError("global hotkeys are only implemented on Windows")
            self._ready.set()
            return
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        self._thread_id = kernel32.GetCurrentThreadId()
        if not user32.RegisterHotKey(None, _HOTKEY_ID, self._modifiers, self._virtual_key):
            self._error = OSError("RegisterHotKey failed (is the combo used by another app?)")
            self._ready.set()
            return
        self._ready.set()
        try:
            message = wintypes.MSG()
            while user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
                if message.message == _WM_HOTKEY and message.wParam == _HOTKEY_ID:
                    self._callback()
        finally:
            user32.UnregisterHotKey(None, _HOTKEY_ID)

    def stop(self) -> None:
        if self._thread_id is not None:
            ctypes.windll.user32.PostThreadMessageW(self._thread_id, _WM_QUIT, 0, 0)
