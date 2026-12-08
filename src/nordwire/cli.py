"""The nordwire command line. It parses arguments, calls the library and prints the result.

Operations holds every front-end operation, so the MCP server offers exactly what the command line does.
MIDI only edits the kit loaded on the Nord; STORE KIT on the Nord is what saves it to a slot.
"""

import argparse
import json
import sys
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from pathlib import Path

import yaml

from nordwire import listen, messages, midifile, player, sysex
from nordwire.config import NordConfig, load_config
from nordwire.device import STORE_KIT_NOTE, NoOutputPortError, Nord, OutputOnlyError
from nordwire.groove import AUDITION_REPEATS, AUDITION_STEPS, STEPS_PER_BEAT
from nordwire.kit import Kit, kit_from_data, kit_schema, kit_to_data, load_kit, save_kit, validate
from nordwire.midi_io import MidiIO, MidoIO, PortNotFoundError, find_port
from nordwire.mutate import mutate_kit_text
from nordwire.params import NordParam, find_param, load_params
from nordwire.pattern import Pattern, pattern_from_data
from nordwire.resources import ROOT

try:
    from nordwire import audio, balance
except ImportError:  # the audio extra (numpy, sounddevice, soundfile) is not installed
    audio = balance = None

KITS_DIR = ROOT / "kits"
KIT_INDEX_JSON = KITS_DIR / "index.json"

AUDIO_EXTRA_HINT = ("recording needs the audio extra: run `uv sync --extra audio` in the nordwire folder, "
                    "or `pip install \"nordwire[audio]\"`")
KIT_LOAD_SETTLE_S = 0.3
AUDITION_LEAD_IN_S = 1.5   # kit load and about 170 CCs before the first hit
AUDITION_TAIL_S = 3.0
DEFAULT_LISTEN_S = 5.0
DEFAULT_DUMP_S = 10.0
DEFAULT_VELOCITY = 100

EXIT_OK = 0
EXIT_USER_ERROR = 1
EXIT_DEVICE_NOT_FOUND = 2


class AudioExtraMissingError(RuntimeError):
    pass


DEVICE_ERRORS = (PortNotFoundError, NoOutputPortError, player.PlayerError)
USER_ERRORS = (ValueError, OSError, yaml.YAMLError, OutputOnlyError, AudioExtraMissingError)


@dataclass(frozen=True)
class Backends:
    """What reaches the outside world: MIDI ports, the audio backend (None: sounddevice) and time."""

    io: MidiIO = field(default_factory=MidoIO)
    audio_backend: object | None = None
    sleep: Callable[[float], None] = time.sleep
    clock: Callable[[], float] = time.monotonic


def source_text(source: str, kind: str) -> str:
    """The text of a kit or pattern given as a file path, or given inline (several lines, or starting with {)."""
    if Path(source).expanduser().is_file():
        return Path(source).expanduser().read_text(encoding="utf-8")
    if "\n" in source or source.lstrip().startswith("{"):
        return source
    raise FileNotFoundError(f"no {kind} file at '{source}' (give a file path or the {kind} itself)")


def parse_kit(text: str) -> Kit:
    return kit_from_data(yaml.safe_load(text))


def parse_pattern(text: str, params: dict[str, NordParam]) -> Pattern:
    return pattern_from_data(json.loads(text), params)


def display_value(text: str | int) -> int | str:
    """A display value as typed: whole numbers become int, names stay text."""
    stripped = str(text).strip()
    return int(stripped) if stripped.lstrip("-").isdigit() else stripped


def param_info(param: NordParam) -> dict:
    return {"name": param.name, "cc": param.cc, "scope": param.scope, "part": param.part,
            "allowed": param.allowed, "about": param.about, "verified": param.verified}


def matching_params(params: dict[str, NordParam], query: str | None) -> list[NordParam]:
    """Every parameter of the part named by query (noise, tone, click, eq, dist, fx, mix), or whose name
    holds every word of it. No query: all of them."""
    wanted = (query or "").lower().strip()
    return [param for param in params.values()
            if param.part == wanted or all(word in param.name for word in wanted.split())]


def groove_seconds(bpm: float) -> float:
    return AUDITION_REPEATS * AUDITION_STEPS / STEPS_PER_BEAT * 60 / bpm


