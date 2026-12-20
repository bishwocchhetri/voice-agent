"""Failure handling: missing models and broken audio must give clear errors."""
from __future__ import annotations

import numpy as np
import pytest

from voice_agent.errors import VoiceAgentError


def test_missing_vad_model_has_a_clear_error(tmp_path):
    from voice_agent.audio.vad import SileroVad

    with pytest.raises(FileNotFoundError, match="not found"):
        SileroVad(tmp_path / "missing.onnx")


def test_missing_piper_voice_has_a_clear_error(tmp_path):
    from voice_agent.audio.tts import PiperSpeaker

    with pytest.raises(FileNotFoundError, match="not found"):
        PiperSpeaker(tmp_path / "missing.onnx")


def test_bad_config_file_has_a_clear_error(tmp_path):
    from voice_agent.config import load_config
    from voice_agent.errors import ConfigError

    with pytest.raises(ConfigError):
        load_config(tmp_path / "nope.yaml")


def test_unsupported_os_is_reported(monkeypatch):
    import sys

    from voice_agent.platform import get_platform

    monkeypatch.setattr(sys, "platform", "linux")
    with pytest.raises(VoiceAgentError, match="supports Windows"):
        get_platform()
