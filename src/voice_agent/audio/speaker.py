"""Speaker verification: accept only the enrolled voice.

Uses a WeSpeaker CAM++ ONNX model through sherpa-onnx (same onnxruntime
stack as the rest of the audio pipeline - no torch). The enrolled profile is
a normalized embedding saved under models/ (biometric data, git-ignored).

This is a layer against casual spoofing by another voice, not against replay:
a recording of your own voice still matches. HIGH risk actions therefore
always require the keyboard PIN on top.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

SAMPLE_RATE = 16000


class SpeakerVerifier:
    def __init__(
        self,
        model_path: str | Path = "models/speaker/wespeaker_en_voxceleb_CAM++_LM.onnx",
        profile_path: str | Path = "models/speaker/profile.npy",
        threshold: float = 0.7,
        num_threads: int = 1,
        extractor=None,  # injectable for tests
    ) -> None:
        if extractor is not None:
            self._extractor = extractor
        else:
            model = Path(model_path)
            # Check the model first: "not found" is the useful error even when
            # sherpa-onnx is not installed at all.
            if not model.exists():
                raise FileNotFoundError(
                    f"speaker model not found: {model} (see README: models section)"
                )
            import sherpa_onnx

            config = sherpa_onnx.SpeakerEmbeddingExtractorConfig(
                model=str(model), num_threads=num_threads
            )
            self._extractor = sherpa_onnx.SpeakerEmbeddingExtractor(config)
        self._profile_path = Path(profile_path)
        self._threshold = threshold
        self._profile: np.ndarray | None = (
            np.load(self._profile_path) if self._profile_path.exists() else None
        )

    @property
    def enrolled(self) -> bool:
        return self._profile is not None

    @property
    def profile_path(self) -> Path:
        return self._profile_path

    def embedding(self, audio: np.ndarray) -> np.ndarray:
        """Normalized speaker embedding for 16 kHz mono float32 audio."""
        stream = self._extractor.create_stream()
        stream.accept_waveform(
            sample_rate=SAMPLE_RATE, waveform=np.asarray(audio, dtype=np.float32)
        )
        stream.input_finished()
        value = self._extractor.compute(stream)
        if value is None:
            raise ValueError("could not compute a speaker embedding from this audio")
        vector = np.asarray(value, dtype=np.float32)
        norm = float(np.linalg.norm(vector))
        return vector / (norm or 1.0)

    def similarity(self, audio: np.ndarray) -> float:
        """Cosine similarity against the enrolled profile (-1 to 1)."""
        if self._profile is None:
            raise ValueError("no speaker profile enrolled; run --enroll-speaker")
        return float(np.dot(self.embedding(audio), self._profile))

    def verify(self, audio: np.ndarray) -> bool:
        """True when the audio matches the enrolled speaker."""
        return self.similarity(audio) >= self._threshold

    def enroll(self, utterances: list[np.ndarray]) -> None:
        """Average several utterances into a profile and save it."""
        embeddings = [self.embedding(item) for item in utterances if len(item)]
        if not embeddings:
            raise ValueError("no speech to enroll")
        profile = np.mean(embeddings, axis=0)
        profile /= float(np.linalg.norm(profile)) or 1.0
        self._profile = profile
        self._profile_path.parent.mkdir(parents=True, exist_ok=True)
        np.save(self._profile_path, profile)
