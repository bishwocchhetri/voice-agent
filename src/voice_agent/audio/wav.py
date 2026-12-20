"""WAV loading for offline STT tests: 16-bit PCM -> 16 kHz mono float32."""
from __future__ import annotations

import wave
from pathlib import Path

import numpy as np

TARGET_RATE = 16000


def load_wav(path: str | Path) -> np.ndarray:
    """Read a 16-bit PCM wav file as mono float32 at 16 kHz."""
    try:
        with wave.open(str(path), "rb") as handle:
            channels = handle.getnchannels()
            rate = handle.getframerate()
            width = handle.getsampwidth()
            frames = handle.readframes(handle.getnframes())
    except wave.Error as exc:
        raise ValueError(f"not a valid wav file: {exc}") from exc
    if width != 2:
        raise ValueError(f"expected 16-bit PCM, got {width * 8}-bit")
    data = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0
    if channels > 1:
        data = data.reshape(-1, channels).mean(axis=1)
    if rate != TARGET_RATE and len(data):
        # Simple linear resample: fine for speech at 16 kHz.
        target = int(len(data) / rate * TARGET_RATE)
        data = np.interp(
            np.linspace(0, len(data) - 1, target), np.arange(len(data)), data
        ).astype(np.float32)
    return data
