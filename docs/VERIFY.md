# Hardware checklist

The test suite never touches hardware. This checklist confirms nordwire works with your Nord Drum 3P and your
wiring. Work top to bottom; each step needs the ones before it. Note what you saw (date, Nord OS version, wiring)
when you report a problem or open a pull request.

## Before you start

- [ ] The Nord's MIDI menu is set as in [SETTINGS.md](SETTINGS.md): global channel, `CC.Sr`, `PC.Sr`.
- [ ] Your config names the output port (and the input port, if a cable comes back from the Nord).
- [ ] The Nord's audio goes somewhere you can hear it. For recording and balance, into an audio input your
      computer sees, on one channel.

## Output (every wiring)

- [ ] **Pads.** `play_pads` plays all six pads, in order, on the Nord. Nothing heard: check the global channel,
      the cable direction (computer OUT to Nord IN), and, through a MIDI THRU, that the device forwards USB MIDI
      to that DIN port.
- [ ] **Kit select.** `select_kit("E1")` shows E1 on the Nord's display. Try a slot in another bank (for
      example `B3`) to confirm bank select.
- [ ] **Apply a kit.** Select a slot you do not mind editing, then `apply_kit` with
      `kits/industrial/crushed-909.yaml`. It reports how many values it applied and no problems, and the kit
      sounds like its preview (`kits/industrial/crushed-909.mp3`).
- [ ] **Display values land.** After applying, press a channel button and compare a few values on the Nord's
      display (tone pitch, noise decay, level) with the kit file.
- [ ] **One parameter.** `set_param` with `reverb amount` 40 on channel 2: the snare gets a long tail.
- [ ] **Audition groove.** `play_groove` plays a two-bar groove on all six pads at the kit's tempo.
- [ ] **Pattern.** Play an example from `patterns/` on the computer's clock. Stopping it leaves no hanging notes.
- [ ] **Follow.** With a drum machine or DAW sending MIDI clock to the computer, follow a pattern: it waits for
      start, plays in time, and a stop resets it to the first step.
- [ ] **Panic.** `panic` silences every note.
- [ ] **Store.** Press STORE KIT on the Nord to keep an applied kit; select another kit and come back to check it
      held. (nordwire cannot do this step: MIDI never stores.)

## Input (only with a cable from the Nord's MIDI OUT)

- [ ] **Listen.** Run `listen` for 5 seconds while you hit pads and turn a knob. You see the pad notes on the
      global channel and the knob's CC.
- [ ] **Learn.** Run `learn` while you press a channel button and turn a few knobs. The result names the Nord
      channel, the parameter and the display value you see on the Nord.
- [ ] **SysEx receive.** Start a kit dump on the Nord during `receive`. A `.syx` file and a JSON sidecar
      (date, size, message count) appear.
- [ ] **SysEx send.** `send` that file back. The Nord takes it without an error on its display.

## Audio (needs the `audio` extra)

- [ ] **Record.** An audition with recording on writes a WAV where the Nord is clearly above the noise floor and
      not clipping. Clipping: lower the input gain or the Nord's master level.
- [ ] **Balance.** `balance_kit` on a kit reports a loudness per pad, names any silent pad, and writes new
      levels into the kit file with its comments kept. Played again, the pads sound even.

## Known findings

- On a mono cable (one output into one input), a channel panned right (pan 4 or more) can drop about 25 dB
  below the same channel at pan 0, and balance then reports it as silent. Many library kits pan their pads for
  stereo; on a mono cable set `pan` to 0 or use both outputs.
- Some tone waves are much quieter on their own (H6, d1, d3, C3, r1). Pair them with noise or raise the level.
- The order of the tone waves on the display is not verified against the parameter table yet; report what your
  Nord shows.
- Which CC values pick a dynamic decay number is not verified; the `dyn` step stands for the whole range.
