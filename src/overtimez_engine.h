// overtimez_engine.h - Overtimez DSP: a hybrid analog / digital stereo rack echo in the manner of the early-80s
// rack delays (and Chase Bliss x EAE's Big Time, which the README says it is modelled on).
//
// SPDX-License-Identifier: MIT
//
// Header-only and free of the plugin framework, so tests/dsp_test.cpp can drive it directly.
//
// Signal flow (per channel; the stereo pair is linked only by the limiter's envelope and by SPREAD):
//
//   in --> PREAMP (COLOR gain, soft clip) --+--> dry (DRY level; DRY CLEAN skips the preamp) ----------------+
//                                           |                                                               |
//                                           v                                                               |
//        +--> (+) --> converter clip --> [0.5x: half rate, 12 bit] --> DELAY LINE (12.2 s) --> Hermite read  |
//        |     ^                                                                  |  + CLUSTER taps          |
//        |     |                                                                  v                          |
//        |     +---- DC block <-- STATE limiter <-- TILT EQ <-- DIFFUSION <-- VOICING filters               |
//        |           (x FEEDBACK)    (digital | compressed | saturated | mangled)        |                   |
//        |                                                                              +--> WET --> (+) <--+--> LEVEL
//        +---- HOLD: the line recirculates itself at unity, input off
//
//   * LOOP mode replaces the delay line with a phrase looper (int16, 60 s at 48 kHz): record, play, overdub (the
//     overdub goes through the same voicing / limiter / FEEDBACK, so it degrades like the pedal's), stop, clear. TIME is
//     the playback speed. The loop's ends are faded (4 ms) so it never clicks at the wrap.
//   * SCALE quantises TIME to musical intervals about the centre of the mode's range (or the tapped / synced time),
//     MOTION modulates the time (LFO) or, with a scale, steps between TIME's interval and DEPTH's interval.
//   * SPREAD: off = two independent channels, wide = CLUSTER and MOTION offset between L and R, ping = ping-pong.
//
// BENT (bend = true; with bend = false none of the bend code runs and the output is bit-identical to the stock echo):
//   Clock, Bit Rot, Starve, Finger, Dropout, Loopback, Diodes (tools/bent_spec.py says what each one does).

#pragma once

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <vector>

