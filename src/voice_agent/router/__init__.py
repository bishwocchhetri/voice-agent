"""Command routing: rules first, the LLM only as a fallback."""
from __future__ import annotations

from ..config import Config
from .llm import LlmRouter
from .route import Route
from .rules import RuleRouter

__all__ = ["Route", "Router"]


class Router:
    def __init__(self, config: Config) -> None:
        self._rules = RuleRouter()
        self._llm = LlmRouter(config)

    def route(self, text: str) -> Route | None:
        """Return a proposed tool call, or None if nothing understood it."""
        route = self._rules.route(text)
        if route is not None:
            return route
        return self._llm.propose(text)

    def examples(self) -> list[str]:
        return self._rules.examples()
