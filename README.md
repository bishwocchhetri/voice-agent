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
| 2 | Tool registry + policy engine tests | pending |
| 3 | Mic, wake word, VAD, STT | pending |
| 4 | Piper TTS, spoken confirmations, kill switch | pending |
| 5 | Full voice pipeline + dry-run mode | pending |
| 6 | Hardening, red-team tests, autostart | pending |
| 7 | Docs and security model | pending |

## Requirements

- Windows 11 (the platform layer currently implements Windows; other systems
  fail with a clear message instead of doing something surprising)
- Python 3.11+

## Setup

```powershell
cd ~/voice-agent
python -m venv .venv
.venv\Scripts\pip install -e ".[dev]"
copy config.example.yaml config.yaml   # then edit it
```

Set a confirmation PIN for high-risk actions (stored in the Windows Credential
Manager, never in the repo):

```powershell
.venv\Scripts\voice-agent --set-pin
```

## Usage (text mode)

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

Commands go through the same pipeline the voice mode will use:

```
text -> router (rules first) -> policy engine -> tool executor -> result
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

## Models

Models are not in git (see `.gitignore`). Download instructions and sizes will
be added with the audio phases; they are stored under `models/`.
