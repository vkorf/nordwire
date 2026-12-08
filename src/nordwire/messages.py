"""Build MIDI messages. Channels are 1-16 here, as devices show them; mido counts 0-15 inside."""

import mido

BANK_SELECT_MSB_CC = 0
BANK_SELECT_LSB_CC = 32
ALL_SOUND_OFF_CC = 120
ALL_NOTES_OFF_CC = 123
MIDI_CHANNELS = range(1, 17)


class MidiValueError(ValueError):
    pass


def _mido_channel(channel: int) -> int:
    if not isinstance(channel, int) or channel not in MIDI_CHANNELS:
        raise MidiValueError(f"channel must be 1-16, got {channel!r}")
    return channel - 1


def _data_byte(name: str, value: int) -> int:
    if not isinstance(value, int) or not 0 <= value <= 127:
        raise MidiValueError(f"{name} must be 0-127, got {value!r}")
    return value


def note_on(channel: int, note: int, velocity: int) -> mido.Message:
    return mido.Message("note_on", channel=_mido_channel(channel), note=_data_byte("note", note),
                        velocity=_data_byte("velocity", velocity))


def note_off(channel: int, note: int) -> mido.Message:
    return mido.Message("note_off", channel=_mido_channel(channel), note=_data_byte("note", note), velocity=0)


def control_change(channel: int, control: int, value: int) -> mido.Message:
    return mido.Message("control_change", channel=_mido_channel(channel), control=_data_byte("control", control),
                        value=_data_byte("value", value))


def program_change(channel: int, program: int) -> mido.Message:
    return mido.Message("program_change", channel=_mido_channel(channel), program=_data_byte("program", program))


def bank_select(channel: int, msb: int, lsb: int) -> list[mido.Message]:
    """Bank select MSB (CC 0) then LSB (CC 32); a program change after them picks the program in that bank."""
    return [control_change(channel, BANK_SELECT_MSB_CC, msb), control_change(channel, BANK_SELECT_LSB_CC, lsb)]


def clock_tick() -> mido.Message:
    return mido.Message("clock")


def start() -> mido.Message:
    return mido.Message("start")


def stop() -> mido.Message:
    return mido.Message("stop")


def continue_playback() -> mido.Message:
    return mido.Message("continue")


def sysex(data: list[int] | bytes) -> mido.Message:
    """A SysEx message from its data bytes, without the F0 and F7 framing bytes."""
    payload = list(data)
    bad = [byte for byte in payload if not isinstance(byte, int) or not 0 <= byte <= 127]
    if bad:
        raise MidiValueError(f"SysEx data bytes must be 0-127, got {bad[0]!r}")
    return mido.Message("sysex", data=payload)


def all_notes_off() -> list[mido.Message]:
    """All notes off (CC 123) and all sound off (CC 120) on every channel."""
    return [control_change(channel, control, 0) for channel in MIDI_CHANNELS
            for control in (ALL_NOTES_OFF_CC, ALL_SOUND_OFF_CC)]


def describe(message: mido.Message) -> dict:
    """A JSON-friendly view of a message, with the channel shown as 1-16."""
    data = message.dict()
    data.pop("time", None)
    if "channel" in data:
        data["channel"] += 1
    return data
