"""Text to speech with Piper (fully local).

Playback is chunked and checks a stop event between chunks, so the kill
switch silences the assistant promptly.
"""
from __future__ import annotations

import threading
from pathlib import Path

import numpy as np


class PiperSpeaker:
    def __init__(
        self,
        model_path: str | Path,
        stop_event: threading.Event | None = None,
        voice=None,  # injectable for tests
    ) -> None:
        self._stop = stop_event or threading.Event()
        if voice is not None:
            self._voice = voice
            return

        # Check the model first: "voice not found" is the more useful error.
        path = Path(model_path)
        if not path.exists():
            raise FileNotFoundError(
                f"piper voice not found: {path} (see README: models section)"
            )
        try:
            from piper_tts.voice import PiperVoice
        except ImportError:  # older releases used the 'piper' module name
            from piper.voice import PiperVoice

        self._voice = PiperVoice.load(str(path))

    @property
    def sample_rate(self) -> int:
        return int(self._voice.config.sample_rate)

    def synthesize(self, text: str) -> np.ndarray:
        """Whole utterance as int16 mono PCM at `sample_rate`."""
        chunks = [
            np.frombuffer(chunk.audio_int16_bytes, dtype=np.int16)
            for chunk in self._voice.synthesize(text)
        ]
        if not chunks:
            return np.zeros(0, dtype=np.int16)
        return np.concatenate(chunks)

    def _open_stream(self):
        import sounddevice as sd

        return sd.OutputStream(samplerate=self.sample_rate, channels=1, dtype="int16")

    def play(self, pcm: np.ndarray) -> None:
        """Play PCM in 100 ms slices, stopping when the stop event is set."""
        if len(pcm) == 0 or self._stop.is_set():
            return
        slice_size = max(1, self.sample_rate // 10)
        with self._open_stream() as stream:
            for start in range(0, len(pcm), slice_size):
                if self._stop.is_set():
                    break
                stream.write(pcm[start : start + slice_size])

    def speak(self, text: str) -> None:
        """Synthesize and play; a set stop event silences it immediately."""
        if not text.strip() or self._stop.is_set():
            return
        self.play(self.synthesize(text))
