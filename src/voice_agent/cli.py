"""Entry point: text REPL, voice loop and offline checks."""
from __future__ import annotations

import argparse
import getpass
import json
import logging
import sys
from pathlib import Path
from typing import Any

from .audit import AuditLog
from .config import Config, load_config
from .errors import ConfigError, StopListening, VoiceAgentError
from .logging_setup import setup_logging
from .pipeline import Agent
from .platform import get_platform
from .policy.engine import PolicyEngine, store_pin
from .router import Router
from .tools.base import ToolContext, ToolSpec
from .tools.builtin import register_builtin_tools
from .tools.registry import ToolRegistry


class ConsoleConfirmer:
    """Asks the person at the keyboard. EOF or anything but yes means no."""

    def confirm(self, tool: ToolSpec, args: dict[str, Any]) -> bool:
        print(f"\n  {tool.name} ({tool.risk.label} risk): {json.dumps(args, ensure_ascii=False)}")
        try:
            answer = input("  Allow? [y/N] ").strip().lower()
        except EOFError:
            return False
        return answer in {"y", "yes"}

    def request_pin(self, tool: ToolSpec, args: dict[str, Any]) -> str | None:
        try:
            return getpass.getpass("  Confirmation PIN: ")
        except EOFError:
            return None


def build_agent(config: Config, confirmer: Any | None = None) -> Agent:
    """Wire all components together from the config."""
    logger = setup_logging(config)
    audit = AuditLog(config.get("logging.audit_file", "logs/audit.jsonl"))
    platform = get_platform()
    registry = ToolRegistry()
    register_builtin_tools(registry, config)
    context = ToolContext(
        config=config,
        platform=platform,
        audit=audit,
        logger=logger,
        dry_run=config.dry_run,
    )
    policy = PolicyEngine(config, audit)
    router = Router(config, registry.specs())
    return Agent(
        config=config,
        router=router,
        registry=registry,
        policy=policy,
        confirmer=confirmer or ConsoleConfirmer(),
        audit=audit,
        logger=logger,
        context=context,
    )


def _set_pin() -> int:
    pin = getpass.getpass("New confirmation PIN (min 4 characters): ")
    if len(pin.strip()) < 4:
        print("PIN too short (min 4 characters)", file=sys.stderr)
        return 2
    if pin != getpass.getpass("Repeat PIN: "):
        print("PINs do not match", file=sys.stderr)
        return 2
    try:
        store_pin(pin)
    except Exception as exc:  # noqa: BLE001 - keyring backends vary
        print(f"could not store PIN in the OS keyring: {exc}", file=sys.stderr)
        return 2
    print("PIN stored in the OS keyring")
    return 0


def _audit_tail(config: Config, count: int) -> int:
    """Review the audit log: verify the chain, then show the last N records."""
    path = Path(config.get("logging.audit_file", "logs/audit.jsonl"))
    ok, message = AuditLog.verify(path)
    print(("audit OK: " if ok else "AUDIT FAILED: ") + message)
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines()[-max(1, count):]:
            if not line.strip():
                continue
            record = json.loads(line)
            data = json.dumps(record.get("data", {}), ensure_ascii=False)
            print(f"{record['seq']:>5} {record['ts']} {record['event']:<18} {data[:120]}")
    return 0 if ok else 1


def _run_once(agent: Agent, command: str) -> int:
    from .latency import LatencyTracker

    tracker = LatencyTracker()
    try:
        outcome = agent.handle(command, latency=tracker)
    except StopListening:
        print("kill switch: stopped")
        return 0
    if outcome.message:
        print(outcome.message)
    print(f"latency: {tracker.format()}")
    return 0 if outcome.status != "error" else 1


