"""File tools, restricted to allowlisted folders.

Searching matches file names only and never reads file content, so a
malicious file cannot inject instructions into the pipeline this way.
"""
from __future__ import annotations

import os
from pathlib import Path

from ...errors import ToolError
from ...paths import is_blocked, resolve_allowed_path
from ...risk import Risk
from ..base import ToolContext, ToolResult, ToolSpec

# Only documents and images are opened: os.startfile would happily execute
# an .exe or .ps1, which must never happen from a voice command.
_OPENABLE_SUFFIXES = {
    ".txt", ".md", ".pdf", ".log", ".json", ".csv", ".png", ".jpg", ".jpeg", ".gif",
}
_OPENABLE_MAX_BYTES = 20 * 1024 * 1024


def register(registry, config) -> None:
    registry.register(
        ToolSpec(
            name="open_file",
            description="Open a document or image inside the allowed folders.",
            schema={
                "type": "object",
                "properties": {"path": {"type": "string", "minLength": 1, "maxLength": 260}},
                "required": ["path"],
                "additionalProperties": False,
            },
            risk=Risk.MEDIUM,
            handler=_open_file,
        )
    )
    registry.register(
        ToolSpec(
            name="search_files",
            description="Search file names inside the allowed folders.",
            schema={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "minLength": 1, "maxLength": 100},
                    "max_results": {"type": "integer", "minimum": 1, "maximum": 50},
                },
                "required": ["query"],
                "additionalProperties": False,
            },
            risk=Risk.LOW,
            handler=_search_files,
        )
    )


def _open_file(ctx: ToolContext, args: dict) -> ToolResult:
    path = resolve_allowed_path(args["path"], ctx.config)
    if not path.is_file():
        raise ToolError(f"not a file: {path}")
    if path.suffix.lower() not in _OPENABLE_SUFFIXES:
        raise ToolError(
            f"refusing to open {path.suffix or 'extensionless'} files; "
            "only documents and images are allowed"
        )
    if path.stat().st_size > _OPENABLE_MAX_BYTES:
        raise ToolError("file is too large to open")
    try:
        ctx.platform.open_path(path)
    except OSError as exc:
        raise ToolError(f"could not open file: {exc}") from exc
    return ToolResult(ok=True, message=f"opened {path}")


def _search_files(ctx: ToolContext, args: dict) -> ToolResult:
    query = args["query"].casefold()
    limit = int(args.get("max_results", 20))
    hits: list[str] = []
    for folder in ctx.config.allowed_folders:
        if not folder.is_dir():
            continue
        for root, dirs, names in os.walk(folder):
            root_path = Path(root)
            # Never descend into blocked folders (SSH keys, browser data...).
            dirs[:] = [d for d in dirs if not is_blocked(root_path / d, ctx.config)]
            for name in names:
                if query in name.casefold():
                    hits.append(str(root_path / name))
                    if len(hits) >= limit:
                        return ToolResult(
                            ok=True,
                            message="\n".join(hits),
                            data={"results": hits},
                        )
    if not hits:
        return ToolResult(ok=True, message="no matching files", data={"results": []})
    return ToolResult(ok=True, message="\n".join(hits), data={"results": hits})
