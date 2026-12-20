"""Notes, timers and reminders.

Everything is stored as plain data under the configured notes folder.
Note text is never read back into the command pipeline, so notes cannot
become instructions.
"""
from __future__ import annotations

import json
import threading
from datetime import datetime

from ...errors import ToolError
from ...risk import Risk
from ..base import ToolContext, ToolResult, ToolSpec


def register(registry, config) -> None:
    registry.register(
        ToolSpec(
            name="add_note",
            description="Append a note.",
            schema={
                "type": "object",
                "properties": {"text": {"type": "string", "minLength": 1, "maxLength": 1000}},
                "required": ["text"],
                "additionalProperties": False,
            },
            risk=Risk.LOW,
            handler=_add_note,
        )
    )
    registry.register(
        ToolSpec(
            name="list_notes",
            description="Show the most recent notes.",
            schema={
                "type": "object",
                "properties": {"limit": {"type": "integer", "minimum": 1, "maximum": 50}},
                "additionalProperties": False,
            },
            risk=Risk.LOW,
            handler=_list_notes,
        )
    )
    registry.register(
        ToolSpec(
            name="set_timer",
            description="Start a timer for a number of seconds.",
            schema={
                "type": "object",
                "properties": {
                    "seconds": {"type": "integer", "minimum": 1, "maximum": 86400},
                    "label": {"type": "string", "maxLength": 100},
                },
                "required": ["seconds"],
                "additionalProperties": False,
            },
            risk=Risk.LOW,
            handler=_set_timer,
        )
    )
    registry.register(
        ToolSpec(
            name="add_reminder",
            description="Save a reminder.",
            schema={
                "type": "object",
                "properties": {"text": {"type": "string", "minLength": 1, "maxLength": 500}},
                "required": ["text"],
                "additionalProperties": False,
            },
            risk=Risk.LOW,
            handler=_add_reminder,
        )
    )
    registry.register(
        ToolSpec(
            name="list_reminders",
            description="Show saved reminders.",
            schema={"type": "object", "additionalProperties": False},
            risk=Risk.LOW,
            handler=_list_reminders,
        )
    )


# -- notes ------------------------------------------------------------------


def _notes_file(ctx: ToolContext):
    folder = ctx.config.notes_folder
    if folder is None:
        raise ToolError("no notes folder configured")
    folder.mkdir(parents=True, exist_ok=True)
    return folder / "notes.md"


def _add_note(ctx: ToolContext, args: dict) -> ToolResult:
    text = args["text"].strip()
    if not text:
        raise ToolError("empty note")
    path = _notes_file(ctx)
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(f"- [{stamp}] {text}\n")
    return ToolResult(ok=True, message=f"note saved to {path}")


def _list_notes(ctx: ToolContext, args: dict) -> ToolResult:
    limit = int(args.get("limit", 10))
    path = _notes_file(ctx)
    if not path.exists():
        return ToolResult(ok=True, message="no notes yet")
    lines = [line for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    picked = lines[-limit:]
    return ToolResult(ok=True, message="\n".join(picked), data={"count": len(picked)})


# -- timers -------------------------------------------------------------------


def _set_timer(ctx: ToolContext, args: dict) -> ToolResult:
    seconds = int(args["seconds"])
    label = args.get("label") or "timer"

    def _fire() -> None:
        ctx.audit.record("timer_fired", label=label, seconds=seconds)
        print(f"\n[timer] {label}: finished after {seconds}s")

    timer = threading.Timer(seconds, _fire)
    timer.daemon = True  # never keeps the process alive
    timer.start()
    ctx.timers.append(timer)
    return ToolResult(ok=True, message=f"timer set for {seconds}s ({label})")


# -- reminders ----------------------------------------------------------------


def _reminders_file(ctx: ToolContext):
    folder = ctx.config.notes_folder
    if folder is None:
        raise ToolError("no notes folder configured")
    folder.mkdir(parents=True, exist_ok=True)
    return folder / "reminders.json"


def _load_reminders(path) -> list[dict]:
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ToolError(f"reminders file is corrupted: {path}") from exc
    if not isinstance(data, list):
        raise ToolError(f"reminders file is corrupted: {path}")
    return data


def _add_reminder(ctx: ToolContext, args: dict) -> ToolResult:
    text = args["text"].strip()
    if not text:
        raise ToolError("empty reminder")
    path = _reminders_file(ctx)
    items = _load_reminders(path)
    items.append(
        {"text": text, "created": datetime.now().isoformat(timespec="seconds"), "done": False}
    )
    path.write_text(json.dumps(items, indent=2, ensure_ascii=False), encoding="utf-8")
    open_count = sum(1 for item in items if not item.get("done"))
    return ToolResult(ok=True, message=f"reminder saved ({open_count} open)")


def _list_reminders(ctx: ToolContext, args: dict) -> ToolResult:
    path = _reminders_file(ctx)
    items = [item for item in _load_reminders(path) if not item.get("done")]
    if not items:
        return ToolResult(ok=True, message="no open reminders")
    lines = [f"- [{item['created']}] {item['text']}" for item in items]
    return ToolResult(ok=True, message="\n".join(lines), data={"count": len(items)})
