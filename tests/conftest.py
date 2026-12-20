"""Shared test fixtures and fakes."""
from __future__ import annotations

import logging
from pathlib import Path

import pytest
import yaml

from voice_agent.audit import AuditLog
from voice_agent.config import Config, load_config
from voice_agent.platform.base import Platform


def write_config(tmp_path: Path, overrides: dict | None = None) -> Config:
    """Write a test config.yaml (safe defaults) and load it."""
    payload = {
        "paths": {
            "allowed_folders": [str(tmp_path / "allowed")],
            "blocked_folders": [str(tmp_path / "blocked")],
            "notes_folder": str(tmp_path / "notes"),
        },
        "apps": {"notepad": {"command": ["notepad.exe"]}},
        "policy": {
            "rate_limit_per_minute": 100,
            "failed_pin_lockout": 3,
            "lockout_seconds": 60,
        },
    }
    for key, value in (overrides or {}).items():
        payload[key] = value
    path = tmp_path / "config.yaml"
    path.write_text(yaml.safe_dump(payload), encoding="utf-8")
    return load_config(path)


@pytest.fixture
def make_config(tmp_path):
    (tmp_path / "allowed").mkdir(exist_ok=True)
    (tmp_path / "blocked").mkdir(exist_ok=True)

    def _make(overrides: dict | None = None) -> Config:
        return write_config(tmp_path, overrides)

    return _make


@pytest.fixture
def audit(tmp_path):
    return AuditLog(tmp_path / "audit.jsonl")


@pytest.fixture
def logger():
    return logging.getLogger("voice_agent_tests")


class FakePlatform(Platform):
    """Records calls instead of touching the real operating system."""

    name = "fake"

    def __init__(self) -> None:
        self.calls: list[tuple[str, tuple]] = []

    def _record(self, name: str, *args) -> None:
        self.calls.append((name, args))

    def open_process(self, argv):
        self._record("open_process", argv)

    def close_process(self, image_name):
        self._record("close_process", image_name)

    def open_url(self, url):
        self._record("open_url", url)

    def open_path(self, path):
        self._record("open_path", path)

    def type_text(self, text):
        self._record("type_text", text)

    def press_keys(self, keys):
        self._record("press_keys", keys)

    def media_key(self, key):
        self._record("media_key", key)

    def set_brightness(self, percent):
        self._record("set_brightness", percent)

    def take_screenshot(self, target):
        self._record("take_screenshot", target)
        return target

    def system_info(self):
        self._record("system_info")
        return {"battery_percent": 80, "disk_free_gb": 100}


@pytest.fixture
def fake_platform():
    return FakePlatform()
