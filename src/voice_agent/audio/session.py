"""Voice session: mic -> wake word -> VAD -> STT -> agent pipeline -> TTS.

`iter_utterances` and `record_once` are the state machines and take plain
block streams, so they are testable without a microphone. `VoiceSession`
wires them to real hardware and the kill switch.
"""
from __future__ import annotations

from collections import deque
from contextlib import nullcontext
from dataclasses import dataclass
from typing import Any, Callable, Iterable, Iterator, Protocol

import numpy as np

from ..errors import StopListening
from ..kill_switch import KillSwitch
from ..latency import LatencyTracker


class WakeWord(Protocol):
    def score(self, chunk: np.ndarray) -> float: ...


class Vad(Protocol):
    def probability(self, chunk: np.ndarray) -> float: ...

    def reset(self) -> None: ...


class Stt(Protocol):
    def transcribe(self, audio: np.ndarray) -> str: ...


@dataclass(frozen=True)
class ListenSettings:
    sample_rate: int = 16000
    block_size: int = 512
    wakeword_threshold: float = 0.5
    vad_threshold: float = 0.5
    silence_seconds: float = 0.8
    min_speech_seconds: float = 0.25
    max_record_seconds: float = 15.0
    no_speech_timeout: float = 5.0
    pre_roll_seconds: float = 0.3


def _join(blocks: list[np.ndarray]) -> np.ndarray:
    if not blocks:
        return np.zeros(0, dtype=np.float32)
    return np.concatenate(blocks)


def iter_utterances(
    blocks: Iterable[np.ndarray],
    wakeword: WakeWord,
    vad: Vad,
    settings: ListenSettings,
    latency: LatencyTracker | None = None,
) -> Iterator[np.ndarray]:
    """Turn a block stream into complete utterances.

    Wakes on the wake word, records while speech is detected, stops after
    enough silence, and gives up when nobody speaks after the wake word.
    """
    frame_seconds = settings.block_size / settings.sample_rate
    silence_frames_needed = max(1, round(settings.silence_seconds / frame_seconds))
    speech_frames_needed = max(1, round(settings.min_speech_seconds / frame_seconds))
    max_frames = max(1, round(settings.max_record_seconds / frame_seconds))
    no_speech_frames = max(1, round(settings.no_speech_timeout / frame_seconds))
    pre_roll_frames = max(1, round(settings.pre_roll_seconds / frame_seconds))

    pre_roll: deque[np.ndarray] = deque(maxlen=pre_roll_frames)
    recording: list[np.ndarray] | None = None
    speech_frames = silence_frames = recorded_frames = waited_frames = 0

    for block in blocks:
        block = np.asarray(block, dtype=np.float32).reshape(-1)
        if len(block) != settings.block_size:
            continue
        if recording is None:
            timer = latency.time("wakeword") if latency else nullcontext()
            with timer:
                hot = wakeword.score(block) >= settings.wakeword_threshold
            pre_roll.append(block)
            if hot:
                recording = list(pre_roll)
                pre_roll.clear()
                vad.reset()
                speech_frames = silence_frames = recorded_frames = waited_frames = 0
            continue

        timer = latency.time("vad") if latency else nullcontext()
        with timer:
            probability = vad.probability(block)
        recording.append(block)
        recorded_frames += 1
        if probability >= settings.vad_threshold:
            speech_frames += 1
            silence_frames = 0
        elif speech_frames:
            silence_frames += 1
        else:
            waited_frames += 1

        finished = (
            (speech_frames >= speech_frames_needed and silence_frames >= silence_frames_needed)
            or recorded_frames >= max_frames
            or (speech_frames == 0 and waited_frames >= no_speech_frames)
        )
        if finished:
            utterance = _join(recording)
            usable = speech_frames >= speech_frames_needed
            recording = None
            vad.reset()
            if usable:
                yield utterance


