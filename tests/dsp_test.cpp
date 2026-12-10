// dsp_test.cpp - Overtimez engine tests (drives src/overtimez_engine.h directly, no plugin framework).
//
// Measures the core echo rather than assuming it: delay time (free, synced, tapped, scaled), the repeat frequency
// response of every voicing, the tilt EQ, the cluster taps, feedback stability at the top in every state and voicing,
// the hold, the loop (length, wrap without a click, speed, overdub), motion, the bends (Bend Off bit-identical) and a
// random-parameter stress in every mode. Exit code 0 = all passed.
//
// SPDX-License-Identifier: MIT
#include "overtimez_engine.h"

#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <memory>
#include <random>
#include <vector>

using namespace ovt;

static int fails = 0;
#define CHECK(c, ...) do { if (!(c)) { ++fails; std::printf("FAIL line %d: ", __LINE__); std::printf(__VA_ARGS__); std::printf("\n"); } } while (0)

constexpr float FS = 48000.0f;

static Settings plain()   // a clean, dry-less, single-echo starting point for measuring
{
    Settings s;
    s.color = 0; s.cluster = 0; s.tilt = 64; s.feedback = 0; s.wet = 127; s.dry = 0; s.diffuse = 0;
    s.scale = kScOff; s.motion = kMoOff; s.mode = kShort; s.voicing = kHiFi; s.state = kDigital; s.spread = kSpOff;
    s.texture = 0; s.crossover = 64; s.levelDb = 0.0f;
    return s;
}

struct Rig
{
    std::unique_ptr<Engine> e;
    std::vector<float> oL, oR;
    Rig() : e(new Engine()) { e->prepare(FS); }
    // run n frames of input from a generator, in blocks of 128 (or random sizes)
    template <class F> void run(int n, F gen, int block = 128)
    {
        std::vector<float> iL((size_t)block), iR((size_t)block), a((size_t)block), b((size_t)block);
        for (int done = 0; done < n; done += block)
        {
            const int m = std::min(block, n - done);
            for (int i = 0; i < m; ++i) { float l, r; gen(done + i, l, r); iL[(size_t)i] = l; iR[(size_t)i] = r; }
            e->process(iL.data(), iR.data(), a.data(), b.data(), m);
            oL.insert(oL.end(), a.begin(), a.begin() + m);
            oR.insert(oR.end(), b.begin(), b.begin() + m);
        }
    }
    void clear() { oL.clear(); oR.clear(); }
};

static auto silence = [](int, float& l, float& r) { l = r = 0.0f; };

static int peakIndex(const std::vector<float>& v, int from)
{
    int best = from; float bv = 0.0f;
    for (int i = from; i < (int)v.size(); ++i) if (std::fabs(v[(size_t)i]) > bv) { bv = std::fabs(v[(size_t)i]); best = i; }
    return best;
}

// echo lag in samples of a unit impulse after the engine has settled
static double measureLag(const Settings& s, int settle = 96000)
{
    Rig r;
    r.e->set(s);
    r.run(settle, silence);
    r.clear();
    r.run(int(14.0f * FS), [](int i, float& l, float& rr) { l = rr = (i == 0) ? 0.5f : 0.0f; });
    return (double)peakIndex(r.oL, 4);
}

static double rmsOf(const std::vector<float>& v, int a, int b)
{
    double s = 0; for (int i = a; i < b; ++i) s += (double)v[(size_t)i] * v[(size_t)i];
    return std::sqrt(s / std::max(1, b - a));
}

// steady-state gain of the first echo at f Hz (feedback 0), relative to the input amplitude
static double echoGainDb(Settings s, float f)
{
    Rig r;
    s.mode = kShort; s.time = 20;   // ~90 ms
    r.e->set(s);
    const float amp = 0.05f;
    r.run(int(1.2f * FS), [&](int i, float& l, float& rr) { l = rr = amp * std::sin(2.0f * kPi * f * (float)i / FS); });
    const int n = (int)r.oL.size();
    const double out = rmsOf(r.oL, n - 24000, n);
    return 20.0 * std::log10(out / (amp * 0.7071) + 1e-9);
}

