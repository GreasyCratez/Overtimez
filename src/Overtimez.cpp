// Overtimez.cpp - Overtimez: a hybrid analog / digital stereo rack echo for standalone MPCs (modelled on the Chase Bliss
// x EAE Big Time): six faders, four delay voicings, four limiter states, a phrase looper, motion and scales.
//
// SPDX-License-Identifier: MIT
//
// The DSP lives in src/overtimez_engine.h, the parameter list in src/overtimez_params.h. This file feeds the engine and
// does what the pedal's "digital brain" does around it: tap tempo and the MPC's tempo, the footswitch gestures (tap =
// tap tempo / record-play / motion on-off by mode), the bypass and hold, and the pedal-style preset slots.
//
// Threads: Overtimez never calls the host and never writes its own parameters. TAP / STOP / CLEAR / SAVE act on any
// change of their parameter (each touch flips it), so nothing has to reset them. prepare()/reset() only raise flags; the
// engine is prepared / reset at the start of the next block, on the audio thread. The MPC gives effects no MIDI, so the
// pedal's MIDI is not modelled; docs/CC-MAP.md lists the CC numbers we assigned.

#include "mpc_plugin.h"
#include "gc_preset_report.h"   // the MPC's knobs follow a preset pick
#include "overtimez_engine.h"
#include "overtimez_params.h"

#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <string>
#include <thread>   // std::this_thread::yield only: Overtimez starts no threads
#include <vector>

using namespace ovt;

class Overtimez : public mpc::Plugin
{
public:
    Overtimez() : mpc::Plugin(makeInfo())
    {
        using namespace mpc;
        auto fader = [&](const char* id, const char* name, float def) { addParam(floatParam(id, name, 0.0f, 127.0f, def, "", 0)); };
        auto ch = [&](const char* id, const char* name, std::vector<std::string> c, int def) { addParam(choiceParam(id, name, std::move(c), def)); };
        auto momentary = [&](const char* id, const char* name) { Param p = boolParam(id, name, false); p.automatable = false; addParam(p); };
        addParam(floatParam("level", "Level", -24.0f, 6.0f, 0.0f, "dB", 1));
        // the six faders of the face
        fader("color", "Color", 50);          // preamp gain and limiter drive
        fader("time", "Time", 70);            // delay time (MOD / SHORT / LONG) or tape speed (LOOP)
        fader("cluster", "Cluster", 0);       // extra taps, then diffusion
        fader("tilt", "Tilt EQ", 64);         // up cuts the lows, down cuts the highs
        fader("feedback", "Feedback", 56);    // repeats
        fader("wet", "Wet", 80);              // output of the echoes
        // the five buttons
        ch("scale", "Scale", { "Off", "Chrom", "Harm", "Octave" }, 0);
        ch("motion", "Motion", { "Off", "Sine", "Square", "Env" }, 1);
        ch("mode", "Mode", { "Mod", "Short", "Long", "Loop" }, 1);
        ch("voicing", "Voicing", { "HiFi", "Focus", "Warm", "Analog" }, 0);
        ch("state", "State", { "Digital", "Compress", "Saturate", "Mangle" }, 2);
        // footswitches and the buttons for their hold gestures
        momentary("tap", "Tap");              // left footswitch
        addParam(boolParam("on", "On", true));            // right footswitch: bypass
        addParam(boolParam("hold", "Hold", false));       // right footswitch held: hold / overload
        momentary("stop", "Stop");            // loop: stop / resume
        momentary("clear", "Clear");          // loop: delete
        // the alt layer
        fader("texture", "Texture", 40);      // one character control per state
        fader("rate", "Rate", 30);            // motion speed (glide for Env and sequences)
        fader("depth", "Depth", 20);          // motion range (the interval of a sequence)
        fader("crossover", "Crossover", 64);  // tilt EQ pivot
        fader("diffuse", "Diffuse", 0);       // diffusion
        fader("dry", "Dry", 100);             // dry level
        ch("spread", "Spread", { "Off", "Wide", "Ping" }, 1);
        addParam(boolParam("half", "Half Rate", false));         // 12 bit, half sample rate
        addParam(boolParam("difftype", "Diff Type", false));     // diffusion twice as strong
        addParam(boolParam("plus12", "Boost 12", false));        // +12 dB of preamp
        ch("playdub", "After Rec", { "Play", "Dub" }, 0);
        // the options menu
        addParam(boolParam("scaleign", "Scale Ign", false));     // motion ignores the scale
        addParam(boolParam("step", "Step", false));              // the footswitch steps the motion
        addParam(boolParam("trails", "Trails", false));          // echoes ring out after bypass
        addParam(boolParam("drykill", "Dry Kill", false));       // no dry at the output
        addParam(boolParam("dryclean", "Dry Clean", false));     // dry skips the preamp
        // sync
        ch("sync", "Sync", { "Free", "MPC" }, 0);
        ch("division", "Division", { "1/2", "1/4.", "1/4", "1/8.", "1/8", "1/16" }, 2);
        // preset slots
        ch("preset", "Preset", { "Left", "Live", "Right" }, 1);
        momentary("savel", "Save Left");
        momentary("saver", "Save Right");
        // BENT page: circuit bends, plugin only; every one is inert while Bend is down
        fader("b_clock", "Clock", 0);
        fader("b_bitrot", "Bit Rot", 0);
        fader("b_starve", "Starve", 0);
        fader("b_finger", "Finger", 0);
        fader("b_dropout", "Dropout", 0);
        fader("b_loopback", "Loopback", 0);
        ch("b_diode", "Diodes", { "Si", "Ge", "LED" }, 0);
        addParam(boolParam("b_bend", "Bend", false));
        // 0.3.0: what Division means. Straight is what every older project gets.
        ch("feel", "Feel", { "Straight", "Triplet", "Double" }, 0);
        if (numParams() != kNumParams) mpc::log("Overtimez: parameter count mismatch");

        addPrograms();
        engine_.prepare(48000.0f);
        for (int i = 0; i < kNumParams; ++i) { eff_[i].store(getNormalised(i)); held_[i].store(false); }
        for (auto& sl : slots_) { sl.valid.store(false); for (auto& v : sl.v) v.store(0.0f); }
    }

