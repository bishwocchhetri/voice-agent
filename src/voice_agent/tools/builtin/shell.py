"""run_shell - HIGH risk and disabled by default.

There is no way to pass arbitrary command text: the only accepted argument is
the *name* of an exact argv list defined in config.yaml. Even with the tool
enabled, the policy engine requires a confirmation and a PIN.
"""
from __future__ import annotations

import subprocess

from ...errors import ToolError
from ...risk import Risk
from ..base import ToolContext, ToolResult, ToolSpec


def register(registry, config) -> None:
    allowed = sorted(config.run_shell_commands)
    registry.register(
        ToolSpec(
            name="run_shell",
            description="Run one of the allowlisted commands from config.yaml.",
            schema={
                "type": "object",
                "properties": {"command": {"type": "string", "enum": allowed}},
                "required": ["command"],
                "additionalProperties": False,
            },
            risk=Risk.HIGH,
            handler=_run_shell,
        )
    )


def _run_shell(ctx: ToolContext, args: dict) -> ToolResult:
    if not ctx.config.run_shell_enabled:
        raise ToolError("run_shell is disabled in config.yaml")
    argv = ctx.config.run_shell_commands.get(args["command"])
    if not argv:
        raise ToolError(f"unknown allowed command: {args['command']}")
    try:
        completed = subprocess.run(
            list(argv),
            shell=False,  # argument list, never a shell string
            capture_output=True,
            text=True,
            timeout=30,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ToolError(f"command failed: {exc}") from exc
    output = (completed.stdout + completed.stderr).strip()[:2000]
    return ToolResult(
        ok=completed.returncode == 0,
        message=output or f"exit code {completed.returncode}",
        data={"exit_code": completed.returncode},
    )
