from pathlib import Path

import pytest

from nordwire.config import (DEFAULT_PAD_NOTES, AudioConfig, ConfigError, NordConfig, config_search_paths,
                             load_config, parse_config)


def write(path: Path, text: str) -> Path:
    path.write_text(text)
    return path


def test_defaults_when_no_file_is_found(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    assert load_config(cwd=tmp_path) == NordConfig()


def test_default_channel_is_10():
    assert NordConfig().channel == 10


def test_default_pad_notes_are_the_nord_defaults():
    assert NordConfig().pad_notes == (60, 62, 64, 65, 67, 69)


def test_no_input_port_means_output_only():
    assert NordConfig(output_port="nord").output_only


def test_explicit_path_is_read(tmp_path):
    path = write(tmp_path / "mine.yaml", "output_port: adapter\nchannel: 3\n")
    config = load_config(path)
    assert (config.output_port, config.channel, config.source) == ("adapter", 3, path)


def test_missing_explicit_path_is_an_error(tmp_path):
    with pytest.raises(ConfigError, match="not found"):
        load_config(tmp_path / "missing.yaml")


def test_local_file_comes_before_user_file(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    write(tmp_path / "nordwire.yaml", "channel: 4\n")
    assert load_config(cwd=tmp_path).channel == 4


def test_user_file_is_used_without_a_local_file(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    (tmp_path / ".config" / "nordwire").mkdir(parents=True)
    write(tmp_path / ".config" / "nordwire" / "config.yaml", "channel: 5\n")
    assert load_config(cwd=tmp_path / "elsewhere").channel == 5


def test_search_order_is_local_then_user(tmp_path):
    paths = config_search_paths(cwd=tmp_path)
    assert paths[0] == tmp_path / "nordwire.yaml" and paths[1].parts[-3:] == (".config", "nordwire", "config.yaml")


def test_audio_block_is_read():
    config = parse_config({"audio": {"device": "interface", "channels": 2, "rate": 48000, "nord_channel": 2}})
    assert config.audio == AudioConfig(device="interface", channels=2, rate=48000, nord_channel=2)


def test_channel_outside_1_to_16_names_the_value():
    with pytest.raises(ConfigError, match="17"):
        parse_config({"channel": 17})


def test_pad_notes_need_six_notes():
    with pytest.raises(ConfigError, match="pad_notes"):
        parse_config({"pad_notes": [60, 62]})


def test_unknown_key_is_named():
    with pytest.raises(ConfigError, match="output"):
        parse_config({"output": "adapter"})


def test_unknown_audio_key_is_named():
    with pytest.raises(ConfigError, match="samplerate"):
        parse_config({"audio": {"samplerate": 44100}})


def test_tempo_must_be_positive():
    with pytest.raises(ConfigError, match="tempo_bpm"):
        parse_config({"tempo_bpm": 0})


def test_example_config_parses_to_the_defaults():
    example = Path(__file__).parents[1] / "config.example.yaml"
    assert load_config(example) == NordConfig(pad_notes=DEFAULT_PAD_NOTES, source=example)
