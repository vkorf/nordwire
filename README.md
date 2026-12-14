<p align="center">
  <img src="assets/banner.png" alt="nordwire: the Nord Drum 3P, from code" width="100%">
</p>

<p align="center">
  <a href="https://nordwire.korf.us"><img alt="site" src="https://img.shields.io/badge/site-nordwire.korf.us-ff0000?style=flat-square&labelColor=141414"></a>
  <img alt="python" src="https://img.shields.io/badge/python-3.12%20%7C%203.13-ffffe0?style=flat-square&labelColor=141414">
  <img alt="MCP" src="https://img.shields.io/badge/MCP-server-0a5cff?style=flat-square&labelColor=141414">
  <img alt="kits" src="https://img.shields.io/badge/kits-83-ffe600?style=flat-square&labelColor=141414">
  <img alt="license" src="https://img.shields.io/badge/license-MIT-ffffe0?style=flat-square&labelColor=141414">
  <a href="https://glama.ai/mcp/servers/vkorf/nordwire"><img alt="nordwire MCP server on Glama" src="https://glama.ai/mcp/servers/vkorf/nordwire/badges/score.svg"></a>
</p>

<p align="center"><b>The Nord Drum 3P, from code.</b></p>

<!-- mcp-name: io.github.vkorf/nordwire -->

**nordwire** is open source control for the Nord Drum 3P over MIDI: kits as text files, a sequencer for a drum
synth that has none, audition and pad balance by measured loudness, and a library of 83 kits in 15 styles, from techno and jazz to math rock and footwork.
Three ways in:

| | |
|---|---|
| 🐍 **Python library** | `import nordwire` and script the drum |
| ⌨️ **Command line** | `nordwire apply kits/industrial/crushed-909.yaml` |
| 🤖 **MCP server** | `nordwire-mcp` lets an AI assistant design, apply and audition kits with you |