    void prepare(double sampleRate, int /*maxBlockSize*/) override
    {
        pendingFs_.store(sampleRate > 1000.0 ? sampleRate : 48000.0, std::memory_order_release);
        resetPending_.store(true, std::memory_order_release);
    }

    void reset() override { resetPending_.store(true, std::memory_order_release); }

    void process(mpc::ProcessContext& ctx) override
    {
        const double newFs = pendingFs_.exchange(0.0, std::memory_order_acq_rel);
        if (newFs > 0.0) { fs_ = newFs; engine_.prepare((float)fs_); resetPending_.store(true); }
        if (resetPending_.exchange(false, std::memory_order_acq_rel)) audioReset();
        int ready = kStageReady;
        if (stage_.compare_exchange_strong(ready, kStageReading, std::memory_order_acq_rel))
        {
            applyStaged();
            stage_.store(kStageIdle, std::memory_order_release);
        }
        updatePresetHold();

        const int n = ctx.numFrames;
        Settings s;
        s.levelDb = eff(kLevel);
        s.color = eff(kColor); s.time = eff(kTime); s.cluster = eff(kCluster); s.tilt = eff(kTilt);
        s.feedback = eff(kFeedback); s.wet = eff(kWet);
        s.scale = effInt(kScale); s.motion = effInt(kMotion); s.mode = effInt(kMode); s.voicing = effInt(kVoicing);
        s.state = effInt(kState);
        s.texture = eff(kTexture); s.rate = eff(kRate); s.depth = eff(kDepth); s.crossover = eff(kCrossover);
        s.diffuse = eff(kDiffuse); s.dry = eff(kDry);
        s.spread = effInt(kSpread); s.half = effBool(kHalf); s.diffType = effBool(kDiffType); s.plus12 = effBool(kPlus12);
        s.dub = effInt(kPlayDub) == 1;
        s.scaleIgnore = effBool(kScaleIgnore); s.step = effBool(kStep); s.trails = effBool(kTrails);
        s.dryKill = effBool(kDryKill); s.dryClean = effBool(kDryClean);
        s.on = getBool(kOn); s.hold = getBool(kHold);
        s.bend = effBool(kBend);
        s.bClock = eff(kBClock); s.bBitRot = eff(kBBitRot); s.bStarve = eff(kBStarve); s.bFinger = eff(kBFinger);
        s.bDropout = eff(kBDropout); s.bLoopback = eff(kBLoopback); s.bDiode = effInt(kBDiode);

        // --- the footswitch and its touch companions: each touch flips the parameter ---
        if (s.mode != lastMode_) { lastMode_ = s.mode; tapQ_ = 0.0; }   // MODE turns tap tempo off
        const float tapN = getNormalised(kTap);
        if (tapN != lastTapN_)
        {
            lastTapN_ = tapN;
            if (s.mode == kMod) motionMuted_ = !motionMuted_;                      // MOD: tap toggles the motion
            else if (s.mode == kLoop) ++recCount_;                                 // LOOP: record / play / overdub
            else if (s.step && s.motion != kMoOff) ++stepCount_;                   // STEP: each tap is one step
            else
            {
                if (lastTapSample_ >= 0)
                {
                    const double sec = (double)(sampleCount_ - lastTapSample_) / fs_;
                    if (sec > 0.03 && sec < 13.0) { tapQ_ = sec; tapRef_ = s.time; }
                }
                lastTapSample_ = sampleCount_;
            }
        }
        const float stopN = getNormalised(kStop), clearN = getNormalised(kClear);
        if (stopN != lastStopN_) { lastStopN_ = stopN; ++stopCount_; }
        if (clearN != lastClearN_) { lastClearN_ = clearN; ++clearCount_; }
        sampleCount_ += n;
        if (s.mode == kMod && motionMuted_) s.motion = kMoOff;
        if (s.mode != kMod) motionMuted_ = false;

        // --- tap tempo or the MPC's tempo set the centre time; TIME then moves about it ---
        if (tapQ_ > 0.0) { s.delaySec = tapQ_; s.timeRef = tapRef_; }
        const mpc::Transport& tr = ctx.transport;
        const bool tempoOk = tr.valid && tr.tempoValid && tr.bpm > 20.0 && tr.bpm < 1000.0;
        hostBpm_.store(tempoOk ? (float)tr.bpm : 0.0f, std::memory_order_relaxed);   // for the TIME readout
        if (effInt(kSync) == 1 && tempoOk)
        {
            s.delaySec = 60.0 / tr.bpm * syncQuarters(effInt(kDivision), effInt(kFeel));
            s.timeRef = 64.0f;
        }
        s.recCount = recCount_; s.stopCount = stopCount_; s.clearCount = clearCount_; s.stepCount = stepCount_;

        engine_.set(s);
        const float* inL = ctx.inputs[0];
        const float* inR = ctx.numInputs > 1 ? ctx.inputs[1] : ctx.inputs[0];
        float* outL = ctx.outputs[0];
        float* outR = ctx.numOutputs > 1 ? ctx.outputs[1] : ctx.outputs[0];
        engine_.process(inL, inR, outL, outR, n);
    }