class Operations:
    """Everything the command line and the MCP server can do, each returning JSON-friendly data."""

    def __init__(self, config: NordConfig, backends: Backends | None = None,
                 params: dict[str, NordParam] | None = None):
        self.config = config
        self.backends = backends or Backends()
        self.params = load_params() if params is None else params
        self.nord = Nord(config, self.backends.io, self.params, sleep=self.backends.sleep, clock=self.backends.clock)

    @property
    def io(self) -> MidiIO:
        return self.backends.io

    def list_ports(self) -> dict:
        return {"outputs": self.io.output_names(), "inputs": self.io.input_names()}

    def status(self) -> dict:
        config = self.config
        return {"config": str(config.source) if config.source else "built-in defaults",
                "output": _port_status(config.output_port, self.io.output_names(), "output"),
                "input": _port_status(config.input_port, self.io.input_names(), "input"),
                "output_only": config.output_only, "channel": config.channel,
                "pad_notes": list(config.pad_notes), "tempo_bpm": config.tempo_bpm,
                "audio_extra": audio is not None, "note": STORE_KIT_NOTE}

    def find_params(self, query: str | None = None) -> dict:
        return {"params": [param_info(param) for param in matching_params(self.params, query)]}

    def describe_param(self, name: str) -> dict:
        param = find_param(name, self.params)
        return {**param_info(param), "values": list(param.display_values)}

    def kit_schema(self) -> dict:
        return kit_schema(self.params)

    def list_kits(self, style: str | None = None) -> dict:
        kits = json.loads(KIT_INDEX_JSON.read_text(encoding="utf-8"))
        styles = sorted({kit["style"] for kit in kits})
        if style is not None and style not in styles:
            raise ValueError(f"no kits in style '{style}'; styles: {', '.join(styles)}")
        chosen = [{**kit, "file": str(KITS_DIR / kit["file"])} for kit in kits
                  if style is None or kit["style"] == style]
        return {"styles": styles, "kits": chosen}

    def show_kit(self, source: str) -> dict:
        kit = parse_kit(source_text(source, "kit"))
        return {"kit": kit_to_data(kit), "problems": validate(kit, self.params)}

    def check_kits(self, sources: list[str]) -> dict:
        checked = [{"kit": source if Path(source).is_file() else "inline kit",
                    "problems": validate(parse_kit(source_text(source, "kit")), self.params)}
                   for source in sources]
        return {"valid": not any(entry["problems"] for entry in checked), "kits": checked}

    def mutate_kit(self, source: str, amount: float, seed: int, parts: list[str] | None = None,
                   output: str | None = None) -> dict:
        text = mutate_kit_text(source_text(source, "kit"), self.params, amount, seed, parts)
        if output is not None:
            Path(output).write_text(text, encoding="utf-8")
        return {"file": output, "kit": text, "amount": amount, "seed": seed, "parts": parts or "all"}

    def select_kit(self, address: str) -> dict:
        return self.nord.select_kit(address)

    def apply_kit(self, source: str) -> dict:
        return self.nord.apply_kit(parse_kit(source_text(source, "kit")))

    def set_param(self, name: str, value: str | int, channel: int | None = None) -> dict:
        return self.nord.set_param(name, display_value(value), channel)

    def play_pads(self, velocity: int = DEFAULT_VELOCITY) -> dict:
        return self.nord.play_pads(velocity)

    def audition(self, source: str, record: str | None = None) -> dict:
        kit = parse_kit(source_text(source, "kit"))
        if record is None:
            return self._audition(kit)
        input_source, backend = self._audio_input()
        result: dict = {}
        seconds = AUDITION_LEAD_IN_S + groove_seconds(kit.tempo_bpm or self.config.tempo_bpm) + AUDITION_TAIL_S
        take = audio.record(seconds, input_source, lambda: result.update(self._audition(kit)), backend)
        return {**result, "recording": audio.save_take(take, input_source, Path(record))}

    def balance_kit(self, path: str, write: bool = False) -> dict:
        input_source, backend = self._audio_input()
        kit = load_kit(Path(path))
        self.nord.apply_kit(kit)
        rig = balance.BalanceRig(play_hits=self._play_hits, set_values=self._set_values,
                                 record=audio.nord_recorder(input_source, backend),
                                 pad_notes=self.config.pad_notes, rate=input_source.rate)
        result = balance.balance_kit(rig, kit)
        if write:
            balance.save_values(Path(path), result["values"])
        return {"file": path, "written": write, **result, "note": STORE_KIT_NOTE}

    def listen(self, seconds: float = DEFAULT_LISTEN_S) -> dict:
        return listen.listen(self.nord, seconds)

    def learn(self, seconds: float = DEFAULT_LISTEN_S, output: str | None = None, name: str = "learned") -> dict:
        learned = listen.learn(self.nord, seconds)
        if output is not None:
            save_kit(learned.kit(name), Path(output))
        return {**learned.summary(), "file": output}

    def play_pattern(self, source: str, bpm: float | None = None, repeats: int = 1, seed: int | None = None,
                     clock_out: str | None = None) -> dict:
        pattern = parse_pattern(source_text(source, "pattern"), self.params)
        played = player.play_pattern(self.io, self.config, pattern, bpm=bpm, repeats=repeats, seed=seed,
                                     clock_port=clock_out, clock=self.backends.clock, sleep=self.backends.sleep)
        return {"pattern": pattern.name, **asdict(played), "note": STORE_KIT_NOTE}

    def follow_pattern(self, source: str, loops: int = 1, clock_in: str | None = None,
                       wait_s: float = player.DEFAULT_FOLLOW_WAIT_S) -> dict:
        pattern = parse_pattern(source_text(source, "pattern"), self.params)
        played = player.follow_pattern(self.io, self.config, pattern, clock_port=clock_in, loops=loops,
                                       wait_s=wait_s, clock=self.backends.clock, sleep=self.backends.sleep)
        return {"pattern": pattern.name, **asdict(played), "note": STORE_KIT_NOTE}

    def export_midi(self, source: str, output: str, bpm: float | None = None, repeats: int = 1) -> dict:
        pattern = parse_pattern(source_text(source, "pattern"), self.params)
        written = midifile.export_midi(pattern, Path(output), pad_notes=self.config.pad_notes,
                                       channel=self.config.channel, bpm=bpm, repeats=repeats)
        return {"pattern": pattern.name, "file": str(written)}

    def sysex_receive(self, output: str, seconds: float = DEFAULT_DUMP_S) -> dict:
        return sysex.receive(self.nord, seconds, Path(output))

    def sysex_send(self, path: str) -> dict:
        return sysex.send(self.nord, Path(path))

    def panic(self) -> dict:
        return self.nord.panic()

    def device_problem(self, error: Exception) -> str:
        """The error, with the MIDI ports this computer sees, so the right one can go in the config."""
        ports = self.list_ports()
        return (f"{error}\nMIDI outputs: {', '.join(ports['outputs']) or 'none'}"
                f"\nMIDI inputs: {', '.join(ports['inputs']) or 'none'}")

    def _audition(self, kit: Kit) -> dict:
        """Load the kit's slot when it names one, apply the kit over it and play the audition groove."""
        selected = self.nord.select_kit(kit.slot)["kit"] if kit.slot else None
        if selected:
            self.backends.sleep(KIT_LOAD_SETTLE_S)
        applied = self.nord.apply_kit(kit)
        return {"selected": selected, "applied": applied, "groove": self.nord.play_groove(bpm=kit.tempo_bpm)}

    def _audio_input(self):
        """The configured audio input and the backend to record it with."""
        if audio is None:
            raise AudioExtraMissingError(AUDIO_EXTRA_HINT)
        backend = self.backends.audio_backend or audio.sounddevice
        return audio.input_source(self.config.audio, backend), backend

    def _play_hits(self, hits: list[dict]) -> None:
        previous_t = 0.0
        for hit in sorted(hits, key=lambda hit: hit["t"]):
            self.backends.sleep(hit["t"] - previous_t)
            previous_t = hit["t"]
            self.nord.send([messages.note_on(self.config.channel, hit["note"], hit["velocity"]),
                            messages.note_off(self.config.channel, hit["note"])])

    def _set_values(self, values: dict[int, dict[str, int]]) -> None:
        for channel, channel_values in values.items():
            for name, value in channel_values.items():
                self.nord.set_param(name, value, channel)


