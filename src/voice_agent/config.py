"""Configuration loading and validation.

Secrets never live in config.yaml: the confirmation PIN is stored in the OS
keyring (see policy/engine.py).
"""
from __future__ import annotations

import copy
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import yaml

from .errors import ConfigError

# Code defaults keep tests and the CLI usable without a config file.
# config.example.yaml is the canonical, documented configuration.
_DEFAULTS: dict[str, Any] = {
    "agent": {"name": "voice-agent", "dry_run": False},
    "logging": {
        "level": "INFO",
        "file": "logs/agent.jsonl",
        "audit_file": "logs/audit.jsonl",
        "console_format": "text",
        "max_bytes": 10 * 1024 * 1024,
        "backups": 3,
    },
    "paths": {
        "allowed_folders": [],
        "blocked_folders": [],
        "notes_folder": "",
        "screenshots_folder": "",
    },
    "apps": {},
    "policy": {
        "rate_limit_per_minute": 30,
        "failed_pin_lockout": 3,
        "lockout_seconds": 300,
    },
    "llm": {
        "enabled": False,
        "provider": "ollama",
        "model": "qwen2.5:3b",
        "base_url": "http://127.0.0.1:11434",
    },
    "tools": {},
}

# Any server URL in the config must point at the local machine.
_LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}
_APP_SUFFIX = ".exe"


@dataclass(frozen=True)
class AppEntry:
    """An allowlisted application and the argv used to start it."""

    command: tuple[str, ...]

    @property
    def exe_name(self) -> str:
        return Path(self.command[0]).name if self.command else ""


def normalize_app_name(name: str) -> str:
    """`Chrome.exe` and ` chrome ` both become `chrome`."""
    cleaned = str(name).strip().lower()
    if cleaned.endswith(_APP_SUFFIX):
        cleaned = cleaned[: -len(_APP_SUFFIX)]
    return cleaned


def _as_path(raw: str | Path) -> Path:
    return Path(os.path.expandvars(os.path.expanduser(str(raw)))).resolve()


def _merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    """Recursively merge `override` into `base` (base is mutated)."""
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            _merge(base[key], value)
        else:
            base[key] = value
    return base


class Config:
    """Validated configuration with typed accessors.

    Unknown keys are kept so later phases can read new settings without
    touching this class.
    """

    def __init__(self, data: dict[str, Any], source: Path | None = None) -> None:
        self._data = data
        self.source = source

    @property
    def data(self) -> dict[str, Any]:
        return self._data

    def get(self, dotted: str, default: Any = None) -> Any:
        """Read a nested value by dotted key, e.g. `get("llm.model")`."""
        node: Any = self._data
        for part in dotted.split("."):
            if not isinstance(node, dict) or part not in node:
                return default
            node = node[part]
        return node

    @property
    def agent_name(self) -> str:
        return str(self.get("agent.name", "voice-agent"))

    @property
    def dry_run(self) -> bool:
        return bool(self.get("agent.dry_run", False))

    @property
    def logging(self) -> dict[str, Any]:
        return dict(self.get("logging", {}))

    @property
    def allowed_folders(self) -> list[Path]:
        return [_as_path(item) for item in self.get("paths.allowed_folders", [])]

    @property
    def blocked_folders(self) -> list[Path]:
        return [_as_path(item) for item in self.get("paths.blocked_folders", [])]

    @property
    def notes_folder(self) -> Path | None:
        raw = self.get("paths.notes_folder")
        if raw:
            return _as_path(raw)
        allowed = self.allowed_folders
        return allowed[0] / "notes" if allowed else None

    @property
    def screenshots_folder(self) -> Path | None:
        raw = self.get("paths.screenshots_folder")
        if raw:
            return _as_path(raw)
        allowed = self.allowed_folders
        return allowed[0] / "screenshots" if allowed else None

    @property
    def apps(self) -> dict[str, AppEntry]:
        entries: dict[str, AppEntry] = {}
        for name, entry in (self.get("apps", {}) or {}).items():
            entries[normalize_app_name(name)] = AppEntry(command=tuple(entry["command"]))
        return entries

    @property
    def run_shell_enabled(self) -> bool:
        return bool(self.get("tools.run_shell.enabled", False))

    @property
    def run_shell_commands(self) -> dict[str, list[str]]:
        raw = self.get("tools.run_shell.allowed_commands", {}) or {}
        return {name: list(argv) for name, argv in raw.items()}


def load_config(path: str | Path | None) -> Config:
    """Load and validate a YAML config file. `path=None` gives pure defaults."""
    source: Path | None = None
    loaded: dict[str, Any] = {}
    if path is not None:
        source = Path(path).expanduser()
        if not source.is_file():
            raise ConfigError(f"config file not found: {source}")
        try:
            raw = yaml.safe_load(source.read_text(encoding="utf-8"))
        except yaml.YAMLError as exc:
            raise ConfigError(f"invalid YAML in {source}: {exc}") from exc
        if raw is None:
            raw = {}
        if not isinstance(raw, dict):
            raise ConfigError(f"config must be a YAML mapping, got {type(raw).__name__}")
        loaded = raw
    data = _merge(copy.deepcopy(_DEFAULTS), loaded)
    _validate(data, source)
    return Config(data, source)


def _validate(data: dict[str, Any], source: Path | None) -> None:
    """Reject unsafe or malformed settings early, with a readable message."""

    def fail(message: str) -> None:
        where = f" ({source})" if source else ""
        raise ConfigError(message + where)

    llm = data.get("llm", {})
    host = urlparse(str(llm.get("base_url", ""))).hostname
    if host not in _LOCAL_HOSTS:
        fail(
            "llm.base_url must be a local address like http://127.0.0.1:11434 "
            "- cloud endpoints are not supported"
        )

    logging_cfg = data.get("logging", {})
    if logging_cfg.get("console_format") not in {"text", "json"}:
        fail("logging.console_format must be 'text' or 'json'")
    for key in ("file", "audit_file"):
        if not logging_cfg.get(key):
            fail(f"logging.{key} must be set")

    paths = data.get("paths", {})
    for key in ("allowed_folders", "blocked_folders"):
        value = paths.get(key, [])
        if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
            fail(f"paths.{key} must be a list of strings")

    policy = data.get("policy", {})
    for key in ("rate_limit_per_minute", "failed_pin_lockout", "lockout_seconds"):
        value = policy.get(key)
        if not isinstance(value, int) or isinstance(value, bool) or value < 0:
            fail(f"policy.{key} must be a non-negative integer")

    apps = data.get("apps", {})
    if not isinstance(apps, dict):
        fail("apps must be a mapping of name -> {command: [...]}")
    for name, entry in apps.items():
        command = entry.get("command") if isinstance(entry, dict) else None
        if (
            not isinstance(command, list)
            or not command
            or not all(isinstance(part, str) for part in command)
        ):
            fail(
                f'apps.{name}.command must be a non-empty list of strings, '
                'e.g. ["notepad.exe"]'
            )

    tools = data.get("tools", {})
    shell = tools.get("run_shell", {}) if isinstance(tools, dict) else {}
    commands = shell.get("allowed_commands", {}) if isinstance(shell, dict) else {}
    if not isinstance(commands, dict) or not all(
        isinstance(argv, list) and all(isinstance(part, str) for part in argv)
        for argv in commands.values()
    ):
        fail("tools.run_shell.allowed_commands must map names to argv lists")
