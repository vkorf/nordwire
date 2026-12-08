import json
from datetime import datetime

import mido
import pytest

from conftest import NORD_PORT
from nordwire import messages, sysex
from nordwire.config import NordConfig
from nordwire.device import Nord, OutputOnlyError, STORE_KIT_NOTE
from test_device import FakeTime

DUMP = [messages.sysex([0x33, 0x7F, 0x19, 1, 2, 3]), messages.sysex([0x33, 0x7F, 0x19, 4, 5])]
DUMP_SIZE = 8 + 7


@pytest.fixture
def fake_time() -> FakeTime:
    return FakeTime()


@pytest.fixture
def nord(config, io, params, fake_time) -> Nord:
    return Nord(config, io, params, sleep=fake_time.sleep, clock=fake_time.clock)


@pytest.mark.parametrize("name", ["receive", "send", "dump_info", "sidecar_path"])
def test_sysex_module_has_public_function(name):
    assert callable(getattr(sysex, name))


def test_receive_writes_the_dump_as_syx(io, nord, tmp_path):
    io.queue(NORD_PORT, *DUMP)
    sysex.receive(nord, 1, tmp_path / "kit.syx")
    assert mido.read_syx_file(str(tmp_path / "kit.syx")) == DUMP


def test_receive_keeps_only_sysex(io, nord, tmp_path):
    io.queue(NORD_PORT, messages.note_on(10, 60, 100), *DUMP)
    assert sysex.receive(nord, 1, tmp_path / "kit.syx")["messages"] == 2


def test_receive_creates_missing_folders(io, nord, tmp_path):
    io.queue(NORD_PORT, *DUMP)
    sysex.receive(nord, 1, tmp_path / "dumps" / "kit.syx")
    assert (tmp_path / "dumps" / "kit.syx").is_file()


def test_receive_writes_a_sidecar_with_size_and_message_count(io, nord, tmp_path):
    io.queue(NORD_PORT, *DUMP)
    sysex.receive(nord, 1, tmp_path / "kit.syx")
    sidecar = json.loads((tmp_path / "kit.json").read_text())
    assert (sidecar["size"], sidecar["messages"]) == (DUMP_SIZE, 2)


def test_receive_sidecar_records_the_date(io, nord, tmp_path):
    io.queue(NORD_PORT, *DUMP)
    sysex.receive(nord, 1, tmp_path / "kit.syx")
    sidecar = json.loads((tmp_path / "kit.json").read_text())
    assert datetime.fromisoformat(sidecar["date"]).tzinfo is not None


def test_receive_size_matches_the_file(io, nord, tmp_path):
    io.queue(NORD_PORT, *DUMP)
    result = sysex.receive(nord, 1, tmp_path / "kit.syx")
    assert result["size"] == (tmp_path / "kit.syx").stat().st_size


def test_receive_without_a_dump_writes_nothing(nord, tmp_path):
    result = sysex.receive(nord, 1, tmp_path / "kit.syx")
    assert (result["file"], list(tmp_path.iterdir())) == (None, [])


def test_receive_without_a_dump_says_how_to_start_one(nord, tmp_path):
    assert "Send Dump" in sysex.receive(nord, 1, tmp_path / "kit.syx")["problem"]


def test_receive_says_store_kit_saves(io, nord, tmp_path):
    io.queue(NORD_PORT, *DUMP)
    assert sysex.receive(nord, 1, tmp_path / "kit.syx")["note"] == STORE_KIT_NOTE


def test_receive_needs_an_input_port(io, params, tmp_path):
    with pytest.raises(OutputOnlyError):
        sysex.receive(Nord(NordConfig(output_port="nord"), io, params), 1, tmp_path / "kit.syx")


def test_send_sends_every_message_of_the_file(io, nord, tmp_path):
    mido.write_syx_file(str(tmp_path / "kit.syx"), DUMP)
    sysex.send(nord, tmp_path / "kit.syx")
    assert io.sent[NORD_PORT] == DUMP


def test_send_waits_a_gap_between_messages(nord, fake_time, tmp_path):
    mido.write_syx_file(str(tmp_path / "kit.syx"), DUMP)
    sysex.send(nord, tmp_path / "kit.syx")
    assert fake_time.sleeps == [sysex.SYSEX_GAP_S, sysex.SYSEX_GAP_S]


def test_send_works_without_an_input_port(io, params, fake_time, tmp_path):
    mido.write_syx_file(str(tmp_path / "kit.syx"), DUMP)
    sysex.send(Nord(NordConfig(output_port="nord"), io, params, sleep=fake_time.sleep), tmp_path / "kit.syx")
    assert len(io.sent[NORD_PORT]) == 2


def test_send_says_store_kit_saves(nord, tmp_path):
    mido.write_syx_file(str(tmp_path / "kit.syx"), DUMP)
    assert sysex.send(nord, tmp_path / "kit.syx")["note"] == STORE_KIT_NOTE


def test_sidecar_sits_next_to_the_dump(tmp_path):
    assert sysex.sidecar_path(tmp_path / "bank.syx") == tmp_path / "bank.json"