def _port_status(query: str | None, available: list[str], kind: str) -> dict:
    if query is None:
        return {"configured": None, "found": None}
    try:
        return {"configured": query, "found": find_port(available, query, kind)}
    except PortNotFoundError as error:
        return {"configured": query, "found": None, "problem": str(error)}


def _mutate(ops: Operations, args) -> dict | str:
    """With -o the kit is written there; without it the new kit YAML is printed."""
    result = ops.mutate_kit(args.file, args.amount, args.seed, args.parts, args.output)
    return result if args.output else result["kit"]


def _add_kit_commands(commands) -> None:
    kit = commands.add_parser("kit", help="show, check or vary kit files (no MIDI is sent)")
    kit_commands = kit.add_subparsers(dest="kit_command", required=True, metavar="COMMAND")
    show = kit_commands.add_parser("show", help="print a kit and its problems")
    show.add_argument("file")
    show.set_defaults(run=lambda ops, args: ops.show_kit(args.file))
    check = kit_commands.add_parser("check", help="validate kit files against the parameter table")
    check.add_argument("files", nargs="+")
    check.set_defaults(run=lambda ops, args: ops.check_kits(args.files))
    mutate = kit_commands.add_parser("mutate", help="a seeded random variation of a kit")
    mutate.add_argument("file")
    mutate.add_argument("--amount", type=float, default=0.2, help="0 keeps every value, 1 may move it anywhere")
    mutate.add_argument("--seed", type=int, default=0, help="the same seed gives the same kit")
    mutate.add_argument("--parts", nargs="+", help="parts to move: noise tone click eq dist (default: all)")
    mutate.add_argument("-o", "--output", help="write the new kit here instead of printing it")
    mutate.set_defaults(run=_mutate)


