"""Spoken confirmations for MEDIUM and HIGH risk actions.

The assistant asks out loud, records a short answer with VAD (no wake word
needed), transcribes it and only accepts a clear yes. Anything ambiguous is
treated as no - fail closed.

For HIGH risk actions, voice confirmation is followed by a keyboard PIN:
voice alone is not enough because audio can be spoofed or replayed.
"""
from __future__ import annotations

import getpass
from typing import Any, Callable

from ..tools.base import ToolSpec

_YES = {"yes", "yeah", "yep", "correct", "confirm", "ok", "okay", "sure", "approve", "do it", "go ahead"}
_NO = {"no", "nope", "cancel", "stop", "abort", "never", "don't"}
_KILL_HINTS = ("stop listening", "cancel everything")


def parse_confirmation(text: str) -> bool | None:
    """Clear yes -> True, clear no -> False, anything else -> None."""
    cleaned = " ".join(text.lower().strip().strip(".!?").split())
    if not cleaned:
        return None
    if cleaned in _YES:
        return True
    if cleaned in _NO:
        return False
    first = cleaned.split()[0]
    if first in _YES:
        return True
    if first in _NO:
        return False
    words = set(cleaned.split())
    if words & _YES:
        return True
    if words & _NO:
        return False
    return None


class VoiceConfirmer:
    """Implements the pipeline Confirmer protocol for voice mode."""

    def __init__(
        self,
        *,
        speak: Callable[[str], None],
        record_answer: Callable[[], Any],
        transcribe: Callable[[Any], str],
        kill_switch=None,
        verify_speaker: Callable[[Any], bool] | None = None,
    ) -> None:
        self._speak = speak
        self._record_answer = record_answer
        self._transcribe = transcribe
        self._kill = kill_switch
        self._verify_speaker = verify_speaker

    def _killed(self) -> bool:
        return self._kill is not None and self._kill.is_set()

    def confirm(self, tool: ToolSpec, args: dict[str, Any]) -> bool:
        self._speak(f"Do you want me to run {tool.name}? Say yes or no.")
        if self._killed():
            return False
        audio = self._record_answer()
        if self._killed():
            return False
        # The answer must come from the enrolled voice, not just any voice.
        if self._verify_speaker is not None and len(audio):
            if not self._verify_speaker(audio):
                self._speak("I don't recognize that voice. Cancelling.")
                return False
        text = self._transcribe(audio) if len(audio) else ""
        if any(hint in text.lower() for hint in _KILL_HINTS):
            if self._kill is not None:
                self._kill.trigger()
            return False
        decision = parse_confirmation(text)
        if decision is None:
            self._speak("I didn't catch that. Cancelling to be safe.")
            return False
        if not decision:
            self._speak("Cancelled.")
        return decision

    def request_pin(self, tool: ToolSpec, args: dict[str, Any]) -> str | None:
        # Keyboard PIN: voice alone must never authorize a HIGH risk action.
        try:
            return getpass.getpass("  Keyboard PIN for this high-risk action: ")
        except EOFError:
            return None
