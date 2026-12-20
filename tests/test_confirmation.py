import pytest

from voice_agent.audio.confirm import parse_confirmation


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("yes", True),
        ("Yes please.", True),
        ("yeah", True),
        ("do it", True),
        ("no", False),
        ("nope", False),
        ("cancel", False),
        ("No way", False),
        ("", None),
        ("maybe later", None),
        ("banana", None),
    ],
)
def test_parse_confirmation(text, expected):
    assert parse_confirmation(text) is expected


# -- VoiceConfirmer speaker verification --------------------------------------


def _confirmer(verify_speaker):
    import numpy as np

    from voice_agent.audio.confirm import VoiceConfirmer
    from voice_agent.risk import Risk
    from voice_agent.tools.base import ToolResult, ToolSpec

    spec = ToolSpec(
        name="demo",
        description="",
        schema={},
        risk=Risk.MEDIUM,
        handler=lambda ctx, args: ToolResult(ok=True, message=""),
    )
    spoken = []
    confirmer = VoiceConfirmer(
        speak=spoken.append,
        record_answer=lambda: np.ones(100, dtype=np.float32),
        transcribe=lambda audio: "yes",
        verify_speaker=verify_speaker,
    )
    return confirmer, spec, spoken


def test_unverified_answer_is_rejected():
    confirmer, spec, spoken = _confirmer(lambda audio: False)
    assert confirmer.confirm(spec, {}) is False
    assert any("don't recognize" in line for line in spoken)


def test_verified_yes_is_accepted():
    confirmer, spec, _ = _confirmer(lambda audio: True)
    assert confirmer.confirm(spec, {}) is True