It runs on macOS, Linux and Windows. Hear the kits and send them to the drum from the browser at
[nordwire.korf.us](https://nordwire.korf.us).

<p align="center">
  <img src="assets/how-it-works.png" alt="An AI assistant, the shell or Python talk to nordwire; nordwire sends MIDI to the Nord Drum 3P and hears MIDI and audio back" width="100%">
</p>

### Thirty seconds of it

```sh
uv run nordwire kits --style techno                       # browse the kit library
uv run nordwire select E1                                 # the slot you want to overwrite
uv run nordwire audition kits/industrial/crushed-909.yaml # send the kit, play a groove on it
uv run nordwire kit mutate kits/techno/dub-techno.yaml --amount 0.2 --seed 7 -o my-kit.yaml
```

Happy with what you hear? Press STORE KIT on the Nord. MIDI only edits the loaded kit.

## What it does

- **Kits as text.** A kit is a YAML file with display values per Nord channel 1-6 (the numbers and names the
  Nord's display shows) plus the kit-wide effects. Files are checked against the full parameter table before
  anything is sent: an unknown name or a value out of range is an error naming the channel and the parameter.
  A JSON schema (`schema/kit.schema.json`) lets an agent write kits too.
- **Device control** (`nordwire.device`). A `Nord` object selects a kit slot (`select_kit`, banks A-H, kits
  1-50), applies a kit over the loaded one (`apply_kit`), sets one parameter (`set_param`), plays pads
  (`play_pads`), plays the audition groove (`play_groove`) and stops every note (`panic`).
- **Listen and learn** (`nordwire.listen`). `listen` shows what the Nord sends for a few seconds (pad notes,
  knob moves). `learn` turns knob moves back into parameter names and display values and can build a kit from
  them.
- **SysEx** (`nordwire.sysex`). `receive` writes a dump you start on the Nord into a `.syx` file with a JSON
  sidecar; `send` sends a `.syx` file back.
- **Audition and balance** (`nordwire.audio`, `nordwire.balance`, optional `audio` extra). Record the Nord from
  any audio input, measure each pad's loudness (`hit_loudness`) and even the pads out (`balance_kit`), writing
  the new levels back into the kit file with its comments kept.
- **Sequencer** (`nordwire.pattern`, `nordwire.player`, `nordwire.midifile`). Patterns in JSON (pads 1-6,
  velocity, length, probability, micro timing, parameter locks by Nord parameter name). Play them on the
  computer's clock, or follow an external MIDI clock from a drum machine or DAW. `export_midi` writes a
  standard MIDI file for any DAW. Example grooves live in `patterns/<style>/`.
- **Kit variations** (`nordwire.mutate`). `mutate` makes a new kit from an existing one, each parameter moved by
  a seeded random amount within its range. The same seed gives the same kit.
- **Kit library.** `kits/<style>/` holds 83 kits in 15 styles, 60 of them with a 10 second MP3 preview.
  `kits/index.json` lists them.

## What it does not do

- **It does not store kits.** MIDI only edits the kit loaded on the Nord. To keep a kit in a slot, press
  STORE KIT on the Nord (with Memory Protect off).
- **It does not read the Nord's current values.** `learn` hears only the knobs you turn while it listens, and a
  SysEx dump is kept as an opaque file, not decoded into a kit.
- **No firmware, samples or GUI editor.** The Nord Drum 3P is covered in full. For the Nord Drum 2 there is a
  parameter table and kit format (`device: nord-drum-2`, see [docs/ND2.md](docs/ND2.md)) that the web player can
  send; waves, dist type and one sent kit are checked on an ND2 with OS 3.00, the rest is not, and the CLI and
  MCP server still speak 3P only. No Nord Drum 1.
- **No listening without an input cable.** In output-only mode `listen`, `learn` and SysEx `receive` stop with
  a clear error.

## Kit library

`kits/<style>/` holds 83 kits in 15 styles: industrial, techno, synthpop, jazz, reggae, post-punk, krautrock,
noise rock, math rock, IDM, drum and bass, footwork, trip-hop, afrobeat and experimental (free improv, gamelan
metal, ambient percussion). Many styles come with grooves in `patterns/<style>/`, odd meters included. 60 kits
have a 10 second MP3 preview recorded from the drum; [nordwire.korf.us](https://nordwire.korf.us) plays those and sends any of them to
your Nord over Web MIDI (Chrome or Edge). `kits/index.json` lists them all, and
[docs/KIT_DESIGN.md](docs/KIT_DESIGN.md) explains how to build your own.

## Install

You need Python 3.12 or newer and [uv](https://docs.astral.sh/uv/).

From PyPI, as a command (the parameter table, schemas and every kit come with it; the MP3 previews do not):

```sh
uv tool install nordwire          # or: pip install nordwire
nordwire kits --style techno
```

Or clone it, for the previews, the patterns and the tests:

```sh
git clone https://github.com/vkorf/nordwire.git
cd nordwire
uv sync
```

For recording and balance, add the audio extra (numpy, sounddevice, soundfile):

```sh
uv sync --extra audio
```

With pip, in a virtual environment: `pip install -e .` or `pip install -e ".[audio]"`. Install from the clone:
the parameter table, schema and kits live next to the source.

On Linux, `python-rtmidi` uses ALSA; you may need the ALSA development package (for example `libasound2-dev`).
On Windows, a MIDI port can be open in only one program at a time.

## Wiring

The Nord Drum 3P has 5-pin DIN MIDI IN and OUT, no USB. Two ways to reach it:

1. **A USB-MIDI adapter.** Adapter OUT to the Nord's MIDI IN, the Nord's MIDI OUT to adapter IN. Both
   directions work: control, listen, learn and SysEx.
2. **Through another device's MIDI THRU.** If the computer already talks to a looper, a drum machine or an
   interface with DIN MIDI OUT or THRU, chain the Nord's MIDI IN from there. Check that the device passes
   messages from its USB input to that DIN port; many pass only their own messages or need a setting. Nothing
   comes back from the Nord on this path, so nordwire runs in output-only mode.

**Output-only mode** is on whenever `input_port` is not set. Selecting kits, applying kits, playing pads,
patterns, the groove and SysEx `send` work; `listen`, `learn` and SysEx `receive` need an input port.

Set up the Nord's MIDI menu first (global channel, CC and program change receive): see
[docs/SETTINGS.md](docs/SETTINGS.md).

## Configure

Copy [config.example.yaml](config.example.yaml) to `./nordwire.yaml` or `~/.config/nordwire/config.yaml`.
Every key is optional:

| Key | Default | Meaning |
|---|---|---|
| `output_port` | none | part of the MIDI output name that reaches the Nord (required to send) |
| `input_port` | none | part of the MIDI input name the Nord sends to; none means output-only |
| `channel` | 10 | the Nord's global MIDI channel |
| `pad_notes` | 60 62 64 65 67 69 | the note each pad plays, pad 1 to 6 |
| `tempo_bpm` | 120 | tempo when a kit or pattern gives none |
| `audio` | system default | input device, channel count, rate and the channel carrying the Nord |

To see the port names your computer uses:

```sh
uv run python -c "import mido; print(mido.get_output_names(), mido.get_input_names())"
```

## Command line

Every command reads the config (`--config FILE`, else `./nordwire.yaml`, else `~/.config/nordwire/config.yaml`)
and prints readable text, or JSON with `--json` (put global options before the command):

```sh
uv run nordwire --json status
uv run nordwire kit check kits/jazz/*.yaml
```

| Command | What it does |
|---|---|
| `ports` | list the MIDI ports this computer sees |
| `status` | config in use, whether the Nord's ports are found, output-only mode, audio extra |
| `params [query]` | search the parameter table by words of a name or by part (noise, tone, click, eq, dist, fx, mix) |
| `param <name>` | one parameter: CC, scope and every display value |
| `schema` | JSON schema of the kit file format |
| `kits [--style S]` | list the kit library |
| `kit show <file>` | print a kit and its problems |
| `kit check <file...>` | validate kits; exits 1 when one has a problem |
| `kit mutate <file> --amount A --seed N [--parts P...] [-o out]` | a seeded random variation of a kit |
| `select <A1..H50>` | load a kit slot on the Nord |
| `apply <file>` | send every value of a kit to the loaded kit |
| `set [--channel N] <param> <value>` | set one parameter by its display value |
| `pads` | hit every pad once |
| `audition <file> [--record out.wav]` | load and apply a kit, play the audition groove, optionally record it |
| `balance <file> [--write]` | even out the pads by measured loudness, optionally write the levels into the file |
| `listen [--seconds S]` | show what the Nord sends |
| `learn [--seconds S] [-o kit.yaml]` | read knob moves on the Nord as kit values |
| `play <pattern> [--clock-out PORT]` | play a pattern on the computer's clock |
| `follow <pattern> [--loops N]` | play a pattern on the MIDI clock of a drum machine or DAW |
| `export-midi <pattern> -o out.mid` | write a pattern as a standard MIDI file |
| `dump -o file.syx [--seconds S]` | receive a SysEx dump started on the Nord |
| `load <file.syx>` | send a `.syx` file to the Nord |
| `panic` | all notes off and all sound off |

`apply`, `audition`, `play` and `follow` also take the kit YAML or pattern JSON itself instead of a file path.
Nothing is stored in a slot: press STORE KIT on the Nord to keep the loaded kit.

Exit codes: 0 ok, 1 a problem with the input (the message says what), 2 the Nord's MIDI port was not found (the
message lists the ports this computer sees). `audition --record` and `balance` need the audio extra
(`uv sync --extra audio`) and say so when it is missing. `listen`, `learn` and `dump` need an `input_port`.

## MCP server

`nordwire mcp` (also installed as `nordwire-mcp`) is a stdio MCP server with the same operations as the command
line, so an AI agent can design, apply and audition kits. It takes the same `--config FILE` option. It is listed
in the [MCP Registry](https://registry.modelcontextprotocol.io) as `io.github.vkorf/nordwire`.

### Claude Code

Straight from PyPI, no clone:

```sh
claude mcp add nordwire -- uvx nordwire mcp
```

From a clone, in the repository folder:

```sh
claude mcp add nordwire -- uv --directory "$PWD" run nordwire-mcp
```

### Claude Desktop

Add this to `claude_desktop_config.json` (Settings, Developer, Edit Config) and restart the app:

```json
{
  "mcpServers": {
    "nordwire": {
      "command": "uvx",
      "args": ["nordwire", "mcp"]
    }
  }
}
```

From a clone instead: `"command": "uv"`, `"args": ["--directory", "/path/to/nordwire", "run", "nordwire-mcp"]`.

If the app cannot find `uvx` or `uv`, put its full path in `command` (`which uv` on macOS and Linux, `where uv` on
Windows).

### Glama

nordwire is listed on [Glama](https://glama.ai/mcp/servers/vkorf/nordwire). There you can browse its tools and quality
score, and try the server online with the [MCP Inspector](https://glama.ai/mcp/inspector).

[![nordwire MCP server](https://glama.ai/mcp/servers/vkorf/nordwire/badges/card.svg)](https://glama.ai/mcp/servers/vkorf/nordwire)

### MCPRush

nordwire is also listed on [MCPRush](https://mcprush.com/to/nordwire-mcp?ref=badge).

[![nordwire MCP server on MCPRush](https://mcprush.com/badge/nordwire-mcp/card.svg)](https://mcprush.com/to/nordwire-mcp?ref=badge)

### Other MCP clients

Any client that launches stdio servers works: `uvx nordwire mcp`, `uv --directory /path/to/nordwire run nordwire-mcp`, or the
`nordwire-mcp` executable inside the virtual environment when you installed with pip.

Tools: `list_ports`, `status`, `find_params`, `describe_param`, `kit_schema`, `list_kits`, `show_kit`,
`check_kit`, `select_kit`, `apply_kit`, `set_param`, `mutate_kit`, `play_pads`, `audition`, `balance_kit`,
`listen`, `learn`, `play_pattern`, `follow_pattern`, `export_midi`, `sysex_receive`, `sysex_send`, `panic`.
Each tool's description says what it does to the Nord. Resources: the kit schema (`nordwire://schema/kit`), the
pattern schema (`nordwire://schema/pattern`) and [docs/KIT_DESIGN.md](docs/KIT_DESIGN.md)
(`nordwire://docs/kit-design`). Pass `--config FILE` in `args` to use a specific config.

## Python

Check a kit from the library without any hardware:

```python
from nordwire.kit import load_kit, validate
from nordwire.params import load_params

kit = load_kit("kits/industrial/crushed-909.yaml")
print(validate(kit, load_params()))   # [] means every value is in range
```

With the Nord connected and configured:

```python
from nordwire.config import load_config
from nordwire.device import Nord
from nordwire.kit import load_kit
from nordwire.midi_io import MidoIO

nord = Nord(load_config(), MidoIO())
nord.select_kit("E1")                                   # load the slot you want to overwrite
nord.apply_kit(load_kit("kits/industrial/crushed-909.yaml"))
nord.play_groove()                                      # hear the kit
# Happy with it? Press STORE KIT on the Nord to keep it in E1.
```

Then try the other kits in `kits/`, a pattern from `patterns/`, or `mutate` for a variation. To design your own
kit, start from [docs/KIT_DESIGN.md](docs/KIT_DESIGN.md).

## Docs

- [docs/SETTINGS.md](docs/SETTINGS.md): Nord settings nordwire relies on.
- [docs/VERIFY.md](docs/VERIFY.md): a hardware checklist to confirm your setup works.
- [docs/KIT_DESIGN.md](docs/KIT_DESIGN.md): how the parameters shape a sound, and how to build a kit in a style.
- [docs/ND2.md](docs/ND2.md): Nord Drum 2 kits, and how they differ from 3P kits.
- [docs/ECOSYSTEM.md](docs/ECOSYSTEM.md): nordwire with trigwire (Elektron Syntakt) and an AI agent.

## Hardware verification

The test suite never touches hardware; MIDI output is checked byte for byte against messages captured from a
real Nord Drum 3P. To confirm your own setup, work through [docs/VERIFY.md](docs/VERIFY.md).

## Works with

[trigwire](https://github.com/vkorf/trigwire) does the same for Elektron boxes (Syntakt first). Both MCP servers
in one assistant give it a drum machine and a drum synth to play together: see
[docs/ECOSYSTEM.md](docs/ECOSYSTEM.md).

## Contributing

Kits, patterns, parameter fixes and hardware reports are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md) and
[CHANGELOG.md](CHANGELOG.md).

## License

MIT, see [LICENSE](LICENSE). nordwire is an independent project, not made or endorsed by Clavia DMI AB.
"Nord" is a trademark of Clavia.
