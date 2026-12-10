"""nordwire must send exactly what the hardware-tested rig sent (fixtures captured from it)."""

import json

import pytest

from nordwire.groove import audition_groove
from nordwire.kit import kit_messages, load_kit, select_messages
from nordwire.params import load_device_params

NORD_CHANNEL = 10
GOLDEN_KITS = ["E01-nin-crushed-909", "E06-broken-machine"]


def load_golden(fixtures_dir, name: str):
    return json.loads((fixtures_dir / "rig" / f"{name}.json").read_text())


def as_hex(outgoing) -> list[str]:
    return [message.hex() for message in outgoing]


@pytest.mark.parametrize("kit_name", GOLDEN_KITS)
def test_applying_a_kit_sends_what_rig_sent(fixtures_dir, params, kit_name):
    kit = load_kit(fixtures_dir / "kits" / f"{kit_name}.yaml")
    golden = load_golden(fixtures_dir, f"apply-{kit_name}")
    assert as_hex(kit_messages(kit, params, NORD_CHANNEL)) == golden["messages"]


@pytest.mark.parametrize("address", ["A1", "E1", "E10", "H50"])
def test_selecting_a_slot_sends_what_rig_sent(fixtures_dir, address):
    golden = load_golden(fixtures_dir, "select")[address]
    assert as_hex(select_messages(address, NORD_CHANNEL)) == golden["messages"]


def test_audition_groove_matches_rig(fixtures_dir):
    golden = load_golden(fixtures_dir, "audition")
    assert audition_groove(golden["pad_notes"], golden["bpm"]) == golden["groove"]


def test_the_nd2_fixture_messages_are_what_the_library_sends(fixtures_dir):
    """Not hardware-captured: the web player's golden test compares against this file, so it must stay current."""
    kit = load_kit(fixtures_dir / "nd2" / "nd2-test-kit.yaml")
    expected = json.loads((fixtures_dir / "nd2" / "nd2-test-kit.messages.json").read_text())["messages"]
    assert as_hex(kit_messages(kit, load_device_params(kit.device), NORD_CHANNEL)) == expected
