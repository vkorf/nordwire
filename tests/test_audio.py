"""Recording and measuring with synthetic signals and a fake audio backend. No audio device is opened."""

import subprocess
import sys
import types
from pathlib import Path

import numpy as np
import pytest
import soundfile

sys.modules.setdefault("sounddevice", types.ModuleType("sounddevice"))  # the audio extra may be absent

from nordwire import audio  # noqa: E402
from nordwire.audio import (DEFAULT_SAMPLE_RATE, AudioConfigError, Source, hit_loudness, nord_recorder,  # noqa: E402
                            record, resolve_source, save_take, trimmed)
from nordwire.config import AudioConfig  # noqa: E402
from nordwire.midi_io import PortNotFoundError  # noqa: E402

SOURCE = Path(__file__).parents[1] / "src" / "nordwire"
AUDIO_MODULES = ("numpy", "sounddevice", "soundfile")
AUDIO_EXTRA_FILES = {"audio", "balance"}
RATE = DEFAULT_SAMPLE_RATE

DEVICES = [
    {"name": "Built-in Output", "max_input_channels": 0, "default_samplerate": 48000.0},
    {"name": "Built-in Microphone", "max_input_channels": 1, "default_samplerate": 48000.0},
    {"name": "Four Input Interface", "max_input_channels": 4, "default_samplerate": 44100.0},
]


class FakeBackend:
    """Stands in for sounddevice: rec returns a prepared take, wait does nothing."""

    def __init__(self, take: np.ndarray, default_input: int = 1):
        self.take = take
        self.requests = []
        self.default = types.SimpleNamespace(device=(default_input, 0))

    def query_devices(self):
        return DEVICES

    def rec(self, frames, **settings):
        self.requests.append({"frames": frames, **settings})
        return self.take

    def wait(self):
        pass


def test_audio_functions_exist():
    for name in ("resolve_source", "input_source", "record", "nord_recorder", "trimmed", "write_wav",
                 "save_take", "hit_loudness"):
        assert callable(getattr(audio, name))


def core_modules() -> list[str]:
    return ["nordwire"] + sorted(f"nordwire.{path.stem}" for path in SOURCE.glob("*.py")
                                 if path.stem not in AUDIO_EXTRA_FILES | {"__init__"})


def import_with_audio_modules_hidden(module: str) -> subprocess.CompletedProcess:
    hide = "; ".join(f"sys.modules[{name!r}] = None" for name in AUDIO_MODULES)
    code = f"import sys, importlib; {hide}; importlib.import_module({module!r})"
    return subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)


@pytest.mark.parametrize("module", core_modules())
def test_module_imports_without_the_audio_extra(module):
    result = import_with_audio_modules_hidden(module)
    assert result.returncode == 0, result.stderr


def test_audio_module_needs_the_audio_extra():
    assert "import of numpy halted" in import_with_audio_modules_hidden("nordwire.audio").stderr


def test_default_input_is_used_without_a_device_name():
    assert resolve_source(AudioConfig(), DEVICES, 1) == Source(device=1, channels=1, rate=48000, nord_index=0)


def test_device_is_found_by_part_of_its_name():
    assert resolve_source(AudioConfig(device="four input"), DEVICES, 1).device == 2


def test_configured_channels_rate_and_nord_channel_are_used():
    source = resolve_source(AudioConfig(device="Four", channels=2, rate=96000, nord_channel=2), DEVICES, 1)
    assert source == Source(device=2, channels=2, rate=96000, nord_index=1)


def test_output_only_devices_are_not_inputs():
    with pytest.raises(PortNotFoundError):
        resolve_source(AudioConfig(device="Output"), DEVICES, 1)


def test_more_channels_than_the_device_has_is_an_error():
    with pytest.raises(AudioConfigError, match="has 1 inputs"):
        resolve_source(AudioConfig(channels=2), DEVICES, 1)


def test_nord_channel_past_the_recorded_channels_is_an_error():
    with pytest.raises(AudioConfigError, match="nord_channel 3"):
        resolve_source(AudioConfig(device="Four", channels=2, nord_channel=3), DEVICES, 1)


def test_missing_default_input_is_an_error():
    with pytest.raises(AudioConfigError, match="no default audio input"):
        resolve_source(AudioConfig(), DEVICES, -1)


def test_record_asks_the_backend_for_the_source_settings():
    backend = FakeBackend(np.zeros((RATE, 4), dtype=np.float32))
    record(1.0, Source(device=2, channels=4, rate=RATE, nord_index=0), backend=backend)
    request = backend.requests[0]
    assert (request["frames"], request["channels"], request["device"]) == (RATE, 4, 2)


def test_record_runs_the_performance_meanwhile():
    played = []
    record(1.0, Source(2, 4, RATE, 0), during=lambda: played.append(True), backend=FakeBackend(np.zeros((RATE, 4))))
    assert played == [True]


def test_nord_recorder_returns_the_nord_channel():
    take = np.zeros((RATE, 4))
    take[:, 2] = 0.5
    mono = nord_recorder(Source(2, 4, RATE, 2), FakeBackend(take))(1.0, lambda: None)
    assert np.all(mono == 0.5)


def test_leading_hum_is_trimmed():
    hum = np.full(RATE, 0.02, dtype=np.float32)
    hit = np.full(RATE, 0.9, dtype=np.float32)
    assert len(trimmed(np.concatenate([hum, hit]))) == RATE


def test_tail_fades_to_silence():
    assert trimmed(np.ones(RATE, dtype=np.float32))[-1] == 0


def test_stems_are_trimmed_together():
    signal = np.zeros((44100, 2))
    signal[22050:, 1] = 0.5
    assert len(trimmed(signal)) == 22050


def test_saved_take_is_the_nord_channel_as_mono_wav(tmp_path):
    take = np.zeros((RATE, 2), dtype=np.float32)
    take[RATE // 2:, 1] = 0.5
    save_take(take, Source(0, 2, RATE, 1), tmp_path / "take.wav")
    assert soundfile.read(tmp_path / "take.wav")[0].shape == (RATE // 2,)


def test_saved_take_reports_length_and_peak(tmp_path):
    take = np.full((RATE, 1), 0.5, dtype=np.float32)
    report = save_take(take, Source(0, 1, RATE, 0), tmp_path / "take.wav")
    assert (report["seconds"], report["peak_dbfs"]) == (1.0, -6.0)


def test_hit_loudness_tells_loud_from_quiet():
    noise = np.random.default_rng(0).standard_normal(RATE // 4)
    mono = np.zeros(2 * RATE)
    mono[:len(noise)] = noise * 0.5
    mono[RATE:RATE + len(noise)] = noise * 0.05
    loud, quiet = hit_loudness(mono, 0.0, 1.0, 2)
    assert round(loud - quiet) == 20