namespace ovt {

constexpr float kPi = 3.14159265358979f;
constexpr int kCtl = 16;                              // control-rate interval (samples)
constexpr int kDelayCap = 604800 + 16;                // frames per channel: 12.6 s at 48 kHz
constexpr int kLoopCap = 60 * 48000;                  // frames per channel: 60 s at 48 kHz, int16
constexpr float kMaxDelaySec = 12.2f;

enum Scale { kScOff, kChrom, kHarm, kOct };
enum Motion { kMoOff, kSine, kSquare, kEnv };
enum Mode { kMod, kShort, kLong, kLoop };
enum Voicing { kHiFi, kFocus, kWarm, kAnalog };
enum State { kDigital, kCompress, kSaturate, kMangle };
enum Spread { kSpOff, kWide, kPing };
enum LoopState { kEmpty, kRec, kPlay, kDub, kStopped };

struct Rng
{
    uint32_t s = 0x2545F491u;
    float next() { s ^= s << 13; s ^= s >> 17; s ^= s << 5; return (float)(s >> 8) * (1.0f / 8388608.0f) - 1.0f; }   // -1..1
    float uni() { return 0.5f * next() + 0.5f; }
};

// Op-amp style soft clip: transparent below ~0.3, never above 1.
inline float softClip(float x)
{
    if (x > -0.25f && x < 0.25f) return x * (1.0f - 0.2963f * x * x);
    x = std::clamp(x, -3.0f, 3.0f);
    return x * (27.0f + x * x) / (27.0f + 9.0f * x * x);
}

// The converter's headroom: transparent to 0.9, a soft knee to 1.0.
inline float convClip(float x)
{
    const float ax = std::fabs(x);
    if (ax <= 0.9f) return x;
    const float t = std::clamp((ax - 0.9f) * 10.0f, 0.0f, 3.0f);
    const float o = 0.9f + 0.1f * (t * (27.0f + t * t) / (27.0f + 9.0f * t * t));
    return x < 0.0f ? -o : o;
}

inline float fastTanh(float x)
{
    x = std::clamp(x, -3.0f, 3.0f);
    return x * (27.0f + x * x) / (27.0f + 9.0f * x * x);
}

inline float exp2f_fast(float x)
{
    x = std::clamp(x, -24.0f, 24.0f);
    const float fl = std::floor(x);
    const float f = x - fl;
    const float p = 1.0f + f * (0.6951786f + f * (0.2261868f + f * 0.0782371f));
    return std::ldexp(p, (int)fl);
}

struct OnePole
{
    float a = 1.0f, z = 0.0f;
    void setHz(float hz, float fs) { a = 1.0f - std::exp(-2.0f * kPi * std::clamp(hz, 1.0f, 0.45f * fs) / fs); }
    void setTime(float sec, float fs) { a = sec <= 0.0f ? 1.0f : 1.0f - std::exp(-1.0f / (sec * fs)); }
    float run(float x) { z += a * (x - z); return z; }
    void reset(float v = 0.0f) { z = v; }
};

// RBJ biquad (transposed direct form II)
struct Biquad
{
    float b0 = 1, b1 = 0, b2 = 0, a1 = 0, a2 = 0, z1 = 0, z2 = 0;
    void set(bool highpass, float fc, float q, float fs)
    {
        fc = std::clamp(fc, 10.0f, 0.45f * fs);
        const float w = 2.0f * kPi * fc / fs, cw = std::cos(w), al = std::sin(w) / (2.0f * q), a0 = 1.0f + al;
        if (highpass) { b0 = (1 + cw) * 0.5f / a0; b1 = -(1 + cw) / a0; b2 = b0; }
        else { b0 = (1 - cw) * 0.5f / a0; b1 = (1 - cw) / a0; b2 = b0; }
        a1 = -2.0f * cw / a0; a2 = (1.0f - al) / a0;
    }
    float run(float x) { const float y = b0 * x + z1; z1 = b1 * x - a1 * y + z2; z2 = b2 * x - a2 * y; return y; }
    void reset() { z1 = z2 = 0.0f; }
};

// A linear ramp toward a target over one control interval.
struct Ramp
{
    float z = 0.0f, d = 0.0f, target = 0.0f;
    void to(float t) { target = t; d = (t - z) * (1.0f / kCtl); }
    void snap(float v) { z = target = v; d = 0.0f; }
    void step() { z += d; }
    // approach the target by `frac` of the remaining distance over this control interval (a smooth one-pole)
    void toSlow(float t, float frac) { target = t; d = (t - z) * std::min(1.0f, frac) * (1.0f / kCtl); }
};

// ---- parameter -> value maps (used by the plugin's display text and by the tests) ---------------------------------
inline void modeRange(int mode, float& lo, float& hi)
{
    if (mode == kMod) { lo = 0.003f; hi = 0.046f; }
    else if (mode == kShort) { lo = 0.046f; hi = 0.736f; }
    else { lo = 0.736f; hi = kMaxDelaySec; }
}
// TIME (0..127) with no scale: exponential across the mode's range.
inline float freeDelaySec(float time, int mode)
{
    float lo, hi; modeRange(mode, lo, hi);
    return lo * std::pow(hi / lo, std::clamp(time, 0.0f, 127.0f) / 127.0f);
}
inline float centreSec(int mode) { float lo, hi; modeRange(mode, lo, hi); return std::sqrt(lo * hi); }
// TIME position -> semitone step of the chosen scale (the fader moves in steps; up = longer = lower).
inline int quantSemis(float pos, int scale)
{
    pos = std::clamp(pos, -1.0f, 1.0f);
    static const int H[7] = { -12, -7, -5, 0, 5, 7, 12 };
    static const int O[3] = { -12, 0, 12 };
    if (scale == kChrom) return (int)std::lround(pos * 12.0f);
    if (scale == kHarm) return H[std::clamp((int)std::lround((pos + 1.0f) * 3.0f), 0, 6)];
    if (scale == kOct) return O[std::clamp((int)std::lround(pos + 1.0f), 0, 2)];
    return 0;
}
// DEPTH (0..1) -> the interval the sequence jumps to, in semitones.
inline int depthInterval(float d01, int scale)
{
    static const int H[3] = { 5, 7, 12 };
    if (scale == kChrom) return (int)std::lround(d01 * 12.0f);
    if (scale == kHarm) return H[std::clamp((int)(d01 * 3.0f), 0, 2)];
    if (scale == kOct) return 12;
    return 0;
}
// COLOR (0..127) -> preamp gain in dB, and the +12 dB boost
inline float preampDb(float color, bool plus12)
{
    const float c = std::clamp(color, 0.0f, 127.0f) * (1.0f / 127.0f);
    return 10.0f * c * c + 10.0f * c + (plus12 ? 12.0f : 0.0f);
}
// WET (0..127) -> linear gain of the echoes
inline float wetGain(float wet) { return wet <= 0.0f ? 0.0f : 1.5f * std::pow(std::clamp(wet, 0.0f, 127.0f) * (1.0f / 127.0f), 1.6f); }
inline float rateHz(float rate) { return 0.05f * std::pow(320.0f, std::clamp(rate, 0.0f, 127.0f) / 127.0f); }   // 0.05 .. 16 Hz
inline float crossoverHz(float x) { return 100.0f * std::pow(80.0f, std::clamp(x, 0.0f, 127.0f) / 127.0f); }    // 100 Hz .. 8 kHz
// Note divisions in quarter notes for the SYNC choice list: 1/2, 1/4., 1/4, 1/8., 1/8, 1/16
constexpr float kDivQ[6] = { 2.0f, 1.5f, 1.0f, 0.75f, 0.5f, 0.25f };
constexpr const char* kDivName[6] = { "1/2", "1/4.", "1/4", "1/8.", "1/8", "1/16" };
// FEEL stretches the division. It is its own parameter because the list above is frozen: a longer list would move every
// stored 0..1 value (automation, preset slots) to another division.
enum Feel { kStraight, kTriplet, kDouble };
constexpr double kFeelMul[3] = { 1.0, 2.0 / 3.0, 2.0 };
inline double syncQuarters(int division, int feel)
{
    return (double)kDivQ[std::clamp(division, 0, 5)] * kFeelMul[std::clamp(feel, 0, 2)];
}
// Folds a tapped / synced time into the mode's range by octaves (a 1/2 note in SHORT plays as a 1/4 when it is too long).
inline float foldSec(float sec, float lo, float hi)
{
    while (sec > hi * 1.0f && sec * 0.5f >= lo * 0.99f) sec *= 0.5f;
    while (sec < lo && sec * 2.0f <= hi * 1.01f) sec *= 2.0f;
    return sec;
}
// The name of a length in quarter notes, or nullptr when it is not a common note.
inline const char* noteName(double q)
{
    static const struct { double q; const char* name; } N[] = {
        { 16.0, "4/1" }, { 8.0, "2/1" }, { 6.0, "1/1." }, { 4.0, "1/1" }, { 3.0, "1/2." }, { 8.0 / 3.0, "1/1T" }, { 2.0, "1/2" },
        { 1.5, "1/4." }, { 4.0 / 3.0, "1/2T" }, { 1.0, "1/4" }, { 0.75, "1/8." }, { 2.0 / 3.0, "1/4T" }, { 0.5, "1/8" },
        { 0.375, "1/16." }, { 1.0 / 3.0, "1/8T" }, { 0.25, "1/16" }, { 1.0 / 6.0, "1/16T" }, { 0.125, "1/32" } };
    for (const auto& n : N) if (std::fabs(q - n.q) < 0.002 * n.q) return n.name;
    return nullptr;
}

struct Settings
{
    // faders 0..127
    float color = 50, time = 70, cluster = 0, tilt = 64, feedback = 56, wet = 80;
    float texture = 40, rate = 30, depth = 20, crossover = 64, diffuse = 0, dry = 100;
    float levelDb = 0.0f;
    int scale = kScOff, motion = kSine, mode = kShort, voicing = kHiFi, state = kSaturate, spread = kWide;
    bool half = false, diffType = false, plus12 = false, dub = false;
    bool scaleIgnore = false, step = false, trails = false, dryKill = false, dryClean = false;
    bool on = true, hold = false;
    double delaySec = 0.0;     // > 0: tap tempo or MPC tempo sets the centre time
    float timeRef = 64.0f;     // the TIME value that means "exactly delaySec"
    uint32_t recCount = 0, stopCount = 0, clearCount = 0, stepCount = 0;   // every change is one touch
    // BENT
    bool bend = false;
    float bClock = 0, bBitRot = 0, bStarve = 0, bFinger = 0, bDropout = 0, bLoopback = 0;   // 0..127
    int bDiode = 0;            // 0 Si (factory), 1 Ge, 2 LED
};

class Engine
{
public:
    Engine()
    {
        for (int c = 0; c < 2; ++c)
        {
            dl_[c].assign((size_t)kDelayCap, 0.0f);
            lp_[c].assign((size_t)kLoopCap + 4, 0);
        }
        prepare(48000.0f);
    }

