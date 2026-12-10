"""The kit library in kits/: every kit validates, kits/index.json lists exactly the files, previews match.

After changing kits, run: uv run python scripts/build_kit_index.py
"""

import json
from pathlib import Path

import pytest

from nordwire.kit import full_volume_levels, load_kit, validate

KITS_DIR = Path(__file__).resolve().parents[1] / "kits"
INDEX = json.loads((KITS_DIR / "index.json").read_text())
KIT_FILES = sorted(KITS_DIR.glob("*/*.yaml"))
PREVIEW_FILES = sorted(KITS_DIR.glob("*/*.mp3"))
STYLES = {"industrial", "techno", "synthpop", "jazz", "reggae", "post-punk", "krautrock", "noise-rock", "math-rock",
          "idm", "dnb", "footwork", "trip-hop", "experimental", "afrobeat"}


def relative(path: Path) -> str:
    return path.relative_to(KITS_DIR).as_posix()


def entry_id(entry: dict) -> str:
    return entry["file"]


@pytest.mark.parametrize("path", KIT_FILES, ids=relative)
def test_kit_is_valid(path, params):
    assert validate(load_kit(path), params) == []


@pytest.mark.parametrize("path", KIT_FILES, ids=relative)
def test_kit_plays_at_full_volume(path, params):
    kit = load_kit(path)
    levels = {ch: {"level": values["level"]} for ch, values in kit.channels.items() if "level" in values}
    assert full_volume_levels(kit, params) == levels


@pytest.mark.parametrize("path", KIT_FILES, ids=relative)
def test_kit_lives_in_the_folder_of_its_style(path):
    assert load_kit(path).style == path.parent.name


def test_every_style_folder_is_a_known_style():
    assert {path.parent.name for path in KIT_FILES} == STYLES


def test_index_lists_every_kit_file_once():
    assert sorted(entry["file"] for entry in INDEX) == [relative(path) for path in KIT_FILES]


@pytest.mark.parametrize("entry", INDEX, ids=entry_id)
def test_index_entry_matches_its_kit(entry):
    kit = load_kit(KITS_DIR / entry["file"])
    assert (entry["name"], entry["style"], entry["tempo"]) == (kit.name, kit.style, kit.tempo_bpm)


def test_index_lists_every_preview_file():
    listed = sorted(entry["preview"] for entry in INDEX if entry["preview"])
    assert listed == [relative(path) for path in PREVIEW_FILES]


@pytest.mark.parametrize("entry", [entry for entry in INDEX if entry["preview"]], ids=entry_id)
def test_preview_sits_next_to_its_kit(entry):
    assert Path(entry["preview"]).with_suffix(".yaml").as_posix() == entry["file"]


def test_kit_names_are_unique():
    names = [entry["name"] for entry in INDEX]
    assert len(names) == len(set(names))
