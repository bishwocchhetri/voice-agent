"""Per-stage latency tracking (wakeword, VAD, STT, router, LLM, policy, tool, TTS)."""
from __future__ import annotations

import time
from contextlib import contextmanager
from typing import Callable, Iterator


class LatencyTracker:
    """Records milliseconds per pipeline stage and formats a one-line report."""

    def __init__(self, clock: Callable[[], float] = time.perf_counter) -> None:
        self._clock = clock
        self._stages: dict[str, float] = {}

    @contextmanager
    def time(self, stage: str) -> Iterator[None]:
        start = self._clock()
        try:
            yield
        finally:
            self.add(stage, (self._clock() - start) * 1000.0)

    def add(self, stage: str, milliseconds: float) -> None:
        self._stages[stage] = self._stages.get(stage, 0.0) + milliseconds

    @property
    def total_ms(self) -> float:
        return sum(self._stages.values())

    def as_dict(self) -> dict[str, float]:
        report = {stage: round(value, 1) for stage, value in self._stages.items()}
        report["total"] = round(self.total_ms, 1)
        return report

    def format(self) -> str:
        return " | ".join(f"{stage} {value:.0f}ms" for stage, value in self.as_dict().items())
