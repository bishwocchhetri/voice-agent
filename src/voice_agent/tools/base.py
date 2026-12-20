"""Core tool types: specs, context and results."""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Callable

from ..risk import Risk

if TYPE_CHECKING:
    from ..audit import AuditLog
    from ..config import Config
    from ..platform.base import Platform


@dataclass(frozen=True)
class ToolResult:
    ok: bool
    message: str
    data: dict[str, Any] = field(default_factory=dict)


@dataclass
class ToolContext:
    """Everything a tool handler may use. Shared state lives here."""

    config: "Config"
    platform: "Platform"
    audit: "AuditLog"
    logger: logging.Logger
    dry_run: bool = False
    timers: list[Any] = field(default_factory=list)


Handler = Callable[[ToolContext, dict[str, Any]], ToolResult]


@dataclass(frozen=True)
class ToolSpec:
    """One tool: what it is, what arguments it accepts and what it does."""

    name: str
    description: str
    schema: dict[str, Any]
    risk: Risk
    handler: Handler
