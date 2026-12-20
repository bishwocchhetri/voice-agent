"""The command pipeline: route -> validate -> policy -> confirm -> execute.

This is the same path voice input uses; phase 1 feeds it typed text.
"""
from __future__ import annotations

import json
from contextlib import nullcontext
from dataclasses import dataclass
from typing import Any, Callable, Protocol

from .audit import AuditLog
from .config import Config
from .errors import StopListening, ToolError
from .latency import LatencyTracker
from .policy.engine import Decision, PolicyEngine
from .router import Route, Router
from .tools.base import ToolContext, ToolResult, ToolSpec
from .tools.registry import ToolRegistry

# The kill switch phrase halts the mic and cancels pending actions.
KILL_PHRASES = ("stop listening", "cancel everything")


class Confirmer(Protocol):
    def confirm(self, tool: ToolSpec, args: dict[str, Any]) -> bool: ...
    def request_pin(self, tool: ToolSpec, args: dict[str, Any]) -> str | None: ...


@dataclass
class Outcome:
    text: str
    status: str = "skipped"  # "ok" | "error" | "skipped"
    message: str = ""
    route: Route | None = None
    decision: Decision | None = None
    result: ToolResult | None = None

    @property
    def ok(self) -> bool:
        return self.status == "ok"


class Agent:
    def __init__(
        self,
        *,
        config: Config,
        router: Router,
        registry: ToolRegistry,
        policy: PolicyEngine,
        confirmer: Confirmer,
        audit: AuditLog,
        logger: Any,
        context: ToolContext,
    ) -> None:
        self.config = config
        self.router = router
        self.registry = registry
        self.policy = policy
        self.confirmer = confirmer
        self.audit = audit
        self.logger = logger
        self.context = context

    def examples(self) -> list[str]:
        return self.router.examples()

    def handle(
        self,
        text: str,
        latency: LatencyTracker | None = None,
        should_cancel: Callable[[], bool] | None = None,
    ) -> Outcome:
        command = " ".join(text.strip().split())
        self.audit.record("command_heard", text=command, source="text")
        if not command:
            return Outcome(text=command, message="empty command")
        if any(phrase in command.casefold() for phrase in KILL_PHRASES):
            self.audit.record("kill_switch", text=command)
            raise StopListening(command)

        # Routing times its own stages ("router", then "llm" if the rules miss).
        route = self.router.route(command, latency=latency)
        if route is None:
            self.audit.record("no_match", text=command)
            return Outcome(
                text=command,
                status="error",
                message="I didn't understand that. Type 'help' to see examples.",
            )

        try:
            spec = self.registry.get(route.tool)
            args = self.registry.validate(route.tool, route.args)
        except ToolError as exc:
            self.audit.record("invalid_tool_call", tool=route.tool, args=route.args, error=str(exc))
            return Outcome(text=command, status="error", route=route, message=f"invalid command: {exc}")

        self.audit.record("tool_call_planned", tool=spec.name, args=args, source=route.source)
        with latency.time("policy") if latency else nullcontext():
            decision = self.policy.decide(spec, args)
        self.audit.record(
            "policy_decision", tool=spec.name, args=args, level=decision.level, reason=decision.reason
        )
        if decision.denied:
            return Outcome(
                text=command, status="error", route=route, decision=decision,
                message=f"refused: {decision.reason}",
            )

        if self.config.dry_run:
            self.audit.record("dry_run", tool=spec.name, args=args, level=decision.level)
            return Outcome(
                text=command, route=route, decision=decision,
                message=f"[dry run] would run {spec.name} {json.dumps(args, ensure_ascii=False)} ({decision.level})",
            )

        if decision.needs_confirmation and not self.confirmer.confirm(spec, args):
            self.audit.record("confirmation_denied", tool=spec.name)
            return Outcome(
                text=command, route=route, decision=decision, message="cancelled",
            )
        if decision.needs_pin:
            pin = self.confirmer.request_pin(spec, args)
            if not self.policy.verify_pin(pin or ""):
                return Outcome(
                    text=command, status="error", route=route, decision=decision,
                    message="wrong PIN or locked out - action cancelled",
                )

        # Last checkpoint before anything touches the OS: the kill switch can
        # still cancel the action here.
        if should_cancel is not None and should_cancel():
            self.audit.record("action_cancelled", tool=spec.name, reason="kill switch")
            return Outcome(text=command, route=route, decision=decision, message="cancelled")

        try:
            with latency.time("tool") if latency else nullcontext():
                result = spec.handler(self.context, args)
        except ToolError as exc:
            result = ToolResult(ok=False, message=str(exc))
        except Exception:  # noqa: BLE001 - a broken tool must never crash the loop
            self.logger.exception("tool crashed")
            result = ToolResult(ok=False, message="tool failed unexpectedly - see logs")
        self.audit.record("tool_result", tool=spec.name, ok=result.ok, message=result.message)
        return Outcome(
            text=command,
            status="ok" if result.ok else "error",
            route=route,
            decision=decision,
            result=result,
            message=result.message,
        )
