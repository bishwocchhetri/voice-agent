"""Append-only, hash-chained local audit log.

Every heard command, planned tool call, policy decision and result is
appended as one JSON line. Each record stores the hash of the previous
record, so editing or deleting history breaks the chain and
`voice-agent --verify-audit` reports it.

Appends take a cross-process file lock and re-read the tail first, so two
agents running at the same time (CLI + daemon) never fork the chain.
"""
from __future__ import annotations

import hashlib
import json
import os
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .errors import VoiceAgentError
from .logging_setup import redact

_GENESIS = "0" * 64


def _canonical(record: dict[str, Any]) -> bytes:
    """Stable bytes for hashing: same JSON text for the same record."""
    return json.dumps(
        record, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")


def _digest(record: dict[str, Any]) -> str:
    return hashlib.sha256(_canonical(record)).hexdigest()


class _FileLock:
    """Exclusive lock shared by all processes writing the audit log."""

    def __init__(self, path: Path) -> None:
        self._path = path
        self._handle = None

    def __enter__(self) -> "_FileLock":
        self._handle = open(self._path, "a+b")
        if os.name == "nt":
            import msvcrt

            self._handle.seek(0, os.SEEK_END)
            if self._handle.tell() == 0:
                self._handle.write(b"\0")
                self._handle.flush()
            self._handle.seek(0)
            msvcrt.locking(self._handle.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl

            fcntl.flock(self._handle.fileno(), fcntl.LOCK_EX)
        return self

    def __exit__(self, *exc_info) -> None:
        if self._handle is None:
            return
        try:
            if os.name == "nt":
                import msvcrt

                self._handle.seek(0)
                msvcrt.locking(self._handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl

                fcntl.flock(self._handle.fileno(), fcntl.LOCK_UN)
        finally:
            self._handle.close()
            self._handle = None


class AuditLog:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock_path = self.path.with_name(self.path.name + ".lock")
        self._lock = threading.Lock()
        last = self._last_record()
        self._seq = int(last["seq"]) + 1 if last else 0
        self._last_hash = str(last["hash"]) if last else _GENESIS

    # -- reading the tail ---------------------------------------------------

    def _last_record(self) -> dict[str, Any] | None:
        """Parse the last non-empty line without reading the whole file."""
        if not self.path.exists():
            return None
        with open(self.path, "rb") as handle:
            handle.seek(0, os.SEEK_END)
            size = handle.tell()
            if size == 0:
                return None
            chunk = 8192
            while True:
                start = max(0, size - chunk)
                handle.seek(start)
                data = handle.read(size - start)
                lines = [line for line in data.splitlines() if line.strip()]
                if lines:
                    try:
                        return json.loads(lines[-1])
                    except json.JSONDecodeError as exc:
                        if start == 0:
                            raise VoiceAgentError(
                                f"audit log is damaged ({self.path}): {exc}. "
                                "Run --verify-audit and keep the file for inspection."
                            ) from exc
                        chunk *= 2
                        continue
                if start == 0:
                    return None
                chunk *= 2

    def _sync_from_disk(self) -> None:
        last = self._last_record()
        if last is None:
            self._seq, self._last_hash = 0, _GENESIS
        else:
            self._seq = int(last["seq"]) + 1
            self._last_hash = str(last["hash"])

    # -- writing ------------------------------------------------------------

    def record(self, event: str, **data: Any) -> dict[str, Any]:
        """Append one record; returns it (already redacted and hashed)."""
        with self._lock, _FileLock(self._lock_path):
            self._sync_from_disk()  # another process may have appended
            record: dict[str, Any] = {
                "seq": self._seq,
                "ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
                "event": event,
                "data": redact(data),
                "prev": self._last_hash,
            }
            record["hash"] = _digest(record)
            with open(self.path, "a", encoding="utf-8") as handle:
                handle.write(json.dumps(record, ensure_ascii=False) + "\n")
                handle.flush()
                os.fsync(handle.fileno())
            self._seq += 1
            self._last_hash = record["hash"]
            return record

    # -- verification -------------------------------------------------------

    @staticmethod
    def verify(path: str | Path) -> tuple[bool, str]:
        """Check the whole chain. Returns (ok, human readable summary)."""
        audit_path = Path(path)
        if not audit_path.exists():
            return True, "no audit log yet"
        previous = _GENESIS
        count = 0
        for lineno, line in enumerate(audit_path.read_text(encoding="utf-8").splitlines(), 1):
            if not line.strip():
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                return False, f"line {lineno}: not valid JSON"
            stored = record.pop("hash", None)
            if stored is None:
                return False, f"line {lineno}: missing hash"
            if record.get("prev") != previous:
                return False, f"line {lineno}: broken chain (records removed or reordered)"
            if _digest(record) != stored:
                return False, f"line {lineno}: hash mismatch (record was modified)"
            previous = stored
            count += 1
        return True, f"{count} records verified"
