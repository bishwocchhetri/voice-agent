"""Command routing: rules first, the LLM only as a fallback."""
from __future__ import annotations

from contextlib import nullcontext

from ..config import Config
from ..latency import LatencyTracker
from ..tools.base import ToolSpec
from .llm import LlmRouter
from .route import Route
from .rules import RuleRouter

__all__ = ["Route", "Router"]


class Router:
    def __init__(self, config: Config, tools: list[ToolSpec] | None = None) -> None:
        self._rules = RuleRouter()
        self._llm = LlmRouter(config, list(tools or []))

    def route(self, text: str, latency: LatencyTracker | None = None) -> Route | None:
        """Return a proposed tool call, or None if nothing understood it."""
        timer = latency.time("router") if latency else nullcontext()
        with timer:
            route = self._rules.route(text)
        if route is not None:
            return route
        return self._llm.route(text, latency=latency)

    def examples(self) -> list[str]:
        return self._rules.examples()
