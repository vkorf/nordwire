import pytest

from nordwire.params import (NordParamError, cc_for_position, find_param, focus_value, params_by_part,
                             parse_kit_address)


def test_focus_values_match_what_the_nord_sends():
    assert [focus_value(ch) for ch in range(1, 7)] == [0, 26, 51, 77, 102, 127]


def test_focus_outside_1_to_6_is_rejected():
    with pytest.raises(NordParamError, match="got 7"):
        focus_value(7)


def test_ends_of_a_range_are_0_and_127():
    assert (cc_for_position(0, 51), cc_for_position(50, 51)) == (0, 127)


def test_hall_is_the_last_reverb_type(params):
    assert find_param("reverb type", params).cc_value("ha") == 127


def test_display_names_ignore_case(params):
    assert find_param("dist type", params).cc_value("sa") == 64


def test_bipolar_centre_is_mid(params):
    assert find_param("pan", params).cc_value(0) == 64


def test_bare_yaml_off_counts_as_off(params):
    assert find_param("mono group", params).cc_value(False) == 0


def test_value_outside_the_display_names_the_range(params):
    with pytest.raises(NordParamError, match=r"0 \.\. 50"):
        find_param("reverb amount", params).cc_value(51)


def test_decay_mode_e2_is_the_second_of_six_steps(params):
    assert find_param("tone decay mode", params).cc_value("E2") == 26


@pytest.mark.parametrize("name", ["tone spectra", "tone pitch", "noise filter freq", "tone wave", "pan"])
def test_display_for_inverts_cc_value_at_every_position(params, name):
    param = params[name]
    assert [param.display_for(param.cc_value(v)) for v in param.display_values] == list(param.display_values)


def test_display_for_a_knob_value_between_steps_takes_the_lower_step(params):
    assert params["reverb type"].display_for(31) == "r1"


def test_display_for_numbers_are_ints(params):
    assert params["pan"].display_for(64) == 0


def test_every_parameter_has_a_unique_cc(params):
    ccs = [p.cc for p in params.values()]
    assert len(ccs) == len(set(ccs))


def test_no_parameter_uses_the_focus_cc(params):
    assert 70 not in {p.cc for p in params.values()}


def test_reverb_amount_is_verified(params):
    assert params["reverb amount"].verified


def test_find_by_unique_words(params):
    assert find_param("bend time", params).name == "tone bend time"


def test_find_loads_the_table_by_default():
    assert find_param("pan").cc == 10


def test_ambiguous_query_lists_the_candidates(params):
    with pytest.raises(NordParamError, match="noise filter type, noise filter freq"):
        find_param("filter", params)


def test_unknown_query_lists_the_known_names(params):
    with pytest.raises(NordParamError, match="known: noise filter type"):
        find_param("cutoff", params)


def test_parts_group_the_table(params):
    assert list(params_by_part(params)) == ["noise", "tone", "click", "eq", "dist", "fx", "mix"]


def test_reverb_and_delay_are_fx(params):
    assert {p.name for p in params_by_part(params)["fx"]} >= {"reverb amount", "delay rate"}


def test_kit_address_parses():
    kit = parse_kit_address("b07")
    assert (kit.bank_index, kit.program) == (1, 6)


def test_user_bank_h_is_the_eighth_bank():
    kit = parse_kit_address("H50")
    assert (kit.bank_index, kit.program) == (7, 49)


@pytest.mark.parametrize("text", ["I1", "A51", "A0", "E"])
def test_bad_kit_address_is_rejected(text):
    with pytest.raises(NordParamError, match=text):
        parse_kit_address(text)
