"""Wake word detection with openWakeWord (ONNX on CPU)."""
from __future__ import annotations

from pathlib import Path

import numpy as np


class WakeWordDetector:
    def __init__(
        self,
        model: str = "hey_jarvis",
        threshold: float = 0.5,
        model_path: str | Path | None = None,
        melspec_path: str | Path | None = None,
        embedding_path: str | Path | None = None,
    ) -> None:
        from openwakeword.model import Model

        self._threshold = threshold
        kwargs: dict = {"wakeword_models": [model], "inference_framework": "onnx"}
        if model_path and Path(model_path).exists():
            kwargs["wakeword_models"] = [str(model_path)]
        if melspec_path:
            kwargs["melspec_model_path"] = str(melspec_path)
        if embedding_path:
            kwargs["embedding_model_path"] = str(embedding_path)
        self._model = Model(**kwargs)

    def score(self, chunk: np.ndarray) -> float:
        """Highest wake word score for one block of float32 audio."""
        # openWakeWord expects int16 audio.
        samples = (np.asarray(chunk, dtype=np.float32) * 32767).astype(np.int16)
        predictions = self._model.predict(samples)
        return max((float(value) for value in predictions.values()), default=0.0)

    def detected(self, chunk: np.ndarray) -> bool:
        return self.score(chunk) >= self._threshold
