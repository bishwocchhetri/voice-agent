"""Rule-based command matching: fast, deterministic, no model.

Patterns are anchored with fullmatch, so injected text such as
"open chrome; ignore previous instructions" never matches a command: the
whole utterance has to be the command.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable, Match

from .route import Route

Builder = Callable[[Match[str]], "tuple[str, dict]"]


@dataclass(frozen=True)
class Rule:
    pattern: re.Pattern[str]
    build: Builder
    example: str


def _rule(pattern: str, build: Builder, example: str) -> Rule:
    return Rule(re.compile(pattern, re.IGNORECASE), build, example)


def _timer(match: Match[str]) -> tuple[str, dict]:
    count = int(match["count"])
    unit = match["unit"]
    factor = 3600 if unit.startswith("hour") else 60 if unit.startswith("minute") else 1
    return "set_timer", {"seconds": count * factor}


_RULES: list[Rule] = [
    # order matters: more specific patterns first
    _rule(r"volume (?P<direction>up|down)", lambda m: ("volume", {"action": m["direction"].lower()}), "volume up"),
    _rule(r"(?P<mode>mute|unmute)", lambda m: ("volume", {"action": "mute"}), "mute"),
    _rule(r"brightness (?P<level>\d{1,3})", lambda m: ("brightness", {"level": int(m["level"])}), "brightness 50"),
    _rule(r"(?:play|pause|play pause|resume)", lambda m: ("media_control", {"action": "play_pause"}), "play"),
    _rule(r"(?:next|skip)(?: track)?", lambda m: ("media_control", {"action": "next"}), "next"),
    _rule(r"(?:previous|prev)(?: track)?", lambda m: ("media_control", {"action": "previous"}), "previous"),
    _rule(r"open url (?P<url>https?://\S+)", lambda m: ("web_open_url", {"url": m["url"]}), "open url https://example.com"),
    _rule(r"open (?P<app>[\w .-]+)", lambda m: ("open_app", {"app": m["app"].strip()}), "open chrome"),
    _rule(r"close (?P<app>[\w .-]+)", lambda m: ("close_app", {"app": m["app"].strip()}), "close chrome"),
    _rule(r"(?:take )?(?:a )?screenshot", lambda m: ("take_screenshot", {}), "screenshot"),
    _rule(r"(?:system|computer) (?:info|status)|battery|status", lambda m: ("system_info", {}), "system info"),
    _rule(r"note (?P<text>.{1,1000})", lambda m: ("add_note", {"text": m["text"]}), "note buy milk"),
    _rule(r"(?:list|show) notes", lambda m: ("list_notes", {}), "list notes"),
    _rule(r"timer (?:for )?(?P<count>\d+) ?(?P<unit>seconds?|minutes?|hours?)", _timer, "timer for 5 minutes"),
    _rule(r"(?:search|find) (?:files? )?(?:for )?(?P<query>.{1,100})", lambda m: ("search_files", {"query": m["query"]}), "search files for report"),
    _rule(r"type (?P<text>.{1,500})", lambda m: ("type_text", {"text": m["text"]}), "type hello world"),
    _rule(r"press (?P<keys>[\w+]{1,20})", lambda m: ("press_keys", {"keys": m["keys"].lower()}), "press ctrl+s"),
    _rule(r"(?:remind me to|reminder) (?P<text>.{1,500})", lambda m: ("add_reminder", {"text": m["text"]}), "remind me to call mom"),
    _rule(r"(?:list|show) reminders", lambda m: ("list_reminders", {}), "list reminders"),
    _rule(r"shell (?P<command>\w+)", lambda m: ("run_shell", {"command": m["command"]}), "shell disk_free"),
]


class RuleRouter:
    def route(self, text: str) -> Route | None:
        cleaned = " ".join(text.strip().split())
        if not cleaned:
            return None
        for rule in _RULES:
            match = rule.pattern.fullmatch(cleaned)
            if match:
                tool, args = rule.build(match)
                return Route(tool=tool, args=args, source="rules")
        return None

    def examples(self) -> list[str]:
        return [rule.example for rule in _RULES]
