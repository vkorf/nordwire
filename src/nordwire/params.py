"""Nord Drum parameters by their display values, channel focus, and kit addresses (A1 .. H50).

Each device (the Nord Drum 3P, the Nord Drum 2) has its own table in data/<device>/params.yaml; both share the
channel focus, the pad notes and the kit addresses.
"""

import math
import re
from dataclasses import dataclass
from pathlib import Path

import yaml

from nordwire.messages import BANK_SELECT_LSB_CC, BANK_SELECT_MSB_CC
from nordwire.resources import ROOT

DEVICES = {"nord-drum-3p": "Nord Drum 3P", "nord-drum-2": "Nord Drum 2"}
DEFAULT_DEVICE = "nord-drum-3p"


def device_data_dir(device: str) -> Path:
    if device not in DEVICES:
        raise NordParamError(f"'{device}' is not a known device (known: {', '.join(DEVICES)})")
    return ROOT / "data" / device.replace("-", "_")


DATA_DIR = ROOT / "data" / "nord_drum_3p"
PARAMS_YAML = DATA_DIR / "params.yaml"
PARAMS_JSON = DATA_DIR / "params.json"

CHANNEL_FOCUS_CC = 70
CHANNELS = range(1, 7)
BANKS = "ABCDEFGH"
KITS_PER_BANK = 50
SCOPES = ("channel", "kit")

# Parameters are grouped by the first word of their name; these words belong to a wider part.
PART_OF_WORD = {"reverb": "fx", "delay": "fx", "echo": "fx", "pan": "mix", "level": "mix", "mono": "mix", "mute": "mix"}

class NordParamError(ValueError):
    pass


def cc_for_position(index: int, positions: int) -> int:
    """CC value for one of `positions` evenly spread steps, rounded up as the Nord does."""
    return math.ceil(index * 127 / (positions - 1))


def position_for_cc(cc_value: int, positions: int) -> int:
    """The step a CC value falls on: the inverse of cc_for_position, for any value 0-127."""
    if not 0 <= cc_value <= 127:
        raise NordParamError(f"CC value must be 0-127, got {cc_value}")
    return cc_value * (positions - 1) // 127


def focus_value(channel: int) -> int:
    """CC 70 value that focuses Nord channel 1-6: 0, 26, 51, 77, 102, 127."""
    if channel not in CHANNELS:
        raise NordParamError(f"Nord channel must be 1-6, got {channel}")
    return cc_for_position(channel - 1, len(CHANNELS))


def _display_text(value) -> str:
    """How a display value is compared: text, lower case. YAML reads bare on/off as booleans."""
    if isinstance(value, bool):
        return "on" if value else "off"
    return str(value).strip().lower()


def _is_number(text: str) -> bool:
    return re.fullmatch(r"-?\d+", text) is not None


def _as_display(position: str) -> int | str:
    return int(position) if _is_number(position) else position


def _runs(positions: tuple[str, ...]) -> list[list[str]]:
    """Positions split into runs: consecutive whole numbers together, every name on its own."""
    runs: list[list[str]] = []
    for position in positions:
        previous = runs[-1][-1] if runs else ""
        if _is_number(position) and _is_number(previous) and int(position) == int(previous) + 1:
            runs[-1].append(position)
        else:
            runs.append([position])
    return runs


def describe_positions(positions: tuple[str, ...]) -> str:
    """Positions as a reader wants them: runs of whole numbers shown as 'low .. high'."""
    return ", ".join(f"{run[0]} .. {run[-1]}" if len(run) > 2 else ", ".join(run) for run in _runs(positions))


@dataclass(frozen=True)
class NordParam:
    name: str
    cc: int
    scope: str
    positions: tuple[str, ...]
    about: str = ""
    verified: bool = False
    cc_values: tuple[int, ...] | None = None   # measured CC value per position, when they are not evenly spread
    send_first: tuple[int, int] | None = None  # (cc, value) the device needs just before this parameter


    @property
    def part(self) -> str:
        """noise, tone, click, eq, dist, fx or mix."""
        first_word = self.name.split()[0]
        return PART_OF_WORD.get(first_word, first_word)

    @property
    def display_values(self) -> tuple[int | str, ...]:
        """Positions as a kit file writes them: numbers as int, names as text."""
        return tuple(_as_display(position) for position in self.positions)

    @property
    def allowed(self) -> str:
        return describe_positions(self.positions)

    def accepts(self, display_value) -> bool:
        return _display_text(display_value) in (p.lower() for p in self.positions)

    def cc_value(self, display_value) -> int:
        if not self.accepts(display_value):
            raise NordParamError(f"{self.name}: '{display_value}' is not a display value (allowed: {self.allowed})")
        index = [p.lower() for p in self.positions].index(_display_text(display_value))
        return self.cc_values[index] if self.cc_values else cc_for_position(index, len(self.positions))

    def display_for(self, cc_value: int) -> int | str:
        """The display value a received CC value shows: numbers as int, names as text."""
        if self.cc_values:
            nearest = min(range(len(self.cc_values)), key=lambda index: abs(self.cc_values[index] - cc_value))
            return self.display_values[nearest]
        return self.display_values[position_for_cc(cc_value, len(self.positions))]