def _repl(agent: Agent) -> int:
    print("voice-agent text mode. Type 'help' for examples, 'quit' to exit.")
    while True:
        try:
            line = input("agent> ")
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        command = line.strip()
        if not command:
            continue
        if command.lower() in {"quit", "exit", "q"}:
            return 0
        if command.lower() in {"help", "?"}:
            print("Examples:")
            for example in agent.examples():
                print(f"  {example}")
            print("  stop listening   (kill switch)")
            continue
        try:
            outcome = agent.handle(command)
        except StopListening:
            print("kill switch: stopped listening (no mic in text mode)")
            continue
        except KeyboardInterrupt:
            print("\ncancelled")
            continue
        if outcome.message:
            print(outcome.message)


def _transcribe(config: Config, wav_path: str) -> int:
    """Offline STT check with honest per-stage latency."""
    from .audio.stt import Transcriber
    from .audio.wav import load_wav
    from .latency import LatencyTracker

    try:
        audio = load_wav(wav_path)
    except (OSError, ValueError) as exc:
        print(f"could not read {wav_path}: {exc}", file=sys.stderr)
        return 2
    tracker = LatencyTracker()
    with tracker.time("model_load"):
        transcriber = Transcriber(
            model_size=str(config.get("stt.model", "small.en")),
            device=str(config.get("stt.device", "cpu")),
            compute_type=str(config.get("stt.compute_type", "int8")),
            download_root=config.get("stt.download_root"),
            beam_size=int(config.get("stt.beam_size", 1)),
            cpu_threads=int(config.get("stt.cpu_threads", 8)),
        )
    with tracker.time("stt"):
        text = transcriber.transcribe(audio)
    print(f"text: {text}")
    print(f"audio: {len(audio) / 16000:.2f}s | latency: {tracker.format()}")
    return 0 if text else 1


def _say(config: Config, text: str) -> int:
    """Speak one sentence with Piper and exit."""
    from .audio.tts import PiperSpeaker

    try:
        speaker = PiperSpeaker(
            config.get("tts.model_path", "models/piper/en_US-lessac-medium.onnx")
        )
    except (OSError, FileNotFoundError) as exc:
        print(f"could not load piper voice: {exc}", file=sys.stderr)
        return 2
    speaker.speak(text)
    return 0


def _enroll_speaker(config: Config, wav_files: list[str]) -> int:
    """Enroll the user's voice for speaker verification."""
    from .audio.speaker import SpeakerVerifier
    from .audio.wav import load_wav

    try:
        verifier = SpeakerVerifier(
            model_path=config.get(
                "speaker_verification.model_path",
                "models/speaker/wespeaker_en_voxceleb_CAM++_LM.onnx",
            ),
            profile_path=config.get("speaker_verification.profile_path", "models/speaker/profile.npy"),
            threshold=float(config.get("speaker_verification.threshold", 0.7)),
        )
    except (OSError, ValueError) as exc:
        print(f"could not load speaker model: {exc}", file=sys.stderr)
        return 2

    if wav_files:
        utterances = []
        for wav in wav_files:
            try:
                utterances.append(load_wav(wav))
            except (OSError, ValueError) as exc:
                print(f"could not read {wav}: {exc}", file=sys.stderr)
                return 2
    else:
        from .audio.capture import Microphone
        from .audio.session import ListenSettings, record_once
        from .audio.vad import SileroVad

        settings = ListenSettings(
            sample_rate=int(config.get("audio.sample_rate", 16000)),
            block_size=int(config.get("audio.block_size", 512)),
            silence_seconds=float(config.get("audio.silence_seconds", 0.8)),
            min_speech_seconds=float(config.get("audio.min_speech_seconds", 0.25)),
            no_speech_timeout=float(config.get("audio.no_speech_timeout", 5)),
        )
        try:
            vad = SileroVad(config.get("vad.model_path", "models/silero/silero_vad.onnx"), settings.sample_rate)
        except (OSError, FileNotFoundError) as exc:
            print(f"could not load VAD model: {exc}", file=sys.stderr)
            return 2
        utterances = []
        try:
            with Microphone(
                settings.sample_rate, settings.block_size, config.get("audio.input_device")
            ) as mic:
                mic_blocks = mic.blocks()
                for index in range(3):
                    print(f"Say a short sentence ({index + 1}/3)...")
                    utterances.append(record_once(mic_blocks, vad, settings, max_seconds=8))
        except Exception as exc:  # noqa: BLE001 - PortAudio errors are not OSError
            print(f"audio input failed: {exc}", file=sys.stderr)
            return 2

    try:
        verifier.enroll(utterances)
    except ValueError as exc:
        print(f"could not enroll: {exc}", file=sys.stderr)
        return 2
    print(f"Speaker profile saved to {verifier.profile_path}")
    return 0


