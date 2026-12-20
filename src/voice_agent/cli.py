"""Text-mode entry point (voice arrives in later phases)."""
from __future__ import annotations

import argparse
import getpass
import json
import logging
import sys
from typing import Any

from .audit import AuditLog
from .config import Config, load_config
from .errors import ConfigError, StopListening, VoiceAgentError
from .logging_setup import setup_logging
from .pipeline import Agent
from .platform import get_platform
from .policy.engine import PolicyEngine, store_pin
from .router import Router
from .tools.base import ToolContext, ToolSpec
from .tools.builtin import register_builtin_tools
from .tools.registry import ToolRegistry


class ConsoleConfirmer:
    """Asks the person at the keyboard. EOF or anything but yes means no."""

    def confirm(self, tool: ToolSpec, args: dict[str, Any]) -> bool:
        print(f"\n  {tool.name} ({tool.risk.label} risk): {json.dumps(args, ensure_ascii=False)}")
        try:
            answer = input("  Allow? [y/N] ").strip().lower()
        except EOFError:
            return False
        return answer in {"y", "yes"}

    def request_pin(self, tool: ToolSpec, args: dict[str, Any]) -> str | None:
        try:
            return getpass.getpass("  Confirmation PIN: ")
        except EOFError:
            return None


def build_agent(config: Config) -> Agent:
    """Wire all components together from the config."""
    logger = setup_logging(config)
    audit = AuditLog(config.get("logging.audit_file", "logs/audit.jsonl"))
    platform = get_platform()
    registry = ToolRegistry()
    register_builtin_tools(registry, config)
    context = ToolContext(
        config=config,
        platform=platform,
        audit=audit,
        logger=logger,
        dry_run=config.dry_run,
    )
    policy = PolicyEngine(config, audit)
    router = Router(config)
    return Agent(
        config=config,
        router=router,
        registry=registry,
        policy=policy,
        confirmer=ConsoleConfirmer(),
        audit=audit,
        logger=logger,
        context=context,
    )


def _set_pin() -> int:
    pin = getpass.getpass("New confirmation PIN (min 4 characters): ")
    if len(pin.strip()) < 4:
        print("PIN too short (min 4 characters)", file=sys.stderr)
        return 2
    if pin != getpass.getpass("Repeat PIN: "):
        print("PINs do not match", file=sys.stderr)
        return 2
    try:
        store_pin(pin)
    except Exception as exc:  # noqa: BLE001 - keyring backends vary
        print(f"could not store PIN in the OS keyring: {exc}", file=sys.stderr)
        return 2
    print("PIN stored in the OS keyring")
    return 0


def _run_once(agent: Agent, command: str) -> int:
    try:
        outcome = agent.handle(command)
    except StopListening:
        print("kill switch: stopped")
        return 0
    if outcome.message:
        print(outcome.message)
    return 0 if outcome.status != "error" else 1


def _repl(agent: Agent) -> int:
    print("voice-agent text mode. Type 'help' for examples, 'quit' to exit.")
    while True:
        try:
            line = input("agent> ")
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        command = line.strip()
        if not command:
            continue
        if command.lower() in {"quit", "exit", "q"}:
            return 0
        if command.lower() in {"help", "?"}:
            print("Examples:")
            for example in agent.examples():
                print(f"  {example}")
            print("  stop listening   (kill switch)")
            continue
        try:
            outcome = agent.handle(command)
        except StopListening:
            print("kill switch: stopped listening (no mic in text mode)")
            continue
        except KeyboardInterrupt:
            print("\ncancelled")
            continue
        if outcome.message:
            print(outcome.message)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="voice-agent",
        description="Fully local voice assistant for this laptop (text mode in phase 1).",
    )
    parser.add_argument("--config", default="config.yaml", help="path to config.yaml")
    parser.add_argument("--once", metavar="COMMAND", help="run one command and exit")
    parser.add_argument("--dry-run", action="store_true", help="show what would happen without executing")
    parser.add_argument("--set-pin", action="store_true", help="store the confirmation PIN in the OS keyring")
    parser.add_argument("--verify-audit", action="store_true", help="check the audit log hash chain")
    args = parser.parse_args(argv)

    try:
        config = load_config(args.config)
    except ConfigError as exc:
        print(f"config error: {exc}", file=sys.stderr)
        return 2

    if args.set_pin:
        return _set_pin()
    if args.verify_audit:
        ok, message = AuditLog.verify(config.get("logging.audit_file", "logs/audit.jsonl"))
        print(("audit OK: " if ok else "AUDIT FAILED: ") + message)
        return 0 if ok else 1
    if args.dry_run:
        config.data.setdefault("agent", {})["dry_run"] = True

    try:
        agent = build_agent(config)
    except VoiceAgentError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    if args.once is not None:
        return _run_once(agent, args.once)
    return _repl(agent)


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
