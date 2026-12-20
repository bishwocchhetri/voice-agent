from pathlib import Path

import pytest

from voice_agent.config import load_config, normalize_app_name
from voice_agent.errors import ConfigError


def _write(tmp_path, text: str) -> Path:
    path = tmp_path / "config.yaml"
    path.write_text(text, encoding="utf-8")
    return path


def test_defaults_are_merged(tmp_path):
    config = load_config(_write(tmp_path, "policy:\n  lockout_seconds: 42\n"))
    assert config.get("policy.lockout_seconds") == 42
    assert config.get("policy.rate_limit_per_minute") == 30
    assert config.get("agent.name") == "voice-agent"


def test_missing_file(tmp_path):
    with pytest.raises(ConfigError, match="not found"):
        load_config(tmp_path / "nope.yaml")


def test_invalid_yaml(tmp_path):
    with pytest.raises(ConfigError, match="invalid YAML"):
        load_config(_write(tmp_path, "[unclosed"))


def test_non_dict_yaml(tmp_path):
    with pytest.raises(ConfigError, match="mapping"):
        load_config(_write(tmp_path, "- just\n- a list\n"))


def test_non_local_llm_url_is_rejected(tmp_path):
    with pytest.raises(ConfigError, match="127.0.0.1"):
        load_config(_write(tmp_path, "llm:\n  base_url: https://api.example.com\n"))


@pytest.mark.parametrize("url", ["http://127.0.0.1:11434", "http://localhost:11434"])
def test_local_llm_urls_are_ok(tmp_path, url):
    config = load_config(_write(tmp_path, f"llm:\n  base_url: {url}\n"))
    assert config.get("llm.base_url") == url


def test_home_is_expanded(tmp_path):
    config = load_config(_write(tmp_path, "paths:\n  allowed_folders:\n    - ~/Documents/x\n"))
    folder = config.allowed_folders[0]
    assert "~" not in str(folder)
    assert folder.is_relative_to(Path.home().resolve())


def test_app_command_must_be_a_list(tmp_path):
    with pytest.raises(ConfigError, match="command must be a non-empty list"):
        load_config(_write(tmp_path, "apps:\n  chrome:\n    command: chrome.exe\n"))


def test_bad_policy_value(tmp_path):
    with pytest.raises(ConfigError, match="rate_limit_per_minute"):
        load_config(_write(tmp_path, "policy:\n  rate_limit_per_minute: lots\n"))


def test_unknown_keys_are_kept(tmp_path):
    config = load_config(_write(tmp_path, "custom:\n  thing: 1\n"))
    assert config.get("custom.thing") == 1


def test_notes_folder_falls_back_to_allowed_folder(tmp_path):
    config = load_config(
        _write(tmp_path, f"paths:\n  allowed_folders:\n    - {tmp_path.as_posix()}\n")
    )
    assert config.notes_folder == tmp_path.resolve() / "notes"


def test_normalize_app_name():
    assert normalize_app_name(" Chrome.EXE ") == "chrome"
    assert normalize_app_name("notepad") == "notepad"
