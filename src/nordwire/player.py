"""Play a pattern on the Nord, either on the computer's clock or following another device's MIDI clock.

Own clock: the computer keeps time and can send MIDI start and clock to other gear so it plays along.
Follow: a drum machine or DAW leads; the player waits for its start, counts 6 clock ticks per step, and a stop
resets the count and waits for the next start.
"""

import random
import time
from collections.abc import Callable
from contextlib import ExitStack, closing
from dataclasses import dataclass

import mido

from nordwire import messages
from nordwire.config import NordConfig
from nordwire.kit import param_messages
from nordwire.midi_io import InputPort, MidiIO, OutputPort, open_input, open_output
from nordwire.pattern import Hit, Pattern

CLOCKS_PER_BEAT = 24
TICKS_PER_STEP = CLOCKS_PER_BEAT // 4  # a step is a sixteenth note
FOLLOW_POLL_S = 0.0005
DEFAULT_FOLLOW_WAIT_S = 120.0

# At the same tick: release notes first, then locks, then new notes, so a lock lands on its hit.
MESSAGE_ORDER = {"note_off": 0, "control_change": 1, "note_on": 2}


class PlayerError(RuntimeError):
    pass


@dataclass(frozen=True)
class TimedMessage:
    tick: int
    message: mido.Message


@dataclass(frozen=True)
class PlayResult:
    sent: int
    steps: int
    timed_out: bool = False


def hit_messages(hit: Hit, pad_notes: tuple[int, ...], channel: int) -> list[TimedMessage]:
    """The hit's locks and note on at its tick, and its note off when its length runs out."""
    start = max(0, hit.step * TICKS_PER_STEP + hit.micro)
    end = start + max(1, round(hit.length * TICKS_PER_STEP))
    note = pad_notes[hit.pad - 1]
    locks = [message for lock in hit.locks for message in param_messages(lock.param, lock.value, hit.pad, channel)]
    return ([TimedMessage(start, message) for message in locks]
            + [TimedMessage(start, messages.note_on(channel, note, hit.velocity)),
               TimedMessage(end, messages.note_off(channel, note))])


def timeline(pattern: Pattern, pad_notes: tuple[int, ...], channel: int, passes: int = 1,
             rng: random.Random | None = None) -> list[TimedMessage]:
    """Every message of `passes` passes in time order. With rng each hit plays by its probability, else always.

    A note off past the end of a pass lands in the next one, or after the last pass.
    """
    if type(passes) is not int or passes < 1:
        raise ValueError(f"passes must be a whole number from 1, got {passes!r}")
    pass_ticks = pattern.length * TICKS_PER_STEP
    events = [TimedMessage(index * pass_ticks + event.tick, event.message)
              for index in range(passes)
              for hit in pattern.hits if rng is None or rng.random() < hit.probability
              for event in hit_messages(hit, pad_notes, channel)]
    return sorted(events, key=lambda event: (event.tick, MESSAGE_ORDER[event.message.type]))


def by_tick(events: list[TimedMessage]) -> dict[int, list[mido.Message]]:
    grouped: dict[int, list[mido.Message]] = {}
    for event in events:
        grouped.setdefault(event.tick, []).append(event.message)
    return grouped


def tick_seconds(bpm: float) -> float:
    return 60 / bpm / CLOCKS_PER_BEAT


def end_tick(events: list[TimedMessage], clock_ticks: int) -> int:
    """The tick after the last one that sends anything: the clock's length, or later for a trailing note off."""
    return max([clock_ticks] + [event.tick + 1 for event in events])


def _wait_until(moment: float, clock: Callable[[], float], sleep: Callable[[float], None]) -> None:
    remaining = moment - clock()
    if remaining > 0:
        sleep(remaining)


