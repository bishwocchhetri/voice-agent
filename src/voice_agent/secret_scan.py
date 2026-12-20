"""Lightweight secret scanner used before every commit.

This is a backstop, not a replacement for a real scanner like gitleaks: it
looks for high-signal patterns and never prints the secret itself.
Run it on staged files (default) or on explicit paths.
"""
from __future__ import annotations

import argparse
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Finding:
    file: str
    line: int
    kind: str


_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("private key block", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("github token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b")),
    ("aws access key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("openai-style key", re.compile(r"\bsk-[A-Za-z0-9]{20,}\b")),
    (
        "assigned secret",
        re.compile(
            r"(?i)\b(api[_-]?key|secret|token|password|passphrase|pin)\b"
            r"\s*[:=]\s*[\"'][^\"'\s]{6,}[\"']"
        ),
    ),
]

# Values that are obviously placeholders, not secrets.
_ALLOW_HINTS = (
    "changeme", "placeholder", "example", "your_", "your-", "<", "xxx",
    "***", "${", "$(", "redacted",
)
_SKIP_SUFFIXES = {
    ".png", ".jpg", ".jpeg", ".gif", ".ico", ".wav", ".mp3", ".onnx",
    ".bin", ".gguf", ".pdf", ".exe", ".dll",
}
_SKIP_DIRS = {".git", "venv", ".venv", "__pycache__", "models", "logs", "node_modules"}
_MAX_BYTES = 1024 * 1024


def scan_text(path: str, text: str) -> list[Finding]:
    findings: list[Finding] = []
    for lineno, line in enumerate(text.splitlines(), 1):
        lowered = line.lower()
        if any(hint in lowered for hint in _ALLOW_HINTS):
            continue
        for kind, pattern in _PATTERNS:
            if pattern.search(line):
                findings.append(Finding(path, lineno, kind))
    return findings


def _iter_files(paths: list[str]):
    for raw in paths:
        path = Path(raw)
        if path.is_dir():
            for child in path.rglob("*"):
                if child.is_file() and not (set(child.parts) & _SKIP_DIRS):
                    yield child
        elif path.is_file():
            yield path


def scan_paths(paths: list[str]) -> list[Finding]:
    findings: list[Finding] = []
    for file in _iter_files(paths):
        if file.suffix.lower() in _SKIP_SUFFIXES:
            continue
        try:
            if file.stat().st_size > _MAX_BYTES:
                continue
            text = file.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        findings.extend(scan_text(str(file), text))
    return findings


def staged_files() -> list[str]:
    completed = subprocess.run(
        ["git", "diff", "--cached", "--name-only", "--diff-filter=ACMR"],
        capture_output=True,
        text=True,
        check=True,
    )
    return [line for line in completed.stdout.splitlines() if line.strip()]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Scan for secrets before committing.")
    parser.add_argument("paths", nargs="*", help="files or folders (default: git staged files)")
    args = parser.parse_args(argv)
    paths = args.paths or staged_files()
    findings = scan_paths(paths)
    for finding in findings:
        # Never print the secret value itself.
        print(f"{finding.file}:{finding.line}: possible {finding.kind}")
    if findings:
        print("secret scan FAILED - remove the secret (store it in the OS keyring instead)")
        return 1
    print(f"secret scan clean ({len(paths)} paths)")
    return 0
