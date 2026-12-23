// plugin_test.cpp - Overtimez, the plugin class itself (not the engine alone), driven in-process the way the host does:
// every factory program rendered (finite, under full scale, not silent, a tail where one belongs), the MPC's tempo
// (the MPC always reports one, host_sim does not), the preset slots, the state round trip and a random-parameter stress
// that also flips every footswitch.
//
// SPDX-License-Identifier: MIT
#include "mpc_plugin.h"
#define GC_PLUGIN_ENTRY(x)   // the plugin's .cpp ends with GC_PLUGIN_ENTRY; the test supplies its own empty one
#include "../src/Overtimez.cpp"
#include "state_0_1_4.h"

#include <cstdio>
#include <memory>
#include <random>
#include <vector>

static int fails = 0;
#define CHECK(c, ...) do { if (!(c)) { ++fails; std::printf("FAIL line %d: ", __LINE__); std::printf(__VA_ARGS__); std::printf("\n"); } } while (0)

struct Host
{
    std::unique_ptr<Overtimez> p;
    std::vector<float> L, R;
    bool tempo = false;
    double bpm = 90.0;
    Host() : p(new Overtimez()) { p->prepare(48000.0, 512); p->reset(); }
    // one block; in = generator of the input sample
    template <class F> void block(int n, int start, F gen)
    {
        L.assign((size_t)n, 0.0f); R.assign((size_t)n, 0.0f);
        for (int i = 0; i < n; ++i) { gen(start + i, L[(size_t)i], R[(size_t)i]); }
        const float* in[2] = { L.data(), R.data() };
        float* out[2] = { L.data(), R.data() };   // in place, as the MPC does
        std::vector<float> iL = L, iR = R;
        const float* in2[2] = { iL.data(), iR.data() };
        (void)in;
        mpc::ProcessContext ctx;
        ctx.inputs = in2; ctx.outputs = out; ctx.numInputs = 2; ctx.numOutputs = 2; ctx.numFrames = n; ctx.sampleRate = 48000.0;
        ctx.transport.valid = true; ctx.transport.tempoValid = tempo; ctx.transport.bpm = bpm;
        p->process(ctx);
    }
};

static float pluck(int i)   // a plucked note every 0.9 s for the first 3 notes: decaying 220 Hz with a couple of harmonics
{
    const float t = (float)(i % 43200) / 48000.0f;
    const int note = i / 43200;
    if (note >= 3) return 0.0f;
    const float f = 220.0f * (note == 1 ? 1.26f : (note == 2 ? 1.5f : 1.0f));
    const float e = std::exp(-4.0f * t);
    return 0.22f * e * (std::sin(2.0f * 3.14159265f * f * t) + 0.4f * std::sin(2.0f * 3.14159265f * 2.0f * f * t));
}

static void testPrograms()
{
    std::printf("-- every factory program (4 s of notes, 8 s of tail, 90 BPM host tempo)\n");
    for (int pi = 0; pi < 40; ++pi)
    {
        Host h; h.tempo = true;
        if (pi >= h.p->numPrograms()) break;
        h.p->setProgram(pi);
        const int total = 12 * 48000, noteEnd = 3 * 43200;
        std::vector<float> oL, oR;
        for (int d = 0; d < total; d += 128)
        {
            h.block(128, d, [&](int i, float& l, float& r) { l = pluck(i); r = 0.8f * pluck(i + 40); });
            oL.insert(oL.end(), h.L.begin(), h.L.end()); oR.insert(oR.end(), h.R.begin(), h.R.end());
        }
        double mx = 0, e0 = 0, eTail = 0, eL = 0, eR = 0; bool fin = true;
        for (int i = 0; i < total; ++i)
        {
            fin = fin && std::isfinite(oL[(size_t)i]) && std::isfinite(oR[(size_t)i]);
            mx = std::max(mx, (double)std::max(std::fabs(oL[(size_t)i]), std::fabs(oR[(size_t)i])));
            if (i < noteEnd) { e0 += (double)oL[(size_t)i] * oL[(size_t)i]; eL += (double)oL[(size_t)i] * oL[(size_t)i]; eR += (double)oR[(size_t)i] * oR[(size_t)i]; }
            if (i >= noteEnd + 2400 && i < noteEnd + 14400) eTail += (double)oL[(size_t)i] * oL[(size_t)i];
        }
        const double rms = std::sqrt(e0 / noteEnd), tail = std::sqrt(eTail / 12000.0);
        const char* nm = h.p->programName(pi);
        const bool loop = std::strstr(nm, "Looper") != nullptr || h.p->get(kMode) < 0.5f;   // a loop has no tail; MOD echoes die in tens of ms
        std::printf("   %-22s peak %.3f  rms %.3f  tail %.4f  L/R %.2f\n", nm, mx, rms, tail, std::sqrt((eL + 1e-12) / (eR + 1e-12)));
        CHECK(fin && mx < 0.999, "%s: finite %d peak %.4f", nm, (int)fin, mx);
        CHECK(rms > 0.01, "%s is silent", nm);
        if (!loop) CHECK(tail > 3e-4, "%s has no tail (%.6f)", nm, tail);
        // not one-sided
        CHECK(eL / (eR + 1e-12) < 6.0 && eR / (eL + 1e-12) < 6.0, "%s is one-sided", nm);
    }
}

