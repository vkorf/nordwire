"""Kits as text: display values per Nord channel 1-6 plus kit-wide values, and the MIDI that sets them.

MIDI only edits the kit loaded on the Nord. Keeping it in a slot is STORE KIT on the device.
"""

import difflib
import re
from dataclasses import dataclass, field
from pathlib import Path

import mido
import yaml

from nordwire import messages
from nordwire.params import (CHANNEL_FOCUS_CC, CHANNELS, DEFAULT_DEVICE, DEVICES, NordParam, NordParamError,
                             focus_value, parse_kit_address)
from nordwire.resources import ROOT

KIT_SCHEMA_JSON = ROOT / "schema" / "kit.schema.json"


def kit_schema_json(device: str) -> Path:
    """schema/kit.schema.json for the 3P, schema/kit.<device>.schema.json for any other device."""
    return KIT_SCHEMA_JSON if device == DEFAULT_DEVICE else ROOT / "schema" / f"kit.{device}.schema.json"
KIT_KEYS = ("name", "device", "slot", "tempo_bpm", "style", "notes", "channels", "kit")

DisplayValue = int | str


class KitError(ValueError):
    pass


@dataclass
class Kit:
    name: str
    channels: dict[int, dict[str, DisplayValue]]
    kit_wide: dict[str, DisplayValue] = field(default_factory=dict)
    slot: str | None = None
    tempo_bpm: float | None = None
    style: str | None = None
    notes: str | None = None
    device: str = DEFAULT_DEVICE


def kit_from_data(data: dict) -> Kit:
    """A Kit from parsed YAML or JSON. Shape errors raise KitError; values are checked by validate()."""
    if not isinstance(data, dict):
        raise KitError(f"a kit must be a mapping with name and channels, got {type(data).__name__}")
    unknown = sorted(set(data) - set(KIT_KEYS))
    if unknown:
        raise KitError(f"unknown kit keys: {', '.join(unknown)} (known: {', '.join(KIT_KEYS)})")
    if "name" not in data:
        raise KitError("a kit needs a name")
    return Kit(name=str(data["name"]), channels=_channels(data.get("channels") or {}),
               kit_wide=_values("kit", data.get("kit") or {}), slot=data.get("slot"),
               tempo_bpm=data.get("tempo_bpm"), style=data.get("style"), notes=data.get("notes"),
               device=data.get("device") or DEFAULT_DEVICE)


def _channels(raw) -> dict[int, dict[str, DisplayValue]]:
    if not isinstance(raw, dict):
        raise KitError("channels must map channel numbers 1-6 to parameter values")
    if not all(re.fullmatch(r"\d+", str(key)) for key in raw):
        raise KitError(f"channel keys must be numbers 1-6, got {', '.join(map(str, raw))}")
    return {int(key): _values(f"channel {key}", values or {}) for key, values in raw.items()}


def _values(where: str, raw) -> dict[str, DisplayValue]:
    if not isinstance(raw, dict):
        raise KitError(f"{where} must map parameter names to display values")
    return dict(raw)


def kit_to_data(kit: Kit) -> dict:
    device = None if kit.device == DEFAULT_DEVICE else kit.device
    data = {"name": kit.name, "device": device, "slot": kit.slot, "tempo_bpm": kit.tempo_bpm, "style": kit.style, "notes": kit.notes,
            "channels": kit.channels, "kit": kit.kit_wide}
    return {key: value for key, value in data.items() if value not in (None, {})}


def load_kit(path: Path) -> Kit:
    return kit_from_data(yaml.safe_load(Path(path).read_text()))


def save_kit(kit: Kit, path: Path) -> None:
    """Write a kit as YAML. Comments are not kept; use with_values() to edit a commented file."""
    Path(path).write_text(yaml.safe_dump(kit_to_data(kit), sort_keys=False, allow_unicode=True))


def _value_problem(where: str, name: str, value, params: dict[str, NordParam], scope: str) -> str | None:
    param = params.get(name)
    if param is None:
        close = difflib.get_close_matches(name, params, n=3)
        hint = f" (did you mean {', '.join(close)}?)" if close else ""
        return f"{where}, '{name}': unknown parameter{hint}"
    if param.scope != scope:
        home = "under kit" if param.scope == "kit" else "under a channel 1-6"
        return f"{where}, {name}: a {param.scope} parameter, put it {home}"
    if not param.accepts(value):
        return f"{where}, {name}: '{value}' is out of range (allowed: {param.allowed})"
    return None


def _header_problems(kit: Kit) -> list[str]:
    problems = []
    if kit.device not in DEVICES:
        problems.append(f"device: '{kit.device}' is not a known device (known: {', '.join(DEVICES)})")
    if kit.slot is not None:
        try:
            parse_kit_address(kit.slot)
        except NordParamError as error:
            problems.append(f"slot: {error}")
    if kit.tempo_bpm is not None and (not isinstance(kit.tempo_bpm, (int, float)) or kit.tempo_bpm <= 0):
        problems.append(f"tempo_bpm: must be a positive number, got {kit.tempo_bpm!r}")
    return problems


def validate(kit: Kit, params: dict[str, NordParam]) -> list[str]:
    """Every problem in the kit, one message each naming where, the parameter and what is allowed."""
    problems = _header_problems(kit)
    for channel, values in kit.channels.items():
        if channel not in CHANNELS:
            problems.append(f"channel {channel}: the Nord has channels 1-6")
            continue
        problems += [_value_problem(f"channel {channel}", name, value, params, "channel")
                     for name, value in values.items()]
    problems += [_value_problem("kit", name, value, params, "kit") for name, value in kit.kit_wide.items()]
    return [problem for problem in problems if problem]


