from voice_agent.audio.session import VoiceSession
from voice_agent.kill_switch import KillSwitch


def test_trigger_and_reset():
    kill = KillSwitch()
    assert not kill.is_set()
    kill.trigger()
    assert kill.is_set()
    kill.reset()
    assert not kill.is_set()


def test_gated_blocks_stop_on_kill():
    kill = KillSwitch()
    gated = VoiceSession._gated(iter([1, 2, 3, 4]), kill)
    assert next(gated) == 1
    kill.trigger()
    assert list(gated) == []


def test_hotkey_callback_can_trigger_kill():
    kill = KillSwitch()

    def callback():
        kill.trigger()

    callback()
    assert kill.is_set()