def _add_device_commands(commands) -> None:
    select = commands.add_parser("select", help="load kit slot A1 .. H50 on the Nord")
    select.add_argument("address", help="bank A-H and kit 1-50, for example E1")
    select.set_defaults(run=lambda ops, args: ops.select_kit(args.address))
    apply = commands.add_parser("apply", help="send every value of a kit to the Nord's loaded kit")
    apply.add_argument("file")
    apply.set_defaults(run=lambda ops, args: ops.apply_kit(args.file))
    set_ = commands.add_parser("set", help="set one parameter on the Nord's loaded kit")
    set_.add_argument("--channel", type=int, help="Nord channel 1-6, for channel parameters")
    set_.add_argument("param", help="parameter name or words of it, for example 'tone pitch'")
    set_.add_argument("value", help="display value as the Nord shows it")
    set_.set_defaults(run=lambda ops, args: ops.set_param(args.param, args.value, args.channel))
    pads = commands.add_parser("pads", help="hit every pad once, pad 1 to 6")
    pads.add_argument("--velocity", type=int, default=DEFAULT_VELOCITY)
    pads.set_defaults(run=lambda ops, args: ops.play_pads(args.velocity))
    audition = commands.add_parser("audition", help="load and apply a kit, then play the audition groove")
    audition.add_argument("file")
    audition.add_argument("--record", metavar="OUT_WAV", help="record the Nord meanwhile (audio extra)")
    audition.set_defaults(run=lambda ops, args: ops.audition(args.file, args.record))
    balance_ = commands.add_parser("balance", help="even out the pads' loudness by measuring them (audio extra)")
    balance_.add_argument("file")
    balance_.add_argument("--write", action="store_true", help="write the new levels into the kit file")
    balance_.set_defaults(run=lambda ops, args: ops.balance_kit(args.file, args.write))
    panic = commands.add_parser("panic", help="all notes off and all sound off on every channel")
    panic.set_defaults(run=lambda ops, args: ops.panic())


def _add_listen_commands(commands) -> None:
    listen_ = commands.add_parser("listen", help="show what the Nord sends (needs an input port)")
    listen_.add_argument("--seconds", type=float, default=DEFAULT_LISTEN_S)
    listen_.set_defaults(run=lambda ops, args: ops.listen(args.seconds))
    learn = commands.add_parser("learn", help="turn knobs on the Nord; read them back as kit values")
    learn.add_argument("--seconds", type=float, default=DEFAULT_LISTEN_S)
    learn.add_argument("--name", default="learned", help="kit name for -o")
    learn.add_argument("-o", "--output", help="save the learned values as a kit file")
    learn.set_defaults(run=lambda ops, args: ops.learn(args.seconds, args.output, args.name))
    dump = commands.add_parser("dump", help="receive a SysEx dump started on the Nord into a .syx file")
    dump.add_argument("-o", "--output", required=True, metavar="FILE_SYX")
    dump.add_argument("--seconds", type=float, default=DEFAULT_DUMP_S)
    dump.set_defaults(run=lambda ops, args: ops.sysex_receive(args.output, args.seconds))
    load = commands.add_parser("load", help="send a .syx file to the Nord (replaces the loaded kit)")
    load.add_argument("file")
    load.set_defaults(run=lambda ops, args: ops.sysex_send(args.file))