    bool formatValue(int index, float v, std::string& out) override
    {
        char buf[40];
        const int iv = (int)std::lround(v);
        switch (index)
        {
            case kLevel: std::snprintf(buf, sizeof buf, "%+.1f dB", (double)v); out = buf; return true;
            case kColor:
                std::snprintf(buf, sizeof buf, "+%.0f dB", (double)preampDb(v, getBool(kPlus12)));
                out = buf; return true;
            case kTime:
            {
                if (getInt(kMode) == kLoop)
                {
                    float semis = getInt(kScale) != kScOff ? (float)(-quantSemis((v - 64.0f) / 64.0f, getInt(kScale))) : -(v - 64.0f) * (24.0f / 64.0f);
                    std::snprintf(buf, sizeof buf, "%.2fx", (double)std::exp2(semis / 12.0f));
                    out = buf; return true;
                }
                if (getInt(kSync) == 1 && getInt(kMode) != kMod)
                {
                    if (getInt(kScale) != kScOff) { std::snprintf(buf, sizeof buf, "%+d st", -quantSemis((v - 64.0f) / 64.0f, getInt(kScale))); out = buf; return true; }
                    // what really plays: the note after folding into the mode's range, or the time when TIME is off centre
                    const double q = syncQuarters(getInt(kDivision), getInt(kFeel));
                    const double bpm = (double)hostBpm_.load(std::memory_order_relaxed);
                    double sec = 0.0, qPlays = q;
                    if (bpm > 0.0)
                    {
                        float lo, hi; modeRange(getInt(kMode), lo, hi);
                        sec = (double)foldSec((float)(60.0 / bpm * q), lo, hi);
                        qPlays = sec * bpm / 60.0;
                    }
                    const char* note = noteName(qPlays);
                    if (note != nullptr && (std::fabs(v - 64.0f) < 0.5f || bpm <= 0.0)) { out = std::string(note) + " sync"; return true; }
                    sec = std::clamp(sec * std::exp2((double)(v - 64.0f) / 64.0), 0.002, (double)kMaxDelaySec);
                    std::snprintf(buf, sizeof buf, sec < 1.0 ? "%.0f ms" : "%.2f s", sec < 1.0 ? sec * 1000.0 : sec);
                    out = buf; return true;
                }
                if (getInt(kScale) != kScOff)
                {
                    std::snprintf(buf, sizeof buf, "%+d st", -quantSemis((v - 64.0f) / 64.0f, getInt(kScale)));
                    out = buf; return true;
                }
                const float ms = 1000.0f * freeDelaySec(v, getInt(kMode));
                std::snprintf(buf, sizeof buf, ms < 100.0f ? "%.1f ms" : (ms < 1000.0f ? "%.0f ms" : "%.2f s"),
                              ms < 1000.0f ? (double)ms : (double)ms * 0.001);
                out = buf; return true;
            }
            case kCluster: case kDepth: case kDiffuse: case kTexture:
                if (iv <= 0) { out = "0 %"; return true; }
                std::snprintf(buf, sizeof buf, "%d %%", (int)std::lround(v / 1.27f));
                out = buf; return true;
            case kTilt:
            {
                const float pos = (v - 64.0f) / 63.0f;
                if (std::fabs(pos) < 0.04f) { out = "Flat"; return true; }
                std::snprintf(buf, sizeof buf, pos > 0.0f ? "Lows -%.0f dB" : "Highs -%.0f dB", (double)(18.0f * std::fabs(std::min(1.0f, std::fabs(pos)))));
                out = buf; return true;
            }
            case kFeedback:
                if (iv >= 125) { out = "Max"; return true; }
                std::snprintf(buf, sizeof buf, "%d %%", (int)std::lround(v / 1.27f));
                out = buf; return true;
            case kWet:
            {
                if (iv <= 0) { out = "Off"; return true; }
                std::snprintf(buf, sizeof buf, "%+.1f dB", (double)(20.0f * std::log10(wetGain(v))));
                out = buf; return true;
            }
            case kDry:
                if (iv <= 0) { out = "Off"; return true; }
                std::snprintf(buf, sizeof buf, "%+.1f dB", (double)(20.0f * std::log10(std::max(v, 0.01f) * 0.01f)));
                out = buf; return true;
            case kRate:
            {
                const float hz = rateHz(v);
                std::snprintf(buf, sizeof buf, hz < 1.0f ? "%.2f Hz" : "%.1f Hz", (double)hz);
                out = buf; return true;
            }
            case kCrossover:
            {
                const float hz = crossoverHz(v);
                std::snprintf(buf, sizeof buf, hz < 1000.0f ? "%.0f Hz" : "%.1f kHz", hz < 1000.0f ? (double)hz : (double)hz * 0.001);
                out = buf; return true;
            }
            case kTap: case kStop: case kClear: case kSaveL: case kSaveR: out = ""; return true;
            case kBClock:
                if (iv <= 0) { out = "Stock"; return true; }
                std::snprintf(buf, sizeof buf, "/%d", 1 + (int)std::lround(7.0f * std::pow(v / 127.0f, 1.5f)));
                out = buf; return true;
            case kBBitRot: case kBStarve: case kBFinger: case kBDropout: case kBLoopback:
                if (iv <= 0) { out = "Off"; return true; }
                std::snprintf(buf, sizeof buf, "%d %%", (int)std::lround(v / 1.27f));
                out = buf; return true;
            default: break;
        }
        if (index < kNumParams && param(index).kind == mpc::Param::Kind::Float)
        {
            std::snprintf(buf, sizeof buf, "%d", iv);
            out = buf; return true;
        }
        return false;
    }

