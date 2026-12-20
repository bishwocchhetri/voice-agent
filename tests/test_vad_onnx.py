"""Integration tests that need the downloaded ONNX models (skipped if absent)."""
from pathlib import Path

import numpy as np
import pytest

MODELS = Path(__file__).resolve().parents[1] / "models"
SILERO = MODELS / "silero" / "silero_vad.onnx"


@pytest.mark.skipif(not SILERO.exists(), reason="silero VAD model not downloaded")
def test_silence_has_low_speech_probability():
    from voice_agent.audio.vad import SileroVad

    vad = SileroVad(SILERO)
    probabilities = [vad.probability(np.zeros(512, dtype=np.float32)) for _ in range(5)]
    assert max(probabilities) < 0.3


@pytest.mark.skipif(not SILERO.exists(), reason="silero VAD model not downloaded")
def test_wrong_frame_size_is_rejected():
    from voice_agent.audio.vad import SileroVad

    vad = SileroVad(SILERO)
    with pytest.raises(ValueError, match="512"):
        vad.probability(np.zeros(256, dtype=np.float32))
