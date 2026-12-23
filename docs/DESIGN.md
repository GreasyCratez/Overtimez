# Overtimez design notes

Overtimez is an original GreasyCratez effect modelled on the idea of a hybrid 1980s rack echo with a modern control
set (the Chase Bliss x EAE Big Time pedal). No text, artwork or code was copied; the skin carries no brand or logo of
that pedal.

## Sources and our reading

* The pedal's public manual (equipboard-hosted PDF, saved as `briefs/Overtimez-ref/manual.pdf`, text in `manual.txt`):
  six faders and their shift layer, five buttons and their shift layer, four modes (Mod 3-46 ms, Short 46-736 ms, Long
  736 ms-12.2 s, Loop), four voicings, four feedback states, two footswitches, ten presets, options menu. Everything
  numeric we state about the pedal comes from there. The manual gives no filter curves, saturation laws or loop
  rules; all of those are our reading, tuned by measurement and ear.
* The pedal's MIDI manual returned 404. The CC numbers are our own assignment (see CC-MAP.md).
* Our reading: voicings are biquad chains (HiFi flat; Focus band-limited; Warm rolled off with soft saturation; Analog
  dark with hiss and wobble). States act on the feedback path (Digital bit/rate crush, Compress sidechain gain,
  Saturate biased tanh, Mangle misbias plus dead zone). Cluster is three extra taps at fractions of the delay time.
  Step, Env and the scale sequences are interpreted, not specified.

## Engine (`src/overtimez_engine.h`)

Per channel: preamp (COLOR, +12 dB option; level-matched since 0.1.2: dry and wet are both divided by the preamp gain,
so it only adds saturation and WET's dB readout is the echo level against the input) -> delay write -> float delay line (12.2 s at 48 kHz, Hermite read,
control rate every 16 samples) -> voicing -> tilt EQ (one-pole split, 18 dB cut) -> diffusion (4 allpass) -> cluster
taps -> state limiter in the loop -> DC block -> feedback and output. Hold recirculates the read at unity. LOOP mode
uses a separate int16 stereo buffer (60 s at 48 kHz), states Empty / Rec / Play / Dub / Stopped; TIME is playback
speed; a 4 ms fade at the ends keeps the wrap click-free. Scale quantisation (Chrom, Harm, Oct) turns motion into
pitched steps. Tap tempo sets a delay and TIME then moves relative to it; SYNC MPC uses 60/bpm x division x feel
(FEEL: Straight 1, Triplet 2/3, Double 2), folded by octaves into the mode's range.
Memory is about 16.4 MB per instance.

## Pages and Q-Link banks

Four pages: PEDAL, ALT (shift layer), MIDI (sync, options, CC chart), BENT. Q-Links are vertical columns of four.
Six faders do not divide into sets of four, so the banks are fader and button groups: bank 1 Color/Time/Cluster/Tilt,
bank 2 Feedback/Wet/Voicing/State, bank 3 Scale/Motion/Mode/Hold, bank 4 Tap/Bypass/Stop/Clear. Choice lists are drawn
pills, never menus. Footswitches are latching touch buttons (Tap, Stop, Clear are momentary). Presets: Preset Left /
Live / Right with SAVE L / SAVE R, the pedal way.

## Parameter order

Level; the six faders; the five buttons; Tap, On, Hold, Stop, Clear; the shift faders; shift buttons; options; Sync and
Division; Preset and the two saves; then the 8 BENT parameters (46 in 0.1.x); then Feel (0.3.0, index 46). Permanent once
released. **Division's six choices are frozen too:** automation and the preset slots store 0..1, so a longer list would
move 1/4 to another note. That is why triplets and 1/1 are the separate Feel parameter. A state with fewer parameters
loads the missing ones at their defaults. `tests/state_0_1_4.h` is a real 0.1.4 project that the tests load.

## BENT (rev GC-39)

Denim mask and a punch-clock mascot. Bend Off is bit-identical to stock (tested in all four modes). Bends:
Clock (sample hold on the converter clock), Bit Rot (random bit flips in the delay words), Starve (low supply: clip
ceiling and dead zone), Finger (hum and wander from touching the net), Dropout (random loop cuts), Loopback (wet fed
back to the input), Diodes (Si / Ge / LED limiter knee). Each has its own random generator and is gated on Bend.

## Not modelled

Balanced I/O, AUX; loop capped at 60 s at 48 kHz (pedal about 3.2 min); loop recorded at the host rate; no loop-state
read-out because a plugin never writes its own parameters.

## 3D face (0.2.0)

PEDAL and ALT are one Blender-rendered unit with two prints: `tools/face3d.py` (artwork and hardware in the flat page's
own positions), `tools/stomp3d/` (the house kit) and the checked-in bakes `tools/chassis/` and `tools/chassis_alt/`.
Re-bake with `python tools/stomp3d/bake.py` and `python tools/stomp3d/bake.py --page=alt`; the normal build needs no
Blender. The six faders keep their 64 frames: one neutral cap per line colour is rendered on the fader nearest the
middle, its shadow kept as see-through black, and slid along the slot, so three strips serve all twelve faders. Cap,
print and windows are ray-cast with the caps at the top, middle and bottom: nothing is hidden at any setting. Lamps,
keys, the HOLD ring and the BYPASS jewel are cut from lit renders. The shift-layer names are now 17.5 px, not 10 or 11.
MIDI and BENT are unchanged flat pages.
