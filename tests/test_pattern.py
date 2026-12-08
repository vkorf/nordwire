import json
import subprocess
import sys
from pathlib import Path

import pytest

from nordwire import pattern as pattern_module
from nordwire.pattern import (HIT_FIELDS, LOCK_FIELDS, PATTERN_FIELDS, Hit, PatternError, load_pattern,
                              pattern_from_data, pattern_schema)

PATTERNS_DIR = Path(__file__).parents[1] / "patterns"
STYLES = {"industrial", "techno", "synthpop", "jazz", "reggae"}
EXAMPLE_PATTERNS = sorted(PATTERNS_DIR.rglob("*.json"))


def pattern_data(*hits, **changes) -> dict:
    return {"name": "test", "length": 16, "hits": list(hits) or [{"step": 0, "pad": 1}]} | changes


def test_public_functions_exist():
    assert all(callable(getattr(pattern_module, name))
               for name in ("pattern_from_data", "load_pattern", "pattern_schema"))


def test_hit_defaults_fill_in():
    assert pattern_from_data(pattern_data()).hits == (Hit(step=0, pad=1),)


def test_tempo_is_read_as_a_number():
    assert pattern_from_data(pattern_data(tempo=128)).tempo == 128.0


def test_lock_resolves_a_partial_parameter_name(params):
    hit = {"step": 0, "pad": 2, "locks": [{"name": "pitch", "value": 60}]}
    assert pattern_from_data(pattern_data(hit), params).hits[0].locks[0].param.name == "tone pitch"


def test_lock_keeps_its_display_value(params):
    hit = {"step": 0, "pad": 2, "locks": [{"name": "tone decay", "value": 30}]}
    assert pattern_from_data(pattern_data(hit), params).hits[0].locks[0].value == 30


def test_unknown_lock_parameter_names_the_hit(params):
    hit = {"step": 3, "pad": 2, "locks": [{"name": "cutoff", "value": 30}]}
    with pytest.raises(PatternError, match=r"hit 0 \(step 3, pad 2\), lock: 'cutoff' matches no"):
        pattern_from_data(pattern_data(hit), params)


def test_ambiguous_lock_parameter_is_rejected(params):
    hit = {"step": 0, "pad": 2, "locks": [{"name": "decay", "value": 30}]}
    with pytest.raises(PatternError, match="matches .* Nord parameters"):
        pattern_from_data(pattern_data(hit), params)


def test_lock_value_out_of_range_says_what_is_allowed(params):
    hit = {"step": 0, "pad": 2, "locks": [{"name": "tone decay", "value": 51}]}
    with pytest.raises(PatternError, match=r"tone decay: '51' is out of range \(allowed: 0 .. 50\)"):
        pattern_from_data(pattern_data(hit), params)


@pytest.mark.parametrize("pad", [0, 7, "1", True])
def test_pad_must_be_1_to_6(pad):
    with pytest.raises(PatternError, match="pad must be 1-6"):
        pattern_from_data(pattern_data({"step": 0, "pad": pad}))


def test_step_must_be_inside_the_pattern():
    with pytest.raises(PatternError, match="step must be 0-15"):
        pattern_from_data(pattern_data({"step": 16, "pad": 1}))


@pytest.mark.parametrize("velocity", [0, 128, 99.5])
def test_velocity_must_be_1_to_127(velocity):
    with pytest.raises(PatternError, match="velocity"):
        pattern_from_data(pattern_data({"step": 0, "pad": 1, "velocity": velocity}))


@pytest.mark.parametrize("probability", [-0.1, 1.5, "half"])
def test_probability_must_be_0_to_1(probability):
    with pytest.raises(PatternError, match="probability"):
        pattern_from_data(pattern_data({"step": 0, "pad": 1, "probability": probability}))


@pytest.mark.parametrize("micro", [6, -6, 1.5])
def test_micro_is_at_most_5_ticks(micro):
    with pytest.raises(PatternError, match="micro"):
        pattern_from_data(pattern_data({"step": 0, "pad": 1, "micro": micro}))


@pytest.mark.parametrize("length", [0, -1, float("inf")])
def test_hit_length_must_be_positive(length):
    with pytest.raises(PatternError, match="length must be a positive"):
        pattern_from_data(pattern_data({"step": 0, "pad": 1, "length": length}))


def test_hit_with_unknown_field_is_rejected():
    with pytest.raises(PatternError, match="unknown fields track"):
        pattern_from_data(pattern_data({"step": 0, "pad": 1, "track": 1}))


def test_hit_without_pad_is_rejected():
    with pytest.raises(PatternError, match="missing pad"):
        pattern_from_data(pattern_data({"step": 0}))


def test_pattern_without_hits_is_rejected():
    with pytest.raises(PatternError, match="missing hits"):
        pattern_from_data({"name": "x", "length": 16})


@pytest.mark.parametrize("length", [0, 257, 16.0])
def test_pattern_length_is_1_to_256_steps(length):
    with pytest.raises(PatternError, match="pattern length"):
        pattern_from_data(pattern_data(length=length))


def test_tempo_must_be_positive():
    with pytest.raises(PatternError, match="tempo"):
        pattern_from_data(pattern_data(tempo=0))


def test_load_reports_broken_json(tmp_path):
    path = tmp_path / "broken.json"
    path.write_text("{")
    with pytest.raises(PatternError, match="not valid JSON"):
        load_pattern(path)


def test_schema_lists_the_pattern_fields():
    assert set(pattern_schema()["properties"]) == PATTERN_FIELDS


def test_schema_lists_the_hit_fields():
    assert set(pattern_schema()["properties"]["hits"]["items"]["properties"]) == HIT_FIELDS


def test_schema_lists_the_lock_fields():
    hit = pattern_schema()["properties"]["hits"]["items"]
    assert set(hit["properties"]["locks"]["items"]["properties"]) == LOCK_FIELDS


def test_every_style_has_an_example_pattern():
    assert STYLES <= {path.parent.name for path in EXAMPLE_PATTERNS}


@pytest.mark.parametrize("path", EXAMPLE_PATTERNS, ids=lambda path: f"{path.parent.name}/{path.name}")
def test_example_pattern_is_valid(path, params):
    assert load_pattern(path, params).hits


@pytest.mark.parametrize("path", EXAMPLE_PATTERNS, ids=lambda path: f"{path.parent.name}/{path.name}")
def test_example_pattern_sits_in_its_style_folder(path):
    assert json.loads(path.read_text())["style"] == path.parent.name


def test_sequencer_modules_import_without_numpy():
    code = ("import sys; sys.modules['numpy'] = None; "
            "import nordwire.pattern, nordwire.player, nordwire.midifile, nordwire.mutate")
    assert subprocess.run([sys.executable, "-c", code], capture_output=True).returncode == 0
