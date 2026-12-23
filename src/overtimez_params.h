// overtimez_params.h - Overtimez parameter list.
//
// SPDX-License-Identifier: MIT
//
// PARAMETER ORDER IS FROZEN once released (saved projects, the skin, Q-Links and the MPC Sample knob mapping depend
// on it). Only ever append.
//
// The faders hold 0..127. The pedal's MIDI manual is not public, so kCC is OUR OWN assignment (docs/CC-MAP.md); it is
// drawn on the MIDI page. -1 = plugin only.

#pragma once

namespace ovt {

enum P
{
    kLevel,                                        // output level (plugin only); parameter 0, nudged by the host
    // --- the six faders of the face, in panel order ----------------------------------------------------------------
    kColor, kTime, kCluster, kTilt, kFeedback, kWet,
    // --- the five buttons of the face --------------------------------------------------------------------------------
    kScale, kMotion, kMode, kVoicing, kState,
    // --- footswitches and the touch buttons that stand for their hold gestures -----------------------------------
    kTap,        // left footswitch: tap tempo / record-play (Loop) / motion on-off (Mod)       momentary
    kOn,         // right footswitch: bypass                                                      latching
    kHold,       // right footswitch held: infinite hold (Short / Long) or OVERLOAD (Mod)          latching
    kStop,       // Loop: stop / resume                                                             momentary
    kClear,      // Loop: delete the loop                                                          momentary
    // --- alt layer (SHIFT): six faders, five buttons --------------------------------------------------------------
    kTexture, kRate, kDepth, kCrossover, kDiffuse, kDry,
    kSpread, kHalf, kDiffType, kPlus12, kPlayDub,
    // --- options menu ------------------------------------------------------------------------------------------------
    kScaleIgnore, kStep, kTrails, kDryKill, kDryClean,
    // --- MIDI / sync page --------------------------------------------------------------------------------------------
    kSync, kDivision,
    // --- preset slots ------------------------------------------------------------------------------------------------
    kPreset, kSaveL, kSaveR,
    // --- BENT page: circuit bends, all inert while Bend is down -------------------------------------------------------
    kBClock, kBBitRot, kBStarve, kBFinger, kBDropout, kBLoopback, kBDiode, kBend,
    // --- added in 0.3.0 (never insert above; never lengthen a released choice list, see docs/DESIGN.md) ---------------
    kFeel,       // what Division means: Straight / Triplet (x 2/3) / Double (x 2)
    kNumParams
};

constexpr int kCC[kNumParams] = {
    -1,
    15, 14, 16, 17, 18, 19,           // Color, Time, Cluster, Tilt, Feedback, Wet
    26, 27, 28, 29, 30,               // Scale, Motion, Mode, Voicing, State
    -1, -1, -1, -1, -1,
    20, 21, 22, 23, 24, 25,           // Texture, Rate, Depth, Crossover, Diffuse, Dry
    31, 32, 33, 34, 35,               // Spread, 0.5x, Diffuse type, +12 dB, Play/Dub
    36, 37, 38, 39, 40,               // Scale ignore, Step, Trails, Dry kill, Dry clean
    -1, 41,
    -1, -1, -1,
    -1, -1, -1, -1, -1, -1, -1, -1,
    42,                               // Feel
};

}  // namespace ovt
