"""Built-in tools.

Adding a tool is one small file: define tool specs and a
`register(registry, config)` function, then list the module below.
"""
from __future__ import annotations

from . import apps, files, input_ctl, media, notes, screenshot, shell, system, web

_MODULES = (apps, files, input_ctl, media, notes, screenshot, shell, system, web)


def register_builtin_tools(registry, config) -> None:
    for module in _MODULES:
        module.register(registry, config)
