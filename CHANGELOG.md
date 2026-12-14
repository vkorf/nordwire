# Changelog

## Unreleased

- **Nord Drum 2: first check on hardware (OS 3.00, 2026-12-14).** An ND2 owner recorded CC 46 for all 38 waves
  and CC 24 for the three dist types: both match the table, and `tone wave` and `dist type` are now
  `verified: true`. A kit sent from the web page triggered all six channels, and tone wave, tone decay and mix
  showed on the display as sent. The table is for OS 3.0x only: OS 2.24 has 33 waves in 35 slots (other CC
  values for every wave) and two dist types, noted in `docs/ND2.md`. The echo BPM encoding, measured on
  OS 2.24, is written down in the table's header; nordwire does not send it yet.
- **Nord Drum 2 parameter table (not checked on hardware).** `data/nord_drum_2/params.yaml` from the ND2 manual's
  CC list, with value lists, EQ frequencies and measured wave CC values from the librarian and mosaic projects.
  A kit says `device: nord-drum-2` (a kit without it is a 3P kit, as before); `load_device_params`,
  `kit_schema(params, device)` and `schema/kit.nord-drum-2.schema.json` follow the device. A parameter can carry
  measured `cc_values` and a `send_first` message (the ND2 takes tone pitch only after CC 63). The web player
  reads `device` and sends ND2 kits byte for byte as the Python side does. Guide: `docs/ND2.md`.
- **Library kits play at full volume.** Every kit's loudest pad now sits at `level: 50`, the others lifted by the
  same amount, so the pads keep their balance. Most were 8 to 10 dB below full level, some 16 dB.
  `nordwire.kit.full_volume_levels` does the same for any kit, and a test keeps the library there.
- README: Glama listing and badge in the MCP server section, Glama score badge in the header row.
- README: MCPRush listing and badge in the MCP server section.

## 0.1.1 (2026-12-08)

- **On PyPI.** `uv tool install nordwire` or `pip install nordwire`; kits, schemas and the parameter table come
  with the package.
- **`nordwire mcp`** starts the MCP server, so `uvx nordwire mcp` runs it with no clone.
- **MCP Registry.** Listed as `io.github.vkorf/nordwire` (`server.json`). A pushed version tag publishes to PyPI
  and the registry from GitHub Actions (`.github/workflows/publish.yml`), with no stored tokens.

## 0.1.0 (2026-12-08)

First public release.

- **Kits as text.** YAML kits with display values per Nord channel 1-6 and the kit-wide effects, checked against
  the full Nord Drum 3P parameter table (`data/nord_drum_3p/params.yaml`) and a JSON schema
  (`schema/kit.schema.json`). Apply a kit, select a slot (A1 to H50), set one parameter.
- **Device control.** A `Nord` object with `select_kit`, `apply_kit`, `set_param`, `play_pads`, `play_groove` and
  `panic`; output-only mode when no input port is set; `listen` and `learn` (knob moves back to parameter names
  and display values); SysEx `receive` into `.syx` and `send`.
- **Sequencer.** Pattern JSON with pads 1-6, velocity, probability, micro timing and parameter locks by Nord
  parameter name (`schema/pattern.schema.json`). Plays on its own clock or follows an external MIDI clock;
  `export_midi` writes a standard MIDI file.
- **Audition and balance** (`audio` extra). Record the Nord from any audio input, measure each pad and even them
  out, levels written back into the kit file with its comments kept.
- **Kit variations.** Seeded `mutate`: the same seed gives the same kit.
- **Command line** `nordwire` and **MCP server** `nordwire-mcp` with the same operations.
- **Web kit player** in `web/player/`: hear a kit's preview and send it to the Nord over Web MIDI.
- **Kit library.** 83 kits in 15 styles (industrial, techno, synthpop, jazz, reggae, post-punk, krautrock,
  noise rock, math rock, IDM, drum and bass, footwork, trip-hop, afrobeat, experimental), 60 with a 10 second
  MP3 preview recorded from the drum, and grooves per style in `patterns/`, odd meters included.
- The wheel carries the parameter table, schemas, kits (without previews) and the kit design guide, so an
  installed nordwire works outside a clone.
- MIDI output matches messages captured from a hardware-tested implementation byte for byte
  (`tests/fixtures/rig/`).
- Known gap: which CC values pick a dynamic decay number is not verified yet.
