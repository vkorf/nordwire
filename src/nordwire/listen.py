"""Hear what the Nord sends: pad hits, knob moves, kit changes. Learn knob moves back into kit values.

CC 70 tells which Nord channel 1-6 the knobs edit; every channel parameter CC after it belongs to that channel.
"""

from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass

import mido

from nordwire.device import STORE_KIT_NOTE, Nord, Received
from nordwire.kit import DisplayValue, Kit
from nordwire.messages import BANK_SELECT_LSB_CC, describe
from nordwire.params import BANKS, CHANNEL_FOCUS_CC, CHANNELS, NordParam, position_for_cc

TIMING_TYPES = ("clock", "active_sensing")


@dataclass(frozen=True)
class LearnedValue:
    """A parameter value read from a knob move. `channel` is the Nord channel 1-6, None for kit-wide."""

    channel: int | None
    param: str
    value: DisplayValue


@dataclass(frozen=True)
class Reading:
    """One received message and what it means on the Nord."""

    received: Received
    text: str
    learned: LearnedValue | None = None
    unplaced: bool = False


@dataclass(frozen=True)
class Learned:
    values: list[LearnedValue]
    unplaced: list[str]

    def kit(self, name: str) -> Kit:
        """A kit holding the learned values, the last move of each parameter winning."""
        channels: dict[int, dict[str, DisplayValue]] = {}
        kit_wide: dict[str, DisplayValue] = {}
        for learned in self.values:
            target = kit_wide if learned.channel is None else channels.setdefault(learned.channel, {})
            target[learned.param] = learned.value
        return Kit(name=name, channels=dict(sorted(channels.items())), kit_wide=kit_wide)

    def summary(self) -> dict:
        return {"values": [vars(learned) for learned in self.values], "unplaced": self.unplaced,
                "note": STORE_KIT_NOTE}


def listen(nord: Nord, seconds: float) -> dict:
    """Capture what the Nord sends for `seconds` and describe each event. Clock and active sensing are counted."""
    received = nord.receive(seconds)
    musical = [item for item in received if item.message.type not in TIMING_TYPES]
    readings = read_messages(musical, nord)
    return {
        "seconds": seconds,
        "counts": dict(Counter(item.message.type for item in received)),
        "events": [{"t": reading.received.t, "what": reading.text, **describe(reading.received.message)}
                   for reading in readings],
        "note": STORE_KIT_NOTE,
    }


def learn(nord: Nord, seconds: float) -> Learned:
    """Turn knobs on the Nord for `seconds`; each move becomes a (channel, parameter, display value)."""
    readings = list(read_messages(nord.receive(seconds), nord))
    return Learned(values=[reading.learned for reading in readings if reading.learned],
                   unplaced=[reading.text for reading in readings if reading.unplaced])


def read_messages(received: list[Received], nord: Nord) -> Iterator[Reading]:
    """What each message means, following the channel focus (CC 70) and bank select along the way."""
    by_cc = {param.cc: param for param in nord.params.values()}
    focus: int | None = None
    bank: int | None = None
    for item in received:
        message = item.message
        if not _on_nord_channel(message, nord.config.channel):
            yield Reading(item, _describe_other(message, nord.config.channel))
        elif message.type == "control_change" and message.control == CHANNEL_FOCUS_CC:
            focus = position_for_cc(message.value, len(CHANNELS)) + 1
            yield Reading(item, f"focus Nord channel {focus}")
        elif message.type == "control_change" and message.control == BANK_SELECT_LSB_CC:
            bank = message.value
            yield Reading(item, f"bank {_bank_name(bank)}")
        elif message.type == "control_change" and message.control in by_cc:
            yield _param_reading(item, by_cc[message.control], focus)
        elif message.type == "program_change":
            yield Reading(item, f"kit {_bank_name(bank)}{message.program + 1} loaded")
        elif message.type == "note_on" and message.velocity > 0:
            yield Reading(item, _describe_note(message, nord.config.pad_notes))
        else:
            yield Reading(item, message.type.replace("_", " "))


def _on_nord_channel(message: mido.Message, channel: int) -> bool:
    return not hasattr(message, "channel") or message.channel == channel - 1


def _describe_other(message: mido.Message, channel: int) -> str:
    return f"{message.type.replace('_', ' ')} on MIDI channel {message.channel + 1}, not the Nord's {channel}"


def _param_reading(item: Received, param: NordParam, focus: int | None) -> Reading:
    value = param.display_for(item.message.value)
    if param.scope == "kit":
        return Reading(item, f"kit {param.name} {value}", LearnedValue(None, param.name, value))
    if focus is None:
        return Reading(item, f"{param.name} {value} on an unknown channel (select a channel on the Nord first)",
                       unplaced=True)
    return Reading(item, f"channel {focus} {param.name} {value}", LearnedValue(focus, param.name, value))


def _bank_name(bank: int | None) -> str:
    return BANKS[bank] if bank is not None and bank < len(BANKS) else "?"


def _describe_note(message: mido.Message, pad_notes: tuple[int, ...]) -> str:
    if message.note in pad_notes:
        return f"pad {pad_notes.index(message.note) + 1} hit, velocity {message.velocity}"
    return f"note {message.note}, velocity {message.velocity}"