def _positions(display: list) -> tuple[str, ...]:
    """Every value the display can show, in order: [low, high] numbers expand to the whole range."""
    if len(display) == 2 and all(isinstance(v, int) for v in display):
        low, high = display
        return tuple(str(v) for v in range(low, high + 1))
    return tuple(str(v) for v in display)


def _param(name: str, spec: dict) -> NordParam:
    if spec["scope"] not in SCOPES:
        raise NordParamError(f"{name}: scope must be one of {SCOPES}, got '{spec['scope']}'")
    positions = _positions(spec["display"])
    cc_values = tuple(spec["cc_values"]) if "cc_values" in spec else None
    if cc_values is not None and len(cc_values) != len(positions):
        raise NordParamError(f"{name}: {len(cc_values)} cc_values for {len(positions)} display values")
    send_first = (spec["send_first"]["cc"], spec["send_first"]["value"]) if "send_first" in spec else None
    return NordParam(name=name, cc=spec["cc"], scope=spec["scope"], positions=positions,
                     about=spec.get("about", ""), verified=spec.get("verified", False), cc_values=cc_values,
                     send_first=send_first)


def load_params(path: Path = PARAMS_YAML) -> dict[str, NordParam]:
    raw = yaml.safe_load(path.read_text())["params"]
    return {name: _param(name, spec) for name, spec in raw.items()}


def load_device_params(device: str) -> dict[str, NordParam]:
    return load_params(device_data_dir(device) / "params.yaml")


def find_param(query: str, params: dict[str, NordParam] | None = None) -> NordParam:
    """The parameter named exactly `query`, else the only one whose name contains every word of it."""
    params = load_params() if params is None else params
    wanted = query.lower().strip()
    if wanted in params:
        return params[wanted]
    hits = [param for name, param in params.items() if all(word in name for word in wanted.split())]
    if len(hits) == 1:
        return hits[0]
    if hits:
        raise NordParamError(f"'{query}' matches {len(hits)} Nord parameters: {', '.join(p.name for p in hits)}")
    raise NordParamError(f"'{query}' matches no Nord parameter; known: {', '.join(params)}")


def params_by_part(params: dict[str, NordParam]) -> dict[str, list[NordParam]]:
    grouped: dict[str, list[NordParam]] = {}
    for param in params.values():
        grouped.setdefault(param.part, []).append(param)
    return grouped


def _param_document(param: NordParam) -> dict:
    document = {"name": param.name, "cc": param.cc, "scope": param.scope, "part": param.part,
                "positions": list(param.positions), "about": param.about, "verified": param.verified}
    if param.cc_values:
        document["cc_values"] = list(param.cc_values)
    if param.send_first:
        document["send_first"] = {"cc": param.send_first[0], "value": param.send_first[1]}
    return document


def params_document(params: dict[str, NordParam], device: str = DEFAULT_DEVICE) -> dict:
    """The parameter table as plain data, the content of params.json."""
    return {
        "device": DEVICES[device],
        "channel_focus_cc": CHANNEL_FOCUS_CC,
        "focus_values": [focus_value(channel) for channel in CHANNELS],
        "bank_select_cc": {"msb": BANK_SELECT_MSB_CC, "lsb": BANK_SELECT_LSB_CC},
        "params": [_param_document(p) for p in params.values()],
    }


@dataclass(frozen=True)
class KitAddress:
    bank: str
    number: int

    def __str__(self) -> str:
        return f"{self.bank}{self.number}"

    @property
    def bank_index(self) -> int:
        return BANKS.index(self.bank)

    @property
    def program(self) -> int:
        return self.number - 1


def parse_kit_address(text: str) -> KitAddress:
    """'A12' or 'a 12' -> bank A, kit 12, as the Nord display shows it."""
    match = re.fullmatch(r"\s*([A-Ha-h])\s*0*(\d{1,2})\s*", str(text))
    if not match or not 1 <= int(match.group(2)) <= KITS_PER_BANK:
        raise NordParamError(f"kit address must look like A1 .. H50, got '{text}'")
    return KitAddress(bank=match.group(1).upper(), number=int(match.group(2)))
