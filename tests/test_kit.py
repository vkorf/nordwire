import pytest
import yaml

from nordwire.kit import (Kit, KitError, full_volume_levels, kit_from_data, kit_messages, kit_to_data, load_kit,
                          param_messages, save_kit, select_messages, validate, with_values)
from nordwire.params import NordParamError, load_device_params

NORD_CHANNEL = 10


def small_kit(**changes) -> Kit:
    fields = {"name": "test", "slot": "E3", "channels": {1: {"pan": 0, "tone wave": "A1"}},
              "kit_wide": {"reverb type": "ha"}} | changes
    return Kit(**fields)


def as_hex(outgoing) -> list[str]:
    return [message.hex() for message in outgoing]


def test_load_reads_channels_as_numbers(fixtures_dir):
    kit = load_kit(fixtures_dir / "kits" / "E01-nin-crushed-909.yaml")
    assert sorted(kit.channels) == [1, 2, 3, 4, 5, 6]


def test_load_reads_kit_wide_values(fixtures_dir):
    kit = load_kit(fixtures_dir / "kits" / "E01-nin-crushed-909.yaml")
    assert kit.kit_wide["reverb type"] == "p2"


def test_fixture_kits_are_valid(fixtures_dir, params):
    assert [validate(load_kit(path), params) for path in (fixtures_dir / "kits").glob("*.yaml")] == [[], []]


def test_unknown_top_level_key_is_rejected():
    with pytest.raises(KitError, match="tempo"):
        kit_from_data({"name": "x", "channels": {}, "tempo": 120})


def test_kit_without_name_is_rejected():
    with pytest.raises(KitError, match="name"):
        kit_from_data({"channels": {}})


def test_style_and_notes_are_optional_fields():
    kit = kit_from_data({"name": "x", "channels": {}, "style": "dub", "notes": "slow"})
    assert (kit.style, kit.notes) == ("dub", "slow")


def test_out_of_range_value_names_channel_parameter_and_range(params):
    problems = validate(small_kit(channels={3: {"reverb amount": 60}}), params)
    assert problems == ["channel 3, reverb amount: '60' is out of range (allowed: 0 .. 50)"]


def test_unknown_parameter_suggests_close_names(params):
    problem, = validate(small_kit(channels={2: {"tone wav": "A1"}}), params)
    assert problem.startswith("channel 2, 'tone wav': unknown parameter (did you mean tone wave,")


def test_channel_outside_1_to_6_is_a_problem(params):
    assert validate(small_kit(channels={7: {"pan": 0}}), params) == ["channel 7: the Nord has channels 1-6"]


def test_kit_wide_parameter_under_a_channel_is_a_problem(params):
    assert validate(small_kit(channels={1: {"reverb type": "ha"}}), params) == [
        "channel 1, reverb type: a kit parameter, put it under kit"]


def test_channel_parameter_under_kit_is_a_problem(params):
    assert validate(small_kit(kit_wide={"level": 30}), params) == [
        "kit, level: a channel parameter, put it under a channel 1-6"]


def test_bad_slot_is_a_problem(params):
    assert validate(small_kit(slot="Z9"), params)[0].startswith("slot:")


def test_every_problem_is_reported(params):
    kit = small_kit(channels={1: {"pan": 20, "level": 99}}, kit_wide={"reverb type": "xx"})
    assert len(validate(kit, params)) == 3


def test_invalid_kit_sends_nothing(params):
    with pytest.raises(KitError, match="channel 1, pan"):
        kit_messages(small_kit(channels={1: {"pan": 20}}), params, NORD_CHANNEL)


def test_channel_parameter_focuses_the_channel_first(params):
    assert as_hex(param_messages(params["reverb amount"], 25, 3, NORD_CHANNEL)) == ["B9 46 33", "B9 30 40"]


def test_kit_parameter_sends_no_focus(params):
    assert as_hex(param_messages(params["reverb type"], "ha", None, NORD_CHANNEL)) == ["B9 0C 7F"]