static void testDelayTimes()
{
    std::printf("-- delay time accuracy\n");
    struct C { const char* name; Settings s; double expectSec; };
    std::vector<C> cs;
    { Settings s = plain(); s.time = 64; cs.push_back({ "short, free, time 64", s, freeDelaySec(64, kShort) }); }
    { Settings s = plain(); s.time = 0; cs.push_back({ "short, free, time 0 (46 ms)", s, 0.046 }); }
    { Settings s = plain(); s.time = 127; cs.push_back({ "short, free, time 127 (736 ms)", s, 0.736 }); }
    { Settings s = plain(); s.mode = kMod; s.time = 64; cs.push_back({ "mod, free, time 64", s, freeDelaySec(64, kMod) }); }
    { Settings s = plain(); s.mode = kLong; s.time = 64; cs.push_back({ "long, free, time 64", s, freeDelaySec(64, kLong) }); }
    { Settings s = plain(); s.mode = kLong; s.time = 127; cs.push_back({ "long, free, time 127 (12.2 s)", s, 12.2 }); }
    { Settings s = plain(); s.delaySec = 0.375; s.timeRef = 64; s.time = 64; cs.push_back({ "synced 0.375 s", s, 0.375 }); }
    { Settings s = plain(); s.delaySec = 0.30; s.timeRef = 40; s.time = 72; cs.push_back({ "tapped 0.30 s, time +32 (x sqrt2)", s, 0.30 * std::sqrt(2.0) }); }
    { Settings s = plain(); s.scale = kOct; s.time = 127; cs.push_back({ "scale octave, time top (x2)", s, centreSec(kShort) * 2.0 }); }
    { Settings s = plain(); s.scale = kOct; s.time = 0; cs.push_back({ "scale octave, time bottom (x0.5)", s, centreSec(kShort) * 0.5 }); }
    { Settings s = plain(); s.scale = kChrom; s.time = 64 + 32; cs.push_back({ "scale chromatic, +6 steps", s, centreSec(kShort) * std::pow(2.0, 6.0 / 12.0) }); }
    { Settings s = plain(); s.scale = kHarm; s.time = 64 + 64; cs.push_back({ "scale harmonic, top (+12)", s, centreSec(kShort) * 2.0 }); }
    for (const C& c : cs)
    {
        const double lag = measureLag(c.s), exp_ = c.expectSec * FS;
        std::printf("   %-38s lag %9.1f  expected %9.1f  (%+.2f ms)\n", c.name, lag, exp_, 1000.0 * (lag - exp_) / FS);
        // the voicing filters delay the peak by a few samples
        CHECK(std::fabs(lag - exp_) <= 5.0, "%s: lag %.1f vs %.1f", c.name, lag, exp_);
    }
}

static void testVoicings()
{
    std::printf("-- repeat frequency response per voicing (first echo, dB re 1 kHz)\n");
    const float fr[] = { 100, 300, 1000, 3000, 5000, 8000, 12000 };
    double tab[4][7];
    const char* names[4] = { "HiFi", "Focus", "Warm", "Analog" };
    for (int v = 0; v < 4; ++v)
    {
        Settings s = plain(); s.voicing = v;
        double ref = echoGainDb(s, 1000.0f);
        std::printf("   %-7s", names[v]);
        for (int k = 0; k < 7; ++k) { tab[v][k] = echoGainDb(s, fr[k]) - ref; std::printf(" %6.1f", tab[v][k]); }
        std::printf("   (1 kHz absolute %.1f dB)\n", ref);
    }
    std::printf("   freq:  ");
    for (float f : fr) std::printf(" %6.0f", (double)f);
    std::printf("\n");
    CHECK(tab[0][6] > -3.5 && tab[0][0] > -1.5, "HiFi should be flat: %.1f / %.1f", tab[0][6], tab[0][0]);
    CHECK(tab[1][0] < -5.0 && tab[1][5] < -6.0, "Focus should shave both ends: %.1f / %.1f", tab[1][0], tab[1][5]);
    CHECK(tab[2][5] < -6.0 && tab[2][4] < 3.0 && tab[2][6] < -20.0, "Warm: %.1f / %.1f", tab[2][5], tab[2][3]);
    CHECK(tab[3][4] < -9.0 && tab[3][5] < -20.0, "Analog should be dark: %.1f / %.1f", tab[3][4], tab[3][5]);
    CHECK(tab[3][3] < tab[2][3] - 2.0, "Analog darker than Warm at 3 kHz");
    for (int a = 0; a < 4; ++a)
        for (int b = a + 1; b < 4; ++b)
        {
            double md = 0; for (int k = 0; k < 7; ++k) md = std::max(md, std::fabs(tab[a][k] - tab[b][k]));
            CHECK(md > 3.0, "%s and %s are not audibly distinct (max diff %.1f dB)", names[a], names[b], md);
        }
}

