"""Web URL tool: opens the browser only, never scrapes the page.

Page content is never read back into the pipeline, which closes the
"web page tells the assistant to do something" injection path.
"""
from __future__ import annotations

import ipaddress
from urllib.parse import urlparse

from ...errors import ToolError
from ...risk import Risk
from ..base import ToolContext, ToolResult, ToolSpec

_BLOCKED_HOSTS = {"localhost", "metadata.google.internal"}


def register(registry, config) -> None:
    registry.register(
        ToolSpec(
            name="web_open_url",
            description="Open an http(s) URL in the default browser.",
            schema={
                "type": "object",
                "properties": {
                    "url": {"type": "string", "minLength": 8, "maxLength": 2000}
                },
                "required": ["url"],
                "additionalProperties": False,
            },
            # Opening links can lead somewhere harmful; confirm first.
            risk=Risk.MEDIUM,
            handler=_open_url,
        )
    )


def validate_url(url: str) -> str:
    """Only plain http(s) URLs to public hosts are opened."""
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        raise ToolError("only http(s) URLs can be opened")
    if not parsed.hostname:
        raise ToolError("URL has no host")
    if parsed.username or parsed.password:
        raise ToolError("URLs with embedded credentials are refused")
    host = parsed.hostname.lower()
    if host in _BLOCKED_HOSTS:
        raise ToolError(f"refusing to open local address: {host}")
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return url  # a normal domain name
    if address.is_loopback or address.is_private or address.is_link_local:
        raise ToolError(f"refusing to open local/private address: {host}")
    return url


def _open_url(ctx: ToolContext, args: dict) -> ToolResult:
    url = validate_url(args["url"])
    try:
        ctx.platform.open_url(url)
    except OSError as exc:
        raise ToolError(f"could not open URL: {exc}") from exc
    return ToolResult(ok=True, message=f"opened {url}")