    // ----- preset slots: saved with the project ---------------------------------------------------------------
    // "OVT1" | u32 nParams | slot L {u8 valid, f32 x n} | slot R {...} | held {u8 x n} | held values {f32 x n}
    void saveExtraState(std::vector<uint8_t>& out) override
    {
        out.clear();
        auto put = [&](const void* p, size_t n) { const uint8_t* b = (const uint8_t*)p; out.insert(out.end(), b, b + n); };
        const uint32_t magic = kMagic, np = kNumParams;
        put(&magic, 4); put(&np, 4);
        for (const SlotA& sl : slots_)
        {
            const uint8_t valid = sl.valid.load() ? 1 : 0;
            put(&valid, 1);
            for (const auto& x : sl.v) { const float f = x.load(); put(&f, 4); }
        }
        for (const auto& h : held_) { const uint8_t b = h.load() ? 1 : 0; put(&b, 1); }
        for (const auto& e : eff_) { const float f = e.load(); put(&f, 4); }
    }

    void loadExtraState(const uint8_t* data, size_t size) override
    {
        uint32_t magic = 0, np = 0;
        if (data == nullptr || size < 8) return;
        std::memcpy(&magic, data, 4); std::memcpy(&np, data + 4, 4);
        // A state from a version with fewer parameters holds fewer. The missing ones get their defaults, never what this
        // instance happens to be set to: an old project must sound the way it was saved.
        if (magic != kMagic || np == 0 || np > (uint32_t)kNumParams) return;
        const size_t slotBytes = 1 + sizeof(float) * np;
        if (size < 8 + 2 * slotBytes + np * (1 + sizeof(float))) return;
        for (int i = (int)np; i < kNumParams; ++i) setNormalised(i, param(i).toNormalised(param(i).def));
        for (;;)   // take the staging buffer (UI thread, microseconds) while the audio thread is not reading it
        {
            int st = stage_.load(std::memory_order_acquire);
            if (st != kStageReading && stage_.compare_exchange_weak(st, kStageWriting, std::memory_order_acq_rel)) break;
            std::this_thread::yield();
        }
        size_t pos = 8;
        for (int k = 0; k < 2; ++k)
        {
            staged_.valid[k] = data[pos] != 0; pos += 1;
            for (int i = (int)np; i < kNumParams; ++i) staged_.v[k][i] = param(i).toNormalised(param(i).def);
            std::memcpy(staged_.v[k], data + pos, sizeof(float) * np); pos += sizeof(float) * np;
        }
        for (int i = 0; i < kNumParams; ++i) staged_.held[i] = i < (int)np && data[pos + i] != 0;
        pos += np;
        for (int i = (int)np; i < kNumParams; ++i) staged_.heldV[i] = param(i).toNormalised(param(i).def);
        std::memcpy(staged_.heldV, data + pos, sizeof(float) * np);
        stage_.store(kStageReady, std::memory_order_release);   // taken over by the audio thread (applyStaged)
    }

private:
    static constexpr uint32_t kMagic = 0x3154564F;   // "OVT1"
    struct SlotA { std::atomic<bool> valid; std::atomic<float> v[kNumParams]; };
    struct Staged { bool valid[2]; float v[2][kNumParams]; bool held[kNumParams]; float heldV[kNumParams]; };

