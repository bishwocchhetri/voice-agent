"""LLM fallback router.

Phase 1 is rules-only, so this never proposes anything. When the Ollama
integration lands (phase 5) the LLM only ever returns a *proposed* tool name
plus JSON arguments: it cannot execute tools and cannot override the policy
engine, and its arguments are validated by the registry like any other.
"""
from __future__ import annotations

from ..config import Config


class LlmRouter:
    def __init__(self, config: Config) -> None:
        self._config = config

    @property
    def available(self) -> bool:
        # Flipped on in phase 5 together with the Ollama client.
        return False

    def propose(self, text: str):
        if not self.available:
            return None
        raise NotImplementedError("LLM routing arrives in phase 5")
