"""nordwire settings: which MIDI ports reach the Nord, its channel, pad notes, tempo and audio input.

Search order: an explicit path, ./nordwire.yaml, ~/.config/nordwire/config.yaml, then built-in defaults.
config.example.yaml documents every key.
"""

from dataclasses import dataclass, field
from pathlib import Path

import yaml

LOCAL_CONFIG_NAME = "nordwire.yaml"
USER_CONFIG_PATH = Path("~/.config/nordwire/config.yaml")

DEFAULT_CHANNEL = 10
DEFAULT_PAD_NOTES = (60, 62, 64, 65, 67, 69)
DEFAULT_TEMPO_BPM = 120.0
PAD_COUNT = 6

TOP_LEVEL_KEYS = {"output_port", "input_port", "channel", "pad_notes", "tempo_bpm", "audio"}
AUDIO_KEYS = {"device", "channels", "rate", "nord_channel"}


class ConfigError(ValueError):
    pass


@dataclass(frozen=True)
class AudioConfig:
    """Where to record the Nord from. Every field is optional; None means the system default."""

    device: str | None = None
    channels: int | None = None
    rate: int | None = None
    nord_channel: int | None = None


@dataclass(frozen=True)
class NordConfig:
    output_port: str | None = None
    input_port: str | None = None
    channel: int = DEFAULT_CHANNEL
    pad_notes: tuple[int, ...] = DEFAULT_PAD_NOTES
    tempo_bpm: float = DEFAULT_TEMPO_BPM
    audio: AudioConfig = field(default_factory=AudioConfig)
    source: Path | None = None

    @property
    def output_only(self) -> bool:
        """True when no input port reaches the computer, so nothing can be heard back from the Nord."""
        return self.input_port is None


def config_search_paths(explicit: Path | None = None, cwd: Path | None = None) -> list[Path]:
    """Places a config file is looked for, first match wins."""
    if explicit is not None:
        return [Path(explicit).expanduser()]
    return [(cwd or Path.cwd()) / LOCAL_CONFIG_NAME, USER_CONFIG_PATH.expanduser()]


def find_config_file(explicit: Path | None = None, cwd: Path | None = None) -> Path | None:
    """The config file to use, or None for defaults. An explicit path must exist."""
    if explicit is not None and not Path(explicit).expanduser().is_file():
        raise ConfigError(f"config file not found: {explicit}")
    return next((path for path in config_search_paths(explicit, cwd) if path.is_file()), None)


def load_config(path: Path | None = None, cwd: Path | None = None) -> NordConfig:
    found = find_config_file(path, cwd)
    if found is None:
        return NordConfig()
    return parse_config(yaml.safe_load(found.read_text()) or {}, source=found)


def parse_config(raw: dict, source: Path | None = None) -> NordConfig:
    _reject_unknown_keys(raw, TOP_LEVEL_KEYS, "config")
    return NordConfig(
        output_port=raw.get("output_port"),
        input_port=raw.get("input_port"),
        channel=_midi_channel(raw.get("channel", DEFAULT_CHANNEL)),
        pad_notes=_pad_notes(raw.get("pad_notes", DEFAULT_PAD_NOTES)),
        tempo_bpm=_tempo(raw.get("tempo_bpm", DEFAULT_TEMPO_BPM)),
        audio=_audio(raw.get("audio") or {}),
        source=source,
    )


def _reject_unknown_keys(raw: dict, known: set[str], where: str) -> None:
    if not isinstance(raw, dict):
        raise ConfigError(f"{where} must be a mapping of keys to values, got {raw!r}")
    unknown = sorted(set(raw) - known)
    if unknown:
        raise ConfigError(f"unknown {where} keys: {', '.join(unknown)} (known: {', '.join(sorted(known))})")


def _midi_channel(value) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or not 1 <= value <= 16:
        raise ConfigError(f"channel must be 1-16, got {value!r}")
    return value


def _pad_notes(value) -> tuple[int, ...]:
    notes = tuple(value) if isinstance(value, (list, tuple)) else ()
    if len(notes) != PAD_COUNT or not all(isinstance(n, int) and 0 <= n <= 127 for n in notes):
        raise ConfigError(f"pad_notes must be {PAD_COUNT} MIDI notes 0-127, got {value!r}")
    return notes


def _tempo(value) -> float:
    if not isinstance(value, (int, float)) or isinstance(value, bool) or value <= 0:
        raise ConfigError(f"tempo_bpm must be a positive number, got {value!r}")
    return float(value)


def _audio(raw: dict) -> AudioConfig:
    _reject_unknown_keys(raw, AUDIO_KEYS, "audio")
    for key in ("channels", "rate", "nord_channel"):
        if raw.get(key) is not None and (not isinstance(raw[key], int) or raw[key] < 1):
            raise ConfigError(f"audio.{key} must be a positive whole number, got {raw[key]!r}")
    return AudioConfig(**raw)