    static mpc::PluginInfo makeInfo()
    {
        mpc::PluginInfo i;
        i.name = "Overtimez";
        i.vendor = "GreasyCratez";
        i.uniqueId = MPC_FOURCC('O', 'v', 't', 'z');   // == "uid" in plugin.json
        i.version = 3000;
        i.isInstrument = false;
        i.numInputs = 2;
        i.numOutputs = 2;
        i.sendsMidi = false;
        i.wantsMidi = false;
        i.tailSamples = 0;     // the echoes ring on
        return i;
    }

    // What a preset slot stores: everything that shapes the sound, not the footswitches, the toggle itself, the
    // momentary buttons or the output level.
    static bool inPreset(int i)
    {
        return i != kLevel && i != kTap && i != kPreset && i != kOn && i != kHold && i != kStop && i != kClear &&
               i != kSaveL && i != kSaveR;
    }

    float eff(int i) const { return param(i).toPlain(eff_[i].load(std::memory_order_relaxed)); }
    int effInt(int i) const { return (int)std::lround(eff(i)); }
    bool effBool(int i) const { return eff(i) >= 0.5f; }

    // Audio thread only. The preset toggle, the pedal's way: moving it to L or R plays that slot without moving any
    // control (the pedal's motorized faders would jump; ours show the stored value as soon as the control is touched);
    // each held value lets go as soon as its own control is touched. LIVE releases them all. SAVE L / SAVE R store
    // what is playing now.
    void updatePresetHold()
    {
        for (int k = 0; k < 2; ++k)
        {
            const int p = k == 0 ? kSaveL : kSaveR;
            const float sv = getNormalised(p);
            if (sv == lastSave_[k]) continue;
            lastSave_[k] = sv;
            for (int i = 0; i < kNumParams; ++i) slots_[k].v[i].store(inPreset(i) ? eff_[i].load() : 0.0f);
            slots_[k].valid.store(true);
        }
        const int pr = getInt(kPreset);
        if (pr != lastPreset_)
        {
            lastPreset_ = pr;
            const bool recall = pr != 1 && slots_[pr == 0 ? 0 : 1].valid.load();
            for (int i = 0; i < kNumParams; ++i)
            {
                const bool hold = recall && inPreset(i);
                held_[i].store(hold);
                if (hold) { eff_[i].store(slots_[pr == 0 ? 0 : 1].v[i].load()); heldAt_[i] = getNormalised(i); }
            }
        }
        for (int i = 0; i < kNumParams; ++i)
        {
            const float cur = getNormalised(i);
            if (held_[i].load(std::memory_order_relaxed))
            {
                if (cur == heldAt_[i]) continue;
                held_[i].store(false, std::memory_order_relaxed);
            }
            eff_[i].store(cur, std::memory_order_relaxed);
        }
    }

