"""nordwire-mcp: the Nord Drum 3P for an AI agent, over stdio. The same operations as the nordwire command line.

MIDI only edits the kit loaded on the Nord; STORE KIT on the Nord is what saves it to a slot.
"""

import argparse
from collections.abc import Callable
from functools import wraps
from pathlib import Path

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from nordwire import __version__
from nordwire.cli import (DEFAULT_DUMP_S, DEFAULT_LISTEN_S, DEFAULT_VELOCITY, DEVICE_ERRORS, ROOT, USER_ERRORS,
                          Backends, Operations)
from nordwire.config import load_config
from nordwire.kit import KIT_SCHEMA_JSON
from nordwire.pattern import PATTERN_SCHEMA_JSON
from nordwire.player import DEFAULT_FOLLOW_WAIT_S

KIT_DESIGN_MD = ROOT / "docs" / "KIT_DESIGN.md"

INSTRUCTIONS = "\n".join([
    "nordwire controls a Nord Drum 3P drum synth over MIDI, on its global MIDI channel (10 by default, set in "
    "the config).",
    "It has six pads, one per Nord channel 1-6, each played by a note (60 62 64 65 67 69 by default); every "
    "channel has noise, tone and click parts with eq and dist, and the kit has reverb and delay.",
    "MIDI only edits the kit loaded on the Nord: STORE KIT on the Nord (Memory Protect off) saves it to a slot. "
    "No tool can store a kit; tell the user to press STORE KIT.",
    "Without an input_port in the config the setup is output-only: sending works, but listen, learn and "
    "sysex_receive cannot hear the Nord, and follow_pattern needs a clock_in port.",
    "To design a kit, read the kit schema and KIT_DESIGN resources, write kit YAML, check_kit it, then apply_kit "
    "and audition it.",
])

NO_HARDWARE = "Hardware effect: none, no MIDI is sent."
EDITS_LOADED_KIT = "Nothing is stored in a slot without STORE KIT on the Nord."
KIT_SOURCE = "kit is a kit file path or the kit YAML itself."
PATTERN_SOURCE = "pattern is a pattern JSON file path or the pattern JSON itself."


def reported(operations: Operations, tool: Callable) -> Callable:
    """The tool with library errors turned into tool errors an agent can read and act on."""
    @wraps(tool)
    def run(*args, **kwargs):
        try:
            return tool(*args, **kwargs)
        except DEVICE_ERRORS as error:
            raise ToolError(operations.device_problem(error)) from error
        except USER_ERRORS as error:
            raise ToolError(str(error)) from error
    return run


def build_server(ops: Operations) -> MCPServer:
    server = MCPServer("nordwire", instructions=INSTRUCTIONS, version=__version__)

    def tool(description: str):
        def register(function: Callable) -> Callable:
            server.add_tool(reported(ops, function), description=description)
            return function
        return register

    _add_lookup_tools(tool, ops)
    _add_kit_tools(tool, ops)
    _add_device_tools(tool, ops)
    _add_listen_tools(tool, ops)
    _add_pattern_tools(tool, ops)
    _add_resources(server)
    return server


def _add_lookup_tools(tool, ops: Operations) -> None:
    @tool(f"List the MIDI input and output ports this computer sees. {NO_HARDWARE}")
    def list_ports() -> dict:
        return ops.list_ports()

    @tool("Report the config in use, whether the Nord's output and input ports are found, output-only mode, "
          f"channel, pad notes and whether the audio extra is installed. {NO_HARDWARE}")
    def status() -> dict:
        return ops.status()

    @tool("Search the Nord parameter table by words of a name or by part (noise, tone, click, eq, dist, fx, mix); "
          f"each result has its CC, scope (channel or kit) and allowed display values. {NO_HARDWARE}")
    def find_params(query: str = "") -> dict:
        return ops.find_params(query)

    @tool(f"One Nord parameter by name: CC, scope, what it does and every display value in order. {NO_HARDWARE}")
    def describe_param(name: str) -> dict:
        return ops.describe_param(name)

    @tool(f"JSON schema of the kit file format, with every parameter's allowed display values. {NO_HARDWARE}")
    def kit_schema() -> dict:
        return ops.kit_schema()

    @tool("List the kit library (industrial, techno, synthpop, jazz, reggae): name, style, tempo, file and "
          f"preview. {NO_HARDWARE}")
    def list_kits(style: str | None = None) -> dict:
        return ops.list_kits(style)


