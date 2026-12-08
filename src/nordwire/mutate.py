"""Kit variations: a new kit from an existing one, each channel parameter moved by a seeded random amount.

The same kit, amount, seed and parts always give the same variation. Values stay inside each parameter's range.
Kit-wide values (reverb type, delay rate and so on) are kept as they are.
"""

import random
from collections.abc import Iterable
from dataclasses import replace

import yaml

from nordwire.kit import DisplayValue, Kit, KitError, kit_from_data, validate, with_values
from nordwire.params import NordParam, params_by_part, position_for_cc


def _position(param: NordParam, value: DisplayValue) -> int:
    return position_for_cc(param.cc_value(value), len(param.positions))


def _moved(param: NordParam, value: DisplayValue, amount: float, rng: random.Random) -> DisplayValue:
    """The value moved up or down by at most `amount` of the parameter's whole range, clamped to it."""
    top = len(param.positions) - 1
    reach = round(amount * top)
    position = _position(param, value) + rng.randint(-reach, reach)
    return param.display_values[min(top, max(0, position))]


def _check_request(kit: Kit, params: dict[str, NordParam], amount: float, parts: Iterable[str] | None) -> None:
    if type(amount) not in (int, float) or not 0 <= amount <= 1:
        raise ValueError(f"amount must be 0-1, got {amount!r}")
    known = set(params_by_part(params))
    unknown = sorted(set(parts or ()) - known)
    if unknown:
        raise ValueError(f"unknown parts: {', '.join(unknown)} (known: {', '.join(sorted(known))})")
    problems = validate(kit, params)
    if problems:
        raise KitError(f"kit '{kit.name}' is not valid:\n" + "\n".join(problems))


def mutate(kit: Kit, params: dict[str, NordParam], amount: float, seed: int,
           parts: Iterable[str] | None = None) -> Kit:
    """A copy of the kit with every channel parameter of the chosen parts (all when None) moved at random.

    amount 0 keeps every value; 1 may move a value anywhere in its range.
    """
    parts = None if parts is None else set(parts)
    _check_request(kit, params, amount, parts)
    rng = random.Random(seed)
    channels = {
        channel: {name: _moved(params[name], value, amount, rng) if parts is None or params[name].part in parts
                  else value
                  for name, value in values.items()}
        for channel, values in kit.channels.items()
    }
    return replace(kit, channels=channels)


def mutate_kit_text(text: str, params: dict[str, NordParam], amount: float, seed: int,
                    parts: Iterable[str] | None = None) -> str:
    """The kit file text with mutate()'s new values written in, comments and layout kept."""
    mutated = mutate(kit_from_data(yaml.safe_load(text)), params, amount, seed, parts)
    for channel, values in mutated.channels.items():
        text = with_values(text, channel, values)
    return text
