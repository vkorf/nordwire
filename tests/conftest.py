"""Shared fixtures. No test reaches real MIDI hardware: mido's port functions fail if anything calls them."""

from pathlib import Path

import mido
import pytest

from fake_io import FakeIO
from nordwire.config import NordConfig
from nordwire.params import load_params

FIXTURES = Path(__file__).parent / "fixtures"
NORD_PORT = "Nord Drum 3P MIDI"
OTHER_PORT = "Other Synth MIDI"

REAL_PORT_FUNCTIONS = ("get_input_names", "get_output_names", "get_ioport_names",
                       "open_input", "open_output", "open_ioport")


@pytest.fixture(autouse=True)
def no_real_midi_ports(monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("a test tried to reach a real MIDI port; use tests/fake_io.py")

    for name in REAL_PORT_FUNCTIONS:
        monkeypatch.setattr(mido, name, refuse)


@pytest.fixture
def io() -> FakeIO:
    return FakeIO([OTHER_PORT, NORD_PORT])


@pytest.fixture
def config() -> NordConfig:
    return NordConfig(output_port="nord drum", input_port="nord drum")


@pytest.fixture(scope="session")
def params():
    return load_params()


@pytest.fixture
def fixtures_dir() -> Path:
    return FIXTURES
