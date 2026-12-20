import threading

import numpy as np

from voice_agent.audio.tts import PiperSpeaker


class FakeChunk:
    def __init__(self, samples):
        self.audio_int16_bytes = samples.tobytes()


class FakeVoice:
    class config:
        sample_rate = 16000

    def __init__(self, chunks=1):
        self.chunks = chunks
        self.spoken = []

    def synthesize(self, text):
        self.spoken.append(text)
        for _ in range(self.chunks):
            yield FakeChunk(np.ones(500, dtype=np.int16))


class SpeakerHarness(PiperSpeaker):
    """PiperSpeaker with a fake voice and a fake output stream."""

    def __init__(self, voice, stop=None, on_write=None):
        super().__init__("unused.onnx", stop_event=stop, voice=voice)
        self.played = []
        self._on_write = on_write

    def _open_stream(self):
        speaker = self

        class Stream:
            def __enter__(self):
                return self

            def __exit__(self, *exc_info):
                return False

            def write(self, data):
                speaker.played.append(np.array(data))
                if speaker._on_write:
                    speaker._on_write()

        return Stream()


def test_speak_synthesizes_and_plays():
    voice = FakeVoice()
    speaker = SpeakerHarness(voice)
    speaker.speak("hello")
    assert voice.spoken == ["hello"]
    assert sum(len(chunk) for chunk in speaker.played) == 500


def test_empty_text_does_nothing():
    voice = FakeVoice()
    SpeakerHarness(voice).speak("   ")
    assert voice.spoken == []


def test_stop_before_speak_plays_nothing():
    stop = threading.Event()
    stop.set()
    voice = FakeVoice()
    speaker = SpeakerHarness(voice, stop=stop)
    speaker.speak("hello")
    assert voice.spoken == []
    assert speaker.played == []


def test_stop_during_playback_halts():
    stop = threading.Event()
    speaker = SpeakerHarness(FakeVoice(chunks=10), stop=stop, on_write=stop.set)
    speaker.speak("hello")
    assert len(speaker.played) < 4  # 10 chunks -> 4 slices; stopped after the first
