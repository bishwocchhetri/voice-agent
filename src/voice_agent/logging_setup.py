"""Structured JSON logging with defense-in-depth secret redaction."""
from __future__ import annotations

import json
import logging
import logging.handlers
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .errors import ConfigError

_SECRET_WORDS = {"pin", "passphrase", "password", "token", "secret", "key"}


def _looks_secret(key: str) -> bool:
    """True for keys like `pin`, `confirm-pin`, `api_key`, `auth_token`."""
    normalized = str(key).lower().replace("-", "_")
    parts = set(normalized.split("_"))
    if parts & _SECRET_WORDS:
        return True
    return normalized.endswith(("pin", "password", "passphrase", "token", "secret"))


def redact(value: Any) -> Any:
    """Mask values under keys that look like secrets (logs and audit log)."""
    if isinstance(value, dict):
        return {
            key: ("***redacted***" if _looks_secret(key) else redact(item))
            for key, item in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [redact(item) for item in value]
    return value


class JsonFormatter(logging.Formatter):
    """One JSON object per line: ts, level, logger, event and optional data."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "event": record.getMessage(),
        }
        data = getattr(record, "data", None)
        if data:
            payload["data"] = redact(data)
        if record.exc_info:
            payload["error"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False)


def setup_logging(config) -> logging.Logger:
    """Configure the `voice_agent` logger once and return it."""
    logger = logging.getLogger("voice_agent")
    if logger.handlers:  # already configured (runs once per process)
        return logger

    settings = config.logging
    level_name = str(settings.get("level", "INFO")).upper()
    level = getattr(logging, level_name, None)
    if not isinstance(level, int):
        raise ConfigError(f"logging.level must be a log level name, got {level_name!r}")
    logger.setLevel(level)
    logger.propagate = False

    console = logging.StreamHandler()
    if settings.get("console_format") == "json":
        console.setFormatter(JsonFormatter())
    else:
        console.setFormatter(
            logging.Formatter("%(asctime)s %(levelname)-7s %(message)s", "%H:%M:%S")
        )
    logger.addHandler(console)

    log_path = Path(settings.get("file", "logs/agent.jsonl"))
    log_path.parent.mkdir(parents=True, exist_ok=True)
    file_handler = logging.handlers.RotatingFileHandler(
        log_path,
        maxBytes=int(settings.get("max_bytes", 10 * 1024 * 1024)),
        backupCount=int(settings.get("backups", 3)),
        encoding="utf-8",
    )
    file_handler.setFormatter(JsonFormatter())
    logger.addHandler(file_handler)
    return logger