static void testTempo()
{
    std::printf("-- the MPC's tempo sets the delay\n");
    Host h; h.tempo = true; h.bpm = 90.0;
    h.p->set(kSync, 1); h.p->set(kDivision, 2);   // 1/4
    h.p->set(kDry, 0); h.p->set(kFeedback, 0); h.p->set(kWet, 127); h.p->set(kMotion, 0); h.p->set(kColor, 0); h.p->set(kTime, 64);
    std::vector<float> o;
    for (int d = 0; d < 2 * 48000; d += 128) { h.block(128, d, [](int, float& l, float& r) { l = r = 0.0f; }); }
    for (int d = 0; d < 3 * 48000; d += 128)
    {
        h.block(128, d, [&](int i, float& l, float& r) { l = r = (i == 0) ? 0.5f : 0.0f; });
        o.insert(o.end(), h.L.begin(), h.L.end());
    }
    int best = 0; float bv = 0;
    for (size_t i = 8; i < o.size(); ++i) if (std::fabs(o[i]) > bv) { bv = std::fabs(o[i]); best = (int)i; }
    const double expect = 60.0 / 90.0 * 48000.0;
    std::printf("   1/4 at 90 BPM: lag %d, expected %.0f\n", best, expect);
    CHECK(std::fabs((double)best - expect) < 6.0, "synced lag");
}

static int echoLag(Host& h)   // samples from an impulse to its loudest echo, after 3 s of settling
{
    for (int d = 0; d < 3 * 48000; d += 128) h.block(128, d, [](int, float& l, float& r) { l = r = 0.0f; });
    int best = 0; float bv = 0;
    for (int d = 0; d < 6 * 48000; d += 128)
    {
        h.block(128, d, [&](int i, float& l, float& r) { l = r = (i == 0) ? 0.5f : 0.0f; });
        for (int i = 0; i < 128; ++i) if (d + i >= 8 && std::fabs(h.L[(size_t)i]) > bv) { bv = std::fabs(h.L[(size_t)i]); best = d + i; }
    }
    return best;
}

static void testFeel()
{
    std::printf("-- Feel: triplets and doubled notes at 96 BPM, and what the TIME readout says\n");
    struct C { int mode, div, feel; float time; double quarters; const char* text; };
    const C cases[] = {
        { kShort, 2, kStraight, 64, 1.0, "1/4 sync" }, { kShort, 2, kTriplet, 64, 2.0 / 3.0, "1/4T sync" },
        { kShort, 4, kTriplet, 64, 1.0 / 3.0, "1/8T sync" }, { kShort, 5, kTriplet, 64, 1.0 / 6.0, "1/16T sync" },
        { kLong, 0, kStraight, 64, 2.0, "1/2 sync" }, { kLong, 0, kTriplet, 64, 4.0 / 3.0, "1/2T sync" },
        { kLong, 0, kDouble, 64, 4.0, "1/1 sync" }, { kLong, 1, kDouble, 64, 3.0, "1/2. sync" },
        { kShort, 0, kStraight, 64, 1.0, "1/4 sync" },          // too long for SHORT: halves, and says so
        { kShort, 0, kDouble, 64, 1.0, "1/4 sync" },
        { kShort, 2, kStraight, 70, std::exp2(6.0 / 64.0), "667 ms" },   // TIME off centre: the real time
    };
    for (const C& c : cases)
    {
        Host h; h.tempo = true; h.bpm = 96.0;
        h.p->set(kSync, 1); h.p->set(kMode, (float)c.mode); h.p->set(kDivision, (float)c.div); h.p->set(kFeel, (float)c.feel);
        h.p->set(kDry, 0); h.p->set(kFeedback, 0); h.p->set(kWet, 127); h.p->set(kMotion, 0); h.p->set(kColor, 0); h.p->set(kTime, c.time);
        const double expect = 60.0 / 96.0 * c.quarters * 48000.0;
        const int lag = echoLag(h);
        std::string t; h.p->formatValue(kTime, c.time, t);
        std::printf("   mode %d div %-4s feel %d time %.0f: lag %d, expected %.0f, reads \"%s\"\n", c.mode, kDivName[c.div], c.feel, (double)c.time, lag, expect, t.c_str());
        CHECK(std::fabs((double)lag - expect) < 6.0, "Feel lag");
        CHECK(t == c.text, "TIME reads \"%s\", not \"%s\"", t.c_str(), c.text);
    }
}

