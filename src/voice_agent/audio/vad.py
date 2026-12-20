"""Silero VAD (ONNX): speech probability for each 32 ms frame.

Using the ONNX model via onnxruntime avoids pulling in a full PyTorch
install on a CPU-only machine.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

WINDOW = 512  # samples per frame at 16 kHz


class SileroVad:
    def __init__(self, model_path: str | Path, sample_rate: int = 16000) -> None:
        model = Path(model_path)
        # Check the model first: "not found" is the useful error even when
        # onnxruntime is not installed at all.
        if not model.exists():
            raise FileNotFoundError(
                f"silero VAD model not found: {model} (see README: models section)"
            )
        import onnxruntime as ort

        self._rate = sample_rate
        # One thread is plenty for a 512-sample frame and keeps idle CPU low.
        options = ort.SessionOptions()
        options.intra_op_num_threads = 1
        options.inter_op_num_threads = 1
        self._session = ort.InferenceSession(
            str(model), sess_options=options, providers=["CPUExecutionProvider"]
        )
        self._input_names = {item.name for item in self._session.get_inputs()}
        self._state = np.zeros((2, 1, 128), dtype=np.float32)

    def reset(self) -> None:
        """Forget the previous utterance's context (call between recordings)."""
        self._state = np.zeros((2, 1, 128), dtype=np.float32)

    def probability(self, chunk: np.ndarray) -> float:
        """Speech probability for exactly one 512-sample float32 frame."""
        if len(chunk) != WINDOW:
            raise ValueError(f"VAD needs {WINDOW} samples per frame, got {len(chunk)}")
        feeds = {
            "input": np.asarray(chunk, dtype=np.float32).reshape(1, -1),
            "state": self._state,
        }
        if "sr" in self._input_names:
            feeds["sr"] = np.array(self._rate, dtype=np.int64)
        output, state = self._session.run(None, feeds)[:2]
        self._state = state
        return float(np.asarray(output).reshape(-1)[0])
