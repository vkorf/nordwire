"""Write a pattern as a standard MIDI file, so any DAW can play or edit it.

Every hit is written (probability is a live-playback feature), with its locks as control changes before it.
"""

from pathlib import Path

import mido

from nordwire.config import DEFAULT_CHANNEL, DEFAULT_PAD_NOTES, DEFAULT_TEMPO_BPM
from nordwire.pattern import Pattern
from nordwire.player import CLOCKS_PER_BEAT, TICKS_PER_STEP, TimedMessage, end_tick, timeline

FILE_TICKS_PER_BEAT = 96
FILE_TICKS_PER_CLOCK = FILE_TICKS_PER_BEAT // CLOCKS_PER_BEAT
FILE_TICKS_PER_STEP = FILE_TICKS_PER_CLOCK * TICKS_PER_STEP


def _with_delta_times(events: list[TimedMessage]) -> list[mido.Message]:
    """Messages with mido's time field set to file ticks since the previous message."""
    previous, timed = 0, []
    for event in events:
        tick = event.tick * FILE_TICKS_PER_CLOCK
        timed.append(event.message.copy(time=tick - previous))
        previous = tick
    return timed


def pattern_track(pattern: Pattern, pad_notes: tuple[int, ...], channel: int, bpm: float,
                  repeats: int = 1) -> mido.MidiTrack:
    """One track: name, tempo, the pattern's messages, and an end exactly at the end of the last pass."""
    events = timeline(pattern, pad_notes, channel, repeats)
    end = end_tick(events, repeats * pattern.length * TICKS_PER_STEP) * FILE_TICKS_PER_CLOCK
    last = events[-1].tick * FILE_TICKS_PER_CLOCK if events else 0
    return mido.MidiTrack([
        mido.MetaMessage("track_name", name=pattern.name, time=0),
        mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(bpm), time=0),
        *_with_delta_times(events),
        mido.MetaMessage("end_of_track", time=end - last),
    ])


def export_midi(pattern: Pattern, path: Path, *, pad_notes: tuple[int, ...] = DEFAULT_PAD_NOTES,
                channel: int = DEFAULT_CHANNEL, bpm: float | None = None, repeats: int = 1) -> Path:
    """Write the pattern to `path` as a type 0 MIDI file. Tempo: bpm, else the pattern's, else the default."""
    midi = mido.MidiFile(type=0, ticks_per_beat=FILE_TICKS_PER_BEAT)
    midi.tracks.append(pattern_track(pattern, pad_notes, channel, bpm or pattern.tempo or DEFAULT_TEMPO_BPM, repeats))
    midi.save(str(path))
    return Path(path)
