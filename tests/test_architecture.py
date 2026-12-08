"""Rules about the code itself: one module touches MIDI hardware, public text stays generic."""

from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
SOURCE = ROOT / "src" / "nordwire"
HARDWARE_MODULE = SOURCE / "midi_io.py"
HARDWARE_CALLS = ("rtmidi", "mido.open_", "mido.get_", "mido.Backend")
PUBLIC_FILES = [*SOURCE.rglob("*.py"), *(ROOT / "data").rglob("*.*"), *(ROOT / "schema").rglob("*.json"),
                *(ROOT / "scripts").rglob("*.py"), ROOT / "config.example.yaml", ROOT / "CHANGELOG.md"]
STUDIO_SPECIFIC = ("Syntakt", "USB MIDI Interface", "/Users/")


def relative(path: Path) -> str:
    return str(path.relative_to(ROOT))


@pytest.mark.parametrize("path", sorted(set(SOURCE.rglob("*.py")) - {HARDWARE_MODULE}), ids=relative)
def test_only_midi_io_reaches_midi_hardware(path):
    assert not [call for call in HARDWARE_CALLS if call in path.read_text()]


@pytest.mark.parametrize("path", PUBLIC_FILES, ids=relative)
def test_public_files_have_no_em_dashes(path):
    assert "\u2014" not in path.read_text()


@pytest.mark.parametrize("path", PUBLIC_FILES, ids=relative)
def test_public_files_name_no_studio_setup(path):
    assert not [name for name in STUDIO_SPECIFIC if name in path.read_text()]
