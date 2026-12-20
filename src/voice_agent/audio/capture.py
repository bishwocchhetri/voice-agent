"""Microphone capture: fixed-size 16 kHz mono blocks."""
from __future__ import annotations

from typing import Iterator

import numpy as np


def list_input_devices() -> str:
    """Human readable list of input devices (used by --list-devices)."""
    import sounddevice as sd

    lines = []
    for index, device in enumerate(sd.query_devices()):
        if device["max_input_channels"] > 0:
            lines.append(f"{index}: {device['name']} ({device['max_input_channels']} in)")
    return "\n".join(lines) or "no input devices found"


class Microphone:
    """Context manager yielding float32 blocks in [-1, 1]."""

    def __init__(
        self,
        sample_rate: int = 16000,
        block_size: int = 512,
        device: int | None = None,
    ) -> None:
        self.sample_rate = sample_rate
        self.block_size = block_size
        self.device = device
        self._stream = None

    def __enter__(self) -> "Microphone":
        import sounddevice as sd

        self._stream = sd.InputStream(
            samplerate=self.sample_rate,
            blocksize=self.block_size,
            channels=1,
            dtype="int16",
            device=self.device,
        )
        self._stream.start()
        return self

    def __exit__(self, *exc_info) -> None:
        if self._stream is not None:
            self._stream.stop()
            self._stream.close()
            self._stream = None

    def blocks(self) -> Iterator[np.ndarray]:
        """Yield blocks until the caller stops or the stream closes."""
        if self._stream is None:
            raise RuntimeError("use Microphone as a context manager")
        while True:
            data, _overflowed = self._stream.read(self.block_size)
            yield data[:, 0].astype(np.float32) / 32768.0
