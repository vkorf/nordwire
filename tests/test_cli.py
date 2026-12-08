"""The nordwire command line against the fake MIDI backend: parsing, output, exit codes. No real port is opened."""

import json

import mido
import pytest

from conftest import NORD_PORT, OTHER_PORT
from nordwire import cli
from nordwire.cli import EXIT_DEVICE_NOT_FOUND, EXIT_OK, EXIT_USER_ERROR, Backends, build_parser, main
from nordwire.config import DEFAULT_PAD_NOTES
from nordwire.kit import kit_messages, load_kit, select_messages
from nordwire.messages import all_notes_off, control_change, sysex

SUBCOMMANDS = [
    ["ports"], ["status"], ["params"], ["param"], ["schema"], ["kits"], ["kit"], ["kit", "show"],
    ["kit", "check"], ["kit", "mutate"], ["select"], ["apply"], ["set"], ["pads"], ["audition"], ["balance"],
    ["listen"], ["learn"], ["play"], ["follow"], ["export-midi"], ["dump"], ["load"], ["panic"],
]
TECHNO_PATTERN = str(cli.ROOT / "patterns" / "techno" / "four-on-the-floor-128.json")
JAZZ_KIT = str(cli.ROOT / "kits" / "jazz" / "waltz-brushes.yaml")