def _voice(config: Config) -> int:
    """The live loop: mic -> wake word -> VAD -> STT -> agent -> TTS."""
    import numpy as np

    from .audio.capture import Microphone
    from .audio.confirm import VoiceConfirmer
    from .audio.session import ListenSettings, VoiceSession, record_once
    from .audio.stt import Transcriber
    from .audio.tts import PiperSpeaker
    from .audio.vad import SileroVad
    from .audio.wakeword import WakeWordDetector
    from .kill_switch import KillSwitch
    from .platform.hotkey import HotkeyListener

    settings = ListenSettings(
        sample_rate=int(config.get("audio.sample_rate", 16000)),
        block_size=int(config.get("audio.block_size", 512)),
        wakeword_threshold=float(config.get("wakeword.threshold", 0.5)),
        vad_threshold=float(config.get("vad.threshold", 0.5)),
        silence_seconds=float(config.get("audio.silence_seconds", 0.8)),
        min_speech_seconds=float(config.get("audio.min_speech_seconds", 0.25)),
        max_record_seconds=float(config.get("audio.max_record_seconds", 15)),
        no_speech_timeout=float(config.get("audio.no_speech_timeout", 5)),
        pre_roll_seconds=float(config.get("audio.pre_roll_seconds", 0.3)),
    )

    kill = KillSwitch()
    # Filled by VoiceSession with the mic block stream so the confirmer can
    # record answers from the same stream.
    blocks_holder: dict = {}

    def record_answer():
        blocks = blocks_holder.get("blocks")
        if blocks is None:
            return np.zeros(0, dtype=np.float32)
        return record_once(blocks, vad, settings)

    try:
        print("loading models...")
        wakeword = WakeWordDetector(
            model=str(config.get("wakeword.model", "hey_jarvis")),
            threshold=settings.wakeword_threshold,
            model_path=config.get("wakeword.model_path"),
            melspec_path=config.get("wakeword.melspec_path"),
            embedding_path=config.get("wakeword.embedding_path"),
        )
        vad = SileroVad(
            config.get("vad.model_path", "models/silero/silero_vad.onnx"),
            settings.sample_rate,
        )
        stt = Transcriber(
            model_size=str(config.get("stt.model", "small.en")),
            device=str(config.get("stt.device", "cpu")),
            compute_type=str(config.get("stt.compute_type", "int8")),
            download_root=config.get("stt.download_root"),
            beam_size=int(config.get("stt.beam_size", 1)),
            cpu_threads=int(config.get("stt.cpu_threads", 8)),
        )
        speaker = PiperSpeaker(
            config.get("tts.model_path", "models/piper/en_US-lessac-medium.onnx"),
            stop_event=kill.event,
        )
        verifier = None
        if config.get("speaker_verification.enabled", False):
            from .audio.speaker import SpeakerVerifier

            verifier = SpeakerVerifier(
                model_path=config.get(
                    "speaker_verification.model_path",
                    "models/speaker/wespeaker_en_voxceleb_CAM++_LM.onnx",
                ),
                profile_path=config.get(
                    "speaker_verification.profile_path", "models/speaker/profile.npy"
                ),
                threshold=float(config.get("speaker_verification.threshold", 0.7)),
            )
            if not verifier.enrolled:
                print(
                    "speaker verification is enabled but no profile is enrolled "
                    "- run --enroll-speaker first",
                    file=sys.stderr,
                )
                return 2
    except (OSError, ValueError, FileNotFoundError) as exc:
        print(f"could not load audio models: {exc}", file=sys.stderr)
        return 2

    confirmer = VoiceConfirmer(
        speak=speaker.speak,
        record_answer=record_answer,
        transcribe=stt.transcribe,
        kill_switch=kill,
        verify_speaker=verifier.verify if verifier else None,
    )
    try:
        agent = build_agent(config, confirmer=confirmer)
    except VoiceAgentError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    hotkey = None
    combo = config.get("kill_switch.hotkey")
    if combo:
        try:
            hotkey = HotkeyListener(str(combo), kill.trigger)
            hotkey.start_listening()
        except VoiceAgentError as exc:
            print(f"warning: kill-switch hotkey unavailable: {exc}", file=sys.stderr)
            hotkey = None

    device = config.get("audio.input_device")
    session = VoiceSession(
        agent=agent,
        wakeword=wakeword,
        vad=vad,
        stt=stt,
        settings=settings,
        mic_factory=lambda: Microphone(
            settings.sample_rate, settings.block_size, device
        ),
        kill_switch=kill,
        speak=speaker.speak,
        blocks_holder=blocks_holder,
        verify_speaker=verifier.verify if verifier else None,
    )
    print(
        f"listening for '{config.get('wakeword.model', 'hey_jarvis')}' "
        f"- speak the wake word, then your command. "
        f"Kill switch: {combo or 'phrase only'} or 'stop listening'. Ctrl+C to stop."
    )
    try:
        session.run()
    except KeyboardInterrupt:
        print("\nstopped")
    except Exception as exc:  # noqa: BLE001 - PortAudio errors are not OSError
        print(f"audio input failed: {exc}", file=sys.stderr)
        return 2
    finally:
        if hotkey is not None:
            hotkey.stop()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="voice-agent",
        description="Fully local voice assistant for this laptop (text mode in phase 1).",
    )
    parser.add_argument("--config", default="config.yaml", help="path to config.yaml")
    parser.add_argument("--once", metavar="COMMAND", help="run one command and exit")
    parser.add_argument("--dry-run", action="store_true", help="show what would happen without executing")
    parser.add_argument("--set-pin", action="store_true", help="store the confirmation PIN in the OS keyring")
    parser.add_argument("--verify-audit", action="store_true", help="check the audit log hash chain")
    parser.add_argument("--audit-tail", type=int, metavar="N", help="verify and show the last N audit records")
    parser.add_argument("--voice", action="store_true", help="start the voice loop (mic + wake word + TTS)")
    parser.add_argument("--list-devices", action="store_true", help="list audio input devices")
    parser.add_argument("--transcribe", metavar="WAV", help="transcribe a wav file (offline STT test)")
    parser.add_argument("--say", metavar="TEXT", help="speak text with Piper and exit")
    parser.add_argument(
        "--enroll-speaker",
        nargs="*",
        metavar="WAV",
        help="enroll your voice for speaker verification (records from the mic, or uses the given wav files)",
    )
    args = parser.parse_args(argv)

    try:
        config = load_config(args.config)
    except ConfigError as exc:
        print(f"config error: {exc}", file=sys.stderr)
        return 2

    if args.set_pin:
        return _set_pin()
    if args.verify_audit:
        ok, message = AuditLog.verify(config.get("logging.audit_file", "logs/audit.jsonl"))
        print(("audit OK: " if ok else "AUDIT FAILED: ") + message)
        return 0 if ok else 1
    if args.audit_tail:
        return _audit_tail(config, args.audit_tail)
    if args.list_devices:
        from .audio.capture import list_input_devices

        print(list_input_devices())
        return 0
    if args.transcribe:
        return _transcribe(config, args.transcribe)
    if args.say:
        return _say(config, args.say)
    if args.enroll_speaker is not None:
        return _enroll_speaker(config, args.enroll_speaker)
    if args.voice:
        return _voice(config)
    if args.dry_run:
        config.data.setdefault("agent", {})["dry_run"] = True

    try:
        agent = build_agent(config)
    except VoiceAgentError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    if args.once is not None:
        return _run_once(agent, args.once)
    return _repl(agent)


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
