import pytest

from nordwire import messages
from nordwire.messages import MidiValueError


def test_channel_10_is_status_nibble_9():
    assert messages.note_on(10, 60, 100).hex() == "99 3C 64"


def test_note_off_has_zero_velocity():
    assert messages.note_off(1, 60).hex() == "80 3C 00"


def test_control_change_bytes():
    assert messages.control_change(10, 70, 26).hex() == "B9 46 1A"


def test_program_change_bytes():
    assert messages.program_change(10, 49).hex() == "C9 31"


def test_bank_select_sends_msb_then_lsb():
    assert [m.hex() for m in messages.bank_select(10, 0, 4)] == ["B9 00 00", "B9 20 04"]


@pytest.mark.parametrize("build, byte", [(messages.clock_tick, "F8"), (messages.start, "FA"),
                                         (messages.continue_playback, "FB"), (messages.stop, "FC")])
def test_realtime_messages(build, byte):
    assert build().hex() == byte


def test_sysex_is_framed():
    assert messages.sysex([0x33, 0x7F]).hex() == "F0 33 7F F7"


@pytest.mark.parametrize("channel", [0, 17])
def test_channel_outside_1_to_16_names_the_value(channel):
    with pytest.raises(MidiValueError, match=f"got {channel}"):
        messages.note_on(channel, 60, 100)


def test_data_byte_over_127_names_the_field_and_value():
    with pytest.raises(MidiValueError, match="velocity must be 0-127, got 128"):
        messages.note_on(1, 60, 128)


def test_sysex_byte_over_127_is_rejected():
    with pytest.raises(MidiValueError, match="240"):
        messages.sysex([0xF0])


def test_all_notes_off_covers_every_channel_twice():
    assert len(messages.all_notes_off()) == 32


def test_describe_shows_channel_1_to_16():
    assert messages.describe(messages.control_change(10, 7, 1))["channel"] == 10