// Projects saved with 0.1.4 must come back exactly: same values, same preset slots, same automation, Feel on Straight.
static void testOldProjects()
{
    std::printf("-- a project saved with 0.1.4\n");
    Host h; h.tempo = true; h.bpm = 96.0;
    h.p->set(kFeel, kDouble);      // worst case: loaded over an instance already in use
    CHECK(h.p->internalLoadState(kState014, sizeof kState014), "0.1.4 state refused");
    CHECK(h.p->getInt(kSync) == 1 && h.p->getInt(kMode) == kLong && h.p->getInt(kDivision) == 3 && h.p->getInt(kPreset) == 0, "0.1.4 values");
    CHECK(h.p->getInt(kFeel) == kStraight, "an old project must load with Feel on Straight");
    std::vector<uint8_t> x; h.p->reset();
    h.block(128, 0, [](int, float& l, float& r) { l = r = 0.0f; });
    h.p->saveExtraState(x);
    const size_t np = (size_t)h.p->numParams();
    auto slot = [&](int k, int i) { float f; std::memcpy(&f, x.data() + 8 + (size_t)k * (1 + 4 * np) + 1 + 4 * (size_t)i, 4); return h.p->param(i).toPlain(f); };
    CHECK(std::lround(slot(0, kDivision)) == 0 && std::lround(slot(1, kDivision)) == 4 && slot(0, kFeel) < 0.5f && slot(1, kFeel) < 0.5f, "0.1.4 preset slots");
    // Automation lanes hold 0..1: the six released divisions keep their places.
    const char* rel[6] = { "1/2", "1/4.", "1/4", "1/8.", "1/8", "1/16" };
    CHECK(h.p->param(kDivision).choices.size() == 6 && kFeel == 46, "the released Division list or parameter order changed");
    for (int k = 0; k < 6; ++k) { h.p->setNormalised(kDivision, (float)k / 5.0f); CHECK(h.p->param(kDivision).choices[(size_t)h.p->getInt(kDivision)] == rel[k], "Division %d", k); }
}

static void testPresetsAndState()
{
    std::printf("-- preset slots and the state round trip\n");
    Host h;
    auto render = [&](int blocks)
    {
        double e = 0;
        for (int b = 0; b < blocks; ++b)
        {
            h.block(128, b * 128, [](int i, float& l, float& r) { l = r = 0.3f * std::sin(0.03f * (float)i); });
            for (float v : h.L) e += (double)v * v;
        }
        return std::sqrt(e / (blocks * 128.0));
    };
    h.p->set(kWet, 20); h.p->set(kFeedback, 0); h.p->set(kDry, 0);
    render(40);
    h.p->set(kSaveL, 1);                       // a touch
    render(4);
    h.p->set(kWet, 120); render(40);
    const double loud = render(100);
    h.p->set(kPreset, 0);                      // LEFT: plays the saved slot, the wet fader is not touched
    render(10);
    const double left = render(100);
    h.p->set(kPreset, 1);                      // LIVE
    render(10);
    const double live = render(100);
    std::printf("   rms: live-hot %.3f, left slot %.3f, live again %.3f\n", loud, left, live);
    CHECK(left < 0.6 * loud && std::fabs(live - loud) < 0.1 * loud, "preset slot recall");
    std::vector<uint8_t> st;
    h.p->saveExtraState(st);
    Host h2;
    h2.p->loadExtraState(st.data(), st.size());
    h2.block(128, 0, [](int i, float& l, float& r) { l = r = 0.3f * std::sin(0.03f * (float)i); });
    bool fin = true; for (float v : h2.L) fin = fin && std::isfinite(v);
    CHECK(fin && st.size() > 100, "state round trip");
    std::printf("   extra state: %zu bytes\n", st.size());
}

static void testStress()
{
    std::printf("-- stress through the plugin: random parameters and footswitches, 40 s\n");
    std::mt19937 g(42);
    std::uniform_real_distribution<float> uni(-1.0f, 1.0f);
    Host h; h.tempo = true;
    bool fin = true; double mx = 0;
    const int np = h.p->numParams();
    for (int b = 0; b < int(40.0 * 48000.0 / 128.0); ++b)
    {
        if (b % 3 == 0)
            for (int k = 0; k < 4; ++k)
            {
                const int i = (int)(g() % (unsigned)np);
                if (i == kLevel) continue;
                h.p->setNormalised(i, (float)(g() % 1001) / 1000.0f);
            }
        if (b % 97 == 0) h.p->setNormalised(kTap, (b / 97) % 2 ? 1.0f : 0.0f);
        h.block(128, b * 128, [&](int, float& l, float& r) { l = 0.3f * uni(g); r = 0.3f * uni(g); });
        for (int i = 0; i < 128; ++i) { fin = fin && std::isfinite(h.L[(size_t)i]) && std::isfinite(h.R[(size_t)i]); mx = std::max(mx, (double)std::max(std::fabs(h.L[(size_t)i]), std::fabs(h.R[(size_t)i]))); }
    }
    std::printf("   finite %d, peak %.4f\n", (int)fin, mx);
    CHECK(fin && mx <= 1.0001, "stress finite %d peak %.4f", (int)fin, mx);
}

int main()
{
    setvbuf(stdout, nullptr, _IONBF, 0);
    testPrograms();
    testTempo();
    testFeel();
    testOldProjects();
    testPresetsAndState();
    testStress();
    std::printf(fails ? "\n%d FAILED\n" : "\nALL PASSED\n", fails);
    return fails ? 1 : 0;
}