static void testTilt()
{
    std::printf("-- tilt EQ\n");
    Settings s = plain();
    const double flat100 = echoGainDb(s, 100), flat8k = echoGainDb(s, 8000);
    s.tilt = 127; const double up100 = echoGainDb(s, 100), up8k = echoGainDb(s, 8000);
    s.tilt = 0; const double dn100 = echoGainDb(s, 100), dn8k = echoGainDb(s, 8000);
    std::printf("   100 Hz: flat %.1f, up %.1f, down %.1f   8 kHz: flat %.1f, up %.1f, down %.1f\n", flat100, up100, dn100, flat8k, up8k, dn8k);
    CHECK(up100 < flat100 - 10.0 && std::fabs(up8k - flat8k) < 3.0, "tilt up should cut the lows");
    CHECK(dn8k < flat8k - 10.0 && std::fabs(dn100 - flat100) < 3.0, "tilt down should cut the highs");
}

static void testCluster()
{
    std::printf("-- cluster taps\n");
    Settings s = plain(); s.time = 64;
    const int D = (int)std::lround(freeDelaySec(64, kShort) * FS);
    auto energyAt = [&](const Settings& st, int centre)
    {
        Rig r; r.e->set(st); r.run(48000, silence); r.clear();
        r.run(int(1.5f * FS), [](int i, float& l, float& rr) { l = rr = (i == 0) ? 0.5f : 0.0f; });
        double e = 0; for (int i = centre - 40; i <= centre + 40; ++i) e = std::max(e, (double)std::fabs(r.oL[(size_t)i]));
        return e;
    };
    const double main0 = energyAt(s, D);
    const double tap0 = energyAt(s, D / 2);
    s.cluster = 30;
    const double tap1 = energyAt(s, D / 2), main1 = energyAt(s, D);
    std::printf("   half-time tap: off %.3f, cluster 30 %.3f (main %.3f -> %.3f)\n", tap0, tap1, main0, main1);
    CHECK(tap0 < 0.01 && tap1 > 0.25 * main0, "cluster tap at D/2 missing");
}