    void audioReset()
    {
        engine_.reset();
        tapQ_ = 0.0; tapRef_ = 64.0f; lastTapSample_ = -1; lastTapN_ = getNormalised(kTap);
        lastStopN_ = getNormalised(kStop); lastClearN_ = getNormalised(kClear);
        lastMode_ = getInt(kMode); motionMuted_ = false;
        lastSave_[0] = getNormalised(kSaveL); lastSave_[1] = getNormalised(kSaveR);
        lastPreset_ = getInt(kPreset);
        for (int i = 0; i < kNumParams; ++i) { held_[i].store(false); eff_[i].store(getNormalised(i)); }
    }

    void applyStaged()
    {
        for (int k = 0; k < 2; ++k)
        {
            for (int i = 0; i < kNumParams; ++i) slots_[k].v[i].store(staged_.v[k][i]);
            slots_[k].valid.store(staged_.valid[k]);
        }
        for (int i = 0; i < kNumParams; ++i)
        {
            const bool hold = staged_.held[i] && inPreset(i);
            held_[i].store(hold);
            if (hold) { eff_[i].store(staged_.heldV[i]); heldAt_[i] = getNormalised(i); }
        }
    }

    // ----- factory programs ------------------------------------------------------------------------------------
    void addPrograms()
    {
        std::vector<float> def((size_t)numParams());
        for (int i = 0; i < numParams(); ++i) def[(size_t)i] = param(i).def;
        struct KV { int p; float v; };
        auto prog = [&](const char* name, std::initializer_list<KV> kv) {
            std::vector<float> v = def;
            for (const KV& x : kv) v[(size_t)x.p] = x.v;
            addProgram(name, v);
        };
        prog("Init", {});
        prog("Nice Delay", { { kColor, 55 }, { kTime, 70 }, { kFeedback, 56 }, { kWet, 86 }, { kMotion, 1 }, { kDepth, 25 }, { kRate, 30 } });
        prog("Soft Chorus", { { kMode, kMod }, { kTime, 40 }, { kFeedback, 18 }, { kCluster, 34 }, { kState, kCompress }, { kTexture, 70 },
                              { kMotion, 1 }, { kDepth, 60 }, { kRate, 46 }, { kWet, 100 }, { kDry, 100 } });
        prog("Slap Double", { { kTime, 12 }, { kFeedback, 24 }, { kCluster, 22 }, { kVoicing, kWarm }, { kState, kSaturate }, { kTexture, 50 },
                              { kWet, 92 }, { kMotion, 0 }, { kColor, 60 } });
        prog("Sagging Echoes", { { kTime, 92 }, { kFeedback, 88 }, { kState, kCompress }, { kTexture, 85 }, { kColor, 60 },
                                 { kVoicing, kFocus }, { kWet, 88 }, { kMotion, 1 }, { kDepth, 18 } });
        prog("Bouncy Steps", { { kScale, kHarm }, { kMotion, kSquare }, { kDepth, 126 }, { kRate, 72 }, { kTime, 64 }, { kFeedback, 52 },
                               { kState, kDigital }, { kWet, 100 }, { kSpread, kPing } });
        prog("Starved Flange", { { kMode, kMod }, { kTime, 22 }, { kFeedback, 96 }, { kState, kMangle }, { kTexture, 70 }, { kColor, 34 },
                                 { kMotion, 1 }, { kDepth, 66 }, { kRate, 26 }, { kWet, 88 }, { kDry, 80 } });
        prog("Cluster Wash", { { kTime, 80 }, { kCluster, 88 }, { kFeedback, 72 }, { kState, kMangle }, { kTexture, 56 }, { kDiffuse, 72 },
                               { kColor, 60 }, { kVoicing, kWarm }, { kWet, 84 }, { kMotion, 0 } });
        prog("Crushed Analog", { { kVoicing, kAnalog }, { kTime, 76 }, { kFeedback, 72 }, { kState, kSaturate }, { kTexture, 62 }, { kColor, 72 },
                                 { kMotion, 1 }, { kDepth, 38 }, { kRate, 22 }, { kWet, 100 } });
        prog("Crumbling Repeater", { { kMode, kLong }, { kTime, 52 }, { kFeedback, 96 }, { kState, kSaturate }, { kTexture, 44 },
                                     { kVoicing, kAnalog }, { kDry, 0 }, { kWet, 108 }, { kMotion, 1 }, { kDepth, 30 }, { kTrails, 1 } });
        prog("Slow Dissolve", { { kMode, kLong }, { kTime, 64 }, { kFeedback, 116 }, { kState, kDigital }, { kDiffuse, 92 }, { kDiffType, 1 },
                                { kCluster, 30 }, { kWet, 88 }, { kMotion, 0 }, { kSpread, kWide } });
        prog("Octave Up Echo", { { kScale, kOct }, { kTime, 20 }, { kFeedback, 62 }, { kState, kDigital }, { kWet, 100 }, { kMotion, 0 } });
        prog("Dub Rack", { { kTime, 86 }, { kFeedback, 82 }, { kVoicing, kAnalog }, { kTilt, 84 }, { kCrossover, 80 }, { kState, kSaturate },
                           { kTexture, 36 }, { kWet, 90 }, { kMotion, 1 }, { kDepth, 12 } });
        prog("Lo-Fi Half Speed", { { kHalf, 1 }, { kVoicing, kWarm }, { kTime, 72 }, { kFeedback, 60 }, { kState, kSaturate }, { kTexture, 30 },
                                   { kWet, 96 }, { kMotion, 1 }, { kDepth, 22 }, { kRate, 14 } });
        prog("Phrase Looper", { { kMode, kLoop }, { kTime, 64 }, { kFeedback, 127 }, { kState, kDigital }, { kVoicing, kHiFi }, { kWet, 100 },
                                { kDry, 100 }, { kMotion, 0 } });
        prog("Bent: Underclocked", { { kTime, 78 }, { kFeedback, 70 }, { kState, kSaturate }, { kMotion, 0 }, { kBend, 1 }, { kBClock, 100 }, { kBBitRot, 44 } });
        prog("Bent: Cold Joints", { { kTime, 84 }, { kFeedback, 80 }, { kVoicing, kAnalog }, { kBend, 1 }, { kBDropout, 84 }, { kBFinger, 54 }, { kBStarve, 30 } });
        prog("Bent: Loopback Howl", { { kTime, 60 }, { kFeedback, 70 }, { kState, kMangle }, { kTexture, 50 }, { kBend, 1 }, { kBLoopback, 88 },
                                      { kBStarve, 40 }, { kBDiode, 2 } });
        prog("Bent: Rotten Bits", { { kTime, 90 }, { kFeedback, 76 }, { kState, kCompress }, { kTexture, 60 }, { kBend, 1 }, { kBBitRot, 110 },
                                    { kBClock, 44 }, { kBDiode, 1 } });
    }

    Engine engine_;
    double fs_ = 48000.0;
    int64_t sampleCount_ = 0, lastTapSample_ = -1;
    double tapQ_ = 0.0;
    std::atomic<float> hostBpm_{ 0.0f };   // the MPC's tempo, 0 = none yet; written by process(), read by the readout
    float tapRef_ = 64.0f, lastTapN_ = 0.0f, lastStopN_ = 0.0f, lastClearN_ = 0.0f;
    int lastMode_ = 1;
    bool motionMuted_ = false;
    uint32_t recCount_ = 0, stopCount_ = 0, clearCount_ = 0, stepCount_ = 0;
    std::atomic<double> pendingFs_{ 0.0 };
    std::atomic<bool> resetPending_{ true };
    SlotA slots_[2];
    std::atomic<float> eff_[kNumParams];
    std::atomic<bool> held_[kNumParams];
    float heldAt_[kNumParams] = {};
    float lastSave_[2] = { 0.0f, 0.0f };
    int lastPreset_ = 1;
    enum { kStageIdle, kStageWriting, kStageReady, kStageReading };
    Staged staged_{};
    std::atomic<int> stage_{ kStageIdle };
};

GC_PLUGIN_ENTRY(Overtimez)
