import mido
import pytest

from nordwire import messages
from nordwire.midi_io import MidoIO, PortNotFoundError, find_port, open_input, open_output

PORTS = ["Nord Drum 3P MIDI", "Other Synth MIDI", "Other Synth MIDI 2"]


def test_exact_name_wins():
    assert find_port(PORTS, "Other Synth MIDI") == "Other Synth MIDI"


def test_unique_substring_matches_ignoring_case():
    assert find_port(PORTS, "nord") == "Nord Drum 3P MIDI"


def test_no_match_lists_the_available_ports():
    with pytest.raises(PortNotFoundError, match="Nord Drum 3P MIDI, Other Synth MIDI, Other Synth MIDI 2"):
        find_port(PORTS, "adapter")


def test_several_matches_list_the_matches():
    with pytest.raises(PortNotFoundError, match="matches several"):
        find_port(PORTS, "synth")


def test_open_output_finds_the_port_by_substring(io):
    open_output(io, "nord").send(messages.start())
    assert [m.type for m in io.sent["Nord Drum 3P MIDI"]] == ["start"]


def test_fake_input_replays_queued_messages(io):
    io.queue("Nord Drum 3P MIDI", messages.note_on(10, 60, 100))
    assert [m.note for m in open_input(io, "nord").iter_pending()] == [60]


def test_fake_loopback_echoes_sent_messages(io):
    io.loopback = True
    open_output(io, "nord").send(messages.stop())
    assert [m.type for m in open_input(io, "nord").iter_pending()] == ["stop"]


def test_fake_without_loopback_echoes_nothing(io):
    open_output(io, "nord").send(messages.stop())
    assert list(open_input(io, "nord").iter_pending()) == []


def test_mido_io_lists_ports_through_mido(monkeypatch):
    monkeypatch.setattr(mido, "get_output_names", lambda: ["A port"])
    assert MidoIO().output_names() == ["A port"]


def test_mido_io_opens_outputs_through_mido(monkeypatch):
    opened = []
    monkeypatch.setattr(mido, "open_output", opened.append)
    MidoIO().open_output("A port")
    assert opened == ["A port"]


def test_tests_cannot_reach_real_ports():
    with pytest.raises(AssertionError, match="real MIDI port"):
        mido.get_output_names()
