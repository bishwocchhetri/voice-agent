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