static void testStability()
{
    std::printf("-- feedback stability at the top, every state x voicing (20 s of notes and noise)\n");
    std::mt19937 rng(7);
    std::uniform_real_distribution<float> uni(-1.0f, 1.0f);
    const char* sn[4] = { "digital", "compress", "saturate", "mangle" };
    const char* vn[4] = { "hifi", "focus", "warm", "analog" };
    double worst = 0.0;
    for (int st = 0; st < 4; ++st)
        for (int vo = 0; vo < 4; ++vo)
            for (int sp = 0; sp < 3; sp += 2)
            {
                Rig r;
                Settings s = plain(); s.state = st; s.voicing = vo; s.feedback = 127; s.color = 127; s.cluster = 80; s.diffuse = 60;
                s.wet = 127; s.dry = 100; s.texture = 90; s.mode = kShort; s.time = 40 + 10 * vo; s.spread = sp; s.plus12 = true;
                r.e->set(s);
                r.run(int(20.0f * FS), [&](int i, float& l, float& rr)
                {
                    const float t = (float)i / FS;
                    const bool on = std::fmod(t, 3.0f) < 0.4f;
                    l = on ? 0.5f * std::sin(2.0f * kPi * 330.0f * t) + 0.2f * uni(rng) : 0.0f;
                    rr = on ? 0.5f * std::sin(2.0f * kPi * 247.0f * t) : 0.0f;
                });
                double mx = 0; bool fin = true;
                for (size_t i = 0; i < r.oL.size(); ++i) { mx = std::max(mx, (double)std::max(std::fabs(r.oL[i]), std::fabs(r.oR[i]))); fin = fin && std::isfinite(r.oL[i]) && std::isfinite(r.oR[i]); }
                worst = std::max(worst, mx);
                CHECK(fin && mx <= 1.0001, "%s/%s spread %d: peak %.4f finite %d", sn[st], vn[vo], sp, mx, (int)fin);
            }
    std::printf("   worst peak over all: %.4f\n", worst);
    // digital at exactly unity: a burst then silence must not grow or die over 12 s
    Rig r; Settings s = plain(); s.feedback = 127; s.mode = kShort; s.time = 20; s.wet = 127;
    r.e->set(s);
    r.run(int(16.0f * FS), [](int i, float& l, float& rr) { l = rr = i < 4000 ? 0.3f * std::sin(0.04f * (float)i) : 0.0f; });
    const double a = rmsOf(r.oL, int(2.0f * FS), int(3.0f * FS)), b = rmsOf(r.oL, int(14.0f * FS), int(15.0f * FS));
    std::printf("   digital unity: level 2-3 s %.4f, 14-15 s %.4f (%+.2f dB)\n", a, b, 20.0 * std::log10(b / a));
    CHECK(a > 0.001 && std::fabs(20.0 * std::log10(b / a)) < 2.5, "digital feedback at max should neither grow nor vanish");
}

static void testHold()
{
    std::printf("-- hold preserves the sound\n");
    Rig r; Settings s = plain(); s.feedback = 0; s.mode = kShort; s.time = 30;   // ~120 ms
    const float D = (float)freeDelaySec(30, kShort);
    r.e->set(s);
    const int burst = int(0.04f * FS);
    r.run(int(0.09f * FS), [&](int i, float& l, float& rr) { l = rr = i < burst ? 0.3f * std::sin(2.0f * kPi * 440.0f * (float)i / FS) : 0.0f; });
    s.hold = true; r.e->set(s);   // the burst is inside the line (written 0..40 ms, line is ~120 ms)
    (void)D;
    r.run(int(12.0f * FS), silence);
    const double a = rmsOf(r.oL, int(2.0f * FS), int(3.0f * FS)), b = rmsOf(r.oL, int(10.5f * FS), int(11.5f * FS));
    std::printf("   hold level 2-3 s %.4f, 10.5-11.5 s %.4f (%+.2f dB)\n", a, b, 20.0 * std::log10(b / a + 1e-9));
    CHECK(a > 0.005 && std::fabs(20.0 * std::log10(b / a)) < 0.6, "hold drifts");
}

