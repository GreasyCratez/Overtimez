# Overtimez

![Overtimez](docs/screenshots/overtimez.png)

A hybrid 80s rack echo effect for Akai MPC standalone, by GreasyCratez. Modelled on the idea of the Chase Bliss x EAE
Big Time pedal (no brand, artwork or code copied). Stereo in, stereo out. Not a clone: an original reading.

Status: 0.3.0 (2026-12-22): triplets and whole notes for the MPC sync (FEEL on the MIDI page); projects saved with older versions sound the same. Tested on the MPC Key 61 (MPC OS 3.11), 2026-12-22. 0.2.0 (2026-12-22): new 3D face for PEDAL and ALT; same controls in the same places, sound, parameters and Q-Links unchanged (released as part of 0.3.0). 0.1.4 (2026-12-20): BENT page only: the Greasy.wtf mark replaces the old crate logo; sound, parameters and Q-Links unchanged. Tested on the MPC Key 61 (MPC OS 3.11.0.12), 2026-12-20, while still numbered 0.1.3 (only the version number changed after that test). 0.1.3 (2026-12-12): preset-pick fix only. 0.1.2 was tested on the MPC Key 61 (MPC OS 3.10.1.12), 2026-12-10.

## Look

Since 0.2.0 a real 3D unit on a butcher-block desk: a dark slate panel between two solid walnut end cheeks. Six long
fader slots with a Phillips screw above and below, knurled milled-aluminium caps with a glowing stripe (red, violet, cyan, cyan, violet, red). Under them the five option
lists are rows of small lamps with their words (touch a line to pick it) above round metal push buttons; HOLD (ours) is the
fourth button and its ring lights amber. Bottom row: TEMPO and BYPASS footswitches, small trims and icons, a red 7-segment display showing the
preset slot (L / - / r), and our LOOP and preset-slot buttons. ALT and MIDI use the same slate, walnut and silver.
The denim colour lives on only in the BENT page. No maker logo or name appears.

## Controls

* Faders: COLOR (preamp drive; level-matched, so it adds grit, not loudness), TIME, CLUSTER (extra taps), TILT EQ, FEEDBACK, WET. Shift layer (ALT page): TEXTURE,
  RATE, DEPTH, CROSSOVER, DIFFUSE, DRY.
* Buttons as pills: SCALE (Off / Chrom / Harm / Octave), MOTION (Off / Sine / Square / Env), MODE (Mod / Short /
  Long / Loop), VOICING (HiFi / Focus / Warm / Analog), STATE (Digital / Compress / Saturate / Mangle). Alt: SPREAD
  (Off / Wide / Ping), HALF RATE, DIFF TYPE, BOOST 12, AFTER REC (Play / Dub).
* Footswitches: TAP (tap tempo; record / play in Loop; toggles motion in Mod; steps the motion with Step on) and
  BYPASS. HOLD (freeze; delete / overload in some modes), STOP and CLEAR for the loop.
* Presets the pedal way: Preset Left / Live / Right with SAVE L / SAVE R.
* MIDI page: Sync (Free or MPC tempo), Division, Feel (Straight, Triplet or Double the division), Trails, Step, Scale Ignore, Dry Kill, Dry Clean, CC chart.
* Synced times: TIME at 64 is exactly on the beat, and TIME's readout shows the note or time that really plays. SHORT
  holds up to 736 ms and LONG 0.74 to 12.2 s; a note outside the mode's range is halved or doubled until it fits. For a
  1/2 note use LONG with Division 1/2; for a whole note add Feel Double. Triplets: Feel Triplet (1/4 becomes 1/4T).
* LEVEL (ALT page) is the output level and parameter 0.

## Pages

PEDAL, ALT, MIDI, BENT. Q-Links are vertical columns of four on each page.

## BENT (rev GC-39)

Clock, Bit Rot, Starve, Finger, Dropout, Loopback, Diodes and the Bend switch. Bend Off is bit-identical to stock.

## Programs

Init, Nice Delay, Soft Chorus, Slap Double, Sagging Echoes, Bouncy Steps, Starved Flange, Cluster Wash, Crushed
Analog, Crumbling Repeater, Slow Dissolve, Octave Up Echo, Dub Rack, Lo-Fi Half Speed, Phrase Looper, and four bent:
Bent: Underclocked, Bent: Cold Joints, Bent: Loopback Howl, Bent: Rotten Bits.

## MPC Sample Knob FX

Shortname OVERTIMEZ. Knobs: Time, Feedbk, Wet. Shift knobs: Cluster, Color, Tilt.

## CPU and memory

0.65% of one PC core on heavy settings (153x real time); the MPC is slower, expect a few percent. About 16.4 MB per
instance (delay 4.8 MB, loop 11.5 MB).

## Not implemented / guessed

* CC numbers are our own (the pedal's MIDI manual was not available), see `docs/CC-MAP.md`.
* Loop records at the host rate, capped at 60 s at 48 kHz (the pedal records about 3.2 min); not carried over from Long.
* No loop-state read-out (a plugin cannot write its own parameters).
* Loop cluster taps are nearest-sample; diffusion is not modulated.
* Step / Env / scale sequence behaviour is our reading. Balanced I/O and AUX are not modelled.

## Contact

Found a bug? Open an issue here with the plugin version, your MPC model and MPC OS version.
Anything else: [support@greasy.wtf](mailto:support@greasy.wtf). New releases and announcements:
[Discord](https://greasy.wtf/discord). Made something with it? We love being tagged:
[X @GreasyCratez](https://x.com/GreasyCratez) · [Instagram @greasy.wtf](https://instagram.com/greasy.wtf),
or post it in #show-and-tell on [Discord](https://greasy.wtf/discord).
All GreasyCratez plugins: [greasy.wtf/cratez](https://greasy.wtf/cratez).

## Licence

Design notes in `docs/DESIGN.md`. MIT licence.

## Build

```
python tools/build_all.py
```

## Changes

* **0.3.0** (2026-12-22): new FEEL switch on the MIDI page: Straight, Triplet (1/2T to 1/16T) or Double (up to a whole note). With Sync on, TIME now shows the note or time that really plays. Projects, preset slots and automation from older versions are unchanged.
* **0.2.0** (2026-12-22): new 3D face for PEDAL and ALT. Sound and parameters unchanged.
* **0.1.4** (2026-12-20): BENT page: the Greasy.wtf mark replaces the old crate logo. Sound, parameters, Q-Links unchanged.
* **0.1.3** (2026-12-12): picking a preset in the MPC's PRESET menu now moves the knobs on the screen to the preset's values. Before, the sound changed but the knobs kept showing the old settings. Sound and parameters unchanged.
* **0.1.2** (2026-12-10): first public release.
