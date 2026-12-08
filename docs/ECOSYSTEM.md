# nordwire and trigwire

nordwire covers the Nord Drum 3P. [trigwire](https://github.com/vkorf/trigwire) covers Elektron instruments (the
Syntakt today). They share a style (YAML kits, JSON patterns, a Python library, a CLI and an MCP server each) and
work side by side: neither needs the other.

## Both MCP servers in one agent

An MCP client can run several servers at once. Add both, and one agent can shape the Syntakt and the Nord in the
same conversation: build a Nord kit, write a Syntakt pattern that plays it, and balance the two.

The nordwire MCP server (`nordwire-mcp`) is planned for the next release; this is the configuration it will
use. In a client that reads an `mcpServers` map (for example a project `.mcp.json`):

```json
{
  "mcpServers": {
    "trigwire": {
      "command": "uv",
      "args": ["run", "--directory", "/path/to/trigwire", "trigwire-mcp"]
    },
    "nordwire": {
      "command": "uv",
      "args": ["run", "--directory", "/path/to/nordwire", "nordwire-mcp"]
    }
  }
}
```

Each server opens only its own ports, so they do not fight over MIDI. On Windows, where a port can be open in
one program at a time, give each server its own interface.

Things an agent can do with both:

- Design a Nord kit for a style from [KIT_DESIGN.md](KIT_DESIGN.md), apply it and play the audition groove.
- Write a Syntakt pattern with trigwire and a matching Nord pattern with nordwire, then follow the Syntakt's
  clock with nordwire so both play in time.
- Record the Nord, balance the kit, and tell you to press STORE KIT on the Nord when it is right.

## A Syntakt MIDI track playing the Nord

Without a computer in the loop, the Syntakt's sequencer can play the Nord directly over DIN MIDI:

1. Cable: Syntakt MIDI OUT to the Nord's MIDI IN.
2. On the Syntakt, set a track to the MIDI machine and its channel (CHAN) to the Nord's global channel
   (factory 10). The track's channel is a different setting from the Syntakt's auto channel.
3. Place trigs with notes 60, 62, 64, 65, 67 and 69 for pads 1-6 (the Nord's factory pad notes).
4. Check the Syntakt's MIDI port configuration sends to the DIN port (SETTINGS > MIDI CONFIG > PORT CONFIG).

To get the Nord's audio into the Syntakt's mix, wire the Nord's output to the Syntakt's external input and raise
that input's level in the mixer (it is stored per pattern on the Syntakt). With EXTERNAL IN set to stereo, a mono
cable lands on one side only; set it to mono.

With the computer in the loop instead, nordwire's follow mode does the same job: the Syntakt sends clock and
start, nordwire plays a Nord pattern on its clock (6 ticks per step), and a stop resets it to the first step.
That keeps Nord parts as JSON files you can edit, export to MIDI and share.

## Where each piece lives

| Job | Tool |
|---|---|
| Nord Drum 3P kits, patterns, audition, balance | nordwire |
| Syntakt parameters, patterns, kits, clock | trigwire |
| Your own studio routing, recordings and songs | your own scripts on top of both |