static void testLoop()
{
    std::printf("-- loop\n");
    Rig r; Settings s = plain(); s.mode = kLoop; s.time = 64; s.feedback = 127; s.state = kDigital; s.wet = 70;
    r.e->set(s);
    r.run(2000, silence);
    s.recCount = 1; r.e->set(s);
    const int rec = int(2.0f * FS);
    r.run(rec, [](int i, float& l, float& rr) { l = rr = 0.5f * std::sin(2.0f * kPi * 220.0f * (float)i / FS); });
    s.recCount = 2; r.e->set(s);      // end of the recording
    r.clear();
    r.run(128, silence);
    const int len = r.e->loopLength();
    std::printf("   recorded 2.000 s -> loop length %d frames (%.3f s), state %d\n", len, (double)len / FS, r.e->loopState());
    CHECK(len >= rec - 40 && len <= rec + 40, "loop length %d vs %d", len, rec);
    CHECK(r.e->loopState() == kPlay, "should be playing");
    r.clear();
    r.run(len * 3, silence);
    double md = 0; int where = 0;
    for (int i = 1; i < (int)r.oL.size(); ++i) { const double d = std::fabs((double)r.oL[(size_t)i] - r.oL[(size_t)i - 1]); if (d > md) { md = d; where = i; } }
    std::printf("   playback: largest sample step %.4f at %d (wraps at multiples of %d); peak %.3f\n", md, where, len, rmsOf(r.oL, 0, (int)r.oL.size()) * 1.414);
    CHECK(md < 0.06, "click at the loop wrap or elsewhere: %.4f", md);
    const double e1 = rmsOf(r.oL, len / 2, len), e2 = rmsOf(r.oL, len + len / 2, 2 * len);
    CHECK(e1 > 0.05 && std::fabs(20.0 * std::log10(e2 / e1)) < 0.3, "loop not stable: %.4f vs %.4f", e1, e2);
    // overdub a second note over it
    s.recCount = 3; r.e->set(s);
    r.clear();
    r.run(len * 2, [](int i, float& l, float& rr) { l = rr = 0.3f * std::sin(2.0f * kPi * 330.0f * (float)i / FS); });
    s.recCount = 4; r.e->set(s); r.run(256, silence);
    CHECK(r.e->loopState() == kPlay, "overdub toggles back to play");
    double mx = 0; bool fin = true;
    for (float v : r.oL) { mx = std::max(mx, (double)std::fabs(v)); fin = fin && std::isfinite(v); }
    r.clear();
    r.run(len * 2, silence);
    md = 0; for (int i = 1; i < (int)r.oL.size(); ++i) md = std::max(md, std::fabs((double)r.oL[(size_t)i] - r.oL[(size_t)i - 1]));
    std::printf("   after overdub: peak during %.3f, largest step during playback %.4f\n", mx, md);
    CHECK(fin && mx <= 1.0001 && md < 0.12, "overdub trouble");
    // speed: time 32 = +12 semitones = 2x
    s.time = 32; r.e->set(s); r.run(4000, silence);
    const double p0 = r.e->loopPos(); r.run(12000, silence); double p1 = r.e->loopPos();
    double adv = p1 - p0; while (adv < 0) adv += len;
    std::printf("   speed at time 32: %.3f loop frames per sample (expect 2)\n", adv / 12000.0);
    CHECK(std::fabs(adv / 12000.0 - 2.0) < 0.02, "loop speed");
    // clear and stop
    s.stopCount = 1; r.e->set(s); r.run(256, silence);
    CHECK(r.e->loopState() == kStopped, "stop");
    s.clearCount = 1; r.e->set(s); r.run(256, silence);
    CHECK(r.e->loopState() == kEmpty && r.e->loopLength() == 0, "clear");
}

static void testMotion()
{
    std::printf("-- motion\n");
    {
        Rig r; Settings s = plain(); s.motion = kSine; s.depth = 100; s.rate = 70; s.time = 64; r.e->set(s);
        float lo = 1e9f, hi = 0;
        for (int b = 0; b < 400; ++b) { r.run(128, silence); const float d = r.e->currentDelay(0); lo = std::min(lo, d); hi = std::max(hi, d); }
        std::printf("   sine: delay %.2f .. %.2f ms\n", lo * 1000.0f, hi * 1000.0f);
        CHECK(hi > lo * 1.02f, "sine motion does not move the time");
    }
    {
        Rig r; Settings s = plain(); s.scale = kOct; s.motion = kSquare; s.depth = 100; s.rate = 60; s.time = 64; r.e->set(s);
        float lo = 1e9f, hi = 0;
        for (int b = 0; b < 1400; ++b) { r.run(128, silence); const float d = r.e->currentDelay(0); lo = std::min(lo, d); hi = std::max(hi, d); }
        std::printf("   octave sequence: delay %.1f .. %.1f ms (ratio %.2f, expect 2)\n", lo * 1000.0f, hi * 1000.0f, hi / lo);
        CHECK(hi / lo > 1.8f && hi / lo < 2.2f, "sequence should alternate by an octave");
    }
    {   // envelope: a note moves the time
        Rig r; Settings s = plain(); s.motion = kEnv; s.depth = 100; s.rate = 40; s.time = 64; r.e->set(s);
        r.run(48000, silence);
        float lo = 1e9f, hi = 0;
        for (int n = 0; n < 4; ++n)
        {
            r.run(6000, [](int i, float& l, float& rr) { l = rr = 0.4f * std::sin(0.05f * (float)i); });
            for (int b = 0; b < 300; ++b) { r.run(128, silence); const float d = r.e->currentDelay(0); lo = std::min(lo, d); hi = std::max(hi, d); }
        }
        std::printf("   env: delay %.1f .. %.1f ms\n", lo * 1000.0f, hi * 1000.0f);
        CHECK(hi > lo * 1.05f, "env motion does not respond to notes");
    }
}

