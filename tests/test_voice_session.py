import numpy as np
import pytest

from voice_agent.audio.session import ListenSettings, iter_utterances


class FakeWakeWord:
    def __init__(self, triggers):
        self.triggers = set(triggers)
        self.calls = 0

    def score(self, chunk):
        self.calls += 1
        return 1.0 if self.calls in self.triggers else 0.0


class FakeVad:
    def __init__(self, pattern):
        self.pattern = list(pattern)
        self.index = 0
        self.resets = 0

    def probability(self, chunk):
        value = self.pattern[min(self.index, len(self.pattern) - 1)]
        self.index += 1
        return value

    def reset(self):
        self.resets += 1
        self.index = 0


SETTINGS = ListenSettings(
    silence_seconds=0.1,  # ~3 frames of 32 ms
    min_speech_seconds=0.05,  # ~2 frames
    max_record_seconds=1.0,  # ~31 frames
    no_speech_timeout=0.5,  # ~15 frames
    pre_roll_seconds=0.0,
)


def blocks(count):
    return [np.zeros(512, dtype=np.float32) for _ in range(count)]


SPEECH_THEN_SILENCE = [0.9] * 3 + [0.1] * 10


def test_utterance_is_captured_after_wake_word():
    utterances = list(
        iter_utterances(blocks(120), FakeWakeWord({3}), FakeVad(SPEECH_THEN_SILENCE), SETTINGS)
    )
    assert len(utterances) == 1
    assert utterances[0].dtype == np.float32
    assert len(utterances[0]) > 0


def test_no_wake_word_means_no_utterance():
    assert list(iter_utterances(blocks(50), FakeWakeWord(set()), FakeVad([0.9]), SETTINGS)) == []


def test_silence_after_wake_word_gives_up():
    assert list(iter_utterances(blocks(60), FakeWakeWord({1}), FakeVad([0.0]), SETTINGS)) == []


def test_max_record_seconds_cuts_off_endless_speech():
    utterances = list(iter_utterances(blocks(80), FakeWakeWord({1}), FakeVad([0.9]), SETTINGS))
    assert len(utterances) == 1
    frames = len(utterances[0]) / 512
    assert 25 <= frames <= 40  # about max_record_seconds worth of 32 ms frames


def test_two_utterances_from_one_stream():
    utterances = list(
        iter_utterances(blocks(100), FakeWakeWord({2, 50}), FakeVad(SPEECH_THEN_SILENCE), SETTINGS)
    )
    assert len(utterances) == 2


def test_tiny_noise_blip_is_not_yielded():
    # One single speech frame is below min_speech_seconds: dropped.
    utterances = list(
        iter_utterances(blocks(40), FakeWakeWord({1}), FakeVad([0.9] + [0.0] * 20), SETTINGS)
    )
    assert utterances == []


def test_vad_state_is_reset_between_recordings():
    vad = FakeVad(SPEECH_THEN_SILENCE)
    list(iter_utterances(blocks(100), FakeWakeWord({2, 50}), vad, SETTINGS))
    # reset on wake + reset after each finished utterance
    assert vad.resets >= 3


@pytest.mark.parametrize("bad_block", [np.zeros(0, dtype=np.float32)])
def test_empty_blocks_do_not_crash(bad_block):
    stream = [bad_block] + blocks(30)
    list(iter_utterances(stream, FakeWakeWord({5}), FakeVad(SPEECH_THEN_SILENCE), SETTINGS))


# -- record_once (confirmation answers, no wake word) --------------------------


def test_record_once_stops_after_silence():
    from voice_agent.audio.session import record_once

    audio = record_once(blocks(100), FakeVad(SPEECH_THEN_SILENCE), SETTINGS)
    frames = len(audio) / 512
    assert 4 <= frames <= 10


def test_record_once_gives_up_when_nobody_speaks():
    from voice_agent.audio.session import record_once

    audio = record_once(blocks(100), FakeVad([0.0]), SETTINGS)
    assert len(audio) / 512 <= 16


def test_record_once_respects_max_seconds():
    from voice_agent.audio.session import record_once

    audio = record_once(blocks(200), FakeVad([0.9]), SETTINGS, max_seconds=0.5)
    assert len(audio) / 512 <= 17
