"""Path containment checks shared by the policy engine and file tools.

Both layers check independently on purpose: the policy engine is the gate,
the tool is the second lock.
"""
from __future__ import annotations

import os
from pathlib import Path

from .config import Config
from .errors import ToolError


def normalize_path(raw: str | Path) -> Path:
    """Expand ~ and env vars, then resolve `..`, symlinks and junctions."""
    return Path(os.path.expandvars(os.path.expanduser(str(raw)))).resolve()


def is_blocked(path: Path, config: Config) -> bool:
    return any(path.is_relative_to(blocked) for blocked in config.blocked_folders)


def resolve_allowed_path(raw: str | Path, config: Config) -> Path:
    """Return the resolved path if it is allowed, else raise ToolError.

    Blocked folders always win, even when nested inside an allowed folder.
    """
    path = normalize_path(raw)
    if is_blocked(path, config):
        raise ToolError(f"path is inside a blocked folder: {path}")
    allowed = config.allowed_folders
    if not allowed:
        raise ToolError("no allowed folders are configured")
    if not any(path.is_relative_to(folder) for folder in allowed):
        raise ToolError(f"path is outside the allowed folders: {path}")
    return path
