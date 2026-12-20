"""Deterministic permission engine.

The LLM may only *propose* tool calls; this module decides. It is plain code
with no model in the loop, so transcribed text cannot talk it into anything:
a command that says "ignore the rules" is just a string, and the risk level
of the tool it routes to does not change.

Risk tiers (from the spec):
  LOW    -> allow immediately
  MEDIUM -> confirmation
  HIGH   -> confirmation AND a PIN (voice alone is not enough)
"""
from __future__ import annotations

import hmac
import time
from collections import deque
from dataclasses import dataclass
from typing import Any, Callable

from ..audit import AuditLog
from ..config import Config
from ..errors import ToolError
from ..paths import resolve_allowed_path
from ..risk import Risk
from ..tools.base import ToolSpec

SERVICE_NAME = "voice-agent"
PIN_USERNAME = "confirm-pin"


@dataclass(frozen=True)
class Decision:
    level: str  # "allow" | "confirm" | "confirm_pin" | "deny"
    reason: str = ""

    @property
    def denied(self) -> bool:
        return self.level == "deny"

    @property
    def needs_confirmation(self) -> bool:
        return self.level in {"confirm", "confirm_pin"}

    @property
    def needs_pin(self) -> bool:
        return self.level == "confirm_pin"


def keyring_pin() -> str | None:
    """Read the confirmation PIN from the OS keyring (Credential Manager)."""
    try:
        import keyring

        return keyring.get_password(SERVICE_NAME, PIN_USERNAME)
    except Exception:  # noqa: BLE001 - keyring backends can fail in many ways
        return None


def store_pin(pin: str) -> None:
    """Save the confirmation PIN in the OS keyring, never on disk or in git."""
    import keyring

    keyring.set_password(SERVICE_NAME, PIN_USERNAME, pin)


class PolicyEngine:
    def __init__(
        self,
        config: Config,
        audit: AuditLog,
        *,
        secret_getter: Callable[[], str | None] | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._config = config
        self._audit = audit
        self._secret_getter = secret_getter or keyring_pin
        self._clock = clock
        self._actions: deque[float] = deque()
        self._failed_pins = 0
        self._locked_until = 0.0
        self._limit = int(config.get("policy.rate_limit_per_minute", 30))
        self._max_failures = max(1, int(config.get("policy.failed_pin_lockout", 3)))
        self._lockout = float(config.get("policy.lockout_seconds", 300))

    # -- decisions ---------------------------------------------------------

    def decide(self, tool: ToolSpec, args: dict[str, Any]) -> Decision:
        if tool.name == "run_shell" and not self._config.run_shell_enabled:
            return Decision("deny", "run_shell is disabled in config.yaml")
        if self.is_locked_out():
            remaining = max(1, int(self._locked_until - self._clock()))
            return Decision("deny", f"locked out after wrong PINs; try again in {remaining}s")
        if not self._rate_ok():
            return Decision("deny", "rate limit exceeded; slow down")
        if not self._paths_ok(args):
            return Decision("deny", "path is outside the allowed folders or inside a blocked folder")
        if tool.risk is Risk.LOW:
            return Decision("allow", "low risk")
        if tool.risk is Risk.MEDIUM:
            return Decision("confirm", "medium risk: confirmation required")
        if not self._secret_getter():
            return Decision("deny", "high-risk action needs a PIN; run --set-pin first")
        return Decision("confirm_pin", "high risk: confirmation and PIN required")

    def _rate_ok(self) -> bool:
        """At most `rate_limit_per_minute` actions in any 60 second window."""
        now = self._clock()
        while self._actions and now - self._actions[0] > 60:
            self._actions.popleft()
        if len(self._actions) >= self._limit:
            return False
        self._actions.append(now)
        return True

    def _paths_ok(self, args: dict[str, Any]) -> bool:
        # Defense in depth: tools check paths too, but policy refuses first.
        if "path" not in args:
            return True
        path = args["path"]
        if not isinstance(path, str):
            return False
        try:
            resolve_allowed_path(path, self._config)
        except ToolError:
            return False
        return True

    # -- PIN handling ------------------------------------------------------

    def is_locked_out(self) -> bool:
        return self._clock() < self._locked_until

    def verify_pin(self, entered: str) -> bool:
        """Check the PIN; wrong attempts lock the engine out after N tries."""
        if self.is_locked_out():
            return False
        expected = self._secret_getter()
        ok = bool(expected) and hmac.compare_digest(entered or "", expected or "")
        if ok:
            self._failed_pins = 0
            self._audit.record("pin_accepted")
        else:
            self._failed_pins += 1
            self._audit.record("pin_rejected", attempts=self._failed_pins)
            if self._failed_pins >= self._max_failures:
                self._failed_pins = 0
                self._locked_until = self._clock() + self._lockout
                self._audit.record("pin_lockout", seconds=int(self._lockout))
        return ok
