import pytest

from conftest import NORD_PORT
from nordwire import listen as listen_module
from nordwire import messages
from nordwire.config import NordConfig
from nordwire.device import Nord, OutputOnlyError, STORE_KIT_NOTE
from nordwire.kit import validate
from nordwire.listen import LearnedValue, learn, listen
from test_device import FakeTime

NORD_CHANNEL = 10
FOCUS_CHANNEL_2 = messages.control_change(NORD_CHANNEL, 70, 26)
PAN_CENTRE = messages.control_change(NORD_CHANNEL, 10, 64)
LEVEL_50 = messages.control_change(NORD_CHANNEL, 7, 127)
REVERB_TYPE_TI = messages.control_change(NORD_CHANNEL, 12, 0)


@pytest.fixture
def nord(config, io, params) -> Nord:
    fake_time = FakeTime()
    return Nord(config, io, params, sleep=fake_time.sleep, clock=fake_time.clock)


def heard(io, nord, *incoming) -> list[str]:
    io.queue(NORD_PORT, *incoming)
    return [event["what"] for event in listen(nord, 1)["events"]]


@pytest.mark.parametrize("name", ["listen", "learn", "read_messages"])
def test_listen_module_has_public_function(name):
    assert callable(getattr(listen_module, name))


def test_listen_names_a_pad_hit(io, nord):
    assert heard(io, nord, messages.note_on(NORD_CHANNEL, 62, 100)) == ["pad 2 hit, velocity 100"]


def test_listen_names_a_note_that_is_no_pad(io, nord):
    assert heard(io, nord, messages.note_on(NORD_CHANNEL, 30, 90)) == ["note 30, velocity 90"]


def test_listen_names_the_focused_channel(io, nord):
    assert heard(io, nord, FOCUS_CHANNEL_2) == ["focus Nord channel 2"]


def test_listen_shows_a_knob_move_as_display_value(io, nord):
    assert heard(io, nord, FOCUS_CHANNEL_2, PAN_CENTRE)[1] == "channel 2 pan 0"


def test_listen_shows_a_kit_parameter(io, nord):
    assert heard(io, nord, REVERB_TYPE_TI) == ["kit reverb type ti"]


def test_listen_names_the_loaded_kit(io, nord):
    incoming = messages.bank_select(NORD_CHANNEL, 0, 4) + [messages.program_change(NORD_CHANNEL, 0)]
    assert heard(io, nord, *incoming)[-1] == "kit E1 loaded"


def test_listen_marks_messages_on_another_midi_channel(io, nord):
    assert "not the Nord's 10" in heard(io, nord, messages.note_on(1, 60, 100))[0]


def test_listen_counts_clock_but_does_not_list_it(io, nord):
    io.queue(NORD_PORT, messages.clock_tick(), messages.clock_tick())
    result = listen(nord, 1)
    assert (result["counts"], result["events"]) == ({"clock": 2}, [])


def test_listen_events_carry_the_message_fields(io, nord):
    io.queue(NORD_PORT, messages.note_on(NORD_CHANNEL, 60, 100))
    assert listen(nord, 1)["events"][0]["channel"] == NORD_CHANNEL


def test_listen_says_store_kit_saves(nord):
    assert listen(nord, 1)["note"] == STORE_KIT_NOTE


def test_listen_needs_an_input_port(io, params):
    with pytest.raises(OutputOnlyError):
        listen(Nord(NordConfig(output_port="nord"), io, params), 1)


def test_learn_maps_a_knob_move_to_channel_parameter_and_value(io, nord):
    io.queue(NORD_PORT, FOCUS_CHANNEL_2, PAN_CENTRE)
    assert learn(nord, 1).values == [LearnedValue(2, "pan", 0)]


def test_learn_follows_focus_changes(io, nord):
    io.queue(NORD_PORT, FOCUS_CHANNEL_2, PAN_CENTRE, messages.control_change(NORD_CHANNEL, 70, 127), LEVEL_50)
    assert [value.channel for value in learn(nord, 1).values] == [2, 6]


def test_learn_maps_a_kit_parameter_to_no_channel(io, nord):
    io.queue(NORD_PORT, REVERB_TYPE_TI)
    assert learn(nord, 1).values == [LearnedValue(None, "reverb type", "ti")]


def test_learn_cannot_place_a_channel_parameter_before_any_focus(io, nord):
    io.queue(NORD_PORT, PAN_CENTRE)
    learned = learn(nord, 1)
    assert (learned.values, len(learned.unplaced)) == ([], 1)


def test_learn_ignores_ccs_on_another_midi_channel(io, nord):
    io.queue(NORD_PORT, messages.control_change(1, 12, 0))
    assert learn(nord, 1).values == []


def test_learn_needs_an_input_port(io, params):
    with pytest.raises(OutputOnlyError):
        learn(Nord(NordConfig(output_port="nord"), io, params), 1)


def test_learned_kit_keeps_the_last_move_of_each_parameter(io, nord):
    io.queue(NORD_PORT, FOCUS_CHANNEL_2, PAN_CENTRE, messages.control_change(NORD_CHANNEL, 10, 127))
    assert learn(nord, 1).kit("learned").channels == {2: {"pan": 9}}


def test_learned_kit_holds_kit_wide_values(io, nord):
    io.queue(NORD_PORT, REVERB_TYPE_TI)
    assert learn(nord, 1).kit("learned").kit_wide == {"reverb type": "ti"}


def test_learned_kit_is_valid(io, nord, params):
    io.queue(NORD_PORT, FOCUS_CHANNEL_2, PAN_CENTRE, LEVEL_50, REVERB_TYPE_TI)
    assert validate(learn(nord, 1).kit("learned"), params) == []


def test_learned_summary_says_store_kit_saves(nord):
    assert learn(nord, 1).summary()["note"] == STORE_KIT_NOTE
