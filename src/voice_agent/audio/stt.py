"""Speech to text with faster-whisper (fully local, CPU int8)."""
from __future__ import annotations

from pathlib import Path

import numpy as np


def _model_is_local(model_size: str, download_root: str | Path | None) -> bool:
    """True when the model is already on disk, so loading can skip the network.

    faster-whisper otherwise asks HuggingFace for updates on every start,
    which is slow and breaks the "works with the network off" requirement.
    """
    if Path(model_size).exists():
        return True
    if not download_root:
        return False
    root = Path(download_root)
    return root.is_dir() and any(root.glob(f"*{model_size}*"))


class Transcriber:
    """Loads the Whisper model once and keeps it in memory."""

    def __init__(
        self,
        model_size: str = "small.en",
        device: str = "cpu",
        compute_type: str = "int8",
        download_root: str | Path | None = None,
        beam_size: int = 1,
        cpu_threads: int = 8,
    ) -> None:
        from faster_whisper import WhisperModel

        kwargs = {}
        if cpu_threads:
            kwargs["cpu_threads"] = cpu_threads
        self._model = WhisperModel(
            model_size,
            device=device,
            compute_type=compute_type,
            download_root=str(download_root) if download_root else None,
            num_workers=1,
            local_files_only=_model_is_local(model_size, download_root),
            **kwargs,
        )
        self._beam_size = beam_size

    def transcribe(self, audio: np.ndarray) -> str:
        """16 kHz mono float32 in, plain text out."""
        if len(audio) == 0:
            return ""
        segments, _info = self._model.transcribe(
            np.asarray(audio, dtype=np.float32),
            language="en",
            beam_size=self._beam_size,
            vad_filter=False,  # we already gated with VAD
        )
        return " ".join(segment.text.strip() for segment in segments).strip()
