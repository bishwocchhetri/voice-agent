"""Risk levels shared by tools and the policy engine.

LOW    runs immediately
MEDIUM needs a confirmation
HIGH   needs a confirmation AND a PIN (voice alone is not enough)
"""
from __future__ import annotations

from enum import IntEnum


class Risk(IntEnum):
    LOW = 1
    MEDIUM = 2
    HIGH = 3

    @property
    def label(self) -> str:
        return self.name