static Settings randomSettings(std::mt19937& g, bool bend)
{
    auto f = [&]() { return (float)(g() % 128); };
    Settings s;
    s.color = f(); s.time = f(); s.cluster = f(); s.tilt = f(); s.feedback = f(); s.wet = f(); s.texture = f(); s.rate = f();
    s.depth = f(); s.crossover = f(); s.diffuse = f(); s.dry = f();
    s.scale = (int)(g() % 4); s.motion = (int)(g() % 4); s.mode = (int)(g() % 4); s.voicing = (int)(g() % 4); s.state = (int)(g() % 4);
    s.spread = (int)(g() % 3); s.half = g() % 4 == 0; s.diffType = g() % 2; s.plus12 = g() % 3 == 0; s.dub = g() % 2;
    s.scaleIgnore = g() % 4 == 0; s.step = g() % 4 == 0; s.trails = g() % 2; s.dryKill = g() % 5 == 0; s.dryClean = g() % 4 == 0;
    s.on = g() % 6 != 0; s.hold = g() % 5 == 0;
    s.levelDb = -6.0f + (float)(g() % 12);
    if (g() % 3 == 0) { s.delaySec = 0.05 + (double)(g() % 100) * 0.02; s.timeRef = f(); }
    if (bend)
    {
        s.bend = true; s.bClock = f(); s.bBitRot = f(); s.bStarve = f(); s.bFinger = f(); s.bDropout = f(); s.bLoopback = f(); s.bDiode = (int)(g() % 3);
    }
    return s;
}

static void testStress(bool bend)
{
    std::printf("-- stress: random parameters every block, 30 s per mode%s\n", bend ? " (BENT on)" : "");
    std::mt19937 g(bend ? 99 : 1234);
    std::uniform_real_distribution<float> uni(-1.0f, 1.0f);
    for (int mode = 0; mode < 4; ++mode)
    {
        Rig r; bool fin = true; double mx = 0;
        uint32_t rc = 0, sc = 0, cc = 0, st = 0;
        const int blocks = int(30.0f * FS / 128.0f);
        std::vector<float> iL(512), iR(512), oL(512), oR(512);
        for (int b = 0; b < blocks; ++b)
        {
            if (b % 8 == 0)
            {
                Settings s = randomSettings(g, bend); s.mode = mode;
                if (g() % 6 == 0) ++rc;
                if (g() % 9 == 0) ++sc;
                if (g() % 60 == 0) ++cc;
                if (g() % 7 == 0) ++st;
                s.recCount = rc; s.stopCount = sc; s.clearCount = cc; s.stepCount = st;
                r.e->set(s);
            }
            const int n = 32 + (int)(g() % 5) * 96;
            for (int i = 0; i < n; ++i) { iL[(size_t)i] = 0.4f * uni(g) * (b % 40 < 20 ? 1.0f : 0.1f); iR[(size_t)i] = 0.4f * uni(g); }
            r.e->process(iL.data(), iR.data(), oL.data(), oR.data(), n);
            for (int i = 0; i < n; ++i) { fin = fin && std::isfinite(oL[(size_t)i]) && std::isfinite(oR[(size_t)i]); mx = std::max(mx, (double)std::max(std::fabs(oL[(size_t)i]), std::fabs(oR[(size_t)i]))); }
        }
        std::printf("   mode %d: finite %d, peak %.4f\n", mode, (int)fin, mx);
        CHECK(fin && mx <= 1.0001, "stress mode %d bend %d: finite %d peak %.4f", mode, (int)bend, (int)fin, mx);
    }
}

