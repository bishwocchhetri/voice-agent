# voice-agent

A fully local, voice-controlled assistant for this laptop. Nothing leaves the
machine: no cloud APIs, no telemetry, and all inference runs locally. The core
works with the network off.

Built by [Bishwojit Chhetri](https://github.com/bishwocchhetri) · [portfolio](https://portfolio-27-two.vercel.app) · [LinkedIn](https://www.linkedin.com/in/bishwojit-mahatara-kshetri-55a265298/)

Tested on Windows 11 with a 13th Gen Intel Core i7-13620H, 16 GB RAM and no
NVIDIA GPU (CPU-only, int8).

## Status

All phases are done.

| Phase | Scope | Status |
|-------|-------|--------|
| 1 | Scaffold, config, logging, text CLI, GitHub repo | done |
| 2 | Tool registry + policy engine tests | done |
| 3 | Mic, wake word, VAD, STT | done |
| 4 | Piper TTS, spoken confirmations, kill switch | done |
| 5 | Full voice pipeline + dry-run mode | done |
| 6 | Hardening, red-team tests, autostart | done |
| 7 | Docs and security model | done |

## How it works

```
mic  or  typed text
  -> wake word (openWakeWord)      "hey jarvis"
  -> VAD (Silero)                  records while you speak
  -> STT (faster-whisper)           speech to text
  -> router                        rules first, local LLM second
  -> policy engine                 deterministic permissions
  -> tool executor                 registry + JSON-schema validation
  -> result                        printed and spoken (Piper)
```

Every stage is swappable through `config.yaml`, and the policy engine - not
the LLM - decides what may run.

## Requirements

- Windows 11 (the platform layer is Windows-only for now; other systems get a
  clear error instead of doing something surprising)
- Python 3.11+ (the audio stack needs prebuilt wheels: this project used 3.13)

## Setup

```powershell
cd ~/voice-agent
python -m venv .venv
.venv\Scripts\pip install -e ".[dev,audio]"
copy config.example.yaml config.yaml   # then edit it
```

Download the models (they are not in git, see [Models](#models)), then set a
confirmation PIN for high-risk actions (stored in the Windows Credential
Manager, never in the repo):

```powershell
.venv\Scripts\voice-agent --set-pin
```

## Usage

Text mode:

```powershell
.venv\Scripts\voice-agent
> volume up
> system info
> open notepad
> note buy milk
> list notes
> help
> quit
```

Voice mode (mic + wake word "hey jarvis" + VAD + Whisper + Piper):

```powershell
.venv\Scripts\voice-agent --voice
```

In voice mode, MEDIUM risk actions are confirmed out loud ("say yes or no") and
HIGH risk actions additionally need the keyboard PIN - voice alone never
authorizes a HIGH risk action. The kill switch is the global hotkey
`ctrl+alt+k` (configurable) or the phrase "stop listening".

Desktop app (chat window with the same pipeline, typed commands and the voice
loop in one place):

```powershell
.venv\Scripts\voice-agent-gui        # or: .venv\Scripts\voice-agent --gui
```

The window starts the mic automatically (`gui.auto_start_voice: false` in
config.yaml turns that off), shows the transcript, the tool and risk level of
every action, and asks for confirmation with dialogs instead of the terminal.
STOP cancels the current action; the "Stop mic" toggle ends the voice loop.

Other flags:

| Flag | Purpose |
|------|---------|
| `--once "command"` | run one command and exit |
| `--dry-run` | print what would happen without executing |
| `--voice` | start the voice loop |
| `--always-listen` | continuous listening: wake word once, then commands run without it |
| `--gui` | open the desktop app |
| `--say "text"` | speak text with Piper |
| `--list-devices` | list audio input devices |
| `--transcribe file.wav` | offline STT check with latency |
| `--enroll-speaker [WAV...]` | enroll your voice (records from the mic, or from wav files) |
| `--set-pin` | store the confirmation PIN in the OS keyring |
| `--verify-audit` | check the audit log hash chain |
| `--audit-tail N` | verify and show the last N audit records |

## Autostart (optional)

Start voice mode at logon with a per-user Startup shortcut (no admin rights):

```powershell
powershell -ExecutionPolicy Bypass -File scripts\autostart.ps1            # install
powershell -ExecutionPolicy Bypass -File scripts\autostart.ps1 -Uninstall # remove
```

## Models

Models are not in git (see `.gitignore`); they live under `models/`.

| Model | Path | Size |
|-------|------|------|
| Whisper `small` (multilingual, English + Nepali) | `models/whisper/` | ~484 MB |
| Silero VAD (ONNX) | `models/silero/silero_vad.onnx` | 2.2 MB |
| openWakeWord: melspectrogram, embedding, hey_jarvis | `models/openwakeword/` | 3.6 MB |
| Piper voice `en_US-lessac-medium` | `models/piper/` | 63 MB |
| Piper voice `ne_NP-google-medium` (Nepali) | `models/piper/` | 73 MB |
| Speaker embedding (WeSpeaker CAM++ VoxCeleb) | `models/speaker/` | 29 MB |
| Ollama `qwen2.5:3b` (optional LLM fallback) | managed by Ollama | ~2 GB |

How to download them:

```powershell
# Whisper (HuggingFace) - 'small' is multilingual; 'small.en' is English only
.venv\Scripts\python -c "from faster_whisper import WhisperModel; WhisperModel('small', device='cpu', compute_type='int8', download_root='models/whisper')"

# Silero VAD (ONNX)
New-Item -ItemType Directory -Force models\silero | Out-Null
Invoke-WebRequest "https://cdn.jsdelivr.net/gh/snakers4/silero-vad@master/src/silero_vad/data/silero_vad.onnx" -OutFile models\silero\silero_vad.onnx

# openWakeWord ONNX models (melspectrogram, embedding_model, hey_jarvis)
New-Item -ItemType Directory -Force models\openwakeword | Out-Null
$base = "https://huggingface.co/Younicorn/openWakeWord-ONNX/resolve/main/onnx"
Invoke-WebRequest "$base/melspectrogram.onnx" -OutFile models\openwakeword\melspectrogram.onnx
Invoke-WebRequest "$base/embedding_model.onnx" -OutFile models\openwakeword\embedding_model.onnx
Invoke-WebRequest "$base/wakeword_hey_jarvis.onnx" -OutFile models\openwakeword\hey_jarvis.onnx

# Piper voice
New-Item -ItemType Directory -Force models\piper | Out-Null
$piper = "https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/lessac/medium"
Invoke-WebRequest "$piper/en_US-lessac-medium.onnx" -OutFile models\piper\en_US-lessac-medium.onnx
Invoke-WebRequest "$piper/en_US-lessac-medium.onnx.json" -OutFile models\piper\en_US-lessac-medium.onnx.json

# Piper Nepali voice (optional: spoken replies in Nepali)
$nepali = "https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/ne/ne_NP/google/medium"
Invoke-WebRequest "$nepali/ne_NP-google-medium.onnx" -OutFile models\piper\ne_NP-google-medium.onnx
Invoke-WebRequest "$nepali/ne_NP-google-medium.onnx.json" -OutFile models\piper\ne_NP-google-medium.onnx.json

# Speaker embedding model (for optional speaker verification)
New-Item -ItemType Directory -Force models\speaker | Out-Null
Invoke-WebRequest "https://huggingface.co/csukuangfj/speaker-embedding-models/resolve/main/wespeaker_en_voxceleb_CAM++_LM.onnx" -OutFile models\speaker\wespeaker_en_voxceleb_CAM++_LM.onnx
```

## LLM fallback (optional)

Simple commands are matched by rules and never touch a model. Ambiguous
commands can fall back to a local LLM through [Ollama](https://ollama.com)
(fully local, no cloud):

```powershell
ollama pull qwen2.5:3b
```

```yaml
llm:
  enabled: true
  provider: ollama
  model: qwen2.5:3b
  base_url: http://127.0.0.1:11434 # must be local
```

The LLM is asked for constrained JSON (`{"tool": ..., "args": {...}}`), its tool
name must be one of the registered tools, the arguments are validated against
the tool schema, and the policy engine still decides whether anything runs. If
Ollama is down, the command is simply reported as not understood.

## Configuration reference

`config.example.yaml` is the canonical, commented configuration. Copy it to
`config.yaml` (git-ignored). Every setting has a safe default in code.

| Key | Meaning |
|-----|---------|
| `agent.name` | Assistant name used in messages |
| `agent.dry_run` | Print planned actions without executing |
| `logging.level` | `DEBUG`/`INFO`/`WARNING`/`ERROR` |
| `logging.file` | Structured JSON log path (rotating) |
| `logging.audit_file` | Append-only audit log path (hash-chained) |
| `logging.console_format` | `text` or `json` on the console |
| `logging.max_bytes`, `logging.backups` | Rotation size and count for the JSON log |
| `paths.allowed_folders` | File tools may only touch these folders |
| `paths.blocked_folders` | Always refused, even inside an allowed folder |
| `paths.notes_folder` | Where notes and reminders are stored |
| `paths.screenshots_folder` | Where screenshots are saved |
| `apps.<name>.command` | Argv of an allowlisted app, e.g. `["notepad.exe"]` |
| `policy.rate_limit_per_minute` | Max actions in any 60 s window |
| `policy.failed_pin_lockout` | Wrong PINs before lockout |
| `policy.lockout_seconds` | Lockout duration |
| `llm.enabled` | Enable the LLM fallback router |
| `llm.model` | Ollama model name (must support JSON output) |
| `llm.base_url` | Ollama endpoint; must be localhost |
| `llm.timeout_seconds` | Request timeout |
| `stt.model` | Whisper size (`small.en`, `base.en`, ...) |
| `stt.device`, `stt.compute_type` | `cpu`/`cuda`, `int8`/`float16` |
| `stt.cpu_threads` | Whisper threads (8 measured fastest here) |
| `stt.download_root` | Where Whisper models live |
| `audio.input_device` | Input device index or `null` for default |
| `audio.sample_rate`, `audio.block_size` | 16000 Hz, 512 samples (32 ms) |
| `audio.pre_roll_seconds` | Audio kept from before the wake word |
| `audio.silence_seconds` | Silence that ends a recording |
| `audio.min_speech_seconds` | Shortest accepted utterance |
| `audio.max_record_seconds` | Hard recording cap |
| `audio.no_speech_timeout` | Give up if nobody speaks after the wake word |
| `wakeword.model`, `wakeword.threshold` | Wake word and its sensitivity |
| `wakeword.model_path/melspec_path/embedding_path` | ONNX model files |
| `vad.model_path`, `vad.threshold` | Silero ONNX file and speech threshold |
| `tts.model_path` | Piper voice file |
| `kill_switch.hotkey` | Global hotkey, e.g. `ctrl+alt+k` |
| `speaker_verification.enabled` | Accept only the enrolled voice |
| `speaker_verification.model_path` | Speaker embedding ONNX model |
| `speaker_verification.profile_path` | Enrolled profile (biometric data, git-ignored) |
| `speaker_verification.threshold` | Cosine similarity threshold (0.7 default) |
| `tools.run_shell.enabled` | Enable the HIGH risk shell tool (off by default) |
| `tools.run_shell.allowed_commands` | Exact argv lists, addressed by name |

## Adding a tool

A tool is one small file. Create `src/voice_agent/tools/builtin/my_tool.py`:

```python
from ...risk import Risk
from ..base import ToolContext, ToolResult, ToolSpec


def register(registry, config) -> None:
    registry.register(
        ToolSpec(
            name="echo_note",
            description="Echo text back as a note.",
            schema={
                "type": "object",
                "properties": {"text": {"type": "string", "maxLength": 200}},
                "required": ["text"],
                "additionalProperties": False,
            },
            risk=Risk.LOW,  # LOW runs, MEDIUM confirms, HIGH confirms + PIN
            handler=_echo,
        )
    )


def _echo(ctx: ToolContext, args: dict) -> ToolResult:
    return ToolResult(ok=True, message=args["text"])
```

Then:

1. add the module to `_MODULES` in `tools/builtin/__init__.py`;
2. add a rule in `router/rules.py` if it should be reachable by voice;
3. add tests (see `tests/test_builtin_tools.py`).

Risk tiers come from the tool's `risk` field and are enforced by the policy
engine, not by the tool.

## Security model

### Trust boundaries

- **Untrusted:** transcribed speech, typed text, file names, web content, and
  anything the LLM returns. None of it can execute anything directly.
- **Trusted code:** router rules, the policy engine, the registry and the tool
  handlers. The LLM only ever *proposes* a tool call.

### Controls

- **Risk tiers:** LOW runs immediately; MEDIUM needs a confirmation; HIGH needs
  a confirmation *and* a keyboard PIN. Voice alone is not enough for HIGH
  because audio can be spoofed or replayed.
- **Deterministic policy:** the LLM never decides permissions; it cannot
  override a refusal.
- **Prompt-injection defense:** rules are fully anchored; LLM tool names are
  constrained to the registry; arguments are schema-validated; content read
  from files or pages is never routed back into tool calls (search matches
  file names only, `open_file` never reads content, `web_open_url` never
  scrapes).
- **Allowlists:** apps and folders only. Blocked folders (SSH keys, cloud
  credentials, browser profiles, `AppData`, Windows system folders) always win,
  even when nested in an allowed folder.
- **Argument validation:** every tool has a JSON schema; `additionalProperties:
  false` everywhere; paths are resolved first, so `..`, symlinks and junctions
  cannot escape, and Windows alternate data streams / device names are refused.
- **No shell strings:** subprocesses always get argv lists with `shell=False`.
  `run_shell` is disabled by default and, when enabled, can only run exact argv
  lists named in the config - never arbitrary text.
- **Local only:** no network server is exposed; the only server URL in the
  config (Ollama) must be localhost. There is no scraping and no cloud call.
- **Kill switch:** global hotkey (`ctrl+alt+k`) and the phrase "stop listening"
  halt recording, stop TTS playback and cancel a pending action at the last
  checkpoint.
- **Speaker verification (optional):** a WeSpeaker embeddings model checks that
  commands and confirmation answers come from the enrolled voice. Off by
  default; enroll with `--enroll-speaker`.
- **Rate limiting and lockout:** actions are rate limited; repeated wrong PINs
  lock all actions out for a while.
- **Audit log:** append-only, hash-chained JSONL of every command, planned tool
  call, policy decision and result. `--verify-audit` detects edits, removals
  and reordering.
- **Secrets:** the PIN lives in the Windows Credential Manager via the OS
  keyring - never in the repo or config. The secret scanner runs before every
  commit.

### Least privilege / sandboxing

Run as a normal user; never launch the assistant elevated. Keep `run_shell`
disabled. For stronger isolation of risky tools, run the whole agent inside a
Windows Sandbox or a VM, or from a separate non-admin account with tightly
scoped allowed folders.

### Known limitations

- Windows is the only platform implementation (others fail with a clear error).
- Speaker verification is optional and off by default. It compares voice
  embeddings, so a replay of your own voice still matches - it guards against
  another voice, not a recording. HIGH actions still require the keyboard PIN.
- The PIN protects against voice spoofing, not against someone who already has
  access to your unlocked session (the keyring is readable by your user).
- The LLM can misroute ambiguous commands; every proposal is still validated
  and policy-checked, but a wrong-but-valid LOW action (e.g. wrong volume
  direction) is possible.
- Whisper can hallucinate text on noise; short/empty results are dropped, and
  anything routed still passes through rules, schema validation and policy.
- Rate-limit and PIN-lockout state is per process and resets when the app
  restarts.
- The audit log detects tampering *within* the file, but a local admin could
  delete the entire file; there is no external anchor or off-machine copy.
- Wake word detection depends on the bundled model (`hey_jarvis` by default);
  false accepts are possible, which is why the policy engine gates everything.
- The kill-switch hotkey is only registered in voice mode; text mode uses
  Ctrl+C and the kill phrase.
- Model files are fetched over HTTPS from HuggingFace/GitHub without pinned
  checksums.

## Performance (measured on this laptop)

| Stage | Result |
|-------|--------|
| Rules-only command (volume up) | 3 ms end to end |
| STT, Whisper small.en int8, 8 threads | ~1.4 s for 1.6 s of audio |
| LLM fallback, warm | ~1.0-1.4 s |
| LLM fallback, first call | ~12 s (model load into RAM) |
| Idle wake word + VAD | 4.1% of one core |
| TTS synthesis | 82 ms for 0.73 s of speech |

Simple commands skip the LLM entirely, which keeps them far below the 4 s
spoken-command-to-action budget.

## Development

```powershell
.venv\Scripts\pytest
.venv\Scripts\python scripts\secret_scan.py   # staged files; exits 1 on findings
```

## Project layout

```
src/voice_agent/
  audio/        mic capture, VAD, wake word, STT, TTS, voice session
  platform/     all OS-specific code (Windows implementation, hotkey)
  policy/       deterministic permission engine
  router/       rules-first routing + local LLM fallback
  tools/        registry, schema validation, built-in tools
  config.py     YAML config loading and validation
  audit.py      hash-chained append-only audit log
  pipeline.py   route -> policy -> confirm -> execute
  cli.py        entry point (text REPL, voice loop, offline checks)
  gui.py        desktop app (Tkinter chat window around the same pipeline)
tests/          unit, integration and red-team tests
scripts/        secret scanner, autostart installer
```
