# Designing a kit

How the Nord Drum 3P's parameters shape a sound, with starting values for common drums and notes per style.
Written for people and for AI agents writing kit YAML. Every value here is a display value, the number or name the
Nord shows; nordwire turns it into MIDI. The full table with ranges is `data/nord_drum_3p/params.yaml`, and
`schema/kit.schema.json` lists every allowed value.

## The kit file

```yaml
# Techno kit: my rumble. Display values per Nord channel 1-6, then kit-wide effects.
name: my rumble
style: techno
slot: E8            # the slot it is meant for (A1 .. H50); optional
tempo_bpm: 132      # for the audition groove; optional
channels:
  1:  # kick: sine with a fast bend, drive
    tone wave: A1
    tone pitch: 33
    level: 40
  2:  # ...
kit:
  reverb type: ha
  delay rate: 46
```

- A channel lists only what it changes. Values left out keep whatever the loaded kit has. To make a kit sound
  the same over any loaded kit, list every channel parameter (the library kits do).
- Comments are kept when nordwire writes values back (balance), so describe each pad in a comment.
- Applying a kit edits the loaded kit. STORE KIT on the Nord keeps it in a slot.

## How a channel makes sound

Each of the six channels mixes three parts, then EQ, distortion, pan, level and the effect sends.

| Part | Parameters | What it does |
|---|---|---|
| Noise | `noise filter type`, `noise filter freq`, `noise filter res`, `noise dyn filter`, `noise decay`, `noise decay mode`, `noise level` | Filtered noise: snares, claps, hats, brushes, washes. L low pass, B band pass, H high pass. Resonance gives a pitched whistle. |
| Tone | `tone wave`, `tone spectra`, `tone freq`, `tone dyn filter`, `tone pitch`, `tone decay`, `tone decay mode`, `tone bend amount`, `tone bend time`, `tone level` | The pitched body. `tone pitch` is a MIDI note number (69 = A440). Bend amount above 0 bends the pitch down from a higher start; bend time is how fast it gets there. |
| Click | `click type`, `click level` | The transient. n noise, P pulse, H high-passed pulse, C chirpy. |
| Mix | `eq freq`, `eq gain`, `dist amount`, `dist type`, `reverb amount`, `delay amount`, `pan`, `level`, `mono group` | `dist type` dr tube drive, SA sample-rate reduction, rn ring mod. Channels with `mono group: "on"` choke each other (closed hat chokes open hat). |

Tone waves by family:

| Family | Waves | Use |
|---|---|---|
| Analog | A1-A6 | Kicks, toms, basses, 808-style tones. A1 is the cleanest sine. |
| T-bridge | t1, t2 | Classic analog drum circuits: clave, rim, snappy bodies. |
| FM | F1-F4 | Bells, glass, metallic tones. `tone spectra` sets the modulator, `tone freq` the amount. |
| Harmonic resonance | H1-H6 | Hollow, pipe-like tones. |
| Drum head | d1-d7 | Acoustic-like skins: kicks, snares, toms. |
| Tuned percussion | P1-P4 | Marimba, woodblock, cowbell-like hits. |
| Cymbal | C1-C3 | Rides, crashes, metal. Raise `tone spectra` for a denser cymbal. |
| Ring mod | r1, r2 | Clangy, inharmonic hits. |

Decay modes: E1-E3 exponential curves, L linear, G gate (noise only), P punch (tone only). The library's hats
use E3 with a short decay; gated snares use G. The `dyn` step is the dynamic decay range; which CC values pick each number is not verified.

## Starting points

| Sound | Tone | Noise | Click and mix |
|---|---|---|---|
| Kick | A1 or d4, pitch 30-38, decay 15-25 (E2), bend amount 15-22, bend time 5-8, level 45-50 | off or L2 at 5 | P1 or P2 at 10-20; `dr` drive 20-50 for industrial |
| Snare | d2 or t1, pitch 52-64, decay 6-12, level 20-50 | B2, freq 28-34, res 2-6, decay 11-16 (E1), level 30-50 | n1 or n2; room or plate reverb 8-16 |
| Clap | low or off | B1 or B2, freq 30-34, res 6-7, decay 12-15 | n2; `SA` for a crushed clap |
| Closed hat | off (or C2 at 10) | H2, freq 42-44, decay 4-5 (E3), level 30-40 | H2 at 8-10; `mono group: "on"` with the open hat |
| Open hat | C1 at 14, pitch 84 | H3, freq 38, decay 17 (E1) | `mono group: "on"` to be choked by the closed hat |
| Ride, crash | C1 or C2, pitch 84-92, spectra 40-55, decay 40-42 | H1, freq 36-40, decay 26-30 | long reverb 12-16 |
| Tom | d4, pitch 45-49, decay 22-26, bend 6-12 | L2 at 6 | P1 or P2 at 5-10 |
| Metal | C2 or F3, pitch 74-81, spectra 58-70 | off | `rn` ring mod 10-20, delay 20-30 |
| Tonal, bell | F-family or P-family, pitch on a scale note | off | reverb and delay to taste; tune pads to the song's key |

## Loudness and mono cables

- Put the loudest pad at `level: 50` and set the others below it. Each `level` step is about 1 dB, so a kit
  whose loudest pad sits at 34 plays 16 dB below full volume. `nordwire.kit.full_volume_levels`
  lifts every channel by the same amount to get there.
- Balance the pads with `balance_kit` (audio extra) instead of by ear: it measures each pad and sets `level` and
  the part levels.
- Waves H6, d1, d3, C3 and r1 are much quieter alone. Add noise or click, or raise `tone level`.
- On a mono cable a pad panned right can nearly vanish. Keep `pan` at 0 for mono, or listen in stereo.
- `eq gain` 0 means the EQ does nothing, whatever `eq freq` says.

## Kit-wide effects

`reverb type` (ti tiled room, r1-r2 room, p1-p4 plate, st stage, ha hall), `reverb color` (negative cuts highs),
`delay rate` (0 = 1.15 s down to 99 = 10 ms) and `delay feedback` (repeats). Each channel's `reverb amount` and
`delay amount` sets how much of it that pad gets.

## Styles

The library in `kits/` has examples of each; listen to the previews first.

- **Industrial.** Distortion on most pads (`dr` drive, `SA` crush), metal from cymbal and ring-mod waves, slow to
  mid tempos, tight rooms or hall for scale.
- **Techno.** A long, low kick with a fast bend, short closed hats, dub delay on a rim or chord stab, hall reverb
  on a rumble pad, little distortion.
- **Synthpop.** Drum-machine models: analog sine kicks, gated noise snares (G decay mode, plate), syndrum toms
  with a long downward bend, bright claps.
- **Jazz.** Drum-head waves, quiet click, brushes from low-passed noise with long decay, a ride from C1 with
  a long tail, panned like a real kit, room reverb.
- **Reggae.** Round kicks, rim shots into long delay (high feedback), spring-like plates, toms and sirens for
  dub, slow tempos with space.

## Writing a kit with an agent

Give the agent `schema/kit.schema.json`, this file and one library kit in the target style. Ask for a full kit
(every channel parameter), validate it with `nordwire.kit.validate`, apply it, listen, and balance it. Store the
keeper with STORE KIT on the Nord.
