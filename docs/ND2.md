# Designing a Nord Drum 2 kit

The Nord Drum 2 (the six-channel rack module, OS 3.0x) shares the 3P's ideas (six channels, each a mix of Noise,
Tone and Click) but not its parameters. A 3P kit does not work on an ND2. The table is
`data/nord_drum_2/params.yaml`, the schema `schema/kit.nord-drum-2.schema.json`. Every value is a display value,
the number or name the ND2 shows.

**Partly checked on an ND2.** The CC numbers come from the ND2 manual; the value lists and the measured wave CC
values come from two open-source ND2 projects that agree with each other (librarian and mosaic). An ND2 owner
checked this on a Nord Drum 2 with OS 3.00 (2026-12-14): the Nord sends the table's CC value for all 38 waves
and for the three dist types, a kit sent from the web page triggered all six channels, and tone wave, tone decay
and mix showed on the display as sent (`mix: 18` reads `2.20`: noise 2, tone 20). The other parameters are not
checked yet. If something sounds wrong on your ND2, open an issue.

**OS 3.0x only.** On OS 2.24 the ND2 has 33 waves (no A5, A6, r1, r2, t1) and two dist types, and every wave
has another CC value (A1 is 86 there, 75 on OS 3), so a kit sent to an OS 2.24 unit gets the wrong waves.
Update the Nord to OS 3 first.

## The kit file

```yaml
name: my rumble
device: nord-drum-2   # required: without it a kit is a 3P kit
tempo_bpm: 132
channels:
  1:  # kick
    tone wave: A1
    tone pitch: 33
    level: 50
```

There are no kit-wide values: the ND2 has no reverb, and its echo is per channel. Leave out `kit:`.

## What differs from the 3P

| 3P | ND2 |
|---|---|
| `noise level`, `tone level` | one `mix`: -20 noise only, 0 both full, 20 tone only |
| `reverb amount`, kit `reverb type` | none |
| `delay amount`, kit `delay rate`, `delay feedback` | per channel `echo amount` (0-20, 0 = off) and `echo feedback` (0-20, rep1-rep9 = a fixed number of repeats); echo tempo stays as the loaded kit has it |
| `noise decay mode` E1-E3, L, G | `noise decay type` E, L, G |
| `tone decay mode` | `tone decay type` E, L |
| `tone freq`, `tone dyn filter` | `tone timbre`, `tone timbre env`, `tone timbre decay` |
| `noise dyn filter` -9..9 | `noise filter env` -50..50 |
| 12 click types | 36: n1-n9, P1-P9, PH1-PH9, C1-C9 |
| `dist type` dr, SA, rn | driv, Srr, rin |
| `eq freq` 0-50, `eq gain` -9..9 | `eq freq` in Hz (50 to 12000, the display's steps), `eq gain` -24..24 dB |
| `pan` -9..9 | `pan` -20..20 |
| `mono group` | `mute group` |

ND2 only: `noise attack` (attack time, or the LFO rate), `noise atk mode` (Ad one shot, LFO1-LFO3 for cyclic noise,
CLP1-CLP9 for claps with a short reverb tail), `noise decay lo` and `tone decay lo` (a second decay heard on soft
hits; "off" for one decay), `tone punch` (off, L1-L3 attack, PUP the first cycle an octave up for a kick, Pdn an
octave down).

Waves: A1-A6 analog (A1 the cleanest sine, `tone timbre` has no effect on it), r1-r2 ring mod, t1 T-bridge, F1-F6 FM
(`tone spectra` the modulator, `tone timbre` the FM amount), H1-H7 harmonic resonance, P1-P4 tuned percussion,
d1-d9 drum heads, C1-C3 cymbals. Click is not distorted.

## Starting points

| Sound | Tone | Noise | Click and mix |
|---|---|---|---|
| Kick | A1 or d4, pitch 30-38, decay 15-25 (E), bend amount 15-25, bend time 5-8, punch PUP | off | P1 or P2 at 10-20; `mix` 15-20 |
| Snare | d2 or t1, pitch 52-64, decay 6-12, timbre 20-30 | BP12, freq 28-34, res 2-6, decay 11-16 (E) | n1 or n2 at 10-20; `mix` -5 to 5 |
| Clap | off | bP6 or BP12, freq 30-34, res 6, atk mode CLP3-CLP6, decay 12-15 | n2; `mix` -20 |
| Closed hat | off | HP24, freq 42-44, decay 4-5 (E) | PH2 at 8-10; `mix` -20; `mute group: "on"` with the open hat |
| Open hat | C1, pitch 84 | HP12, freq 38, decay 17 | `mix` -10; `mute group: "on"` |
| Tom | d4, pitch 45-49, decay 22-26, bend 6-12 | LP24 at low freq | P1 at 5-10; `mix` 15 |
| Metal | C2 or F3, pitch 74-81, spectra 58-70, timbre 30-40 | off | `dist type: rin` 10-20, echo amount 6-10 |

## Loudness

Put the loudest pad at `level: 50` and the others below it; each step is about 1 dB. `full_volume_levels` in
`nordwire.kit` does this for any kit.
