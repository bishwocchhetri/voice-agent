"""Exception hierarchy for voice-agent.

Every error the user can cause (bad config, refused action, broken audio)
gets one of these so the CLI can print a clear message instead of a traceback.
"""
from __future__ import annotations


class VoiceAgentError(Exception):
    """Base class for all voice-agent errors."""


class ConfigError(VoiceAgentError):
    """config.yaml is missing or invalid."""


class ToolError(VoiceAgentError):
    """A tool refused or failed to run."""


class PolicyDenied(VoiceAgentError):
    """The policy engine denied an action."""


class StopListening(VoiceAgentError):
    """The kill switch phrase was heard."""
