"""Player tests. Follow tests port the follow behaviour of the studio rig: start, 6 ticks per step, stop resets."""

import random

import mido
import pytest

from conftest import NORD_PORT, OTHER_PORT
from nordwire import player as player_module
from nordwire.config import NordConfig
from nordwire.pattern import pattern_from_data
from nordwire.player import (TICKS_PER_STEP, PlayerError, follow_pattern, play_pattern, tick_seconds, timeline)

PAD_NOTES = (60, 62, 64, 65, 67, 69)
CHANNEL = 10
CLOCK = mido.Message("clock")
START = mido.Message("start")
STOP = mido.Message("stop")


class FakeTime:
    """A clock that only moves when the player sleeps, so timing tests run instantly."""

    def __init__(self):
        self.now = 0.0
        self.sleeps: list[float] = []

    def clock(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


@pytest.fixture
def fake_time() -> FakeTime:
    return FakeTime()


def make_pattern(*hits, length=4, **fields):
    return pattern_from_data({"name": "test", "length": length, "hits": list(hits), **fields})


ONE_KICK = make_pattern({"step": 0, "pad": 1, "velocity": 100})


def types(sent) -> list[str]:
    return [message.type for message in sent]


def test_public_functions_exist():
    assert all(callable(getattr(player_module, name))
               for name in ("timeline", "hit_messages", "play", "follow", "play_pattern", "follow_pattern"))


def test_hit_plays_its_pad_note_on_the_nord_channel():
    note_on = timeline(make_pattern({"step": 0, "pad": 3, "velocity": 90}), PAD_NOTES, CHANNEL)[0].message
    assert (note_on.type, note_on.note, note_on.velocity, note_on.channel + 1) == ("note_on", 64, 90, CHANNEL)


def test_hit_lands_six_ticks_per_step():
    assert timeline(make_pattern({"step": 2, "pad": 1}), PAD_NOTES, CHANNEL)[0].tick == 2 * TICKS_PER_STEP


def test_micro_shifts_the_hit_by_clock_ticks():
    assert timeline(make_pattern({"step": 2, "pad": 1, "micro": -2}), PAD_NOTES, CHANNEL)[0].tick == 10


def test_micro_never_moves_a_hit_before_the_start():
    assert timeline(make_pattern({"step": 0, "pad": 1, "micro": -3}), PAD_NOTES, CHANNEL)[0].tick == 0


def test_note_off_follows_after_the_hit_length():
    events = timeline(make_pattern({"step": 0, "pad": 1, "length": 2}), PAD_NOTES, CHANNEL)
    assert [(event.tick, event.message.type) for event in events] == [(0, "note_on"), (12, "note_off")]


def test_long_note_off_lands_in_the_next_loop():
    events = timeline(make_pattern({"step": 3, "pad": 1, "length": 3}), PAD_NOTES, CHANNEL, passes=2)
    assert [event.tick for event in events if event.message.type == "note_off"][0] == 6 * TICKS_PER_STEP


def test_lock_lands_before_the_note_on_its_step(params):
    hit = {"step": 0, "pad": 2, "locks": [{"name": "tone decay", "value": 50}]}
    events = timeline(pattern_from_data({"name": "t", "length": 4, "hits": [hit]}, params), PAD_NOTES, CHANNEL)
    assert types(event.message for event in events if event.tick == 0) == ["control_change"] * 2 + ["note_on"]


def test_lock_focuses_the_pad_channel_then_sets_the_value(params):
    hit = {"step": 0, "pad": 2, "locks": [{"name": "tone decay", "value": 50}]}
    events = timeline(pattern_from_data({"name": "t", "length": 4, "hits": [hit]}, params), PAD_NOTES, CHANNEL)
    assert [(e.message.control, e.message.value) for e in events[:2]] == [(70, 26), (50, 127)]


def test_previous_note_off_comes_before_a_new_note_on_at_the_same_tick():
    events = timeline(make_pattern({"step": 0, "pad": 1}, {"step": 1, "pad": 1}), PAD_NOTES, CHANNEL)
    assert types(event.message for event in events if event.tick == TICKS_PER_STEP) == ["note_off", "note_on"]


def test_passes_repeat_the_pattern():
    events = timeline(ONE_KICK, PAD_NOTES, CHANNEL, passes=3)
    assert [event.tick for event in events if event.message.type == "note_on"] == [0, 24, 48]


def test_probability_is_the_same_for_the_same_seed():
    pattern = make_pattern(*({"step": step, "pad": 3, "probability": 0.5} for step in range(4)), length=4)
    assert timeline(pattern, PAD_NOTES, CHANNEL, 8, random.Random(3)) == timeline(
        pattern, PAD_NOTES, CHANNEL, 8, random.Random(3))


def test_probability_drops_some_hits():
    pattern = make_pattern(*({"step": step, "pad": 3, "probability": 0.5} for step in range(4)), length=4)
    assert 0 < len(timeline(pattern, PAD_NOTES, CHANNEL, 8, random.Random(3))) < 2 * 4 * 8


def test_without_a_random_source_every_hit_plays():
    pattern = make_pattern({"step": 0, "pad": 3, "probability": 0.0})
    assert len(timeline(pattern, PAD_NOTES, CHANNEL)) == 2


def test_zero_passes_are_refused():
    with pytest.raises(ValueError, match="passes"):
        timeline(ONE_KICK, PAD_NOTES, CHANNEL, passes=0)


def test_tick_length_follows_the_tempo():
    assert tick_seconds(125) == pytest.approx(0.02)


# Own clock


def test_play_sends_the_pattern_to_the_nord(io, config, fake_time):
    play_pattern(io, config, ONE_KICK, bpm=120, clock=fake_time.clock, sleep=fake_time.sleep)
    assert types(io.sent[NORD_PORT]) == ["note_on", "note_off"]


def test_play_keeps_time_on_the_given_clock(io, config, fake_time):
    play_pattern(io, config, ONE_KICK, bpm=125, clock=fake_time.clock, sleep=fake_time.sleep)
    assert fake_time.now == pytest.approx(4 * TICKS_PER_STEP * 0.02)


def test_play_uses_the_pattern_tempo_without_a_bpm(io, config, fake_time):
    play_pattern(io, config, make_pattern({"step": 0, "pad": 1}, tempo=125), clock=fake_time.clock,
                 sleep=fake_time.sleep)
    assert fake_time.now == pytest.approx(4 * TICKS_PER_STEP * 0.02)


def test_play_repeats_the_pattern(io, config, fake_time):
    play_pattern(io, config, ONE_KICK, bpm=120, repeats=3, clock=fake_time.clock, sleep=fake_time.sleep)
    assert types(io.sent[NORD_PORT]).count("note_on") == 3


def test_play_sends_start_clock_and_stop_to_the_clock_port(io, config, fake_time):
    play_pattern(io, config, ONE_KICK, bpm=120, clock_port=OTHER_PORT, clock=fake_time.clock, sleep=fake_time.sleep)
    assert types(io.sent[OTHER_PORT]) == ["start"] + ["clock"] * 4 * TICKS_PER_STEP + ["stop"]


def test_play_without_a_clock_port_sends_no_clock(io, config, fake_time):
    play_pattern(io, config, ONE_KICK, bpm=120, clock=fake_time.clock, sleep=fake_time.sleep)
    assert "clock" not in types(io.sent[NORD_PORT])


def test_play_sends_stop_when_interrupted(io, config, fake_time):
    def interrupted(seconds):
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        play_pattern(io, config, ONE_KICK, bpm=120, clock_port=OTHER_PORT, clock=fake_time.clock, sleep=interrupted)
    assert types(io.sent[OTHER_PORT])[-1] == "stop"


def test_play_needs_an_output_port(io, fake_time):
    with pytest.raises(PlayerError, match="output_port"):
        play_pattern(io, NordConfig(), ONE_KICK, clock=fake_time.clock, sleep=fake_time.sleep)


# Follow an external clock


PATTERN_WITH_LATE_HIT = make_pattern({"step": 0, "pad": 1, "velocity": 100}, {"step": 2, "pad": 2, "length": 3})


def follow_on(io, config, fake_time, *incoming, **options):
    io.queue(OTHER_PORT, *incoming)
    return follow_pattern(io, config, options.pop("pattern", ONE_KICK), clock_port=OTHER_PORT, wait_s=1,
                          clock=fake_time.clock, sleep=fake_time.sleep, **options)


def test_follow_plays_on_the_incoming_clock_from_start(io, config, fake_time):
    result = follow_on(io, config, fake_time, *[CLOCK] * 6, START, *[CLOCK] * 24)
    assert (types(io.sent[NORD_PORT]), result.steps) == (["note_on", "note_off"], 4)


def test_follow_ignores_clock_before_start(io, config, fake_time):
    follow_on(io, config, fake_time, *[CLOCK] * 24)
    assert io.sent[NORD_PORT] == []


def test_follow_starts_over_after_a_stop(io, config, fake_time):
    follow_on(io, config, fake_time, START, CLOCK, STOP, START, *[CLOCK] * 24)
    assert types(io.sent[NORD_PORT]) == ["note_on", "note_on", "note_off"]


def test_follow_counts_six_ticks_per_step(io, config, fake_time):
    follow_on(io, config, fake_time, START, *[CLOCK] * (2 * TICKS_PER_STEP + 1), pattern=PATTERN_WITH_LATE_HIT)
    assert [message.note for message in io.sent[NORD_PORT] if message.type == "note_on"] == [60, 62]


def test_follow_waits_for_the_step_to_arrive(io, config, fake_time):
    follow_on(io, config, fake_time, START, *[CLOCK] * (2 * TICKS_PER_STEP), pattern=PATTERN_WITH_LATE_HIT)
    assert [message.note for message in io.sent[NORD_PORT] if message.type == "note_on"] == [60]


def test_follow_ends_after_the_last_loop(io, config, fake_time):
    result = follow_on(io, config, fake_time, START, *[CLOCK] * 60, loops=2)
    assert (types(io.sent[NORD_PORT]).count("note_on"), result.timed_out) == (2, False)


def test_follow_times_out_without_enough_clock(io, config, fake_time):
    assert follow_on(io, config, fake_time, START, *[CLOCK] * 6).timed_out


def test_follow_reads_the_clock_from_the_config_input(io, fake_time):
    config = NordConfig(output_port=NORD_PORT, input_port=OTHER_PORT)
    io.queue(OTHER_PORT, START, *[CLOCK] * 25)
    follow_pattern(io, config, ONE_KICK, wait_s=1, clock=fake_time.clock, sleep=fake_time.sleep)
    assert types(io.sent[NORD_PORT]) == ["note_on", "note_off"]


def test_follow_needs_an_input_for_the_clock(io, fake_time):
    with pytest.raises(PlayerError, match="input"):
        follow_pattern(io, NordConfig(output_port=NORD_PORT), ONE_KICK, clock=fake_time.clock,
                       sleep=fake_time.sleep)