def _add_kit_tools(tool, ops: Operations) -> None:
    @tool(f"Read a kit and report its values and problems. {KIT_SOURCE} {NO_HARDWARE}")
    def show_kit(kit: str) -> dict:
        return ops.show_kit(kit)

    @tool("Validate a kit against the parameter table; every problem names the channel and parameter. "
          f"{KIT_SOURCE} {NO_HARDWARE}")
    def check_kit(kit: str) -> dict:
        return ops.check_kits([kit])

    @tool("Make a variation of a kit: every channel parameter of the chosen parts (all when empty) moves by a "
          "seeded random amount 0-1 within its range; the same seed gives the same kit. Returns the new kit YAML "
          f"and writes it to output when given. {KIT_SOURCE} {NO_HARDWARE}")
    def mutate_kit(kit: str, amount: float = 0.2, seed: int = 0, parts: list[str] | None = None,
                   output: str | None = None) -> dict:
        return ops.mutate_kit(kit, amount, seed, parts, output)


def _add_device_tools(tool, ops: Operations) -> None:
    @tool("Load kit slot A1 .. H50 on the Nord (bank select and program change). Hardware effect: the Nord "
          "switches to that stored kit; unsaved edits to the loaded kit are lost.")
    def select_kit(address: str) -> dict:
        return ops.select_kit(address)

    @tool(f"Send every valid value of a kit to the Nord. {KIT_SOURCE} Hardware effect: overwrites the values of "
          f"the kit loaded on the Nord; invalid values are skipped and reported. {EDITS_LOADED_KIT}")
    def apply_kit(kit: str) -> dict:
        return ops.apply_kit(kit)

    @tool("Set one parameter by its display value; channel parameters need channel 1-6, kit parameters none. "
          f"Hardware effect: changes that value on the kit loaded on the Nord. {EDITS_LOADED_KIT}")
    def set_param(name: str, value: str | int, channel: int | None = None) -> dict:
        return ops.set_param(name, value, channel)

    @tool("Hit every pad once, pad 1 to 6, about 0.8 s apart. Hardware effect: the Nord plays its loaded kit; "
          "no value changes.")
    def play_pads(velocity: int = DEFAULT_VELOCITY) -> dict:
        return ops.play_pads(velocity)

    @tool(f"Audition a kit: load its slot when it names one, apply it, and play a two-bar groove on every pad. "
          f"{KIT_SOURCE} With record (a .wav path) the Nord is recorded from the configured audio input meanwhile "
          f"(needs the audio extra). Hardware effect: changes the loaded kit and plays it. {EDITS_LOADED_KIT}")
    def audition(kit: str, record: str | None = None) -> dict:
        return ops.audition(kit, record)

    @tool("Even out a kit file's pads: apply it, hit each pad, measure its loudness from the audio input and move "
          "channel and part levels over a few passes; reports silent pads. With write the new levels go into the "
          "kit file, comments kept. Needs the audio extra. Hardware effect: changes levels on the loaded kit and "
          f"plays every pad. {EDITS_LOADED_KIT}")
    def balance_kit(path: str, write: bool = False) -> dict:
        return ops.balance_kit(path, write)

    @tool("All notes off and all sound off on every MIDI channel of the Nord's port. Hardware effect: silences "
          "the Nord; the kit is unchanged.")
    def panic() -> dict:
        return ops.panic()