def record_once(
    blocks: Iterable[np.ndarray],
    vad: Vad,
    settings: ListenSettings,
    max_seconds: float = 6.0,
) -> np.ndarray:
    """Record one VAD-gated utterance without a wake word (confirmations)."""
    frame_seconds = settings.block_size / settings.sample_rate
    silence_needed = max(1, round(settings.silence_seconds / frame_seconds))
    speech_needed = max(1, round(settings.min_speech_seconds / frame_seconds))
    max_frames = max(1, round(max_seconds / frame_seconds))
    no_speech_frames = max(1, round(settings.no_speech_timeout / frame_seconds))

    vad.reset()
    recorded: list[np.ndarray] = []
    speech = silence = waited = 0
    for block in blocks:
        block = np.asarray(block, dtype=np.float32).reshape(-1)
        if len(block) != settings.block_size:
            continue
        probability = vad.probability(block)
        recorded.append(block)
        if probability >= settings.vad_threshold:
            speech += 1
            silence = 0
        elif speech:
            silence += 1
        else:
            waited += 1
        if (
            (speech >= speech_needed and silence >= silence_needed)
            or len(recorded) >= max_frames
            or (speech == 0 and waited >= no_speech_frames)
        ):
            break
    return _join(recorded)


class VoiceSession:
    """The full voice loop, wired to real hardware by the CLI."""

    def __init__(
        self,
        *,
        agent,
        wakeword: WakeWord,
        vad: Vad,
        stt: Stt,
        settings: ListenSettings,
        mic_factory,
        kill_switch: KillSwitch | None = None,
        speak: Callable[[str], None] | None = None,
        blocks_holder: dict[str, Any] | None = None,
        verify_speaker: Callable[[np.ndarray], bool] | None = None,
    ) -> None:
        self._agent = agent
        self._wakeword = wakeword
        self._vad = vad
        self._stt = stt
        self._settings = settings
        self._mic_factory = mic_factory
        self._kill = kill_switch or KillSwitch()
        self._speak = speak
        self._verify_speaker = verify_speaker
        # Lets the CLI's confirmer record answers from the same mic stream.
        self._blocks_holder = blocks_holder

    @staticmethod
    def _gated(blocks: Iterable[np.ndarray], kill: KillSwitch) -> Iterator[np.ndarray]:
        """Stop feeding blocks as soon as the kill switch is set."""
        for block in blocks:
            if kill.is_set():
                return
            yield block

    def run(self) -> None:
        with self._mic_factory() as mic:
            blocks = mic.blocks()
            if self._blocks_holder is not None:
                self._blocks_holder["blocks"] = blocks
            while True:
                self._kill.reset()
                for utterance in iter_utterances(
                    self._gated(blocks, self._kill),
                    self._wakeword,
                    self._vad,
                    self._settings,
                ):
                    if self._kill.is_set():
                        break
                    tracker = LatencyTracker()
                    # Speaker check happens before the audio is even transcribed.
                    if self._verify_speaker is not None:
                        with tracker.time("speaker"):
                            trusted = self._verify_speaker(utterance)
                        if not trusted:
                            print("ignoring: voice does not match the enrolled speaker")
                            if self._speak:
                                self._speak("I don't recognize that voice.")
                            continue
                    with tracker.time("stt"):
                        text = self._stt.transcribe(utterance)
                    if not text:
                        print("(heard nothing intelligible)")
                        continue
                    print(f"heard: {text}")
                    try:
                        outcome = self._agent.handle(
                            text, latency=tracker, should_cancel=self._kill.is_set
                        )
                    except StopListening:
                        self._kill.trigger()
                        print("kill switch phrase heard")
                        break
                    if outcome.message:
                        print(outcome.message)
                    if self._speak and outcome.message and not self._kill.is_set():
                        with tracker.time("tts"):
                            self._speak(outcome.message[:300])
                    print(f"latency: {tracker.format()}")
                # The inner loop only ends early on a kill switch; otherwise
                # the mic stream itself ended, so stop instead of spinning.
                if not self._kill.is_set():
                    break
