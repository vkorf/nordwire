"""A Nord Drum 3P reached over MIDI: load a kit slot, apply a kit, set a parameter, play it, hear it back.

MIDI only edits the kit loaded on the Nord. STORE KIT on the Nord is what saves it to a slot.
"""

import time
from collections.abc import Callable
from dataclasses import dataclass, replace

import mido

from nordwire import messages
from nordwire.config import NordConfig
from nordwire.groove import AUDITION_REPEATS, audition_groove
from nordwire.kit import DisplayValue, Kit, kit_messages, param_messages, select_messages, validate
from nordwire.midi_io import MidiIO, find_port
from nordwire.params import NordParam, find_param, load_params, parse_kit_address

STORE_KIT_NOTE = "MIDI only edits the kit loaded on the Nord; STORE KIT on the Nord is what saves it to a slot."
CC_GAP_S = 0.005
PAD_HIT_S = 0.2
PAD_GAP_S = 0.6
POLL_INTERVAL_S = 0.001


class NoOutputPortError(RuntimeError):
    pass


class OutputOnlyError(RuntimeError):
    pass


@dataclass(frozen=True)
class Received:
    """A message that arrived from the Nord, `t` seconds after listening began."""

    t: float
    message: mido.Message


class Nord:
    """One Nord Drum 3P on the ports named in the config. Each operation opens its port, uses it and closes it."""

    def __init__(self, config: NordConfig, io: MidiIO, params: dict[str, NordParam] | None = None,
                 sleep: Callable[[float], None] = time.sleep, clock: Callable[[], float] = time.monotonic):
        self.config = config
        self.io = io
        self.params = load_params() if params is None else params
        self.sleep = sleep
        self.clock = clock

    @property
    def output_only(self) -> bool:
        return self.config.output_only

    def send(self, outgoing: list[mido.Message], gap_s: float = 0.0) -> str:
        """Send messages in order to the Nord's output port, `gap_s` apart. Returns the port name."""
        name = self._output_port_name()
        port = self.io.open_output(name)
        try:
            for message in outgoing:
                port.send(message)
                self.sleep(gap_s)
        finally:
            port.close()
        return name

    def receive(self, seconds: float) -> list[Received]:
        """Every message the Nord sends during the next `seconds`."""
        port = self.io.open_input(self._input_port_name())
        received: list[Received] = []
        start = self.clock()
        try:
            while (now := self.clock() - start) < seconds:
                received += [Received(round(now, 3), message) for message in port.iter_pending()]
                self.sleep(POLL_INTERVAL_S)
        finally:
            port.close()
        return received

    def select_kit(self, address: str) -> dict:
        """Load kit slot A1 .. H50 on the Nord: bank select, then program change."""
        outgoing = select_messages(address, self.config.channel)
        self.send(outgoing)
        return {"kit": str(parse_kit_address(address)), "messages": len(outgoing), "note": STORE_KIT_NOTE}

    def apply_kit(self, kit: Kit) -> dict:
        """Send every valid value of the kit over the loaded kit. Invalid values are skipped and reported."""
        sendable = _valid_part(kit, self.params)
        self.send(kit_messages(sendable, self.params, self.config.channel), gap_s=CC_GAP_S)
        return {"name": kit.name, "applied": _value_count(sendable), "problems": validate(kit, self.params),
                "note": STORE_KIT_NOTE}

    def set_param(self, query: str, value: DisplayValue, channel: int | None = None) -> dict:
        """Set one parameter by its display value. Channel parameters need the Nord channel 1-6."""
        param = find_param(query, self.params)
        nord_channel = channel if param.scope == "channel" else None
        self.send(param_messages(param, value, nord_channel, self.config.channel), gap_s=CC_GAP_S)
        return {"param": param.name, "channel": nord_channel or "kit", "value": value, "cc": param.cc,
                "cc_value": param.cc_value(value), "verified": param.verified, "note": STORE_KIT_NOTE}

    def play_pads(self, velocity: int = 100) -> dict:
        """Hit every pad once, one after another, so each can be heard."""
        port = self.io.open_output(self._output_port_name())
        try:
            for note in self.config.pad_notes:
                port.send(messages.note_on(self.config.channel, note, velocity))
                self.sleep(PAD_HIT_S)
                port.send(messages.note_off(self.config.channel, note))
                self.sleep(PAD_GAP_S)
        finally:
            port.close()
        return {"pads": [{"pad": pad, "note": note} for pad, note in enumerate(self.config.pad_notes, start=1)],
                "velocity": velocity, "note": STORE_KIT_NOTE}

    def play_groove(self, bpm: float | None = None, repeats: int = AUDITION_REPEATS) -> dict:
        """Play the audition groove on the loaded kit, so every pad is heard in context."""
        tempo = bpm or self.config.tempo_bpm
        hits = sorted(audition_groove(list(self.config.pad_notes), tempo, repeats), key=lambda hit: hit["t"])
        port = self.io.open_output(self._output_port_name())
        try:
            previous_t = 0.0
            for hit in hits:
                self.sleep(hit["t"] - previous_t)
                previous_t = hit["t"]
                port.send(messages.note_on(self.config.channel, hit["note"], hit["velocity"]))
                port.send(messages.note_off(self.config.channel, hit["note"]))
        finally:
            port.close()
        return {"hits": len(hits), "bpm": tempo, "seconds": previous_t, "note": STORE_KIT_NOTE}

    def panic(self) -> dict:
        """All notes off and all sound off on every MIDI channel of the Nord's port."""
        outgoing = messages.all_notes_off()
        return {"port": self.send(outgoing), "messages": len(outgoing), "note": STORE_KIT_NOTE}

    def _output_port_name(self) -> str:
        if self.config.output_port is None:
            raise NoOutputPortError("no output_port is set: name the MIDI port that reaches the Nord in the config")
        return find_port(self.io.output_names(), self.config.output_port, "output")

    def _input_port_name(self) -> str:
        if self.output_only:
            raise OutputOnlyError("output-only mode: no input_port is set, so nothing from the Nord can be heard. "
                                  "Set input_port to a MIDI port that receives from the Nord to listen, learn "
                                  "or receive SysEx.")
        return find_port(self.io.input_names(), self.config.input_port, "input")


def _valid_part(kit: Kit, params: dict[str, NordParam]) -> Kit:
    """The kit with only the values that pass validation, in their original order."""
    channels = {channel: {name: value for name, value in values.items()
                          if _is_valid_value(channel, name, value, params)}
                for channel, values in kit.channels.items()}
    kit_wide = {name: value for name, value in kit.kit_wide.items() if _is_valid_value(None, name, value, params)}
    return replace(kit, channels=channels, kit_wide=kit_wide, slot=None, tempo_bpm=None)


def _is_valid_value(channel: int | None, name: str, value: DisplayValue, params: dict[str, NordParam]) -> bool:
    """True when one value, on its Nord channel or kit-wide when channel is None, passes validation."""
    single = Kit(name="value", channels={} if channel is None else {channel: {name: value}},
                 kit_wide={name: value} if channel is None else {})
    return not validate(single, params)


def _value_count(kit: Kit) -> int:
    return sum(len(values) for values in kit.channels.values()) + len(kit.kit_wide)