    void prepare(float fs)
    {
        fs_ = fs > 1000.0f ? fs : 48000.0f;
        maxDelay_ = std::min((float)(kDelayCap - 16), kMaxDelaySec * fs_);
        loopCap_ = std::min(kLoopCap, (int)(60.0f * 48000.0f));
        dcR_ = 1.0f - 2.0f * kPi * 20.0f / fs_;
        envA_ = 1.0f - std::exp(-1.0f / (0.004f * fs_));
        envR_ = 1.0f - std::exp(-1.0f / (0.150f * fs_));
        inEnvA_ = 1.0f - std::exp(-1.0f / (0.010f * fs_));
        inEnvR_ = 1.0f - std::exp(-1.0f / (0.200f * fs_));
        baseSlew_ = 1.0f - std::exp(-(float)kCtl / (0.080f * fs_));
        edge_ = std::max(16, (int)(0.004f * fs_));
        reset();
    }

    void reset()
    {
        for (int c = 0; c < 2; ++c)
        {
            std::fill(dl_[c].begin(), dl_[c].end(), 0.0f);
            v1_[c].reset(); v2_[c].reset(); tilt_[c].reset();
            std::memset(apz_[c], 0, sizeof apz_[c]); std::memset(apI_[c], 0, sizeof apI_[c]);
            fb_[c] = 0.0f; dcX_[c] = dcY_[c] = 0.0f; held_[c] = 0.0f; wetPrev_[c] = 0.0f;
            dBase_[c] = -1.0f;
        }
        voicingSet_ = -1;
        w_ = 0; ctl_ = 0; holdCtr_ = 0; crushCtr_ = 0;
        env_ = inEnv_ = 0.0f; envSlow_ = 0.0f; gr_.snap(1.0f);
        lfoPh_ = 0.0f; seqVal_ = 0; seqTimer_ = 0.0f; seqSmooth_[0] = seqSmooth_[1] = 0.0f;
        envBend_ = 0.0f; envSign_ = 1.0f; sqS_[0] = sqS_[1] = 0.0f; envCool_ = 0;
        wobPh_[0] = wobPh_[1] = 0.0f;
        rng_ = Rng{}; brng_ = Rng{ 0x7F4A7C15u };
        loopState_ = kEmpty; loopLen_ = 0; lpos_ = 0.0;
        first_ = true;
        gPre_.snap(1.0f); gDryC_.snap(1.0f); gIn_.snap(0.0f); gFb_.snap(0.0f); gWet_.snap(0.0f);
        gDry_.snap(1.0f); gLevel_.snap(1.0f); gHold_.snap(0.0f); gEng_.snap(1.0f); gOv_.snap(0.0f);
        for (auto& r : gTap_) r.snap(0.0f);
        gDiff_.snap(0.0f); gTiltL_.snap(1.0f); gTiltH_.snap(1.0f); gSatNorm_.snap(1.0f); gBias_.snap(0.0f);
        wobBend_ = 0.0f; dropGain_ = 1.0f; dropLeft_ = 0; humPh_ = 0.0f;
    }

    void set(const Settings& s) { s_ = s; }
    const Settings& settings() const { return s_; }

    float currentDelay(int c = 0) const { return dCur_[c] / fs_; }     // seconds, after slewing
    int loopState() const { return loopState_; }
    int loopLength() const { return loopLen_; }
    double loopPos() const { return lpos_; }
    float sampleRate() const { return fs_; }
    float centreOf(int mode) const { return centreSec(mode); }