def _add_pattern_commands(commands) -> None:
    play = commands.add_parser("play", help="play a pattern on the Nord on the computer's clock")
    play.add_argument("pattern")
    play.add_argument("--bpm", type=float, help="default: the pattern's tempo, then the config's")
    play.add_argument("--repeats", type=int, default=1)
    play.add_argument("--seed", type=int, help="seed for hit probabilities")
    play.add_argument("--clock-out", metavar="PORT", help="also send start, clock and stop to this port")
    play.set_defaults(run=lambda ops, args: ops.play_pattern(args.pattern, args.bpm, args.repeats, args.seed,
                                                             args.clock_out))
    follow = commands.add_parser("follow", help="play a pattern on the MIDI clock of a drum machine or DAW")
    follow.add_argument("pattern")
    follow.add_argument("--loops", type=int, default=1)
    follow.add_argument("--clock-in", metavar="PORT", help="input carrying the clock (default: input_port)")
    follow.add_argument("--wait", type=float, default=player.DEFAULT_FOLLOW_WAIT_S, help="give up after seconds")
    follow.set_defaults(run=lambda ops, args: ops.follow_pattern(args.pattern, args.loops, args.clock_in,
                                                                 args.wait))
    export = commands.add_parser("export-midi", help="write a pattern as a standard MIDI file")
    export.add_argument("pattern")
    export.add_argument("-o", "--output", required=True, metavar="OUT_MID")
    export.add_argument("--bpm", type=float)
    export.add_argument("--repeats", type=int, default=1)
    export.set_defaults(run=lambda ops, args: ops.export_midi(args.pattern, args.output, args.bpm, args.repeats))


def _add_lookup_commands(commands) -> None:
    commands.add_parser("ports", help="list the MIDI ports this computer sees").set_defaults(
        run=lambda ops, args: ops.list_ports())
    commands.add_parser("status", help="config, ports found, output-only mode, audio extra").set_defaults(
        run=lambda ops, args: ops.status())
    params = commands.add_parser("params", help="search the parameter table by name or part")
    params.add_argument("query", nargs="*", help="words of a name, or a part: noise tone click eq dist fx mix")
    params.set_defaults(run=lambda ops, args: ops.find_params(" ".join(args.query)))
    param = commands.add_parser("param", help="one parameter: CC, scope and every display value")
    param.add_argument("name")
    param.set_defaults(run=lambda ops, args: ops.describe_param(args.name))
    commands.add_parser("schema", help="JSON schema of the kit file format").set_defaults(
        run=lambda ops, args: ops.kit_schema())
    kits = commands.add_parser("kits", help="list the kit library")
    kits.add_argument("--style", help="industrial, techno, synthpop, jazz or reggae")
    kits.set_defaults(run=lambda ops, args: ops.list_kits(args.style))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="nordwire", description="Control a Nord Drum 3P over MIDI. " + STORE_KIT_NOTE,
        epilog="`nordwire mcp` starts the MCP server (stdio).")
    parser.add_argument("--config", type=Path, help="config file (default: ./nordwire.yaml, then "
                                                    "~/.config/nordwire/config.yaml)")
    parser.add_argument("--json", action="store_true", help="print JSON instead of readable text")
    commands = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")
    _add_lookup_commands(commands)
    _add_kit_commands(commands)
    _add_device_commands(commands)
    _add_listen_commands(commands)
    _add_pattern_commands(commands)
    return parser


def render(result: dict | str, as_json: bool) -> str:
    """JSON with --json, else readable YAML-like text. Text results (a kit) print as they are."""
    if as_json:
        return json.dumps(result, indent=2, default=str)
    if isinstance(result, str):
        return result.rstrip("\n")
    plain = json.loads(json.dumps(result, default=str))
    return yaml.safe_dump(plain, sort_keys=False, allow_unicode=True, width=110).rstrip("\n")


def result_exit_code(result: dict | str) -> int:
    """A check that found problems is a user error."""
    return EXIT_USER_ERROR if isinstance(result, dict) and result.get("valid") is False else EXIT_OK


def _fail(message: str, code: int) -> int:
    print(f"nordwire: {message}", file=sys.stderr)
    return code


def main(argv: list[str] | None = None, backends: Backends | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        ops = Operations(load_config(args.config), backends)
        result = args.run(ops, args)
    except DEVICE_ERRORS as error:
        return _fail(ops.device_problem(error), EXIT_DEVICE_NOT_FOUND)
    except USER_ERRORS as error:
        return _fail(str(error), EXIT_USER_ERROR)
    print(render(result, args.json))
    return result_exit_code(result)
