# Nord Drum 3P settings

nordwire talks to the Nord over plain MIDI. A few settings on the Nord decide whether it listens. Check them once
before the first run. The MIDI menu opens with SHIFT + the MIDI button (on the 3P it shares a button with BEND;
see your manual if the layout differs).

## Settings to check

| Setting | Set it to | Why |
|---|---|---|
| Global MIDI channel | 10 (factory), or any channel 1-16 | Everything nordwire sends goes on this channel. Put the same number in `channel` in your config. |
| CC receive and send | `CC.Sr` (receive and send) | Without CC receive the Nord ignores parameter edits. Send is needed for `learn`. |
| Program change receive and send | `PC.Sr` | Without PC receive `select_kit` does nothing. |
| Pad notes | factory 60, 62, 64, 65, 67, 69 | `play_pads`, the groove and patterns play these notes. If you changed them, set `pad_notes` to match. |
| Local Control | On for normal playing | Turn it Off only if a sequencer echoes your own pad hits back into the Nord and pads double. |
| Memory Protect | Off when you want to store | With it on, STORE KIT does not save. |

## What the Nord does with nordwire's messages

- **Channel focus.** Most parameters belong to one of the six Nord channels. nordwire focuses a channel with
  CC 70 (channels 1-6 = values 0, 26, 51, 77, 102, 127) before sending its values. This is what the Nord itself
  sends when you press a channel button.
- **Kit select.** Bank select MSB (CC 0) = 0, LSB (CC 32) = bank (A = 0 .. H = 7), then program change =
  kit number - 1. Banks A-H with kits 1-50 each.
- **Values.** nordwire sends the CC value that lands on the display value you wrote, using the Nord's mapping
  `ceil(index * 127 / (positions - 1))`.

## Storing a kit

MIDI only edits the kit that is loaded. To keep it:

1. Make sure Memory Protect is off.
2. Press STORE KIT, choose the slot with the kit dial, press STORE KIT again.

Before applying a kit you want to keep, select the slot you mean to overwrite (`select_kit`), so the edits are
made over that slot's kit and STORE KIT goes to the right place.

## SysEx dumps

Kit and bank dumps are started on the Nord (see the manual's MIDI dump section). nordwire's SysEx `receive`
listens and writes what arrives to a `.syx` file. `send` plays a `.syx` file back to the Nord with a short gap
between messages. What the Nord does with it depends on the dump type (see the manual); nordwire never reports a
kit as stored. Storing to a slot is STORE KIT on the device.
