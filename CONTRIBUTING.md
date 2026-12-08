# Contributing

Bug reports, parameter fixes, kits, patterns and code are all welcome.

## Dev setup

You need Python 3.12 or newer and [uv](https://docs.astral.sh/uv/).

```sh
git clone https://github.com/vkorf/nordwire.git
cd nordwire
uv sync
uv run pytest -q
```

The dev group includes numpy and soundfile, so the audio tests run with synthetic signals. sounddevice is not
needed for tests.

## Testing without hardware

No test opens a real MIDI or audio port or sends anything to a Nord. `tests/conftest.py` makes mido's port
functions fail if anything calls them. Code that talks MIDI takes a `MidiIO`; tests pass `FakeIO` from
[tests/fake_io.py](tests/fake_io.py), which records what was sent per port and replays queued input:

```python
from fake_io import FakeIO
from nordwire.kit import kit_messages, load_kit
from nordwire.midi_io import open_output


def test_applying_a_kit_focuses_channel_1_first(params):
    io = FakeIO(["Nord Drum 3P MIDI"])
    port = open_output(io, "nord")
    for message in kit_messages(load_kit("kits/industrial/crushed-909.yaml"), params, channel=10):
        port.send(message)
    assert (port.sent[0].control, port.sent[0].value) == (70, 0)
```

Rules:

- No test reaches hardware. Use the fakes for new features too; recording and playing audio are injected.
- One behaviour per test, with a name that says what it checks.
- A bug fix starts with a test that fails without the fix.
- Timing code takes an injectable sleep or clock, so tests run instantly.
- Golden fixtures in `tests/fixtures/rig/` are the MIDI a hardware-tested implementation produced. Changes must
  keep them byte for byte.

To check a change on a real Nord, follow [docs/VERIFY.md](docs/VERIFY.md) and note what you saw in the pull
request.

## Code layout

| Module | Job |
|---|---|
| `config.py` | settings: ports, channel, pad notes, tempo, audio input |
| `messages.py` | MIDI message builders, channels 1-16 |
| `midi_io.py` | the only module that opens MIDI ports (`MidiIO`, `MidoIO`, `find_port`) |
| `params.py` | the parameter table, display value to CC mapping, kit addresses |
| `kit.py` | kit files: load, validate, save, apply and select messages, comment-keeping edits |
| `groove.py` | the audition groove |
| `device.py`, `listen.py`, `sysex.py` | the `Nord` object, listen and learn, SysEx dumps |
| `audio.py`, `balance.py` | recording and kit balance (only these import the `audio` extra) |
| `pattern.py`, `player.py`, `midifile.py`, `mutate.py` | patterns, playing and following, MIDI export, kit variations |

Style: small functions with names that need no comment, typed records, command-query separation, imports at the
top of the module, no new runtime dependencies without a good reason.

## Parameters

The parameter table is `data/nord_drum_3p/params.yaml`. After editing it, regenerate the derived files and run
the tests:

```sh
uv run python scripts/export_params.py
uv run pytest -q
```

Set `verified: true` on a parameter only after checking it on a Nord, and say how in the pull request.

## Kits

A kit goes in `kits/<style>/<slug>.yaml` (styles: industrial, techno, synthpop, jazz, reggae), with a `style`
field matching its folder and a comment per channel describing the pad. An optional preview goes next to it as
`<slug>.mp3`: about 10 seconds of the audition groove, mono, 96 kbit/s:

```sh
ffmpeg -i take.wav -map_metadata -1 -ac 1 -codec:a libmp3lame -b:a 96k kits/<style>/<slug>.mp3
```

Then rebuild the index; the tests check it matches the files:

```sh
uv run python scripts/build_kit_index.py
uv run pytest -q tests/test_kit_library.py
```

Kits and docs stay generic: no personal names, home paths or studio-specific gear in names or comments.

## Writing

English, plain and direct. No em dashes. Never write that MIDI stores a kit: STORE KIT on the Nord does.
