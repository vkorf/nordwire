"""Even out a kit: hit each pad alone, measure it, and move channel levels until the pads match.

The Nord must have the kit applied first. Hitting pads, setting values and recording are passed in, so
tests use synthetic signals. The new values are only on the loaded kit until STORE KIT on the Nord;
balanced_text() writes them into the kit file.
"""

import statistics
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from nordwire.audio import DEFAULT_SAMPLE_RATE, NordRecorder, hit_loudness
from nordwire.kit import Kit, with_values
from nordwire.params import CHANNELS

LEAD_IN_S = 0.5
GAP_S = 0.6
TAIL_S = 0.5
HITS_PER_PAD = 2          # some sounds (crushed noise) vary several dB from hit to hit
VELOCITY = 100
PASSES = 2
DEFAULT_LEVEL = 40
LEVEL_MAX = 50
DB_PER_LEVEL_STEP = 1.0   # measured: CH LEVEL 46 -> 2 dropped a kick about 50 dB
SILENT_DB = -55.0         # a pad this quiet needs a sound change, not a level change
GAIN_DAMPING = 0.8        # one measurement swings a few dB, so move part of the way each pass
PART_LEVELS = ("noise level", "tone level", "click level")

ChannelValues = dict[int, dict[str, int]]


@dataclass(frozen=True)
class BalanceRig:
    """How balance reaches the Nord: play timed hits {t, note, velocity}, set display values per channel,
    record the Nord's channel while something plays."""

    play_hits: Callable[[list[dict]], None]
    set_values: Callable[[ChannelValues], None]
    record: NordRecorder
    pad_notes: tuple[int, ...]
    rate: int = DEFAULT_SAMPLE_RATE


def audible(loudness_db: dict[int, float]) -> dict[int, float]:
    return {ch: db for ch, db in loudness_db.items() if db > SILENT_DB}


def balanced_gains(gains: dict[int, float], loudness_db: dict[int, float]) -> dict[int, float]:
    """Gain steps that move every audible pad toward their median loudness. A gain step is one CH LEVEL
    step up to the maximum, then one step on each sounding part level. Silent pads keep their gain."""
    heard = audible(loudness_db)
    if not heard:
        return dict(gains)
    target = statistics.median(heard.values())
    return {ch: min(2 * LEVEL_MAX, max(0.0, gain + GAIN_DAMPING * (target - heard[ch]) / DB_PER_LEVEL_STEP))
            if ch in heard else gain for ch, gain in gains.items()}


def gain_values(channel: dict, gain: float) -> dict[str, int]:
    """Display values for one channel's gain: CH LEVEL first, the rest added to its sounding parts."""
    boost = max(0, round(gain) - LEVEL_MAX)
    values = {"level": min(LEVEL_MAX, round(gain))}
    values |= {part: min(LEVEL_MAX, int(channel[part]) + boost)
               for part in PART_LEVELS if int(channel.get(part, 0)) > 0}
    return values


def mean_db(values: list[float]) -> float:
    """Average of dB values taken as power."""
    return round(float(10 * np.log10(np.mean(10 ** (np.array(values) / 10)))), 2)


def pad_hits(pad_notes: tuple[int, ...]) -> list[dict]:
    """Each pad hit alone HITS_PER_PAD times, GAP_S apart after a lead-in, at the same velocity."""
    notes = [note for note in pad_notes for _ in range(HITS_PER_PAD)]
    return [{"t": LEAD_IN_S + k * GAP_S, "note": note, "velocity": VELOCITY} for k, note in enumerate(notes)]


def measure_pads(rig: BalanceRig) -> dict[int, float]:
    """Loudness in dB of each pad hit alone, averaged over its hits."""
    hits = pad_hits(rig.pad_notes)
    mono = rig.record(LEAD_IN_S + len(hits) * GAP_S + TAIL_S, lambda: rig.play_hits(hits))
    per_hit = hit_loudness(mono, LEAD_IN_S, GAP_S, len(hits), rig.rate)
    return {ch: mean_db(per_hit[i * HITS_PER_PAD:(i + 1) * HITS_PER_PAD]) for i, ch in enumerate(CHANNELS)}


def _pass_record(gains: dict[int, float], loudness_db: dict[int, float]) -> dict:
    return {"gains": {ch: round(gain) for ch, gain in gains.items()}, "loudness_db": loudness_db}


def _channel_values(kit: Kit, gains: dict[int, float]) -> ChannelValues:
    return {ch: gain_values(kit.channels.get(ch, {}), gains[ch]) for ch in CHANNELS}


def balance_kit(rig: BalanceRig, kit: Kit, passes: int = PASSES) -> dict:
    """Measure and correct channel gains a few times on the Nord, where `kit` is applied.
    Returns the final display values per channel, the pads still silent and every pass measured."""
    gains = {ch: float(kit.channels.get(ch, {}).get("level", DEFAULT_LEVEL)) for ch in CHANNELS}
    history = []
    for _ in range(passes):
        loudness = measure_pads(rig)
        history.append(_pass_record(gains, loudness))
        gains = balanced_gains(gains, loudness)
        rig.set_values(_channel_values(kit, gains))
    final = measure_pads(rig)
    history.append(_pass_record(gains, final))
    return {"values": _channel_values(kit, gains),
            "silent_pads": [ch for ch, db in final.items() if db <= SILENT_DB], "passes": history}


def balanced_text(text: str, values: ChannelValues) -> str:
    """Kit YAML text with the balanced values written over the existing lines, comments kept."""
    for channel, channel_values in values.items():
        text = with_values(text, channel, channel_values)
    return text


def save_values(path: Path, values: ChannelValues) -> None:
    path.write_text(balanced_text(path.read_text(), values))
