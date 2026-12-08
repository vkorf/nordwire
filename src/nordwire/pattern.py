"""Patterns for the Nord: which pad plays on which step, how hard, and parameter locks by Nord parameter name.

The Nord Drum 3P has no sequencer, so nordwire plays patterns from the computer. A lock sends a parameter value
just before its hit; the value stays on the loaded kit until something changes it. MIDI only edits the loaded
kit: nothing is kept in a slot without STORE KIT on the Nord.

schema/pattern.schema.json describes the JSON format.
"""

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from nordwire.config import PAD_COUNT
from nordwire.kit import DisplayValue
from nordwire.params import NordParam, NordParamError, find_param, load_params
from nordwire.resources import ROOT

PATTERN_SCHEMA_JSON = ROOT / "schema" / "pattern.schema.json"
MAX_PATTERN_LENGTH = 256
MAX_MICRO_TICKS = 5
DEFAULT_VELOCITY = 100
DEFAULT_HIT_LENGTH = 1.0

PATTERN_FIELDS = {"name", "length", "hits", "tempo", "style", "notes"}
REQUIRED_PATTERN_FIELDS = {"name", "length", "hits"}
HIT_FIELDS = {"step", "pad", "velocity", "length", "probability", "micro", "locks"}
REQUIRED_HIT_FIELDS = {"step", "pad"}
LOCK_FIELDS = {"name", "value"}


class PatternError(ValueError):
    pass


@dataclass(frozen=True)
class Lock:
    """A Nord parameter set to a display value just before its hit."""

    param: NordParam
    value: DisplayValue


@dataclass(frozen=True)
class Hit:
    step: int
    pad: int
    velocity: int = DEFAULT_VELOCITY
    length: float = DEFAULT_HIT_LENGTH
    probability: float = 1.0
    micro: int = 0
    locks: tuple[Lock, ...] = ()


@dataclass(frozen=True)
class Pattern:
    name: str
    length: int
    hits: tuple[Hit, ...]
    tempo: float | None = None
    style: str | None = None
    notes: str | None = None


def _is_int(value: Any) -> bool:
    return type(value) is int


def _is_number(value: Any) -> bool:
    return type(value) in (int, float) and math.isfinite(value)


def _is_text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _require_fields(data: Any, allowed: set[str], required: set[str], where: str) -> None:
    if not isinstance(data, dict):
        raise PatternError(f"{where} must be a JSON object")
    unknown = sorted(set(data) - allowed)
    if unknown:
        raise PatternError(f"{where}: unknown fields {', '.join(unknown)} (known: {', '.join(sorted(allowed))})")
    missing = sorted(required - set(data))
    if missing:
        raise PatternError(f"{where}: missing {', '.join(missing)}")


def _check(condition: bool, message: str) -> None:
    if not condition:
        raise PatternError(message)


def _lock(data: Any, params: dict[str, NordParam], where: str) -> Lock:
    _require_fields(data, LOCK_FIELDS, LOCK_FIELDS, f"{where}, lock")
    try:
        param = find_param(str(data["name"]), params)
    except NordParamError as error:
        raise PatternError(f"{where}, lock: {error}") from error
    value = data["value"]
    _check(param.accepts(value), f"{where}, lock {param.name}: '{value}' is out of range (allowed: {param.allowed})")
    return Lock(param=param, value=value)


def _hit(data: Any, length: int, params: dict[str, NordParam], where: str) -> Hit:
    _require_fields(data, HIT_FIELDS, REQUIRED_HIT_FIELDS, where)
    step, pad, micro = data["step"], data["pad"], data.get("micro", 0)
    velocity = data.get("velocity", DEFAULT_VELOCITY)
    hit_length = data.get("length", DEFAULT_HIT_LENGTH)
    probability = data.get("probability", 1.0)
    locks = data.get("locks", [])
    _check(_is_int(step) and 0 <= step < length, f"{where}: step must be 0-{length - 1}")
    _check(_is_int(pad) and 1 <= pad <= PAD_COUNT, f"{where}: pad must be 1-{PAD_COUNT}")
    _check(_is_int(velocity) and 1 <= velocity <= 127, f"{where}: velocity must be 1-127")
    _check(_is_number(hit_length) and hit_length > 0, f"{where}: length must be a positive number of steps")
    _check(_is_number(probability) and 0 <= probability <= 1, f"{where}: probability must be 0-1")
    _check(_is_int(micro) and abs(micro) <= MAX_MICRO_TICKS,
           f"{where}: micro must be -{MAX_MICRO_TICKS} to {MAX_MICRO_TICKS} clock ticks")
    _check(isinstance(locks, list), f"{where}: locks must be a list")
    return Hit(step=step, pad=pad, velocity=velocity, length=float(hit_length), probability=float(probability),
               micro=micro, locks=tuple(_lock(lock, params, where) for lock in locks))


def _optional_text(data: dict, key: str) -> str | None:
    value = data.get(key)
    _check(value is None or isinstance(value, str), f"pattern {key} must be text")
    return value


def pattern_from_data(data: Any, params: dict[str, NordParam] | None = None) -> Pattern:
    """A Pattern from parsed JSON. Any problem raises PatternError naming the hit and what is allowed."""
    _require_fields(data, PATTERN_FIELDS, REQUIRED_PATTERN_FIELDS, "pattern")
    params = load_params() if params is None else params
    length, tempo, hits = data["length"], data.get("tempo"), data["hits"]
    _check(_is_text(data["name"]), "pattern name must be non-empty text")
    _check(_is_int(length) and 1 <= length <= MAX_PATTERN_LENGTH,
           f"pattern length must be 1-{MAX_PATTERN_LENGTH} steps")
    _check(tempo is None or (_is_number(tempo) and tempo > 0), "pattern tempo must be a positive number")
    _check(isinstance(hits, list), "pattern hits must be a list")
    return Pattern(
        name=data["name"], length=length, tempo=None if tempo is None else float(tempo),
        style=_optional_text(data, "style"), notes=_optional_text(data, "notes"),
        hits=tuple(_hit(hit, length, params, f"hit {index} {_hit_label(hit)}".rstrip())
                   for index, hit in enumerate(hits)),
    )


def _hit_label(data: Any) -> str:
    """'(step 4, pad 2)' when the hit has them, so errors point at the right line of a pattern file."""
    if not isinstance(data, dict) or "step" not in data or "pad" not in data:
        return ""
    return f"(step {data['step']}, pad {data['pad']})"


def load_pattern(path: Path, params: dict[str, NordParam] | None = None) -> Pattern:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise PatternError(f"{path}: not valid JSON: {error}") from error
    return pattern_from_data(data, params)


def pattern_schema() -> dict:
    """JSON schema of the pattern file format."""
    return json.loads(PATTERN_SCHEMA_JSON.read_text(encoding="utf-8"))
