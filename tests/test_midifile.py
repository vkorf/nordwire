from pathlib import Path

import mido
import pytest

from nordwire import midifile as midifile_module
from nordwire.midifile import FILE_TICKS_PER_BEAT, FILE_TICKS_PER_STEP, export_midi
from nordwire.pattern import load_pattern, pattern_from_data

PATTERNS_DIR = Path(__file__).parents[1] / "patterns"
PAD_NOTES = (60, 62, 64, 65, 67, 69)

GROOVE = pattern_from_data({"name": "groove", "length": 16, "tempo": 128, "hits": [
    {"step": 0, "pad": 1, "velocity": 120}, {"step": 4, "pad": 2, "velocity": 100},
    {"step": 6, "pad": 3, "velocity": 50, "probability": 0.1}, {"step": 12, "pad": 2, "length": 2},
]})


def read_back(path: Path) -> list[tuple[float, mido.Message]]:
    """(step, message) for every channel message in the file, step counted from the file's own ticks."""
    midi = mido.MidiFile(str(path))
    now, found = 0, []
    for message in midi.tracks[0]:
        now += message.time
        if not message.is_meta:
            found.append((now / (midi.ticks_per_beat / 4), message))
    return found


def note_ons(path: Path) -> list[tuple[float, int, int]]:
    return [(step, message.note, message.velocity) for step, message in read_back(path)
            if message.type == "note_on"]


def test_public_functions_exist():
    assert callable(midifile_module.export_midi)


def test_export_reads_back_with_the_same_notes_and_steps(tmp_path):
    path = export_midi(GROOVE, tmp_path / "groove.mid", pad_notes=PAD_NOTES)
    assert note_ons(path) == [(0, 60, 120), (4, 62, 100), (6, 64, 50), (12, 62, 100)]


def test_export_writes_note_offs_after_the_hit_length(tmp_path):
    path = export_midi(GROOVE, tmp_path / "groove.mid", pad_notes=PAD_NOTES)
    assert [step for step, message in read_back(path) if message.type == "note_off"] == [1, 5, 7, 14]


def test_export_uses_the_nord_channel(tmp_path):
    path = export_midi(GROOVE, tmp_path / "groove.mid", channel=10)
    assert {message.channel + 1 for _, message in read_back(path)} == {10}


def test_export_writes_the_pattern_tempo(tmp_path):
    midi = mido.MidiFile(str(export_midi(GROOVE, tmp_path / "groove.mid")))
    tempo = next(message.tempo for message in midi.tracks[0] if message.type == "set_tempo")
    assert mido.tempo2bpm(tempo) == pytest.approx(128)


def test_export_lasts_exactly_the_pattern(tmp_path):
    midi = mido.MidiFile(str(export_midi(GROOVE, tmp_path / "groove.mid")))
    assert sum(message.time for message in midi.tracks[0]) == 16 * FILE_TICKS_PER_STEP


def test_export_repeats_the_pattern(tmp_path):
    path = export_midi(GROOVE, tmp_path / "groove.mid", repeats=2)
    assert [step for step, _, _ in note_ons(path)] == [0, 4, 6, 12, 16, 20, 22, 28]


def test_export_keeps_micro_timing(tmp_path):
    swung = pattern_from_data({"name": "swing", "length": 4, "hits": [{"step": 2, "pad": 3, "micro": 3}]})
    assert note_ons(export_midi(swung, tmp_path / "swing.mid"))[0][0] == 2.5


def test_export_writes_locks_before_their_note(tmp_path, params):
    locked = pattern_from_data({"name": "lock", "length": 4, "hits": [
        {"step": 1, "pad": 2, "locks": [{"name": "tone decay", "value": 50}]}]}, params)
    messages = [(step, message.type) for step, message in read_back(export_midi(locked, tmp_path / "lock.mid"))]
    assert messages[:3] == [(1, "control_change"), (1, "control_change"), (1, "note_on")]


def test_file_resolution_is_96_ticks_per_beat(tmp_path):
    assert mido.MidiFile(str(export_midi(GROOVE, tmp_path / "groove.mid"))).ticks_per_beat == FILE_TICKS_PER_BEAT


@pytest.mark.parametrize("path", sorted(PATTERNS_DIR.rglob("*.json")), ids=lambda path: path.stem)
def test_every_example_pattern_exports(path, tmp_path, params):
    pattern = load_pattern(path, params)
    exported = export_midi(pattern, tmp_path / "out.mid")
    assert len(note_ons(exported)) == len(pattern.hits)