    void process(const float* inL, const float* inR, float* outL, float* outR, int n)
    {
        const float* in[2] = { inL, inR };
        float* out[2] = { outL, outR };
        for (int i = 0; i < n; ++i)
        {
            if (ctl_ == 0) control();
            ctl_ = (ctl_ + 1) % kCtl;
            stepRamps();

            const bool loopMode = s_.mode == kLoop;
            float x[2] = { in[0][i], in[1][i] }, pre[2], dryP[2];
            for (int c = 0; c < 2; ++c)
            {
                const float p = softClip(x[c] * gPre_.z);
                pre[c] = p;
                dryP[c] = s_.dryClean ? x[c] : p * gDryC_.z;
            }
            const float aIn = std::max(std::fabs(x[0]), std::fabs(x[1]));
            inEnv_ += (aIn > inEnv_ ? inEnvA_ : inEnvR_) * (aIn - inEnv_);

            // ---- what goes into the line this sample ------------------------------------------------------------
            float vin[2];
            if (s_.spread == kPing)
            {
                const float mid = 0.5f * (pre[0] + pre[1]) * gIn_.z;
                vin[0] = mid + fb_[1];
                vin[1] = fb_[0];
            }
            else { vin[0] = pre[0] * gIn_.z + fb_[0]; vin[1] = pre[1] * gIn_.z + fb_[1]; }

            float yraw[2] = { 0.0f, 0.0f };
            if (!loopMode)
            {
                int holdN = s_.half ? 2 : 1;
                if (s_.bend) holdN *= bendHold_;
                const bool hold = holdN > 1;
                if (hold) { if (holdCtr_ == 0) { held_[0] = vin[0]; held_[1] = vin[1]; } holdCtr_ = (holdCtr_ + 1) % holdN; }
                for (int c = 0; c < 2; ++c)
                {
                    float v = hold ? held_[c] : vin[c];
                    if (s_.bend) v += bendNoise(c);
                    if (s_.voicing == kAnalog) v += analogNoise();
                    v = convClip(v);
                    if (s_.half) v = std::floor(v * 2048.0f + 0.5f) * (1.0f / 2048.0f);
                    dl_[c][(size_t)w_] = v;
                }
                for (int c = 0; c < 2; ++c)
                {
                    float rp = (float)w_ - dCur_[c];
                    if (rp < 0.0f) rp += (float)kDelayCap;
                    yraw[c] = readHermite(dl_[c].data(), kDelayCap, rp);
                }
                if (++w_ >= kDelayCap) w_ = 0;
            }
            else
            {
                loopRead(yraw);
            }

            // ---- taps, voicing, diffusion, tilt -----------------------------------------------------------------
            float yv[2];
            for (int c = 0; c < 2; ++c)
            {
                float y = yraw[c];
                if (!loopMode)
                {
                    for (int k = 0; k < 3; ++k)
                    {
                        if (gTap_[k].z > 0.0005f)
                        {
                            float rp = (float)(w_ - 1) - tapD_[c][k];   // w_ already moved on by one
                            while (rp < 0.0f) rp += (float)kDelayCap;
                            y += gTap_[k].z * readLinear(dl_[c].data(), kDelayCap, rp);
                        }
                    }
                }
                else if (gTap_[0].z + gTap_[1].z + gTap_[2].z > 0.0005f && loopLen_ > 0 && loopState_ != kEmpty && loopState_ != kRec)
                {
                    for (int k = 0; k < 3; ++k)
                    {
                        int idx = (int)lpos_ - (int)(tapFrac_[c][k] * (float)loopLen_);
                        while (idx < 0) idx += loopLen_;
                        y += gTap_[k].z * (float)lp_[c][(size_t)idx] * (1.0f / 32768.0f);
                    }
                }
                y = v2_[c].run(v1_[c].run(y));
                if (s_.voicing == kWarm) y *= 1.0f - 0.10f * y * y;
                else if (s_.voicing == kAnalog) y = y / (1.0f + 0.15f * std::fabs(y));
                yv[c] = y;
            }
            if (gDiff_.z > 0.0005f)
            {
                for (int c = 0; c < 2; ++c)
                {
                    float a = yv[c];
                    for (int k = 0; k < 4; ++k)
                    {
                        const int len = apLen_[c][k];
                        int& ix = apI_[c][k];
                        const float z = apz_[c][k][ix];
                        const float o = -0.55f * a + z;
                        apz_[c][k][ix] = a + 0.55f * o;
                        if (++ix >= len) ix = 0;
                        a = o;
                    }
                    yv[c] += gDiff_.z * (a - yv[c]);
                }
            }
            for (int c = 0; c < 2; ++c)
            {
                const float lo = tilt_[c].run(yv[c]);
                yv[c] = lo * gTiltL_.z + (yv[c] - lo) * gTiltH_.z;
            }

            // ---- the limiter in the feedback path (stereo-linked envelope) ----------------------------------------------
            const float a = std::max(std::fabs(yv[0]), std::fabs(yv[1]));
            env_ += (a > env_ ? envA_ : envR_) * (a - env_);
            if (s_.state == kDigital && crushHold_ > 1)
            {
                if (crushCtr_ == 0) { cHeld_[0] = yv[0]; cHeld_[1] = yv[1]; }
                crushCtr_ = (crushCtr_ + 1) % crushHold_;
            }
            float fbn[2];
            for (int c = 0; c < 2; ++c)
            {
                float f = limiter(c, yv[c]);
                // DC block (the saturating states leave an offset; an FDN-free loop still must not integrate it)
                const float dcY = f - dcX_[c] + dcR_ * dcY_[c];
                dcX_[c] = f; dcY_[c] = dcY;
                f = dcY;
                if (s_.bend && s_.bStarve > 0.0f) f = starveClip(f);
                f = f * gFb_.z * dropGain_;
                if (s_.state != kDigital) f = softClip(f);
                // HOLD: the line recirculates itself, unprocessed, at unity
                fbn[c] = gHold_.z > 0.0f ? gHold_.z * yraw[c] + (1.0f - gHold_.z) * f : f;
            }
            if (loopMode)
            {
                loopWrite(pre, fbn);
                fb_[0] = fb_[1] = 0.0f;
            }
            else
            {
                fb_[0] = fbn[0]; fb_[1] = fbn[1];
                if (s_.bend && s_.bLoopback > 0.0f)
                {
                    const float lb = 0.45f * (s_.bLoopback / 127.0f);
                    fb_[0] += lb * wetPrev_[0]; fb_[1] += lb * wetPrev_[1];
                }
            }

            // ---- output ------------------------------------------------------------------------------------------
            for (int c = 0; c < 2; ++c)
            {
                const float w = yv[c] * gWet_.z;
                wetPrev_[c] = w;
                const float dryOut = gEng_.z * dryP[c] * gDry_.z + (1.0f - gEng_.z) * x[c];
                const float o = convClip((dryOut + w) * gLevel_.z);
                out[c][i] = o;
            }
        }
    }

private:
    // ---- small helpers ----------------------------------------------------------------------------------------------
    static float readHermite(const float* b, int cap, float pos)
    {
        int i = (int)pos;
        const float f = pos - (float)i;
        if (i >= cap) i -= cap;
        const int im = i == 0 ? cap - 1 : i - 1, i1 = i + 1 >= cap ? i + 1 - cap : i + 1, i2 = i1 + 1 >= cap ? i1 + 1 - cap : i1 + 1;
        const float ym = b[im], y0 = b[i], y1 = b[i1], y2 = b[i2];
        const float c1 = 0.5f * (y1 - ym), c2 = ym - 2.5f * y0 + 2.0f * y1 - 0.5f * y2, c3 = 0.5f * (y2 - ym) + 1.5f * (y0 - y1);
        return ((c3 * f + c2) * f + c1) * f + y0;
    }
    static float readLinear(const float* b, int cap, float pos)
    {
        int i = (int)pos;
        const float f = pos - (float)i;
        if (i >= cap) i -= cap;
        const int i1 = i + 1 >= cap ? i + 1 - cap : i + 1;
        return b[i] + f * (b[i1] - b[i]);
    }

    void stepRamps()
    {
        gPre_.step(); gDryC_.step(); gIn_.step(); gFb_.step(); gWet_.step(); gDry_.step(); gLevel_.step(); gHold_.step();
        gEng_.step(); gr_.step(); gSatNorm_.step(); gBias_.step(); gTiltL_.step(); gTiltH_.step(); gDiff_.step();
        for (auto& r : gTap_) r.step();
        for (int c = 0; c < 2; ++c)
        {
            dCur_[c] += dInc_[c];
            for (int k = 0; k < 3; ++k) tapD_[c][k] += tapInc_[c][k];
        }
    }

