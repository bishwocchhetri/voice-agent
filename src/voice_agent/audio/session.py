"""Voice session: mic -> wake word -> VAD -> STT -> agent pipeline.

`iter_utterances` is the state machine and takes plain block streams, so it
is testable without a microphone. `VoiceSession` wires it to real hardware.
"""
from __future__ import annotations

from collections import deque
from contextlib import nullcontext
from dataclasses import dataclass
from typing import Iterable, Iterator, Protocol

import numpy as np

from ..errors import StopListening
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
            utterance = np.concatenate(recording)
            usable = speech_frames >= speech_frames_needed
            recording = None
            vad.reset()
            if usable:
                yield utterance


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
    ) -> None:
        self._agent = agent
        self._wakeword = wakeword
        self._vad = vad
        self._stt = stt
        self._settings = settings
        self._mic_factory = mic_factory

    def run(self) -> None:
        with self._mic_factory() as mic:
            # Only the recording part is timed here; STT and agent get their
            # own tracker per command so the report is per-command.
            for utterance in iter_utterances(
                mic.blocks(), self._wakeword, self._vad, self._settings
            ):
                tracker = LatencyTracker()
                with tracker.time("stt"):
                    text = self._stt.transcribe(utterance)
                if not text:
                    print("(heard nothing intelligible)")
                    continue
                print(f"heard: {text}")
                try:
                    outcome = self._agent.handle(text, latency=tracker)
                except StopListening:
                    print("kill switch: stopped listening")
                    return
                if outcome.message:
                    print(outcome.message)
                print(f"latency: {tracker.format()}")