def play(output: OutputPort, pattern: Pattern, *, pad_notes: tuple[int, ...], channel: int, bpm: float,
         repeats: int = 1, seed: int | None = None, clock_out: OutputPort | None = None,
         clock: Callable[[], float] = time.monotonic, sleep: Callable[[float], None] = time.sleep) -> PlayResult:
    """Play `repeats` passes on the computer's clock. With clock_out, that port gets start, clock and stop."""
    events = timeline(pattern, pad_notes, channel, repeats, random.Random(seed))
    clock_ticks = repeats * pattern.length * TICKS_PER_STEP
    scheduled, last, interval = by_tick(events), end_tick(events, clock_ticks), tick_seconds(bpm)
    started = clock()
    if clock_out is not None:
        clock_out.send(messages.start())
    try:
        for tick in range(last):
            _wait_until(started + tick * interval, clock, sleep)
            if clock_out is not None and tick < clock_ticks:
                clock_out.send(messages.clock_tick())
            for message in scheduled.get(tick, []):
                output.send(message)
        _wait_until(started + last * interval, clock, sleep)
    finally:
        if clock_out is not None:
            clock_out.send(messages.stop())
    return PlayResult(sent=len(events), steps=clock_ticks // TICKS_PER_STEP)


def follow(clock_in: InputPort, output: OutputPort, pattern: Pattern, *, pad_notes: tuple[int, ...], channel: int,
           loops: int = 1, seed: int | None = None, wait_s: float = DEFAULT_FOLLOW_WAIT_S,
           clock: Callable[[], float] = time.monotonic, sleep: Callable[[float], None] = time.sleep) -> PlayResult:
    """Wait for MIDI start on clock_in, then play `loops` passes on its clock, 6 ticks per step.

    A stop before the end (a recording restart sends start, stop, start) waits for the next start.
    Gives up after wait_s seconds; the result says how many steps were played.
    """
    events = timeline(pattern, pad_notes, channel, loops, random.Random(seed))
    scheduled, last = by_tick(events), end_tick(events, loops * pattern.length * TICKS_PER_STEP)
    sent, ticks, started = 0, None, clock()
    while clock() - started < wait_s:
        for message in clock_in.iter_pending():
            if message.type == "start":
                ticks = 0
            elif message.type == "stop":
                ticks = None
            elif message.type == "clock" and ticks is not None:
                if ticks >= last:
                    return PlayResult(sent=sent, steps=ticks // TICKS_PER_STEP)
                for outgoing in scheduled.get(ticks, []):
                    output.send(outgoing)
                    sent += 1
                ticks += 1
        sleep(FOLLOW_POLL_S)
    return PlayResult(sent=sent, steps=(ticks or 0) // TICKS_PER_STEP, timed_out=True)


def _nord_output(io: MidiIO, config: NordConfig) -> OutputPort:
    if config.output_port is None:
        raise PlayerError("no output_port in the config: set the MIDI port that reaches the Nord")
    return open_output(io, config.output_port)


def play_pattern(io: MidiIO, config: NordConfig, pattern: Pattern, *, bpm: float | None = None, repeats: int = 1,
                 seed: int | None = None, clock_port: str | None = None,
                 clock: Callable[[], float] = time.monotonic,
                 sleep: Callable[[float], None] = time.sleep) -> PlayResult:
    """Play the pattern to the Nord on the computer's clock; clock_port, if given, gets start, clock and stop.

    Tempo: bpm, else the pattern's tempo, else the config's.
    """
    with ExitStack() as ports:
        output = ports.enter_context(closing(_nord_output(io, config)))
        clock_out = ports.enter_context(closing(open_output(io, clock_port))) if clock_port is not None else None
        return play(output, pattern, pad_notes=config.pad_notes, channel=config.channel,
                    bpm=bpm or pattern.tempo or config.tempo_bpm, repeats=repeats, seed=seed, clock_out=clock_out,
                    clock=clock, sleep=sleep)


def follow_pattern(io: MidiIO, config: NordConfig, pattern: Pattern, *, clock_port: str | None = None,
                   loops: int = 1, seed: int | None = None, wait_s: float = DEFAULT_FOLLOW_WAIT_S,
                   clock: Callable[[], float] = time.monotonic,
                   sleep: Callable[[float], None] = time.sleep) -> PlayResult:
    """Play the pattern to the Nord on the MIDI clock arriving at clock_port (default: the config's input_port)."""
    clock_source = clock_port or config.input_port
    if clock_source is None:
        raise PlayerError("following needs an input that receives MIDI clock: set input_port or give clock_port")
    with ExitStack() as ports:
        output = ports.enter_context(closing(_nord_output(io, config)))
        clock_in = ports.enter_context(closing(open_input(io, clock_source)))
        return follow(clock_in, output, pattern, pad_notes=config.pad_notes, channel=config.channel, loops=loops,
                      seed=seed, wait_s=wait_s, clock=clock, sleep=sleep)