class FakeTime:
    """A clock that only moves when something sleeps, so timed commands run instantly."""

    def __init__(self):
        self.now = 0.0

    def clock(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += max(0.0, seconds)


@pytest.fixture
def backends(io) -> Backends:
    fake_time = FakeTime()
    return Backends(io=io, sleep=fake_time.sleep, clock=fake_time.clock)


def write_config(path, **keys) -> str:
    path.write_text("".join(f"{key}: {value}\n" for key, value in keys.items()))
    return str(path)


@pytest.fixture
def config_file(tmp_path) -> str:
    return write_config(tmp_path / "nordwire.yaml", output_port="nord drum", input_port="nord drum")


@pytest.fixture
def output_only_config(tmp_path) -> str:
    return write_config(tmp_path / "output-only.yaml", output_port="nord drum")


@pytest.fixture
def run(config_file, backends, capsys):
    """Run nordwire with the test config; returns (exit code, stdout, stderr)."""
    def run_cli(*argv: str, config: str = config_file):
        code = main(["--config", config, *argv], backends)
        captured = capsys.readouterr()
        return code, captured.out, captured.err
    return run_cli


@pytest.mark.parametrize("command", SUBCOMMANDS, ids=" ".join)
def test_every_subcommand_has_help(command, capsys):
    with pytest.raises(SystemExit) as exit_info:
        build_parser().parse_args([*command, "--help"])
    assert exit_info.value.code == 0


def test_ports_lists_inputs_and_outputs_as_json(run):
    code, out, _ = run("--json", "ports")
    assert (code, json.loads(out)) == (EXIT_OK, {"outputs": [OTHER_PORT, NORD_PORT],
                                                 "inputs": [OTHER_PORT, NORD_PORT]})


def test_status_reports_the_port_it_found(run):
    _, out, _ = run("--json", "status")
    assert json.loads(out)["output"]["found"] == NORD_PORT


def test_text_output_is_readable_by_default(run):
    _, out, _ = run("param", "tone pitch")
    assert "name: tone pitch" in out


def test_params_search_takes_several_words(run):
    _, out, _ = run("--json", "params", "noise", "decay", "mode")
    assert [param["name"] for param in json.loads(out)["params"]] == ["noise decay mode"]


def test_params_search_by_part(run):
    _, out, _ = run("--json", "params", "click")
    assert {param["part"] for param in json.loads(out)["params"]} == {"click"}


def test_kits_filters_by_style(run):
    _, out, _ = run("--json", "kits", "--style", "jazz")
    assert {kit["style"] for kit in json.loads(out)["kits"]} == {"jazz"}


def test_unknown_style_is_a_user_error(run):
    code, _, err = run("kits", "--style", "polka")
    assert (code, "styles:" in err) == (EXIT_USER_ERROR, True)


def test_select_sends_bank_select_and_program_change(run, io):
    run("select", "E1")
    assert io.sent[NORD_PORT] == select_messages("E1", 10)


def test_apply_sends_the_kit_messages(run, io, fixtures_dir, params):
    kit_file = fixtures_dir / "kits" / "E01-nin-crushed-909.yaml"
    run("apply", str(kit_file))
    assert io.sent[NORD_PORT] == kit_messages(load_kit(kit_file), params, 10)


def test_set_focuses_the_channel_then_sends_the_value(run, io):
    run("set", "--channel", "2", "tone pitch", "60")
    assert io.sent[NORD_PORT] == [control_change(10, 70, 26), control_change(10, 31, 60)]


def test_pads_hits_every_pad(run, io):
    run("pads")
    assert [message.note for message in io.sent[NORD_PORT] if message.type == "note_on"] == list(DEFAULT_PAD_NOTES)


def test_panic_sends_all_notes_off(run, io):
    run("panic")
    assert io.sent[NORD_PORT] == all_notes_off()


def test_missing_port_exits_2_listing_the_ports(run, tmp_path):
    config = write_config(tmp_path / "elsewhere.yaml", output_port="no such port")
    code, _, err = run("panic", config=config)
    assert (code, f"MIDI outputs: {OTHER_PORT}, {NORD_PORT}" in err) == (EXIT_DEVICE_NOT_FOUND, True)


def test_no_output_port_exits_2(run, tmp_path):
    code, _, _ = run("pads", config=write_config(tmp_path / "empty.yaml", channel=10))
    assert code == EXIT_DEVICE_NOT_FOUND


def test_bad_kit_address_exits_1_with_the_message(run):
    code, _, err = run("select", "Z9")
    assert (code, "A1 .. H50" in err) == (EXIT_USER_ERROR, True)


def test_missing_config_file_exits_1(run, tmp_path):
    code, _, _ = run("ports", config=str(tmp_path / "missing.yaml"))
    assert code == EXIT_USER_ERROR


def test_missing_kit_file_exits_1(run, tmp_path):
    code, _, _ = run("apply", str(tmp_path / "missing.yaml"))
    assert code == EXIT_USER_ERROR


def test_kit_check_passes_a_valid_kit(run, fixtures_dir):
    code, _, _ = run("kit", "check", str(fixtures_dir / "kits" / "E01-nin-crushed-909.yaml"))
    assert code == EXIT_OK


def test_kit_check_names_channel_and_parameter_of_a_bad_kit(run, tmp_path):
    bad = tmp_path / "bad.yaml"
    bad.write_text("name: bad\nchannels:\n  2:\n    tone pitch: 900\n")
    code, out, _ = run("kit", "check", str(bad))
    assert (code, "channel 2, tone pitch" in out) == (EXIT_USER_ERROR, True)


def test_kit_mutate_prints_the_same_kit_for_the_same_seed(run, fixtures_dir):
    kit_file = str(fixtures_dir / "kits" / "E01-nin-crushed-909.yaml")
    first = run("kit", "mutate", kit_file, "--amount", "0.3", "--seed", "7")[1]
    assert run("kit", "mutate", kit_file, "--amount", "0.3", "--seed", "7")[1] == first


def test_kit_mutate_writes_the_output_file(run, fixtures_dir, tmp_path, params):
    out = tmp_path / "variation.yaml"
    run("kit", "mutate", str(fixtures_dir / "kits" / "E01-nin-crushed-909.yaml"), "--seed", "3", "-o", str(out))
    assert load_kit(out).name == "industrial crushed 909"


def test_listen_in_output_only_mode_exits_1(run, output_only_config):
    code, _, err = run("listen", config=output_only_config)
    assert (code, "output-only" in err) == (EXIT_USER_ERROR, True)


def test_listen_describes_a_pad_hit(run, io):
    io.queue(NORD_PORT, mido.Message("note_on", channel=9, note=62, velocity=90))
    _, out, _ = run("--json", "listen", "--seconds", "0.01")
    assert json.loads(out)["events"][0]["what"] == "pad 2 hit, velocity 90"


def test_learn_saves_the_knob_moves_as_a_kit(run, io, tmp_path):
    io.queue(NORD_PORT, control_change(10, 70, 26), control_change(10, 31, 60))
    out = tmp_path / "learned.yaml"
    run("learn", "--seconds", "0.01", "-o", str(out))
    assert load_kit(out).channels == {2: {"tone pitch": 60}}


def test_dump_saves_received_sysex(run, io, tmp_path):
    io.queue(NORD_PORT, sysex([0x33, 0x01]))
    out = tmp_path / "kit.syx"
    run("dump", "-o", str(out), "--seconds", "0.01")
    assert mido.read_syx_file(str(out)) == [sysex([0x33, 0x01])]


def test_load_sends_the_syx_file(run, io, tmp_path):
    path = tmp_path / "kit.syx"
    mido.write_syx_file(str(path), [sysex([0x33, 0x02])])
    run("load", str(path))
    assert io.sent[NORD_PORT] == [sysex([0x33, 0x02])]


def test_play_sends_the_pattern_notes(run, io):
    run("play", TECHNO_PATTERN, "--seed", "1")
    assert any(message.type == "note_on" for message in io.sent[NORD_PORT])


def test_play_with_clock_out_sends_start_to_that_port(run, io):
    run("play", TECHNO_PATTERN, "--clock-out", OTHER_PORT)
    assert io.sent[OTHER_PORT][0] == mido.Message("start")


def test_follow_gives_up_without_a_start(run):
    _, out, _ = run("--json", "follow", TECHNO_PATTERN, "--wait", "0.01")
    assert json.loads(out)["timed_out"] is True


def test_export_midi_writes_a_midi_file(run, tmp_path):
    out = tmp_path / "groove.mid"
    run("export-midi", TECHNO_PATTERN, "-o", str(out))
    assert mido.MidiFile(str(out)).type == 0


def test_invalid_pattern_exits_1(run, tmp_path):
    pattern = tmp_path / "bad.json"
    pattern.write_text('{"name": "bad", "length": 16, "hits": [{"step": 0, "pad": 9}]}')
    code, _, err = run("play", str(pattern))
    assert (code, "pad must be 1-6" in err) == (EXIT_USER_ERROR, True)


@pytest.mark.parametrize("command", [["audition", JAZZ_KIT, "--record", "take.wav"], ["balance", JAZZ_KIT]],
                         ids=lambda command: command[0])
def test_audio_commands_explain_how_to_install_the_extra(run, monkeypatch, command):
    monkeypatch.setattr(cli, "audio", None)
    code, _, err = run(*command)
    assert (code, "--extra audio" in err) == (EXIT_USER_ERROR, True)


def test_inline_kit_yaml_is_accepted(run, io):
    run("apply", "name: inline\nchannels:\n  1:\n    tone pitch: 40\n")
    assert io.sent[NORD_PORT] == [control_change(10, 70, 0), control_change(10, 31, 40)]