def param_messages(param: NordParam, display_value: DisplayValue, nord_channel: int | None,
                   midi_channel: int) -> list[mido.Message]:
    """MIDI that sets one parameter. A channel parameter focuses its Nord channel (CC 70) first."""
    value = param.cc_value(display_value)
    if param.scope == "kit":
        return [messages.control_change(midi_channel, param.cc, value)]
    if nord_channel is None:
        raise NordParamError(f"{param.name} is a channel parameter: give a channel 1-6")
    first = [messages.control_change(midi_channel, *param.send_first)] if param.send_first else []
    return [messages.control_change(midi_channel, CHANNEL_FOCUS_CC, focus_value(nord_channel)), *first,
            messages.control_change(midi_channel, param.cc, value)]


def kit_messages(kit: Kit, params: dict[str, NordParam], channel: int) -> list[mido.Message]:
    """MIDI that sets every value of the kit over the loaded one: channels in file order, then kit-wide."""
    problems = validate(kit, params)
    if problems:
        raise KitError(f"kit '{kit.name}' is not valid:\n" + "\n".join(problems))
    jobs = [(nord_channel, name, value) for nord_channel, values in kit.channels.items()
            for name, value in values.items()]
    jobs += [(None, name, value) for name, value in kit.kit_wide.items()]
    return [message for nord_channel, name, value in jobs
            for message in param_messages(params[name], value, nord_channel, channel)]


def select_messages(address: str, channel: int) -> list[mido.Message]:
    """MIDI that loads a kit slot (A1 .. H50): bank select MSB 0, LSB = bank, then program = kit - 1."""
    kit_address = parse_kit_address(address)
    return messages.bank_select(channel, 0, kit_address.bank_index) + [
        messages.program_change(channel, kit_address.program)]


def _yaml_scalar(value: DisplayValue) -> str:
    """A value as it should appear in the kit file; text YAML would read as something else is quoted."""
    text = str(value)
    if isinstance(value, str) and yaml.safe_load(text) != value:
        return f'"{text}"'
    return text


CHANNEL_LEVEL = "level"


def full_volume_levels(kit: Kit, params: dict[str, NordParam]) -> dict[int, dict[str, int]]:
    """Every channel level raised by one amount so the loudest channel sits at the top of the range.
    The pads keep their balance, and the kit plays at full volume."""
    top = params[CHANNEL_LEVEL].display_values[-1]
    levels = {ch: int(values[CHANNEL_LEVEL]) for ch, values in kit.channels.items() if CHANNEL_LEVEL in values}
    lift = top - max(levels.values(), default=top)
    return {ch: {CHANNEL_LEVEL: level + lift} for ch, level in levels.items()}


CHANNEL_HEADER = re.compile(r"^  (\d+):")
TOP_LEVEL_LINE = re.compile(r"^[^\s#]")
VALUE_LINE = re.compile(r"^(    )([a-z][a-z ]*): ([^#\n]*?)(\s*#.*)?$")


def with_values(text: str, channel: int, values: dict[str, DisplayValue]) -> str:
    """The kit YAML text with one channel's existing parameter lines set to new values, comments kept."""
    lines, current = [], None
    for line in text.splitlines(keepends=True):
        body = line.rstrip("\n")
        if header := CHANNEL_HEADER.match(body):
            current = int(header.group(1))
        elif TOP_LEVEL_LINE.match(body):
            current = None
        elif current == channel and (entry := VALUE_LINE.match(body)) and entry.group(2) in values:
            indent, name, _, comment = entry.groups()
            line = f"{indent}{name}: {_yaml_scalar(values[name])}{comment or ''}" + line[len(body):]
        lines.append(line)
    return "".join(lines)


def _value_schema(param: NordParam) -> dict:
    values = param.display_values
    if all(isinstance(value, int) for value in values):
        return {"type": "integer", "minimum": values[0], "maximum": values[-1], "description": param.about}
    return {"enum": list(values), "description": param.about}


def _values_schema(params: dict[str, NordParam], scope: str) -> dict:
    return {"type": "object", "additionalProperties": False,
            "properties": {name: _value_schema(param) for name, param in params.items() if param.scope == scope}}


def kit_schema(params: dict[str, NordParam], device: str = DEFAULT_DEVICE) -> dict:
    """JSON schema of the kit file format, with every parameter's allowed display values."""
    device_schema = {"device": {"const": device, "description": f"this kit is for the {DEVICES[device]}"}}
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": f"{DEVICES[device]} kit",
        "description": "Display values per Nord channel 1-6 and kit-wide values. Applying a kit edits the kit "
                       "loaded on the Nord; STORE KIT on the device keeps it in a slot.",
        "type": "object",
        "required": ["name", "channels"] if device == DEFAULT_DEVICE else ["name", "device", "channels"],
        "additionalProperties": False,
        "properties": {
            "name": {"type": "string"},
            **device_schema,
            "slot": {"type": "string", "pattern": "^[A-Ha-h]0*([1-9]|[1-4][0-9]|50)$",
                     "description": "kit address the kit is meant for, A1 .. H50"},
            "tempo_bpm": {"type": "number", "exclusiveMinimum": 0},
            "style": {"type": "string"},
            "notes": {"type": "string"},
            "channels": {"type": "object", "propertyNames": {"pattern": "^[1-6]$"},
                         "additionalProperties": _values_schema(params, "channel")},
            "kit": _values_schema(params, "kit"),
        },
    }