    float analogNoise()
    {
        // companding hiss: quiet in silence, breathing around notes
        return 6.0e-4f * rng_.next() * (0.25f + 4.0f * std::min(inEnv_, 0.5f) + 2.0f * std::min(env_, 0.5f));
    }
    float bendNoise(int c)
    {
        float add = 0.0f;
        if (s_.bBitRot > 0.0f)
        {
            const float k = s_.bBitRot * (1.0f / 127.0f);
            if (brng_.uni() < 3.0e-4f * k * k * 48000.0f / fs_ * 4.0f)
            {
                const int bit = 6 + (int)(brng_.uni() * 5.99f);              // bits 6..11 of 16
                add += (brng_.next() < 0.0f ? -1.0f : 1.0f) * (float)(1 << bit) * (1.0f / 32768.0f);
            }
        }
        if (s_.bFinger > 0.0f)
        {
            const float k = s_.bFinger * (1.0f / 127.0f);
            if (c == 0) { humPh_ += 2.0f * kPi * 60.0f / fs_; if (humPh_ > 2.0f * kPi) humPh_ -= 2.0f * kPi; }
            add += 0.012f * k * std::min(inEnv_ * 4.0f, 1.0f) * (c == 0 ? std::sin(humPh_) : std::sin(humPh_ + 0.6f));
        }
        return add;
    }
    float starveClip(float f) const
    {
        const float k = s_.bStarve * (1.0f / 127.0f);
        const float ceil = 1.0f - 0.8f * k;
        const float dz = 0.03f * k;
        const float m = std::max(std::fabs(f) - dz, 0.0f);
        return (f < 0.0f ? -1.0f : 1.0f) * ceil * fastTanh(m / ceil);
    }

    float limiter(int c, float y)
    {
        switch (s_.state)
        {
            case kDigital:
            {
                if (crushBits_ >= 15.5f && crushHold_ <= 1) return y;
                float v = crushHold_ > 1 ? cHeld_[c] : y;
                if (crushBits_ < 15.5f) v = std::floor(v * crushLevels_ + 0.5f) / crushLevels_;
                return v;
            }
            case kCompress: return y * gr_.z;
            case kSaturate:
            {
                const float t = fastTanh(satK_ * y + gBias_.z) - satTa_;
                return t * gSatNorm_.z;
            }
            default:   // mangle
            {
                const float t = fastTanh(satK_ * (y + gBias_.z)) - satTa_;
                float o = t * gSatNorm_.z;
                const float dz = mangleDead_;
                const float m = std::max(std::fabs(o) - dz, 0.0f);
                return o < 0.0f ? -m : m;
            }
        }
    }

    // ---- loop ----------------------------------------------------------------------------------------------------------
    void loopRead(float* yr)
    {
        yr[0] = yr[1] = 0.0f;
        if (loopState_ == kPlay || loopState_ == kDub)
        {
            const int i = (int)lpos_;
            const float f = (float)(lpos_ - (double)i);
            const int i1 = i + 1 >= loopLen_ ? 0 : i + 1;
            for (int c = 0; c < 2; ++c)
            {
                const float a = (float)lp_[c][(size_t)i], b = (float)lp_[c][(size_t)i1];
                yr[c] = (a + f * (b - a)) * (1.0f / 32768.0f);
            }
        }
    }

    void loopWrite(const float* pre, const float* fbn)
    {
        const float rin[2] = { s_.spread == kPing ? 0.5f * (pre[0] + pre[1]) : pre[0], s_.spread == kPing ? 0.5f * (pre[0] + pre[1]) : pre[1] };
        if (loopState_ == kRec)
        {
            const int idx = (int)lpos_;
            if (idx >= loopCap_ - 1) { finishRecording(); return; }
            for (int c = 0; c < 2; ++c) lp_[c][(size_t)idx] = toI16(rin[c] * gIn_.z);
            lpos_ += 1.0;
            return;
        }
        if (loopState_ == kDub || loopState_ == kPlay)
        {
            const int idx = (int)lpos_;
            if (loopState_ == kDub)
            {
                float win = 1.0f;
                if (idx < edge_) win = (float)idx / (float)edge_;
                else if (idx > loopLen_ - 1 - edge_) win = (float)(loopLen_ - 1 - idx) / (float)edge_;
                win = std::clamp(win, 0.0f, 1.0f);
                for (int c = 0; c < 2; ++c)
                {
                    const float v = fbn[c] + rin[c] * gIn_.z * win;
                    lp_[c][(size_t)idx] = toI16(v);
                }
            }
            lpos_ += loopRate_;
            if (lpos_ >= (double)loopLen_) lpos_ -= (double)loopLen_;
            if (lpos_ < 0.0) lpos_ += (double)loopLen_;
        }
    }

    static int16_t toI16(float v) { return (int16_t)std::clamp((int)std::lround(v * 32767.0f), -32767, 32767); }

    void finishRecording()
    {
        loopLen_ = std::clamp((int)lpos_, 0, loopCap_ - 2);
        if (loopLen_ < 1024) { loopState_ = kEmpty; loopLen_ = 0; lpos_ = 0.0; return; }
        const int f = std::min(edge_, loopLen_ / 4);
        for (int c = 0; c < 2; ++c)
            for (int k = 0; k < f; ++k)
            {
                const float g = (float)k / (float)f;
                lp_[c][(size_t)k] = (int16_t)std::lround((float)lp_[c][(size_t)k] * g);
                lp_[c][(size_t)(loopLen_ - 1 - k)] = (int16_t)std::lround((float)lp_[c][(size_t)(loopLen_ - 1 - k)] * g);
            }
        lpos_ = 0.0;
        loopState_ = s_.dub ? kDub : kPlay;
    }

    void loopEvents()
    {
        if (s_.recCount != lastRec_)
        {
            lastRec_ = s_.recCount;
            if (s_.mode == kLoop)
            {
                if (loopState_ == kEmpty) { loopState_ = kRec; lpos_ = 0.0; loopLen_ = 0; }
                else if (loopState_ == kRec) finishRecording();
                else if (loopState_ == kPlay) loopState_ = kDub;
                else if (loopState_ == kDub) loopState_ = kPlay;
                else if (loopState_ == kStopped) loopState_ = kPlay;
            }
        }
        if (s_.stopCount != lastStop_)
        {
            lastStop_ = s_.stopCount;
            if (s_.mode == kLoop)
            {
                if (loopState_ == kStopped) loopState_ = kPlay;
                else if (loopState_ == kPlay || loopState_ == kDub) { loopState_ = kStopped; lpos_ = 0.0; }
                else if (loopState_ == kRec) finishRecording();
            }
        }
        if (s_.clearCount != lastClear_)
        {
            lastClear_ = s_.clearCount;
            loopState_ = kEmpty; loopLen_ = 0; lpos_ = 0.0;
        }
    }

    // ---- control rate ---------------------------------------------------------------------------------------------
    void setVoicing(int v)
    {
        if (v == voicingSet_) return;
        voicingSet_ = v;
        for (int c = 0; c < 2; ++c)
        {
            switch (v)
            {
                case kHiFi:   v1_[c].set(true, 25.0f, 0.7f, fs_);    v2_[c].set(false, 17000.0f, 0.7f, fs_); break;
                case kFocus:  v1_[c].set(true, 200.0f, 0.7f, fs_);   v2_[c].set(false, 5000.0f, 0.7f, fs_);  break;
                case kWarm:   v1_[c].set(false, 5200.0f, 0.95f, fs_); v2_[c].set(false, 6600.0f, 0.85f, fs_);  break;
                default:      v1_[c].set(false, 3000.0f, 0.62f, fs_); v2_[c].set(false, 4600.0f, 0.55f, fs_); break;
            }
        }
    }