static void testBendOff()
{
    std::printf("-- Bend Off is bit-identical to the stock echo\n");
    std::mt19937 g(5);
    for (int mode = 0; mode < 4; ++mode)
    {
        Rig a, b;
        for (int blk = 0; blk < 600; ++blk)
        {
            Settings s = randomSettings(g, false);
            s.mode = mode; s.on = true;
            Settings t = s;
            t.bClock = 127; t.bBitRot = 127; t.bStarve = 127; t.bFinger = 127; t.bDropout = 127; t.bLoopback = 127; t.bDiode = 2;   // bend left Off
            a.e->set(s); b.e->set(t);
            std::vector<float> iL(128), iR(128), oL(128), oR(128), pL(128), pR(128);
            for (int i = 0; i < 128; ++i) { iL[(size_t)i] = 0.3f * std::sin(0.02f * (float)(blk * 128 + i)); iR[(size_t)i] = iL[(size_t)i] * 0.7f; }
            a.e->process(iL.data(), iR.data(), oL.data(), oR.data(), 128);
            b.e->process(iL.data(), iR.data(), pL.data(), pR.data(), 128);
            CHECK(std::memcmp(oL.data(), pL.data(), 128 * sizeof(float)) == 0 && std::memcmp(oR.data(), pR.data(), 128 * sizeof(float)) == 0,
                  "mode %d block %d differs with Bend off", mode, blk);
            if (fails) return;
        }
    }
}

static void testBendsBounded()
{
    std::printf("-- bends at full travel stay bounded and audibly change the sound\n");
    for (int d = 0; d < 3; ++d)
    {
        Rig a, b;
        Settings s = plain(); s.state = kSaturate; s.feedback = 110; s.color = 100; s.wet = 100; s.dry = 100; s.time = 50; s.cluster = 40;
        a.e->set(s);
        s.bend = true; s.bClock = 127; s.bBitRot = 127; s.bStarve = 127; s.bFinger = 127; s.bDropout = 127; s.bLoopback = 127; s.bDiode = d;
        b.e->set(s);
        auto gen = [](int i, float& l, float& rr) { const float t = (float)i / FS; l = rr = std::fmod(t, 2.0f) < 0.3f ? 0.4f * std::sin(2.0f * kPi * 196.0f * t) : 0.0f; };
        a.run(int(20.0f * FS), gen); b.run(int(20.0f * FS), gen);
        double mx = 0, diff = 0; bool fin = true;
        for (size_t i = 0; i < b.oL.size(); ++i) { mx = std::max(mx, (double)std::fabs(b.oL[i])); fin = fin && std::isfinite(b.oL[i]); diff += std::fabs((double)b.oL[i] - a.oL[i]); }
        std::printf("   diode %d: peak %.3f, mean difference from stock %.4f\n", d, mx, diff / (double)b.oL.size());
        CHECK(fin && mx <= 1.0001 && diff / (double)b.oL.size() > 0.002, "bends diode %d", d);
    }
}

static void testCpu()
{
    Rig r; Settings s = plain(); s.state = kSaturate; s.feedback = 80; s.color = 60; s.cluster = 90; s.diffuse = 70; s.motion = kSine; s.depth = 60;
    s.voicing = kAnalog; s.spread = kPing; s.wet = 100; s.dry = 100; s.time = 60;
    r.e->set(s);
    const int n = int(20.0f * FS);
    std::vector<float> iL(128), iR(128), oL(128), oR(128);
    for (int i = 0; i < 128; ++i) { iL[(size_t)i] = 0.3f * std::sin(0.03f * (float)i); iR[(size_t)i] = iL[(size_t)i]; }
    const auto t0 = std::chrono::steady_clock::now();
    for (int d = 0; d < n; d += 128) r.e->process(iL.data(), iR.data(), oL.data(), oR.data(), 128);
    const double sec = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
    std::printf("-- cpu (PC, heavy settings: cluster, diffusion, motion, ping-pong): %.1fx real time = %.2f %% of one core\n", 20.0 / sec, 100.0 * sec / 20.0);
}

int main()
{
    setvbuf(stdout, nullptr, _IONBF, 0);
    testDelayTimes();
    testVoicings();
    testTilt();
    testCluster();
    testStability();
    testHold();
    testLoop();
    testMotion();
    testBendOff();
    testBendsBounded();
    testStress(false);
    testStress(true);
    testCpu();
    std::printf(fails ? "\n%d FAILED\n" : "\nALL PASSED\n", fails);
    return fails ? 1 : 0;
}
