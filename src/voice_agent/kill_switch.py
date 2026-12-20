"""The kill switch: one event that halts the mic, TTS and pending actions.

Triggered by the global hotkey (platform/hotkey.py) or by the spoken phrase
"stop listening" (handled in the pipeline). Every long-running part of the
voice loop checks it.
"""
from __future__ import annotations

import threading


class KillSwitch:
    def __init__(self) -> None:
        self._event = threading.Event()

    def trigger(self) -> None:
        self._event.set()

    def reset(self) -> None:
        self._event.clear()

    def is_set(self) -> bool:
        return self._event.is_set()

    @property
    def event(self) -> threading.Event:
        return self._event
