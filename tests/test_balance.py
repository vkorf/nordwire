"""Balance gives the results rig gave (fixtures captured from it) and runs on synthetic recordings."""

import json
import sys
import types

import numpy as np
import pytest

sys.modules.setdefault("sounddevice", types.ModuleType("sounddevice"))  # the audio extra may be absent

from nordwire import balance  # noqa: E402
from nordwire.audio import DEFAULT_SAMPLE_RATE  # noqa: E402
from nordwire.balance import (GAP_S, LEAD_IN_S, BalanceRig, balance_kit, balanced_gains,  # noqa: E402
                              balanced_text, gain_values, mean_db, pad_hits, save_values)
from nordwire.config import DEFAULT_PAD_NOTES  # noqa: E402
from nordwire.kit import Kit  # noqa: E402

RATE = DEFAULT_SAMPLE_RATE
LATENCY_S = 0.1


def int_keys(mapping: dict) -> dict:
    return {int(key): value for key, value in mapping.items()}


def load_rig_fixture(fixtures_dir, name: str) -> tuple[str, list]:
    text = (fixtures_dir / "rig" / f"{name}.json").read_text()
    return text, json.loads(text)


def test_balance_functions_exist():
    for name in ("balance_kit", "measure_pads", "balanced_gains", "gain_values", "mean_db", "pad_hits",
                 "balanced_text", "save_values"):
        assert callable(getattr(balance, name))


def test_balanced_gains_match_rig(fixtures_dir):
    text, cases = load_rig_fixture(fixtures_dir, "balance")
    computed = [{**case, "balanced": balanced_gains(int_keys(case["gains"]), int_keys(case["loudness_db"]))}
                for case in cases]
    assert json.dumps(computed, indent=1) == text


def test_gain_values_match_rig(fixtures_dir):
    text, cases = load_rig_fixture(fixtures_dir, "gain_values")
    computed = [{**case, "values": gain_values(case["channel"], case["gain"])} for case in cases]
    assert json.dumps(computed, indent=1) == text


def test_quiet_pad_moves_toward_the_median():
    gains = balanced_gains({1: 20.0, 2: 20.0, 3: 20.0}, {1: -20.0, 2: -20.0, 3: -30.0})
    assert gains == {1: 20.0, 2: 20.0, 3: 28.0}


def test_silent_pad_keeps_its_gain():
    gains = balanced_gains({1: 30.0, 2: 30.0}, {1: -20.0, 2: -61.0})
    assert gains[2] == 30.0


def test_all_silent_pads_keep_their_gains():
    assert balanced_gains({1: 30.0, 2: 10.0}, {1: -70.0, 2: -61.0}) == {1: 30.0, 2: 10.0}


def test_gain_within_range_sets_only_channel_level():
    assert gain_values({"noise level": 20, "tone level": 0}, 33) == {"level": 33, "noise level": 20}


def test_gain_past_the_maximum_raises_sounding_parts():
    values = gain_values({"noise level": 20, "tone level": 0, "click level": 48}, 56)
    assert values == {"level": 50, "noise level": 26, "click level": 50}


def test_mean_db_of_equal_values_is_that_value():
    assert mean_db([-10.0, -10.0]) == -10.0


def test_mean_db_averages_power():
    assert mean_db([0.0, -100.0]) == -3.01


def test_each_pad_is_hit_twice_in_pad_order():
    assert [hit["note"] for hit in pad_hits((60, 62))] == [60, 60, 62, 62]


def test_pad_hits_are_evenly_spaced_after_the_lead_in():
    assert [hit["t"] for hit in pad_hits((60,))] == [LEAD_IN_S, LEAD_IN_S + GAP_S]


class SyntheticNord:
    """Plays hits as noise bursts whose loudness follows each channel's CH LEVEL, 1 dB per step.
    Each burst is heard LATENCY_S after its hit time, as through a real audio input."""

    def __init__(self, levels: dict[int, int], silent: tuple[int, ...] = ()):
        self.levels = dict(levels)
        self.silent = silent
        self.hits = []
        self.set_calls = []

    def play_hits(self, hits: list[dict]) -> None:
        self.hits = hits

    def set_values(self, values: dict[int, dict[str, int]]) -> None:
        self.set_calls.append(values)
        self.levels |= {ch: params["level"] for ch, params in values.items()}

    def record(self, seconds: float, during) -> np.ndarray:
        during()
        mono = np.zeros(int(seconds * RATE))
        burst = np.random.default_rng(1).standard_normal(RATE // 10)
        for hit in self.hits:
            channel = DEFAULT_PAD_NOTES.index(hit["note"]) + 1
            if channel not in self.silent:
                start = int((hit["t"] + LATENCY_S) * RATE)
                mono[start:start + len(burst)] += burst * 10 ** ((self.levels[channel] - 50) / 20)
        return mono

    def rig(self) -> BalanceRig:
        return BalanceRig(self.play_hits, self.set_values, self.record, DEFAULT_PAD_NOTES)


def kit_with_levels(levels: dict[int, int]) -> Kit:
    return Kit(name="test", channels={ch: {"level": level, "tone level": 30} for ch, level in levels.items()})


UNEVEN = {1: 40, 2: 30, 3: 40, 4: 40, 5: 40, 6: 40}


def test_balancing_brings_a_quiet_pad_up():
    result = balance_kit(SyntheticNord(UNEVEN).rig(), kit_with_levels(UNEVEN))
    assert result["values"][2]["level"] > 36


def test_balancing_measures_every_pass_and_the_result():
    result = balance_kit(SyntheticNord(UNEVEN).rig(), kit_with_levels(UNEVEN))
    assert len(result["passes"]) == 3


def test_balancing_reports_silent_pads():
    result = balance_kit(SyntheticNord(UNEVEN, silent=(5,)).rig(), kit_with_levels(UNEVEN))
    assert result["silent_pads"] == [5]


def test_silent_pad_keeps_its_level_when_balanced():
    result = balance_kit(SyntheticNord(UNEVEN, silent=(5,)).rig(), kit_with_levels(UNEVEN))
    assert result["values"][5]["level"] == 40


KIT_TEXT = "name: test\nchannels:\n  1:  # kick\n    level: 30\n    noise level: 5\n  2:\n    level: 10\n"


def test_balanced_values_replace_only_named_lines():
    assert balanced_text(KIT_TEXT, {1: {"level": 44}, 2: {"level": 12}}) == (
        "name: test\nchannels:\n  1:  # kick\n    level: 44\n    noise level: 5\n  2:\n    level: 12\n")


def test_saved_values_land_in_the_kit_file(tmp_path):
    path = tmp_path / "kit.yaml"
    path.write_text(KIT_TEXT)
    save_values(path, {2: {"level": 12}})
    assert path.read_text() == KIT_TEXT.replace("level: 10", "level: 12")


@pytest.mark.parametrize("passes", [0, 1, 3])
def test_balancing_sends_new_values_once_per_pass(passes):
    nord = SyntheticNord(UNEVEN)
    balance_kit(nord.rig(), kit_with_levels(UNEVEN), passes=passes)
    assert len(nord.set_calls) == passes
