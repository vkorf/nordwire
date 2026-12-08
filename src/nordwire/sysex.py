"""SysEx dumps: save a kit or bank dump the Nord sends into a .syx file, and send a .syx file back.

A dump sent to the Nord replaces the loaded kit only. STORE KIT on the Nord (Memory Protect off) saves it.
"""

import json
from datetime import datetime, timezone
from pathlib import Path

import mido

from nordwire.device import STORE_KIT_NOTE, Nord

SYSEX_GAP_S = 0.05
NOTHING_RECEIVED = "no SysEx arrived: start the dump on the Nord (Send Dump in the MIDI menu) while listening"


def receive(nord: Nord, seconds: float, path: Path) -> dict:
    """Listen for a dump started on the Nord; save it as `path` (.syx) with a JSON sidecar next to it."""
    dump = [item.message for item in nord.receive(seconds) if item.message.type == "sysex"]
    if not dump:
        return {"file": None, "messages": 0, "size": 0, "problem": NOTHING_RECEIVED, "note": STORE_KIT_NOTE}
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    mido.write_syx_file(str(path), dump)
    info = dump_info(dump)
    sidecar_path(path).write_text(json.dumps(info, indent=2) + "\n")
    return {"file": str(path), "sidecar": str(sidecar_path(path)), **info, "note": STORE_KIT_NOTE}


def send(nord: Nord, path: Path) -> dict:
    """Send a .syx file to the Nord, one message at a time with a gap so it keeps up."""
    dump = mido.read_syx_file(str(path))
    port = nord.send(dump, gap_s=SYSEX_GAP_S)
    return {"file": str(path), "messages": len(dump), "size": _byte_count(dump), "port": port,
            "note": STORE_KIT_NOTE}


def dump_info(dump: list[mido.Message]) -> dict:
    """What the sidecar records about a dump: when it was received, its size and message count."""
    return {"date": datetime.now(timezone.utc).isoformat(timespec="seconds"), "size": _byte_count(dump),
            "messages": len(dump)}


def sidecar_path(path: Path) -> Path:
    return Path(path).with_suffix(".json")


def _byte_count(dump: list[mido.Message]) -> int:
    return sum(len(message.bin()) for message in dump)