    void control()
    {
        if (first_)
        {
            lastRec_ = s_.recCount; lastStop_ = s_.stopCount; lastClear_ = s_.clearCount; lastStep_ = s_.stepCount;
            for (int c = 0; c < 2; ++c)
            {
                static const int L[2][4] = { { 149, 211, 307, 419 }, { 163, 233, 331, 443 } };
                for (int k = 0; k < 4; ++k) apLen_[c][k] = std::clamp((int)std::lround((float)L[c][k] * fs_ / 48000.0f), 8, kApMax - 1);
            }
        }
        setVoicing(s_.voicing);
        loopEvents();
        const float dt = (float)kCtl / fs_;

        // ---- effective COLOR / FEEDBACK (OVERLOAD ramps both to the top while HOLD is down in MOD) ----
        const bool overload = s_.hold && s_.mode == kMod;
        gOv_.to(overload ? 1.0f : 0.0f);
        gOv_.z += (gOv_.target - gOv_.z) * std::min(1.0f, dt / 1.2f);
        const float colorEff = s_.color + (127.0f - s_.color) * gOv_.z;
        const float fbEff = s_.feedback + (127.0f - s_.feedback) * gOv_.z;
        const float colorN = std::clamp(colorEff, 0.0f, 127.0f) * (1.0f / 127.0f);
        const float fbN = std::clamp(fbEff, 0.0f, 127.0f) * (1.0f / 127.0f);
        const float texN = std::clamp(s_.texture, 0.0f, 127.0f) * (1.0f / 127.0f);

        // ---- preamp ----
        const float preDb = preampDb(colorEff, s_.plus12);
        const float preG = std::pow(10.0f, preDb / 20.0f);
        gPre_.to(preG);
        // level-matched: the preamp only adds saturation, never level. The dry is unity below clipping (the same
        // loudness as bypass) and the echoes are scaled back by the preamp gain too, so WET's dB readout is the echo
        // level against the input. (0.1.1 left +2.2 dB on the dry and +5.5 dB on the echoes at COLOR 50; user report
        // 2026-12-06: louder than bypass even at a low WET.)
        gDryC_.to(1.0f / preG);

        // ---- engaged / bypassed, hold ----
        const bool engaged = s_.on;
        const bool holding = s_.hold && s_.mode != kMod && s_.mode != kLoop;
        gEng_.toSlow(engaged ? 1.0f : 0.0f, dt / 0.015f);
        gHold_.toSlow(holding ? 1.0f : 0.0f, dt / 0.02f);
        gIn_.to(engaged && !holding ? 1.0f : 0.0f);
        float fbGain = s_.state == kDigital ? (fbN >= 0.995f ? 1.0f : fbN) : 1.2f * std::pow(fbN, 1.25f);
        if (s_.mode == kLoop) fbGain = std::min(fbGain, 1.0f);
        if (!engaged && !s_.trails) fbGain = 0.0f;
        // bend: dropouts (cold joints) cut the loop for a few tens of ms
        dropGain_ = 1.0f;
        if (s_.bend && s_.bDropout > 0.0f)
        {
            const float k = s_.bDropout * (1.0f / 127.0f);
            if (dropLeft_ > 0) { dropLeft_ -= kCtl; dropGain_ = 0.0f; }
            else if (brng_.uni() < (0.4f + 5.0f * k) * dt) dropLeft_ = (int)((0.010f + 0.05f * brng_.uni()) * fs_);
        }
        gFb_.to(fbGain);
        gWet_.to((engaged || s_.trails) ? wetGain(s_.wet) / preG : 0.0f);
        gDry_.to(s_.dryKill ? 0.0f : std::clamp(s_.dry, 0.0f, 127.0f) * 0.01f);
        gLevel_.to(std::pow(10.0f, s_.levelDb * 0.05f));

        // ---- the state's limiter parameters ----
        float k = 1.8f + 2.0f * colorN;
        float bias = 0.0f;
        if (s_.bend && s_.bDiode == 1) { k *= 0.6f; bias = 0.12f; }
        else if (s_.bend && s_.bDiode == 2) k *= 2.2f;
        satK_ = k;
        if (s_.state == kCompress)
        {
            const float thr = 0.35f / (1.0f + 0.6f * colorN);
            const float ratio = 1.5f + 8.5f * texN;
            const float e = std::max(env_, 1e-4f);
            gr_.to(e > thr ? std::exp2(std::log2(thr / e) * (1.0f - 1.0f / ratio)) : 1.0f);
        }
        else if (s_.state == kSaturate)
        {
            const float a = bias + 0.6f * texN;
            satTa_ = fastTanh(a);
            gBias_.to(a);
            gSatNorm_.to(std::min(1.0f / (k * std::max(1.0f - satTa_ * satTa_, 0.05f)), 0.9f / (1.0f + std::fabs(satTa_))));
        }
        else if (s_.state == kMangle)
        {
            const float b = texN * (0.15f + 1.2f * std::min(env_, 0.8f)) + bias;
            gBias_.to(b);
            satTa_ = fastTanh(k * b);
            gSatNorm_.to(std::min(1.0f / (k * std::max(1.0f - satTa_ * satTa_, 0.05f)), 0.9f / (1.0f + std::fabs(satTa_))));
            mangleDead_ = 0.02f * texN;
        }
        else
        {
            crushBits_ = 16.0f - 10.0f * texN;
            crushLevels_ = std::exp2(crushBits_ - 1.0f);
            crushHold_ = 1 + (int)(3.0f * texN);
            if (texN <= 0.001f) { crushBits_ = 16.0f; crushHold_ = 1; }
        }
        if (s_.state != kSaturate && s_.state != kMangle) { gBias_.to(0.0f); }
        if (s_.state != kCompress) gr_.to(1.0f);
        if (s_.state != kSaturate && s_.state != kMangle) { satTa_ = 0.0f; gSatNorm_.to(1.0f); }
        bendHold_ = 1;
        if (s_.bend && s_.bClock > 0.0f) bendHold_ = 1 + (int)std::lround(7.0f * std::pow(s_.bClock * (1.0f / 127.0f), 1.5f));

        // ---- tilt EQ ----
        {
            const float pos = std::clamp((s_.tilt - 64.0f) * (1.0f / 63.0f), -1.0f, 1.0f);   // up = cut the lows
            const float cutDb = -18.0f * std::fabs(pos);
            const float g = std::pow(10.0f, cutDb * 0.05f);
            gTiltL_.to(pos > 0.0f ? g : 1.0f);
            gTiltH_.to(pos < 0.0f ? g : 1.0f);
            const float xo = crossoverHz(s_.crossover);
            for (int c = 0; c < 2; ++c) tilt_[c].setHz(xo, fs_);
        }

        // ---- diffusion and cluster ----
        const float clN = std::clamp(s_.cluster, 0.0f, 127.0f) * (1.0f / 127.0f);
        float dif = std::clamp(s_.diffuse, 0.0f, 127.0f) * (1.0f / 127.0f);
        if (s_.diffType) dif = std::min(1.0f, 2.0f * dif);
        dif = std::min(1.0f, dif + std::clamp((clN - 0.75f) * 4.0f, 0.0f, 1.0f));
        gDiff_.to(dif);
        const float w0 = std::clamp(clN * 4.0f, 0.0f, 1.0f) * 0.7f;
        const float w1 = std::clamp((clN - 0.25f) * 5.0f, 0.0f, 1.0f) * (1.0f - 0.5f * std::clamp((clN - 0.6f) * 5.0f, 0.0f, 1.0f)) * 0.6f;
        const float w2 = std::clamp((clN - 0.45f) * 5.0f, 0.0f, 1.0f) * 0.5f;
        gTap_[0].to(w0); gTap_[1].to(w1); gTap_[2].to(w2);

        // ---- the delay time ----
        float lo, hi; modeRange(s_.mode, lo, hi);
        const bool timed = s_.delaySec > 0.0 && s_.mode != kMod;
        float cSec = timed ? (float)s_.delaySec : centreSec(s_.mode);
        if (timed) cSec = foldSec(cSec, lo, hi);
        const float ref = timed ? s_.timeRef : 64.0f;
        const float pos = (s_.time - ref) * (1.0f / 64.0f);
        int semis = 0;
        float baseSec;
        if (s_.scale != kScOff) { semis = quantSemis(pos, s_.scale); baseSec = cSec * std::exp2((float)semis / 12.0f); }
        else if (timed) baseSec = cSec * std::exp2(pos);
        else baseSec = freeDelaySec(s_.time, s_.mode);
        baseSec = std::clamp(baseSec, 0.002f, kMaxDelaySec);

        // loop speed (TIME is the tape motor): pitch = -semis; free: 2 octaves up / down across the fader
        const float loopSemis = s_.scale != kScOff ? (float)(-semis) : -(std::clamp(s_.time, 0.0f, 127.0f) - 64.0f) * (24.0f / 64.0f);

        // ---- motion ----
        float modRel[2] = { 0.0f, 0.0f };      // relative change of the delay
        float modSemis[2] = { 0.0f, 0.0f };    // extra semitones (sequence), + = shorter
        const float depthN = std::clamp(s_.depth, 0.0f, 127.0f) * (1.0f / 127.0f);
        const int motion = s_.motion;
        const bool seqMode = s_.scale != kScOff && !s_.scaleIgnore;
        float speedMod[2] = { 0.0f, 0.0f };    // loop: relative speed change
        if (motion != kMoOff)
        {
            const float hz = rateHz(s_.rate);
            lfoPh_ += hz * dt; if (lfoPh_ >= 1.0f) lfoPh_ -= std::floor(lfoPh_);
            const float offs = s_.spread == kSpOff ? 0.0f : 0.25f;
            // input-triggered steps (ENV): a transient moves the sequence on
            bool trig = false;
            if (motion == kEnv)
            {
                const float fast = inEnv_ + 0.5f * env_;
                envSlow_ += (fast - envSlow_) * std::min(1.0f, dt / 0.25f);
                if (envCool_ > 0) envCool_ -= kCtl;
                if (envCool_ <= 0 && fast > 1.6f * envSlow_ + 0.01f) { trig = true; envCool_ = (int)(0.12f * fs_); }
            }
            bool stepTrig = s_.stepCount != lastStep_;
            lastStep_ = s_.stepCount;
            const bool stepOnly = s_.step && s_.mode != kMod && s_.mode != kLoop;
            if (seqMode)
            {
                bool advance = false;
                if (stepOnly) advance = stepTrig;
                else if (motion == kEnv) advance = trig;
                else
                {
                    seqTimer_ += dt;
                    const float period = motion == kSquare ? std::max(0.5f / hz, 0.02f) : std::max(baseSec, 0.05f);
                    if (seqTimer_ >= period) { seqTimer_ -= period; advance = true; }
                }
                if (advance) seqVal_ ^= 1;
                const float interval = (float)depthInterval(depthN, s_.scale);
                const float tgt = seqVal_ ? interval : 0.0f;
                const float glide = motion == kSquare ? 0.004f : 0.004f + 0.9f * (std::clamp(s_.rate, 0.0f, 127.0f) * (1.0f / 127.0f));
                for (int c = 0; c < 2; ++c) seqSmooth_[c] += (tgt - seqSmooth_[c]) * std::min(1.0f, dt / glide);
                modSemis[0] = seqSmooth_[0]; modSemis[1] = seqSmooth_[1];
            }
            else
            {
                const float dev = 0.035f * depthN * depthN * 1.7f;                          // pitch swing, up to about +-1 semitone
                for (int c = 0; c < 2; ++c)
                {
                    float ph = lfoPh_ + (c == 1 ? offs : 0.0f); ph -= std::floor(ph);
                    float v;
                    if (motion == kSine) v = std::sin(2.0f * kPi * ph);
                    else if (motion == kSquare) { v = ph < 0.5f ? 1.0f : -1.0f; sqS_[c] += (v - sqS_[c]) * std::min(1.0f, dt / 0.012f); v = sqS_[c]; }
                    else
                    {   // ENV: a transient throws the time off, it relaxes back at RATE
                        if (c == 0 && trig) { envSign_ = -envSign_; envBend_ = envSign_; }
                        if (c == 0) envBend_ += (0.0f - envBend_) * std::min(1.0f, dt / (0.05f + 1.5f * std::clamp(s_.rate, 0.0f, 127.0f) * (1.0f / 127.0f)));
                        v = envBend_;
                    }
                    if (motion == kEnv) { modRel[c] = std::exp2(0.5f * depthN * v) - 1.0f; speedMod[c] = -modRel[c] * 0.5f; }
                    else
                    {
                        const float amp = std::min(dev / (2.0f * kPi * hz) / std::max(baseSec, 1e-3f), 0.45f);
                        modRel[c] = amp * v;
                        speedMod[c] = dev * v;
                    }
                }
            }
        }
        else { seqSmooth_[0] = seqSmooth_[1] = 0.0f; }
        // analog wobble (BBD clock) and the finger's wander
        float wob[2] = { 0.0f, 0.0f };
        if (s_.voicing == kAnalog)
        {
            wobPh_[0] += 0.37f * dt; wobPh_[1] += 0.91f * dt;
            if (wobPh_[0] > 1.0f) wobPh_[0] -= 1.0f;
            if (wobPh_[1] > 1.0f) wobPh_[1] -= 1.0f;
            wob[0] = 2.2e-4f * (std::sin(2.0f * kPi * wobPh_[0]) + 0.6f * std::sin(2.0f * kPi * wobPh_[1]));
            wob[1] = 2.2e-4f * (std::sin(2.0f * kPi * wobPh_[0] + 1.3f) + 0.6f * std::sin(2.0f * kPi * wobPh_[1] + 0.7f));
        }
        if (s_.bend && s_.bFinger > 0.0f)
        {
            wobBend_ += (brng_.next() * 0.03f * (s_.bFinger * (1.0f / 127.0f)) - wobBend_) * std::min(1.0f, dt / 0.4f);
            wob[0] += wobBend_; wob[1] += wobBend_ * 0.8f;
        }

        // ---- write the targets ----
        if (s_.mode == kLoop)
        {
            float rs = std::exp2((loopSemis + modSemis[0] * (seqMode ? 1.0f : 0.0f)) / 12.0f);
            if (!seqMode && motion != kMoOff) rs *= 1.0f + speedMod[0];
            loopRate_ = std::clamp(rs, 0.2f, 4.5f);
        }
        const float baseS = baseSec * fs_;
        for (int c = 0; c < 2; ++c)
        {
            if (dBase_[c] < 0.0f) dBase_[c] = baseS;
            dBase_[c] += (baseS - dBase_[c]) * (first_ ? 1.0f : baseSlew_);
            float d = dBase_[c] * (1.0f + modRel[c]) * (1.0f + wob[c]) * std::exp2(-modSemis[c] / 12.0f);
            d = std::clamp(d, 4.0f, maxDelay_);
            if (first_ || dCur_[c] <= 0.0f) dCur_[c] = d;
            dInc_[c] = (d - dCur_[c]) * (1.0f / kCtl);
            // cluster taps: some synced to the time, some not; the right channel's differ a little in WIDE / PING
            static const float FL[3] = { 0.5f, 0.337f, 0.661f };
            static const float FR[3] = { 0.5f, 0.292f, 0.713f };
            for (int t = 0; t < 3; ++t)
            {
                float f = (c == 0 || s_.spread == kSpOff) ? FL[t] : FR[t];
                if (t == 0 && c == 1 && s_.spread != kSpOff) f = 0.5f * 1.045f;
                tapFrac_[c][t] = f;
                lfoTap_[c][t] += (0.31f + 0.17f * (float)t + 0.05f * (float)c) * dt;
                if (lfoTap_[c][t] > 1.0f) lfoTap_[c][t] -= 1.0f;
                const float m = 1.0f + 0.0035f * std::sin(2.0f * kPi * lfoTap_[c][t]);
                float td = std::clamp(d * f * m, 3.0f, maxDelay_);
                if (first_ || tapD_[c][t] <= 0.0f) tapD_[c][t] = td;
                tapInc_[c][t] = (td - tapD_[c][t]) * (1.0f / kCtl);
            }
        }
        first_ = false;
    }