def _add_listen_tools(tool, ops: Operations) -> None:
    @tool("Capture what the Nord sends for some seconds (pad hits, knob moves, kit changes) and describe each "
          "event. Needs an input port. Hardware effect: none, nothing is sent; the Nord is only heard.")
    def listen(seconds: float = DEFAULT_LISTEN_S) -> dict:
        return ops.listen(seconds)

    @tool("Read knob moves made on the Nord during some seconds as (channel, parameter, display value); with "
          "output, save them as a kit file. Needs an input port. Hardware effect: none, nothing is sent.")
    def learn(seconds: float = DEFAULT_LISTEN_S, output: str | None = None, name: str = "learned") -> dict:
        return ops.learn(seconds, output, name)

    @tool("Wait for a SysEx dump the user starts on the Nord and save it as a .syx file with a JSON sidecar. "
          "Needs an input port. Hardware effect: none, nothing is sent.")
    def sysex_receive(output: str, seconds: float = DEFAULT_DUMP_S) -> dict:
        return ops.sysex_receive(output, seconds)

    @tool("Send a .syx file to the Nord. Hardware effect: replaces the kit loaded on the Nord with the dump. "
          f"{EDITS_LOADED_KIT}")
    def sysex_send(path: str) -> dict:
        return ops.sysex_send(path)


def _add_pattern_tools(tool, ops: Operations) -> None:
    @tool(f"Play a pattern on the computer's clock. {PATTERN_SOURCE} bpm defaults to the pattern's tempo; "
          "clock_out, a MIDI output, also gets start, clock and stop. Hardware effect: the Nord plays the pads; "
          f"parameter locks change values on the loaded kit. {EDITS_LOADED_KIT}")
    def play_pattern(pattern: str, bpm: float | None = None, repeats: int = 1, seed: int | None = None,
                     clock_out: str | None = None) -> dict:
        return ops.play_pattern(pattern, bpm, repeats, seed, clock_out)

    @tool(f"Play a pattern on the MIDI clock of a drum machine or DAW: waits for its start, 6 clock ticks per "
          f"step, a stop waits for the next start. {PATTERN_SOURCE} clock_in defaults to the config's input_port. "
          "Hardware effect: the Nord plays the pads; parameter locks change values on the loaded kit. "
          f"{EDITS_LOADED_KIT}")
    def follow_pattern(pattern: str, loops: int = 1, clock_in: str | None = None,
                       wait_s: float = DEFAULT_FOLLOW_WAIT_S) -> dict:
        return ops.follow_pattern(pattern, loops, clock_in, wait_s)

    @tool(f"Write a pattern as a standard MIDI file for any DAW. {PATTERN_SOURCE} {NO_HARDWARE}")
    def export_midi(pattern: str, output: str, bpm: float | None = None, repeats: int = 1) -> dict:
        return ops.export_midi(pattern, output, bpm, repeats)


def _add_resources(server: MCPServer) -> None:
    @server.resource("nordwire://schema/kit", name="kit schema", mime_type="application/json",
                     description="JSON schema of the kit YAML format, with every parameter's display values.")
    def kit_schema_resource() -> str:
        return KIT_SCHEMA_JSON.read_text(encoding="utf-8")

    @server.resource("nordwire://schema/pattern", name="pattern schema", mime_type="application/json",
                     description="JSON schema of the pattern format played by play_pattern and follow_pattern.")
    def pattern_schema_resource() -> str:
        return PATTERN_SCHEMA_JSON.read_text(encoding="utf-8")

    @server.resource("nordwire://docs/kit-design", name="KIT_DESIGN", mime_type="text/markdown",
                     description="How the Nord's parameters shape kick, snare, hat, metal and tonal sounds.")
    def kit_design_resource() -> str:
        return KIT_DESIGN_MD.read_text(encoding="utf-8")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="nordwire-mcp", description="MCP server (stdio) for a Nord Drum 3P.")
    parser.add_argument("--config", type=Path, help="config file (default: ./nordwire.yaml, then "
                                                    "~/.config/nordwire/config.yaml)")
    return parser


def main(argv: list[str] | None = None) -> None:
    args = build_parser().parse_args(argv)
    build_server(Operations(load_config(args.config), Backends())).run()
