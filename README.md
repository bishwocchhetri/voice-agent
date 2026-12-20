# voice-agent

A fully local, voice-controlled assistant for this laptop. Nothing leaves the
machine: no cloud APIs, no telemetry, and inference stays local. The core works
with the network off. Phase 1 is a text-mode CLI; audio arrives in later phases.

Tested on Windows 11 with a 13th Gen Intel Core i7-13620H, 16 GB RAM and no
NVIDIA GPU (CPU-only).

## Status

| Phase | Scope | Status |
|-------|-------|--------|
| 1 | Scaffold, config, logging, text CLI, GitHub repo | done |
| 2 | Tool registry + policy engine tests | done |
| 3 | Mic, wake word, VAD, STT | done |
| 4 | Piper TTS, spoken confirmations, kill switch | done |
| 5 | Full voice pipeline + dry-run mode | done |
| 6 | Hardening, red-team tests, autostart | done |
| 7 | Docs and security model | pending |

## Requirements

- Windows 11 (the platform layer currently implements Windows; other systems
  fail with a clear message instead of doing something surprising)
- Python 3.11+

## Setup

```powershell
cd ~/voice-agent
python -m venv .venv
.venv\Scripts\pip install -e ".[dev,audio]"
copy config.example.yaml config.yaml   # then edit it
```

(The audio stack needs Python <= 3.14 for prebuilt wheels; this venv uses 3.13.)

Set a confirmation PIN for high-risk actions (stored in the Windows Credential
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
HIGH risk actions additionally need the keyboard PIN. The kill switch is the
global hotkey `ctrl+alt+k` (configurable) or the phrase "stop listening".

Other useful flags: `--list-devices` (audio inputs), `--transcribe file.wav`
(offline STT check with latency), `--say "text"` (speak with Piper),
`--dry-run`, `--set-pin`, `--verify-audit`, `--audit-tail N` (verify and show
the last N audit records).

Commands go through the same pipeline in both modes:

```
text/voice -> router (rules first) -> policy engine -> tool executor -> result
```

The router never executes anything. The policy engine is plain deterministic
code: LOW risk runs immediately, MEDIUM asks for confirmation, HIGH asks for
confirmation plus a PIN. The LLM (later phase) can only propose tool calls and
can never override a policy decision.

## Security model (summary)

- Allowlisted apps and folders only; blocked folders (SSH keys, AWS config,
  browser profiles, `AppData`, Windows system folders) always win.
- Every tool has a JSON schema; arguments are validated before execution.
- No string-built shell commands. `run_shell` is disabled by default and, when
  enabled, only runs exact argv lists named in the config.
- Transcribed text, file content and web content are untrusted: content read
  from a file or page is displayed, never routed into tool calls.
- Append-only, hash-chained audit log (`logs/audit.jsonl`) of heard commands,
  planned calls, policy decisions and results. Verify with
  `voice-agent --verify-audit`.
- Rate limiting and PIN lockout after repeated failures.
- Secrets live in the OS keyring; `.gitignore` excludes models, logs, audio,
  screenshots and local config.

Known limitations are documented in phase 7.

## Development

```powershell
.venv\Scripts\pytest
python scripts\secret_scan.py   # scans staged files, exits 1 on findings
```

## Autostart (optional)

Start voice mode at logon with a per-user Startup shortcut (no admin rights):

```powershell
powershell -ExecutionPolicy Bypass -File scripts\autostart.ps1            # install
powershell -ExecutionPolicy Bypass -File scripts\autostart.ps1 -Uninstall # remove
```

## LLM fallback (optional)

Simple commands are matched by rules and never touch a model. Ambiguous
commands can fall back to a local LLM through [Ollama](https://ollama.com)
(fully local, no cloud):

```powershell
# install Ollama, then pull a small tool-calling model
ollama pull qwen2.5:3b
```

Enable it in `config.yaml`:

```yaml
llm:
  enabled: true
  provider: ollama
  model: qwen2.5:3b
  base_url: http://127.0.0.1:11434 # must be local
```

The LLM is asked for constrained JSON (`{"tool": ..., "args": {...}}`), its
tool name must be one of the registered tools, the arguments are validated
against the tool schema, and the policy engine still decides whether anything
runs. If Ollama is down, the command is simply reported as not understood.

## Models

Models are not in git (see `.gitignore`); they live under `models/`.

| Model | Path | Size |
|-------|------|------|
| Whisper `small.en` (faster-whisper / CTranslate2) | `models/whisper/` | ~484 MB |
| Silero VAD (ONNX) | `models/silero/silero_vad.onnx` | 2.2 MB |
| openWakeWord: melspectrogram, embedding, hey_jarvis | `models/openwakeword/` | 3.6 MB |
| Piper voice `en_US-lessac-medium` | `models/piper/` | 63 MB |

How to download them:

```powershell
# Whisper (HuggingFace)
.venv\Scripts\python -c "from faster_whisper import WhisperModel; WhisperModel('small.en', device='cpu', compute_type='int8', download_root='models/whisper')"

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
```

Model paths are configurable in `config.yaml` (`stt.download_root`,
`vad.model_path`, `wakeword.*_path`).
