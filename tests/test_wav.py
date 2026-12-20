import wave

import numpy as np
import pytest

from voice_agent.audio.wav import load_wav


def _write_wav(path, rate, channels, data: bytes, width=2):
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(channels)
        handle.setsampwidth(width)
        handle.setframerate(rate)
        handle.writeframes(data)


def test_stereo_22050_is_converted_to_16k_mono(tmp_path):
    rate = 22050
    t = np.arange(rate, dtype=np.float32) / rate
    tone = (np.sin(2 * np.pi * 440 * t) * 16000).astype(np.int16)
    path = tmp_path / "tone.wav"
    _write_wav(path, rate, 2, np.repeat(tone, 2).tobytes())

    audio = load_wav(path)

    assert audio.dtype == np.float32
    assert abs(len(audio) - 16000) < 10  # resampled to 1 second at 16 kHz
    assert np.max(np.abs(audio)) > 0.1


def test_rejects_non_16_bit(tmp_path):
    path = tmp_path / "eight.wav"
    _write_wav(path, 16000, 1, b"\x80" * 100, width=1)
    with pytest.raises(ValueError, match="16-bit"):
        load_wav(path)


def test_rejects_non_wav(tmp_path):
    path = tmp_path / "fake.wav"
    path.write_text("this is not audio", encoding="utf-8")
    with pytest.raises(ValueError, match="not a valid wav"):
        load_wav(path)