def test_channel_parameter_without_channel_is_rejected(params):
    with pytest.raises(NordParamError, match="channel 1-6"):
        param_messages(params["pan"], 0, None, NORD_CHANNEL)


def test_kit_messages_go_channel_by_channel_then_kit_wide(params):
    assert as_hex(kit_messages(small_kit(), params, NORD_CHANNEL)) == [
        "B9 46 00", "B9 0A 40", "B9 46 00", "B9 2E 00", "B9 0C 7F"]


def test_kit_messages_use_the_given_midi_channel(params):
    assert kit_messages(small_kit(), params, 1)[0].channel == 0


def test_select_sends_bank_then_program():
    assert as_hex(select_messages("C3", NORD_CHANNEL)) == ["B9 00 00", "B9 20 02", "C9 02"]


def test_saved_kit_loads_back_equal(tmp_path, fixtures_dir):
    kit = load_kit(fixtures_dir / "kits" / "E06-broken-machine.yaml")
    save_kit(kit, tmp_path / "copy.yaml")
    assert load_kit(tmp_path / "copy.yaml") == kit


def test_saved_off_stays_text(tmp_path):
    save_kit(small_kit(channels={1: {"mono group": "off"}}), tmp_path / "kit.yaml")
    assert yaml.safe_load((tmp_path / "kit.yaml").read_text())["channels"][1]["mono group"] == "off"


TEXT = ("# a kit\nname: x\nchannels:\n  1:  # kick\n    level: 31  # loud\n    noise level: 5\n"
        "  2:\n    level: 12\n    mono group: \"off\"\nkit:\n  reverb type: p2\n")


def test_with_values_changes_only_the_given_channel():
    assert with_values(TEXT, 2, {"level": 40}) == TEXT.replace("level: 12", "level: 40")


def test_with_values_keeps_comments():
    assert "    level: 44  # loud\n" in with_values(TEXT, 1, {"level": 44})


def test_with_values_quotes_text_yaml_would_misread():
    assert 'mono group: "on"' in with_values(TEXT, 2, {"mono group": "on"})


def test_with_values_leaves_kit_wide_lines_alone():
    assert with_values(TEXT, 2, {"reverb type": "ha"}) == TEXT


def test_full_volume_puts_the_loudest_channel_at_the_top(params):
    kit = small_kit(channels={1: {"level": 34}, 2: {"level": 28}})
    assert full_volume_levels(kit, params)[1] == {"level": 50}


def test_full_volume_keeps_the_gap_between_channels(params):
    kit = small_kit(channels={1: {"level": 34}, 2: {"level": 28}})
    assert full_volume_levels(kit, params)[2] == {"level": 44}


def test_full_volume_skips_channels_without_a_level(params):
    kit = small_kit(channels={1: {"level": 34}, 2: {"pan": 0}})
    assert list(full_volume_levels(kit, params)) == [1]


def test_a_kit_without_a_device_is_a_3p_kit():
    assert kit_from_data({"name": "test", "channels": {}}).device == "nord-drum-3p"


def test_a_kit_reads_its_device():
    assert kit_from_data({"name": "test", "device": "nord-drum-2", "channels": {}}).device == "nord-drum-2"


def test_an_unknown_device_is_a_problem(params):
    assert validate(small_kit(device="nord-drum-9"), params) == [
        "device: 'nord-drum-9' is not a known device (known: nord-drum-3p, nord-drum-2)"]


def test_a_3p_kit_is_written_without_a_device_line():
    assert "device" not in kit_to_data(small_kit())


def test_an_nd2_kit_is_written_with_its_device_after_the_name():
    assert list(kit_to_data(small_kit(device="nord-drum-2")))[:2] == ["name", "device"]


def test_nd2_pitch_sends_the_half_step_lsb_first():
    nd2 = load_device_params("nord-drum-2")
    kit = Kit(name="x", device="nord-drum-2", channels={2: {"tone pitch": 60}})
    assert as_hex(kit_messages(kit, nd2, NORD_CHANNEL)) == ["B9 46 1A", "B9 3F 00", "B9 1F 3C"]
