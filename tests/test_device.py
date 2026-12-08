import json

import pytest

from conftest import NORD_PORT
from fake_io import FakeIO
from nordwire import device, messages
from nordwire.config import NordConfig
from nordwire.device import NoOutputPortError, Nord, OutputOnlyError, STORE_KIT_NOTE
from nordwire.groove import audition_groove
from nordwire.kit import Kit, load_kit
from nordwire.midi_io import PortNotFoundError
from nordwire.params import NordParamError

NORD_CHANNEL = 10


class FakeTime:
    """A clock that only moves when something sleeps, so timed code runs instantly."""

    def __init__(self):
        self.now = 0.0
        self.sleeps: list[float] = []

    def clock(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


@pytest.fixture
def fake_time() -> FakeTime:
    return FakeTime()


@pytest.fixture
def nord(config, io, params, fake_time) -> Nord:
    return Nord(config, io, params, sleep=fake_time.sleep, clock=fake_time.clock)


def sent_hex(io) -> list[str]:
    return [message.hex() for message in io.sent[NORD_PORT]]


def sent_types(io) -> list[str]:
    return [message.type for message in io.sent[NORD_PORT]]


@pytest.mark.parametrize("name", ["send", "receive", "select_kit", "apply_kit", "set_param", "play_pads",
                                  "play_groove", "panic"])
def test_nord_has_public_operation(name):
    assert callable(getattr(Nord, name))


def test_select_kit_sends_bank_select_and_program_change(nord, io, fixtures_dir):
    nord.select_kit("E1")
    golden = json.loads((fixtures_dir / "rig" / "select.json").read_text())["E1"]["messages"]
    assert sent_hex(io) == golden


def test_select_kit_reports_the_address_as_the_nord_shows_it(nord):
    assert nord.select_kit("e 01")["kit"] == "E1"


def test_select_kit_rejects_a_bad_address(nord):
    with pytest.raises(NordParamError, match="A1 .. H50"):
        nord.select_kit("J1")


@pytest.mark.parametrize("kit_name", ["E01-nin-crushed-909", "E06-broken-machine"])
def test_apply_kit_sends_what_rig_sent(nord, io, fixtures_dir, kit_name):
    nord.apply_kit(load_kit(fixtures_dir / "kits" / f"{kit_name}.yaml"))
    golden = json.loads((fixtures_dir / "rig" / f"apply-{kit_name}.json").read_text())["messages"]
    assert sent_hex(io) == golden


def test_apply_kit_counts_applied_values(nord):
    kit = Kit(name="two", channels={1: {"pan": 0}}, kit_wide={"reverb type": "ha"})
    assert nord.apply_kit(kit)["applied"] == 2


def test_apply_kit_skips_and_reports_invalid_values(nord):
    kit = Kit(name="bad", channels={1: {"pan": 0, "level": 99, "wobble": 3}})
    result = nord.apply_kit(kit)
    assert (result["applied"], len(result["problems"])) == (1, 2)


def test_apply_kit_sends_only_the_valid_values(nord, io):
    nord.apply_kit(Kit(name="bad", channels={1: {"pan": 0, "level": 99}}))
    assert [message.control for message in io.sent[NORD_PORT]] == [70, 10]


def test_apply_kit_waits_a_small_gap_between_ccs(nord, fake_time):
    nord.apply_kit(Kit(name="one", channels={1: {"pan": 0}}))
    assert fake_time.sleeps == [device.CC_GAP_S, device.CC_GAP_S]


def test_apply_kit_says_store_kit_saves(nord):
    assert nord.apply_kit(Kit(name="empty", channels={}))["note"] == STORE_KIT_NOTE


def test_set_param_focuses_the_channel_first(nord, io):
    nord.set_param("pan", 0, channel=2)
    assert [(m.control, m.value) for m in io.sent[NORD_PORT]] == [(70, 26), (10, 64)]


def test_set_param_finds_a_parameter_by_words(nord):
    assert nord.set_param("reverb type", "ha")["param"] == "reverb type"


def test_set_kit_param_sends_no_focus(nord, io):
    nord.set_param("reverb type", "ha", channel=3)
    assert [m.control for m in io.sent[NORD_PORT]] == [12]


def test_set_channel_param_without_channel_is_an_error(nord):
    with pytest.raises(NordParamError, match="channel 1-6"):
        nord.set_param("pan", 0)


def test_set_param_rejects_a_value_out_of_range(nord, io):
    with pytest.raises(NordParamError, match="not a display value"):
        nord.set_param("level", 99, channel=1)


def test_set_param_sends_on_the_configured_channel(nord, io):
    nord.set_param("pan", 0, channel=1)
    assert {m.channel + 1 for m in io.sent[NORD_PORT]} == {NORD_CHANNEL}


def test_set_param_says_store_kit_saves(nord):
    assert nord.set_param("pan", 0, channel=1)["note"] == STORE_KIT_NOTE


def test_play_pads_hits_every_pad_note_in_order(nord, io, config):
    nord.play_pads()
    assert [m.note for m in io.sent[NORD_PORT] if m.type == "note_on"] == list(config.pad_notes)


def test_play_pads_releases_every_note(nord, io):
    nord.play_pads()
    assert sent_types(io).count("note_off") == 6


def test_play_groove_plays_the_audition_groove_in_time_order(nord, io, config):
    nord.play_groove(bpm=120, repeats=1)
    groove = sorted(audition_groove(list(config.pad_notes), 120, 1), key=lambda hit: hit["t"])
    assert [m.note for m in io.sent[NORD_PORT] if m.type == "note_on"] == [hit["note"] for hit in groove]


def test_play_groove_waits_until_each_hit(nord, fake_time):
    result = nord.play_groove(bpm=120, repeats=1)
    assert sum(fake_time.sleeps) == pytest.approx(result["seconds"])


def test_play_groove_uses_the_configured_tempo_by_default(nord, config):
    assert nord.play_groove(repeats=1)["bpm"] == config.tempo_bpm


def test_panic_silences_every_channel(nord, io):
    nord.panic()
    assert sent_hex(io) == [message.hex() for message in messages.all_notes_off()]


def test_panic_reports_the_resolved_port(nord):
    assert nord.panic()["port"] == NORD_PORT


class PortKeepingIO(FakeIO):
    """A FakeIO that keeps every port it opens, so a test can check they were closed."""

    def __init__(self, ports):
        super().__init__(ports)
        self.opened = []

    def open_output(self, name):
        self.opened.append(super().open_output(name))
        return self.opened[-1]


def test_operations_close_the_port(config, params, fake_time):
    io = PortKeepingIO([NORD_PORT])
    Nord(config, io, params, sleep=fake_time.sleep).panic()
    assert [port.closed for port in io.opened] == [True]


def test_missing_output_port_is_a_clear_error(io, params):
    with pytest.raises(NoOutputPortError, match="output_port"):
        Nord(NordConfig(), io, params).panic()


def test_unknown_output_port_lists_the_available_ones(io, params):
    with pytest.raises(PortNotFoundError, match=NORD_PORT):
        Nord(NordConfig(output_port="nowhere"), io, params).panic()


def test_output_only_nord_sends(io, params, fake_time):
    Nord(NordConfig(output_port="nord"), io, params, sleep=fake_time.sleep).panic()
    assert len(io.sent[NORD_PORT]) == 32


def test_output_only_nord_cannot_receive(io, params):
    with pytest.raises(OutputOnlyError, match="input_port"):
        Nord(NordConfig(output_port="nord"), io, params).receive(1)


def test_receive_returns_what_the_nord_sent(nord, io):
    io.queue(NORD_PORT, messages.note_on(NORD_CHANNEL, 60, 100))
    assert [item.message.note for item in nord.receive(0.5)] == [60]


def test_receive_listens_for_the_given_seconds(nord, fake_time):
    nord.receive(0.5)
    assert fake_time.now == pytest.approx(0.5, abs=device.POLL_INTERVAL_S)
