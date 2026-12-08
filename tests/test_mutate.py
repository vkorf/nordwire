import pytest
import yaml

from nordwire import mutate as mutate_module
from nordwire.kit import KitError, kit_from_data, load_kit, validate
from nordwire.mutate import mutate, mutate_kit_text

KIT_FILE = "E06-broken-machine.yaml"


@pytest.fixture
def kit_path(fixtures_dir):
    return fixtures_dir / "kits" / KIT_FILE


@pytest.fixture
def kit(kit_path):
    return load_kit(kit_path)


def changed(before, after) -> set[tuple[int, str]]:
    return {(channel, name) for channel, values in after.channels.items()
            for name, value in values.items() if before.channels[channel][name] != value}


def test_public_functions_exist():
    assert all(callable(getattr(mutate_module, name)) for name in ("mutate", "mutate_kit_text"))


def test_same_seed_gives_the_same_kit(kit, params):
    assert mutate(kit, params, 0.5, seed=7) == mutate(kit, params, 0.5, seed=7)


def test_another_seed_gives_another_kit(kit, params):
    assert mutate(kit, params, 0.5, seed=7) != mutate(kit, params, 0.5, seed=8)


def test_mutated_kit_is_valid(kit, params):
    assert validate(mutate(kit, params, 1.0, seed=1), params) == []


@pytest.mark.parametrize("seed", range(5))
def test_values_stay_in_range_at_full_amount(kit, params, seed):
    mutated = mutate(kit, params, 1.0, seed=seed)
    assert all(params[name].accepts(value) for values in mutated.channels.values() for name, value in values.items())


def test_amount_zero_keeps_every_value(kit, params):
    assert changed(kit, mutate(kit, params, 0.0, seed=3)) == set()


def test_small_amount_moves_values_a_little(kit, params):
    mutated = mutate(kit, params, 0.1, seed=3)
    assert all(abs(mutated.channels[channel]["level"] - kit.channels[channel]["level"]) <= 5
               for channel in kit.channels)


def test_only_the_chosen_parts_change(kit, params):
    mutated = mutate(kit, params, 1.0, seed=3, parts=["tone"])
    assert {params[name].part for _, name in changed(kit, mutated)} == {"tone"}


def test_kit_wide_values_are_kept(kit, params):
    assert mutate(kit, params, 1.0, seed=3).kit_wide == kit.kit_wide


def test_the_original_kit_is_untouched(kit, kit_path, params):
    mutate(kit, params, 1.0, seed=3)
    assert kit == load_kit(kit_path)


def test_amount_above_one_is_refused(kit, params):
    with pytest.raises(ValueError, match="amount must be 0-1"):
        mutate(kit, params, 1.5, seed=3)


def test_unknown_part_is_refused(kit, params):
    with pytest.raises(ValueError, match="unknown parts: drums"):
        mutate(kit, params, 0.5, seed=3, parts=["drums"])


def test_invalid_kit_is_refused(params):
    broken = kit_from_data({"name": "broken", "channels": {1: {"tone decay": 99}}})
    with pytest.raises(KitError, match="channel 1, tone decay"):
        mutate(broken, params, 0.5, seed=3)


def test_kit_text_gets_the_mutated_values(kit, kit_path, params):
    text = mutate_kit_text(kit_path.read_text(), params, 0.5, seed=7)
    assert kit_from_data(yaml.safe_load(text)) == mutate(kit, params, 0.5, seed=7)


def test_kit_text_keeps_comments(kit_path, params):
    text = mutate_kit_text(kit_path.read_text(), params, 0.5, seed=7)
    assert "# servo whine: FM chirp falling" in text
