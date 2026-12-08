"""Record the Nord from an audio input and measure how loud its hits are. Needs the audio extra.

Recording goes through PortAudio (sounddevice). The backend is a parameter, so tests pass a fake one.
"""

import threading
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import sounddevice
import soundfile

from nordwire.config import AudioConfig
from nordwire.midi_io import find_port

BLOCK_SIZE = 4096
TRIM_BELOW_PEAK = 10 ** (-20 / 20)   # input hum sits well below this, hits peak near 0 dBFS
FADE_OUT_S = 0.3
LOUDNESS_WINDOW_S = 0.1
HIGH_PASS_WINDOW_S = 0.005   # subtracting a 5 ms average drops the sub-bass the ear barely hears
DEFAULT_SAMPLE_RATE = 44100
SILENCE_FLOOR = 1e-12

NordRecorder = Callable[[float, Callable[[], None]], np.ndarray]


class AudioConfigError(ValueError):
    pass


@dataclass(frozen=True)
class Source:
    """An opened input: PortAudio device index, channels to record, sample rate, Nord channel (0-based)."""

    device: int
    channels: int
    rate: int
    nord_index: int


def _input_devices(devices: Sequence[dict]) -> dict[int, dict]:
    return {index: device for index, device in enumerate(devices) if device["max_input_channels"] > 0}


def _pick_device(inputs: dict[int, dict], query: str | None, default_index: int) -> int:
    if query is None:
        if default_index not in inputs:
            raise AudioConfigError("no default audio input; set audio.device in the config")
        return default_index
    name = find_port([device["name"] for device in inputs.values()], query, "audio input")
    return next(index for index, device in inputs.items() if device["name"] == name)


def resolve_source(audio: AudioConfig, devices: Sequence[dict], default_index: int) -> Source:
    """The input to record from, given the configured audio keys and the devices the system lists."""
    index = _pick_device(_input_devices(devices), audio.device, default_index)
    device = devices[index]
    channels = audio.channels or device["max_input_channels"]
    nord_index = (audio.nord_channel or 1) - 1
    if channels > device["max_input_channels"]:
        raise AudioConfigError(f"'{device['name']}' has {device['max_input_channels']} inputs, not {channels}")
    if nord_index >= channels:
        raise AudioConfigError(f"audio.nord_channel {nord_index + 1} is past the {channels} recorded channels")
    return Source(index, channels, audio.rate or int(device["default_samplerate"]), nord_index)


def input_source(audio: AudioConfig, backend=sounddevice) -> Source:
    """The configured input, looked up among the devices the audio backend sees."""
    return resolve_source(audio, list(backend.query_devices()), backend.default.device[0])


def record(seconds: float, source: Source, during: Callable[[], None] | None = None,
           backend=sounddevice) -> np.ndarray:
    """Record every channel of `source` (frames x channels); run `during()`, for example MIDI hits, meanwhile."""
    take = backend.rec(int(seconds * source.rate), samplerate=source.rate, channels=source.channels,
                       device=source.device, dtype="float32", blocksize=BLOCK_SIZE, latency="high")
    if during:
        threading.Thread(target=during).start()
    backend.wait()
    return take


def nord_recorder(source: Source, backend=sounddevice) -> NordRecorder:
    """A recorder of the Nord's channel alone, for balance: (seconds, during) -> mono signal."""
    return lambda seconds, during: record(seconds, source, during, backend)[:, source.nord_index]


def trimmed(signal: np.ndarray, rate: int = DEFAULT_SAMPLE_RATE) -> np.ndarray:
    """Cut leading silence and fade the tail out. Works on one channel or several kept together."""
    level = np.abs(signal) if signal.ndim == 1 else np.abs(signal).max(axis=1)
    loud = np.flatnonzero(level > level.max() * TRIM_BELOW_PEAK) if len(signal) else []
    clip = (signal[loud[0]:] if len(loud) else signal).copy()
    fade = min(len(clip), int(FADE_OUT_S * rate))
    ramp = np.linspace(1, 0, fade)
    clip[len(clip) - fade:] *= ramp if clip.ndim == 1 else ramp[:, None]
    return clip


def write_wav(signal: np.ndarray, path: Path, rate: int = DEFAULT_SAMPLE_RATE) -> dict:
    """Write a 24-bit WAV and report its length and peak."""
    path.parent.mkdir(parents=True, exist_ok=True)
    soundfile.write(path, signal, rate, subtype="PCM_24")
    peak = float(np.max(np.abs(signal))) if len(signal) else 0.0
    return {"file": str(path), "seconds": round(len(signal) / rate, 2),
            "peak_dbfs": round(float(20 * np.log10(peak)), 1) if peak else None}


def save_take(take: np.ndarray, source: Source, path: Path) -> dict:
    """Save the Nord's channel of a take as a trimmed 24-bit mono WAV and report its length and peak."""
    return write_wav(trimmed(take[:, source.nord_index], source.rate), path, source.rate)


def hit_loudness(mono: np.ndarray, first_hit_s: float, gap_s: float, hits: int,
                 rate: int = DEFAULT_SAMPLE_RATE) -> list[float]:
    """Loudness in dB of evenly spaced hits: the loudest 100 ms (high-passed RMS) in each hit's slot."""
    smooth = int(HIGH_PASS_WINDOW_S * rate)
    high = mono - np.convolve(mono, np.ones(smooth) / smooth, "same")
    window = int(LOUDNESS_WINDOW_S * rate)
    power = np.convolve(high ** 2, np.ones(window) / window, "same")
    slot = int(gap_s * rate)
    start = int(first_hit_s * rate)
    return [round(float(10 * np.log10(power[start + k * slot:start + (k + 1) * slot].max() + SILENCE_FLOOR)), 2)
            for k in range(hits)]
