"""The only module that touches real MIDI ports. Everything else takes a MidiIO, so tests can pass a fake."""

from collections.abc import Iterable
from typing import Protocol

import mido


class PortNotFoundError(LookupError):
    pass


class InputPort(Protocol):
    def iter_pending(self) -> Iterable[mido.Message]: ...
    def close(self) -> None: ...


class OutputPort(Protocol):
    def send(self, message: mido.Message) -> None: ...
    def close(self) -> None: ...


class MidiIO(Protocol):
    def input_names(self) -> list[str]: ...
    def output_names(self) -> list[str]: ...
    def open_input(self, name: str) -> InputPort: ...
    def open_output(self, name: str) -> OutputPort: ...


class MidoIO:
    """MidiIO backed by mido's default backend, python-rtmidi (CoreMIDI, ALSA or Windows MM)."""

    def input_names(self) -> list[str]:
        return mido.get_input_names()

    def output_names(self) -> list[str]:
        return mido.get_output_names()

    def open_input(self, name: str) -> InputPort:
        return mido.open_input(name)

    def open_output(self, name: str) -> OutputPort:
        return mido.open_output(name)


def find_port(available: list[str], query: str, kind: str = "MIDI") -> str:
    """The port named exactly `query`, else the only one containing it (case-insensitive)."""
    if query in available:
        return query
    matches = [name for name in available if query.lower() in name.lower()]
    if len(matches) == 1:
        return matches[0]
    listed = ", ".join(matches or available) or "none"
    problem = "matches several" if matches else "matches no"
    raise PortNotFoundError(f"'{query}' {problem} {kind} ports; available: {listed}")


def open_output(io: MidiIO, query: str) -> OutputPort:
    return io.open_output(find_port(io.output_names(), query, "output"))


def open_input(io: MidiIO, query: str) -> InputPort:
    return io.open_input(find_port(io.input_names(), query, "input"))