    // ---- state ------------------------------------------------------------------------------------------------------
    static constexpr int kApMax = 512;
    Settings s_;
    float fs_ = 48000.0f, maxDelay_ = 12.2f * 48000.0f;
    int loopCap_ = kLoopCap;
    std::vector<float> dl_[2];
    std::vector<int16_t> lp_[2];
    int w_ = 0, ctl_ = 0, holdCtr_ = 0, crushCtr_ = 0, edge_ = 192, voicingSet_ = -1;
    float dCur_[2] = { 0, 0 }, dInc_[2] = { 0, 0 }, dBase_[2] = { -1, -1 };
    float tapD_[2][3] = {}, tapInc_[2][3] = {}, tapFrac_[2][3] = {}, lfoTap_[2][3] = {};
    Biquad v1_[2], v2_[2];
    OnePole tilt_[2];
    float apz_[2][4][kApMax] = {};
    int apI_[2][4] = {}, apLen_[2][4] = { { 149, 211, 307, 419 }, { 163, 233, 331, 443 } };
    float fb_[2] = { 0, 0 }, dcX_[2] = { 0, 0 }, dcY_[2] = { 0, 0 }, held_[2] = { 0, 0 }, wetPrev_[2] = { 0, 0 };
    float cHeld_[2] = { 0, 0 };
    float dcR_ = 0.9974f, envA_ = 0.0f, envR_ = 0.0f, inEnvA_ = 0.0f, inEnvR_ = 0.0f, baseSlew_ = 0.1f;
    float env_ = 0.0f, inEnv_ = 0.0f, envSlow_ = 0.0f;
    Ramp gPre_, gDryC_, gIn_, gFb_, gWet_, gDry_, gLevel_, gHold_, gEng_, gOv_, gTap_[3], gDiff_, gTiltL_, gTiltH_, gSatNorm_, gBias_, gr_;
    float satK_ = 2.0f, satTa_ = 0.0f, mangleDead_ = 0.0f, crushBits_ = 16.0f, crushLevels_ = 32768.0f;
    int crushHold_ = 1, bendHold_ = 1;
    float lfoPh_ = 0.0f, seqTimer_ = 0.0f, seqSmooth_[2] = { 0, 0 }, sqS_[2] = { 0, 0 };
    int seqVal_ = 0;
    float envBend_ = 0.0f, envSign_ = 1.0f;
    int envCool_ = 0;
    float wobPh_[2] = { 0, 0 };
    Rng rng_, brng_{ 0x7F4A7C15u };
    float wobBend_ = 0.0f, dropGain_ = 1.0f, humPh_ = 0.0f;
    int dropLeft_ = 0;
    int loopState_ = kEmpty, loopLen_ = 0;
    double lpos_ = 0.0;
    float loopRate_ = 1.0f;
    uint32_t lastRec_ = 0, lastStop_ = 0, lastClear_ = 0, lastStep_ = 0;
    bool first_ = true;
};

}  // namespace ovt
