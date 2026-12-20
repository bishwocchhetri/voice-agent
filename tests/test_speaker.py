from pathlib import Path
import wave

import numpy as np
import pytest

from voice_agent.audio.speaker import SpeakerVerifier


class FakeStream:
    def __init__(self):
        self.waveform = None
        self.finished = False

    def accept_waveform(self, sample_rate, waveform):
        assert sample_rate == 16000
        self.waveform = waveform

    def input_finished(self):
        self.finished = True


class FakeExtractor:
    """Maps audio to a 3-dim vector derived from its mean."""

    dim = 3

    def create_stream(self):
        return FakeStream()

    def compute(self, stream):
        if stream.waveform is None or not stream.finished:
            return None
        return [float(np.mean(stream.waveform)), 1.0, 0.0]


def make_verifier(tmp_path, threshold=0.7):
    return SpeakerVerifier(
        profile_path=tmp_path / "profile.npy", threshold=threshold, extractor=FakeExtractor()
    )


def test_verify_before_enrollment_raises(tmp_path):
    verifier = make_verifier(tmp_path)
    assert not verifier.enrolled
    with pytest.raises(ValueError, match="enroll"):
        verifier.verify(np.ones(100, dtype=np.float32))


def test_enroll_and_verify(tmp_path):
    verifier = make_verifier(tmp_path)
    verifier.enroll([np.full(100, 2.0, dtype=np.float32)])
    assert verifier.enrolled
    assert verifier.verify(np.full(100, 2.0, dtype=np.float32))
    assert not verifier.verify(np.full(100, -2.0, dtype=np.float32))


def test_profile_persists(tmp_path):
    make_verifier(tmp_path).enroll([np.full(100, 2.0, dtype=np.float32)])
    again = make_verifier(tmp_path)
    assert again.enrolled
    assert again.verify(np.full(100, 2.0, dtype=np.float32))


def test_enroll_empty_raises(tmp_path):
    with pytest.raises(ValueError, match="no speech"):
        make_verifier(tmp_path).enroll([np.zeros(0, dtype=np.float32)])


def test_threshold_is_enforced(tmp_path):
    verifier = make_verifier(tmp_path, threshold=0.99)
    verifier.enroll([np.full(100, 2.0, dtype=np.float32)])
    assert verifier.similarity(np.full(100, 2.0, dtype=np.float32)) > 0.99
    assert not verifier.verify(np.full(100, -2.0, dtype=np.float32))


def test_missing_model_has_a_clear_error(tmp_path):
    with pytest.raises(FileNotFoundError, match="not found"):
        SpeakerVerifier(model_path=tmp_path / "missing.onnx", profile_path=tmp_path / "p.npy")


# -- real model integration (skipped when the models are not downloaded) ------

ROOT = Path(__file__).resolve().parents[1]
MODEL = ROOT / "models" / "speaker" / "wespeaker_en_voxceleb_CAM++_LM.onnx"
PIPER = ROOT / "models" / "piper" / "en_US-lessac-medium.onnx"


def _speech_16k(text, path):
    from voice_agent.audio.tts import PiperSpeaker
    from voice_agent.audio.wav import load_wav

    speaker = PiperSpeaker(PIPER)
    pcm = speaker.synthesize(text)
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(speaker.sample_rate)
        handle.writeframes(pcm.tobytes())
    return load_wav(path)


@pytest.mark.skipif(
    not (MODEL.exists() and PIPER.exists()), reason="speaker or piper model not downloaded"
)
def test_same_voice_matches_and_other_audio_does_not(tmp_path):
    verifier = SpeakerVerifier(model_path=MODEL, profile_path=tmp_path / "profile.npy", threshold=0.7)
    first = _speech_16k("the quick brown fox jumps over the lazy dog", tmp_path / "a.wav")
    second = _speech_16k("please open the browser for me", tmp_path / "b.wav")
    verifier.enroll([first])
    assert verifier.verify(second)  # same voice, different words
    assert not verifier.verify(np.zeros(16000, dtype=np.float32))  # silence is not me
