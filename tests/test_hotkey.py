import pytest

from voice_agent.errors import VoiceAgentError
from voice_agent.platform.hotkey import parse_hotkey


def test_parse_combo():
    modifiers, virtual_key = parse_hotkey("ctrl+alt+k")
    assert modifiers & 0x0002  # ctrl
    assert modifiers & 0x0001  # alt
    assert virtual_key == ord("K")


def test_parse_function_key():
    _, virtual_key = parse_hotkey("f9")
    assert virtual_key == 0x78


@pytest.mark.parametrize("bad", ["", "hyper+k", "ctrl+", "ctrl+f13", "ctrl+!!"])
def test_bad_combos(bad):
    with pytest.raises(VoiceAgentError):
        parse_hotkey(bad)
