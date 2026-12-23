#!/usr/bin/env python3
"""Overtimez skin: writes Plugin Skins (TUI.json, Q-Links.json, every PNG) from code, plus screen previews.

Four tabs (function keys):
  PEDAL  the face as it sits on the desk: the header band, six faders (COLOR TIME CLUSTER TILT EQ FEEDBACK WET) on a
         washed-denim panel, under them the five buttons as radio lists (SCALE MOTION MODE, HOLD (ours, the right
         footswitch held), VOICING STATE), and the two footswitches (TAP on the left, BYPASS on the right) with our
         LOOP STOP / CLEAR buttons between them. The preset slots (ours) sit bottom right. Q-Links: four columns
           1  COLOR, TIME, CLUSTER, TILT EQ           (the faders; the four most-played)
           2  FEEDBACK, WET, VOICING, STATE          (the two right faders and the two buttons under them)
           3  SCALE, MOTION, MODE, HOLD               (the other buttons)
           4  TAP, BYPASS, STOP, CLEAR                (footswitches)
         Six faders do not split into sets of four, so the bank frames are drawn around fader + button groups; the
         reasoning is in docs/DESIGN.md.
  ALT    the shift layer: TEXTURE RATE DEPTH CROSSOVER DIFFUSE DRY and the alt buttons, with notes on what each does.
  MIDI   sync to the MPC's tempo, the options menu, LEVEL, and the CC chart (ours: the pedal's MIDI manual is not public).
  BENT   the circuit-bent board (tools/bent_board.py + tools/bent_spec.py), the GreasyCratez BENT series.
All pages are laid out in vertical Q-Link columns of four ("Bank Direction": "Column"). One layout table drives both
TUI.json and the preview renders, so the previews show the geometry the MPC gets (text is approximate: the MPC draws
values in Titillium Web).

No brand, logo or product name of the pedal this is modelled on appears anywhere in the skin.

PEDAL and ALT are one 3D unit, baked by tools/stomp3d/bake.py from tools/face3d.py; the tables below hold their controls
in flat page positions and skin.place() moves them to where they landed on the baked page.

Usage:  make_skin.py <build/params.json> <out skins dir> [--preview <dir>]
        --preview also writes the catalog screenshot to <dir>/../screenshots/overtimez.png.
"""
import argparse
import json
import math
import os
import random
import shutil
import sys

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.environ.get("MPC_SDK") or os.path.join(HERE, "..", "..", ".."), "tools"))
from gen_ui import (Obj, obj, dump_json, entry, component_definition, action, knob_filmstrip_data,  # noqa: E402
                    button_data, knob_overlay_data, overlay_component)
import bent_board  # noqa: E402
import bent_spec   # noqa: E402
import face3d      # noqa: E402  the PEDAL and ALT pages as 3D scenes (tools/stomp3d)
import stomp3d     # noqa: E402
import skin        # noqa: E402  (tools/stomp3d/skin.py)

CHASSIS = os.path.join(HERE, "chassis")
CH = {}             # page -> stomp3d.Chassis, loaded in main()

FONT_SEMI = os.path.join(HERE, "fonts", "BarlowSemiCondensed-SemiBold.ttf")
FONT_MED = os.path.join(HERE, "fonts", "BarlowSemiCondensed-Medium.ttf")
FONT_MARK = os.path.join(HERE, "fonts", "SedgwickAve-Regular.ttf")

# ------------------------------------------------------------------------------------------------------------------
# Parameters: a mirror of src/overtimez_params.h (checked against build/params.json)
# ------------------------------------------------------------------------------------------------------------------
PARAMS = ["Level", "Color", "Time", "Cluster", "Tilt EQ", "Feedback", "Wet",
          "Scale", "Motion", "Mode", "Voicing", "State",
          "Tap", "On", "Hold", "Stop", "Clear",
          "Texture", "Rate", "Depth", "Crossover", "Diffuse", "Dry",
          "Spread", "Half Rate", "Diff Type", "Boost 12", "After Rec",
          "Scale Ign", "Step", "Trails", "Dry Kill", "Dry Clean",
          "Sync", "Division", "Preset", "Save Left", "Save Right",
          "Clock", "Bit Rot", "Starve", "Finger", "Dropout", "Loopback", "Diodes", "Bend", "Feel"]
P = {n: i for i, n in enumerate(PARAMS)}
CHOICES = {"Scale": ["Off", "Chrom", "Harm", "Octave"], "Motion": ["Off", "Sine", "Square", "Env"],
           "Mode": ["Mod", "Short", "Long", "Loop"], "Voicing": ["HiFi", "Focus", "Warm", "Analog"],
           "State": ["Digital", "Compress", "Saturate", "Mangle"], "Spread": ["Off", "Wide", "Ping"],
           "After Rec": ["Play", "Dub"], "Sync": ["Free", "MPC"],
           "Division": ["1/2", "1/4.", "1/4", "1/8.", "1/8", "1/16"], "Preset": ["Left", "Live", "Right"],
           "Diodes": ["Si", "Ge", "LED"], "Feel": ["Straight", "Triplet", "Double"]}
BOOLS = ["Tap", "On", "Hold", "Stop", "Clear", "Half Rate", "Diff Type", "Boost 12", "Scale Ign", "Step", "Trails",
         "Dry Kill", "Dry Clean", "Save Left", "Save Right", "Bend"]
MOMENTARY = ("Tap", "Stop", "Clear", "Save Left", "Save Right")
# our own CC assignment (docs/CC-MAP.md)
CCS = [("TIME", 14), ("COLOR", 15), ("CLUSTER", 16), ("TILT EQ", 17), ("FEEDBACK", 18), ("WET", 19), ("TEXTURE", 20),
       ("RATE", 21), ("DEPTH", 22), ("CROSSOVER", 23), ("DIFFUSE", 24), ("DRY", 25), ("SCALE", 26), ("MOTION", 27),
       ("MODE", 28), ("VOICING", 29), ("STATE", 30), ("SPREAD", 31), ("HALF RATE", 32), ("DIFF TYPE", 33),
       ("BOOST 12", 34), ("AFTER REC", 35), ("SCALE IGN", 36), ("STEP", 37), ("TRAILS", 38), ("DRY KILL", 39),
       ("DRY CLEAN", 40), ("DIVISION", 41), ("FEEL", 42)]


def H(name):
    return "Parameter %d" % P[name]


# ------------------------------------------------------------------------------------------------------------------
# Palette: dark slate panel between two walnut cheeks, white thin print, silver hardware, red / violet / cyan stripes
# ------------------------------------------------------------------------------------------------------------------
SLATE_HI, SLATE_LO = (78, 86, 95), (66, 73, 81)
SLATE_EDGE = (112, 122, 134)
BAND, BAND_HI = (30, 52, 92), (42, 68, 112)
PRINT = (240, 240, 236)
PRINT_DIM = (186, 194, 204)
AMBER = (240, 190, 110)
INK = (28, 32, 40)
SLOT_DARK = (12, 14, 18)
LED_RED = (255, 60, 50)
LED_VIOLET = (170, 120, 255)
STRIPE_COL = ["red", "violet", "cyan", "cyan", "violet", "red"]     # the six faders, left to right
BG = (14, 16, 20)
W, HT = 1280, 628
SS = 4

CHEEK = 44
FACE_X, FACE_Y, FACE_W, FACE_H = 44, 6, 1192, 616
COLX = face3d.COLX                                       # the six strips
PILL_GAP, PILL_W = 0, 120

SIDE_LINE = PRINT_DIM
FONT_NAME = "Titillium Web"


def font(path, size):
    return ImageFont.truetype(path, size)


def rgba(rgb, a=255):
    return tuple(rgb) + (a,)


def mix(c1, c2, t):
    return tuple(int(round(c1[i] + (c2[i] - c1[i]) * t)) for i in range(3))


def tracked(d, xy, text, fnt, fill, track=1.5, anchor="mm"):
    widths = [d.textlength(ch, font=fnt) for ch in text]
    total = sum(widths) + track * (len(text) - 1)
    x = xy[0] - total / 2 if anchor[0] == "m" else (xy[0] - total if anchor[0] == "r" else xy[0])
    asc, desc = fnt.getmetrics()
    y = xy[1] - (asc + desc) / 2 + desc * 0.35 if anchor[1] == "m" else xy[1]
    for ch, w_ in zip(text, widths):
        d.text((x, y), ch, font=fnt, fill=fill)
        x += w_ + track
    return total


def downsample(im, w, h):
    return im.resize((w, h), Image.LANCZOS)


def linear(w, h, c1, c2, angle_deg=90):
    im = Image.new("RGB", (w, h))
    px = im.load()
    a = math.radians(angle_deg)
    dx, dy = math.cos(a), math.sin(a)
    proj = [x * dx + y * dy for x, y in ((0, 0), (w, 0), (0, h), (w, h))]
    lo, hi = min(proj), max(proj)
    for y in range(h):
        for x in range(w):
            px[x, y] = mix(c1, c2, (x * dx + y * dy - lo) / (hi - lo))
    return im


def enclosure(im, x0, y0, w, h, surface, outline, radius=26):
    sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([x0 + 3, y0 + 6, x0 + w + 3, y0 + h + 6], radius=radius, fill=(0, 0, 0, 140))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(7)))
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, w - 1, h - 1], radius=radius, fill=255)
    im.paste(surface, (x0, y0), m)
    d = ImageDraw.Draw(im, "RGBA")
    d.rounded_rectangle([x0, y0, x0 + w - 1, y0 + h - 1], radius=radius, outline=rgba(outline, 220), width=2)
    d.rounded_rectangle([x0 + 3, y0 + 3, x0 + w - 4, y0 + h - 4], radius=radius - 3, outline=(255, 255, 255, 60), width=1)


def choice_pill(text, on, w, h, momentary=False):
    """A silver pill: lit brushed silver with dark print when selected, a dark outlined pill otherwise."""
    big = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    if on:
        fillim = linear(w * SS, h * SS, (226, 229, 234), (150, 154, 162), 90).convert("RGBA")
        m = Image.new("L", big.size, 0)
        ImageDraw.Draw(m).rounded_rectangle([SS, SS, w * SS - SS, h * SS - SS], radius=h * SS / 2 - SS, fill=255)
        big.paste(fillim, (0, 0), m)
        d.rounded_rectangle([SS, SS, w * SS - SS, h * SS - SS], radius=h * SS / 2 - SS, outline=(250, 250, 252, 255), width=int(SS * 1.5))
        col = rgba(INK)
    else:
        d.rounded_rectangle([SS, SS, w * SS - SS, h * SS - SS], radius=h * SS / 2 - SS, fill=(14, 18, 24, 150 if not momentary else 190),
                            outline=rgba(PRINT_DIM, 190), width=int(SS * 1.5))
        col = rgba(PRINT)
    tracked(d, (w * SS / 2, h * SS / 2), text, font(FONT_SEMI, int(h * SS * 0.50)), col, track=SS * 1.3)
    return downsample(big, w, h)


def seg7_strip(w, h):
    """The red 7-segment digit behind the smoked glass, one frame per preset slot: L (left), - (live), r (right)."""
    glyphs = ["def", "g", "eg"]
    x0, x1, y0, y1 = w * .24, w * .76, h * .15, h * .85
    ym, t = (y0 + y1) / 2, w * .13
    g = t * .16                                          # the hair gap between segments

    def bar(ax, ay, bx, by):                             # a segment: a bar with pointed ends, slightly italic
        q = t / 2
        pts = [(ax + g, ay), (ax + q + g, ay - q), (bx - q - g, by - q), (bx - g, by), (bx - q - g, by + q), (ax + q + g, ay + q)] if ay == by else \
              [(ax, ay + g), (ax + q, ay + q + g), (bx + q, by - q - g), (bx, by - g), (bx - q, by - q - g), (ax - q, ay + q + g)]
        return [((x + (ym - y) * .07) * SS, y * SS) for x, y in pts]

    seg = {"a": bar(x0, y0, x1, y0), "b": bar(x1, y0, x1, ym), "c": bar(x1, ym, x1, y1), "d": bar(x0, y1, x1, y1),
           "e": bar(x0, ym, x0, y1), "f": bar(x0, y0, x0, ym), "g": bar(x0, ym, x1, ym)}
    strip = Image.new("RGBA", (w, h * 3), (0, 0, 0, 0))
    for fi, lit in enumerate(glyphs):
        big = Image.new("RGBA", (w * SS, h * SS), (255, 40, 30, 0))
        d = ImageDraw.Draw(big)
        for nm, pts in seg.items():
            if nm not in lit:
                d.polygon(pts, fill=(58, 16, 16, 255))
        for blur, a in ((5.0, 200), (1.6, 255)):
            gl = Image.new("RGBA", big.size, (255, 40, 30, 0))
            for nm in lit:
                ImageDraw.Draw(gl).polygon(seg[nm], fill=(255, 40, 30, a))
            big.alpha_composite(gl.filter(ImageFilter.GaussianBlur(blur * SS)))
        d = ImageDraw.Draw(big)
        for nm in lit:
            d.polygon(seg[nm], fill=(255, 92, 74, 255))
        strip.paste(downsample(big, w, h), (0, fi * h))
    return strip


def clock_motif(d, cx, cy, r, col, a=255):
    """Our own motif: a time-clock dial, twelve ticks and two hands."""
    d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=rgba(col, a), width=max(2, int(r * 0.10)))
    for k in range(12):
        ang = math.radians(k * 30)
        r0 = r * (0.70 if k % 3 == 0 else 0.80)
        d.line([(cx + math.sin(ang) * r0, cy - math.cos(ang) * r0), (cx + math.sin(ang) * r * 0.90, cy - math.cos(ang) * r * 0.90)],
               fill=rgba(col, a), width=max(1, int(r * 0.07)))
    d.line([(cx, cy), (cx, cy - r * 0.55)], fill=rgba(col, a), width=max(2, int(r * 0.09)))
    d.line([(cx, cy), (cx - r * 0.34, cy + r * 0.20)], fill=rgba(col, a), width=max(2, int(r * 0.11)))
    d.ellipse([cx - r * 0.08, cy - r * 0.08, cx + r * 0.08, cy + r * 0.08], fill=rgba(col, a))


# ------------------------------------------------------------------------------------------------------------------
# Page backgrounds
# ------------------------------------------------------------------------------------------------------------------
def face_surface(w, h):
    s = linear(w, h, SLATE_HI, SLATE_LO, 90).convert("RGBA")
    return s


WOOD_DARK, WOOD_LIGHT = (82, 40, 20), (168, 98, 56)
_CHEEKS = []


def wood_cheek(w, h, seed, mirror):
    """A walnut end cheek seen from the front: warm brown, long vertical grain, a rounded oiled edge."""
    rnd = random.Random(seed)
    im = Image.new("RGB", (w, h))
    px = im.load()
    waves = [(rnd.uniform(40, 90), rnd.uniform(0, 6.3), 0.0) for _ in range(3)]
    for y in range(h):
        for x in range(w):
            xx = x + sum(a * math.sin(y / p + ph) for p, ph, a in waves)
            g = 0.5 + 0.5 * math.sin(xx * 0.95)
            g2 = 0.5 + 0.5 * math.sin(xx * 0.23 + 1.3)
            px[x, y] = mix(WOOD_LIGHT, WOOD_DARK, 0.28 * g ** 3 + 0.35 * g2)
    im = im.convert("RGBA")
    sh = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(sh)
    for x in range(w):
        t = x / float(w - 1)
        if mirror:
            t = 1.0 - t
        hl = math.exp(-((t - 0.32) / 0.16) ** 2) * 60
        dk = max(0.0, (t - 0.80) / 0.20) ** 1.5 * 150 + max(0.0, (0.10 - t) / 0.10) * 70
        d.line([(x, 0), (x, h)], fill=(255, 236, 210, int(hl)) if hl > dk else (20, 8, 2, int(dk)))
    return Image.alpha_composite(im, sh)


def cheeks():
    """Both walnut cheeks and their shadow on the panel, as one layer over a page."""
    if not _CHEEKS:
        im = Image.new("RGBA", (W, HT), (0, 0, 0, 0))
        sh = Image.new("RGBA", (W, HT), (0, 0, 0, 0))
        d = ImageDraw.Draw(sh)
        d.rectangle([CHEEK - 2, FACE_Y, CHEEK + 7, FACE_Y + FACE_H], fill=(0, 0, 8, 170))
        d.rectangle([W - CHEEK - 7, FACE_Y, W - CHEEK + 2, FACE_Y + FACE_H], fill=(0, 0, 8, 170))
        im = Image.alpha_composite(im, sh.filter(ImageFilter.GaussianBlur(4)))
        for x0, seed, mirror in ((0, 11, False), (W - CHEEK, 23, True)):
            ch = wood_cheek(CHEEK, FACE_H, seed, mirror)
            m = Image.new("L", (CHEEK, FACE_H), 0)
            ImageDraw.Draw(m).rounded_rectangle([0, 0, CHEEK - 1, FACE_H - 1], radius=3, fill=255)
            im.paste(ch, (x0, FACE_Y), m)
        _CHEEKS.append(im)
    return _CHEEKS[0]


def draw_header(im, sub):
    """No band: a thin title line along the top, our clock at its left, the one-line description at its right."""
    d = ImageDraw.Draw(im, "RGBA")
    clock_motif(d, FACE_X + 40, 30, 14, AMBER)
    tracked(d, (FACE_X + 66, 30), "OVERTIMEZ", font(FONT_MED, 24), rgba(PRINT), track=9, anchor="lm")
    tracked(d, (FACE_X + FACE_W - 24, 30), sub, font(FONT_MED, 15), rgba(PRINT_DIM, 200), track=5, anchor="rm")
    d.line([(FACE_X + 24, 46), (FACE_X + FACE_W - 24, 46)], fill=(255, 255, 255, 36), width=1)


def new_page(sub):
    im = Image.new("RGBA", (W, HT), rgba(BG))
    im.alpha_composite(linear(W, HT, (28, 32, 38), (10, 12, 16), 90).convert("RGBA"))
    enclosure(im, FACE_X, FACE_Y, FACE_W, FACE_H, face_surface(FACE_W, FACE_H), SLATE_EDGE, radius=6)
    draw_header(im, sub)
    return im


def finish(im):
    """The walnut cheeks go over everything else on a page."""
    im.alpha_composite(cheeks())
    return im


def draw_midi_tab():
    im = new_page("SYNC  /  OPTIONS  /  CC")
    d = ImageDraw.Draw(im, "RGBA")
    lab = font(FONT_SEMI, 19)
    for x, y, t in ((MA, 92, "SYNC"), (MA, 190, "DIVISION"), (MA, 332, "TRAILS"), (MA, 392, "STEP"),
                    (MB, 92, "SCALE IGNORE"), (MB, 192, "DRY KILL"), (MB, 292, "DRY CLEAN"), (MB, 390, "FEEL")):
        tracked(d, (x, y), t, lab, rgba(PRINT), track=1.6)
    # CC chart, three columns
    tracked(d, (940, 92), "CC CHART  (OURS)", font(FONT_SEMI, 21), rgba(AMBER), track=3)
    cf, nf = font(FONT_SEMI, 18), font(FONT_MED, 18)
    for i, (nm, cc) in enumerate(CCS):
        col, row = divmod(i, 10)
        x = 640 + col * 200
        y = 126 + row * 30
        d.text((x, y), "%3d" % cc, font=cf, fill=rgba(AMBER))
        d.text((x + 44, y), nm, font=nf, fill=rgba(PRINT))
    notes = ["KNOBS AND FADERS: 0 - 127.   CHOICES AND SWITCHES: THE POSITION NUMBER (0 = FIRST, 1 = ON).",
             "THE MPC SENDS EFFECTS NO MIDI: THESE ARE FOR YOUR OWN CONTROLLERS.",
             "SYNC MPC: THE MPC TEMPO SETS THE CENTRE TIME; TIME MOVES ABOUT IT.",
             "FEEL: TRIPLET OR TWICE THE DIVISION.  1/1 = 1/2 + DOUBLE.  LONG NOTES NEED MODE LONG."]
    for i, t in enumerate(notes):
        d.text((640, 452 + i * 26), t, font=font(FONT_MED, 15), fill=rgba(PRINT_DIM, 210))
    return finish(im)


# ------------------------------------------------------------------------------------------------------------------
# Widget tables (one per page)
# ------------------------------------------------------------------------------------------------------------------
def slug(p):
    return p.lower().replace(" ", "")


def pill_list(p, x, y, w, h, n=None, gap=PILL_GAP, cols=1, texts=None, dots=False):
    texts = texts or [c.upper() for c in CHOICES[p]]
    n = len(texts)
    out = []
    for k, t in enumerate(texts):
        r, c = divmod(k, cols) if cols > 1 else (k, 0)
        out.append(dict(kind="pill", param=p, idx=k, n=n, x=x + c * (w + gap), y=y + r * (h + gap), w=w, h=h,
                        img="pill_%s_%d" % (slug(p), k), text=t, dots=dots, row=k))
    return out


def bool_pill(p, cx, y, w=PILL_W, h=30, momentary=False, text="ON"):
    return dict(kind="pill", param=p, idx=1, n=1, x=cx - w // 2, y=y, w=w, h=h, img="pill_%s" % slug(p), text=text, momentary=momentary)


def faders(params):
    F = face3d
    return [dict(kind="fader", param=p, cx=COLX[c], y0=F.TRAVEL[0], y1=F.TRAVEL[1], w=F.CAP_W, h=F.CAP_H, color=F.METAL, line=F.LINES[STRIPE_COL[c]],
                 shape="machined", slot=F.SLOT, slot_rim=(96, 108, 124), wy=F.WIN_Y, ww=F.WIN_W, wh=F.WIN_H, frames=64) for c, p in enumerate(params)]


def key(param, text, cx, cy, w, h, idx=1, n=1, text_on=None, momentary=False):
    img = "key_%s%s" % (slug(param), "_%d" % idx if n > 1 else "")
    return dict(kind="button", param=param, id="%s %d" % (param, idx), idx=idx, n=n, cx=cx, cy=cy, w=w, h=h, radius=8, pad=4, text=text, text_on=text_on,
                sizes=[19], lit=face3d.SILVER, glow=.30, ink=PRINT, ink_on=(18, 22, 30), momentary=momentary, on=img + "_on.png", off=img + "_off.png")


def face_widgets():
    """PEDAL, in FLAT page positions: tools/face3d.py builds the 3D scene from this table and skin.place() moves every
    control to where it landed on the baked page."""
    F = face3d
    wg = faders(["Color", "Time", "Cluster", "Tilt EQ", "Feedback", "Wet"])
    for c, p in ((0, "Scale"), (1, "Motion"), (2, "Mode"), (4, "Voicing"), (5, "State")):
        for k, t in enumerate(CHOICES[p]):
            wg.append(dict(kind="option", param=p, id="%s %d" % (p, k), idx=k, n=4, x=COLX[c] - 60, y=F.LIST_Y + k * F.ROW, w=118, h=F.ROW, dx=8, r=3.9,
                           colors=[F.LAMPS[k]], off=[int(v * .42) for v in F.LAMPS[k]], text=t.upper(), size=17.5, track=1.4, gap=7, fg=(178, 192, 210), on_fg=(255, 255, 255), img="opt_%s_%d" % (slug(p), k)))
    wg.append(dict(kind="button", param="Hold", cx=COLX[3], cy=F.PUSH_Y, size=F.PUSH, shape="push", pad=2, text="", lit=(255, 176, 70), glow=2.4,
                   ink=PRINT, ink_on=PRINT, on="btn_hold_on.png", off="btn_hold_off.png"))
    wg.append(dict(kind="led", param="On", id="On led", cx=COLX[3] + 54, cy=F.FS_Y, colors=[F.VIOLET], off=(66, 46, 100), r=6.5, square=True, strip="led_on.png", frames=2))
    wg.append(dict(kind="seg", param="Preset", cx=COLX[0], cy=F.FS_Y, w=F.SEG_W - 4, h=F.SEG_H - 4, strip="seg7.png", frames=3))
    wg.append(dict(kind="stomp", param="Tap", cx=COLX[1], cy=F.FS_Y, size=F.FS))
    wg.append(dict(kind="stomp", param="On", cx=COLX[3], cy=F.FS_Y, size=F.FS))
    wg.append(key("Stop", "STOP", F.STOP_X, F.FS_Y, 100, 38, momentary=True))
    wg.append(key("Clear", "CLEAR", F.CLEAR_X, F.FS_Y, 100, 38, momentary=True))
    for k, t in enumerate(("L", "LIVE", "R")):
        wg.append(key("Preset", t, F.SLOT_X + (k - 1) * 80, 560, 76, 30, idx=k, n=3))
    wg.append(key("Save Left", "SAVE L", F.SLOT_X - 60, 596.5, 116, 30, momentary=True))
    wg.append(key("Save Right", "SAVE R", F.SLOT_X + 60, 596.5, 116, 30, momentary=True))
    return wg


def alt_widgets():
    F = face3d
    wg = faders(["Texture", "Rate", "Depth", "Crossover", "Diffuse", "Dry"])
    y = F.ALT_KEY_Y + 15
    for k, t in enumerate(CHOICES["Spread"]):
        wg.append(key("Spread", t.upper(), COLX[0], y + k * 35, 114, 31, idx=k, n=3))
    for c, p in ((1, "Half Rate"), (2, "Diff Type"), (3, "Boost 12")):
        wg.append(key(p, "OFF", COLX[c], y, 114, 31, text_on="ON"))
    for k, t in enumerate(CHOICES["After Rec"]):
        wg.append(key("After Rec", t.upper(), COLX[4], y + k * 35, 114, 31, idx=k, n=2))
    wg.append(dict(kind="knob", param="Level", cx=COLX[5], cy=412, size=76, style="silver", wy=479, ww=F.WIN_W, wh=F.WIN_H + 1))
    return wg


MA, MB = 160, 440


def midi_widgets():
    wg = []
    wg += pill_list("Sync", MA - 106, 106, 104, 30, gap=6, cols=2)
    wg += pill_list("Division", MA - 106, 204, 104, 30, gap=6, cols=2)
    wg.append(bool_pill("Trails", MA, 346, 120, 30))
    wg.append(bool_pill("Step", MA, 406, 120, 30))
    wg.append(bool_pill("Scale Ign", MB, 106, 120, 30))
    wg.append(bool_pill("Dry Kill", MB, 206, 120, 30))
    wg.append(bool_pill("Dry Clean", MB, 306, 120, 30))
    wg += pill_list("Feel", MB - 75, 406, 150, 48, gap=8)
    return wg


FACE_BANKS = [["Color", "Time", "Cluster", "Tilt EQ"], ["Feedback", "Wet", "Voicing", "State"],
              ["Scale", "Motion", "Mode", "Hold"], ["Tap", "On", "Stop", "Clear"]]
ALT_BANKS = [["Texture", "Rate", "Depth", "Crossover"], ["Diffuse", "Dry", "After Rec", "Level"],
             ["Spread", "Half Rate", "Diff Type", "Boost 12"]]
MIDI_BANKS = [["Sync", "Division", "Trails", "Step"], ["Scale Ign", "Dry Kill", "Dry Clean", "Feel"]]
PEDAL_PAGES = [("PEDAL", "bg_pedal.png", lambda: WG["pedal"], FACE_BANKS), ("ALT", "bg_alt.png", lambda: WG["alt"], ALT_BANKS),
               ("MIDI", "bg_midi.png", midi_widgets, MIDI_BANKS)]


# ------------------------------------------------------------------------------------------------------------------
# TUI
# ------------------------------------------------------------------------------------------------------------------
def widget_box(wd):
    return wd.get("box") or [wd["x"], wd["y"], wd["w"], wd["h"]]


def children_for(widgets):
    ch = []
    for wd in widgets:
        p = wd["param"]
        remap = [("Data", H(p))]
        k = wd["kind"]
        if skin.baked(wd) and k != "seg":
            ch.append(skin.entry_for(wd, H, remap))
            continue
        x, y, w, h = widget_box(wd)
        if k == "pill":
            bid, n = (wd["idx"], wd["n"]) if wd["n"] > 1 else (1, 1)
            ch.append(entry("%s %d" % (p, wd["idx"]), "Button", button_data(wd["img"] + "_on.png", wd["img"] + "_off.png", bid, n),
                            "%d %d %d %d" % (x, y, w, h), "No", "Hide", "Always", remap=remap))
        elif k == "seg":
            strip = obj(("version", 2), ("imageType", "FilmStrip"), ("colour", "0"), ("image", wd["strip"]),
                        ("numFrames", wd["frames"]), ("handleName", "Data"))
            ch.append(entry(p + " led", "Image", strip, "%d %d %d %d" % (x, y, w, h), "No", "Hide", "Always", remap=remap))
    return ch


QPAD = 2
WG = {}              # placed widgets of the two baked pages


def bank_rect(widgets, params):
    boxes = [widget_box(wd) for wd in widgets if wd["param"] in params]
    x0 = min(b[0] for b in boxes) - QPAD
    y0 = min(b[1] for b in boxes) - QPAD
    x1 = max(b[0] + b[2] for b in boxes) + QPAD
    y1 = max(b[1] + b[3] for b in boxes) + QPAD
    return "%d %d %d %d" % (x0, y0, x1 - x0, y1 - y0)


def page_rects(widgets, banks):
    page = next((p for p in ("pedal", "alt") if widgets is WG.get(p)), None)
    if page:
        return [skin.qrect(widgets, b, pad=3, ch=CH[page]) for b in banks]
    return [bank_rect(widgets, b) for b in banks]


def build_tui(cell_defs):
    defs = list(cell_defs.items())
    bgc = "ff0c101c"
    defs.append(("knob overlay", overlay_component("KnobOverlay", knob_overlay_data(False), bgc)))
    tabs = []
    for fk, (name, bg, wfn, banks) in enumerate(PEDAL_PAGES):
        wg = wfn()
        tabs.append(obj(("version", 1), ("tabName", name), ("fnKeyIndex", fk), ("fnKeySubIndex", 0),
                        ("componentDefinition", component_definition([], children_for(wg), bgc, bg_image=bg)),
                        ("qlinkBoundsData", page_rects(wg, banks))))
    bdefs, bchildren, brects = bent_board.tui_page(bent_spec.SPEC, H)
    defs.extend(bdefs.items())
    tabs.append(obj(("version", 1), ("tabName", "BENT"), ("fnKeyIndex", len(PEDAL_PAGES)), ("fnKeySubIndex", 0),
                    ("componentDefinition", component_definition([], bchildren, bgc, bg_image="bg_bent.png")),
                    ("qlinkBoundsData", brects)))
    replacements = [obj(("key", H(n)), ("value", list(ch))) for n, ch in CHOICES.items()]
    replacements += [obj(("key", H(n)), ("value", ["Off", "On"])) for n in BOOLS]
    page = obj(("version", 1),
               ("componentDefinitions", obj(("version", 2), ("importFiles", []),
                                            ("localComponentDefinitions", [obj(("key", k), ("value", v)) for k, v in defs]))),
               ("replacementStrings", replacements),
               ("info", obj(("version", 1), ("type", "CompleteDescription"))),
               ("tabs", tabs))
    return obj(("pageData", page))


def build_qlinks():
    def qmap_cols(cols):
        """Column banks (Bank Direction "Column"): column c, read top to bottom, is Q-Links 13+c, 9+c, 5+c, 1+c."""
        m = {}
        for c, params in enumerate(cols):
            for r, p in enumerate(params):
                m[13 + c - 4 * r] = P[p]
        return Obj(("Q-Link %d" % q, m.get(q, -1)) for q in range(1, 17))

    entries = []
    for tab, (_, _, _, banks) in enumerate(PEDAL_PAGES):
        entries.append(obj(("Tab", tab + 1), ("SubTab", 1), ("Bank Direction", "Column"), ("Q-Links", qmap_cols(banks))))
    entries.append(obj(("Tab", len(PEDAL_PAGES) + 1), ("SubTab", 1), ("Bank Direction", "Column"),
                       ("Q-Links", qmap_cols(bent_spec.qlink_columns(bent_spec.SPEC)))))
    return obj(("version", 4), ("info", obj(("version", 1), ("type", "CompleteDescription"))),
               ("Screen Mode Q-Links", obj(("version", 4), ("map", entries))),
               ("Program Mode Q-Links", qmap_cols(FACE_BANKS)))


# ------------------------------------------------------------------------------------------------------------------
# Previews
# ------------------------------------------------------------------------------------------------------------------
DEMO = {"Level": 0.8, "Color": 56, "Time": 70, "Cluster": 22, "Tilt EQ": 64, "Feedback": 62, "Wet": 86,
        "Scale": 0, "Motion": 1, "Mode": 1, "Voicing": 2, "State": 2, "On": 1, "Hold": 0, "Preset": 1,
        "Texture": 44, "Rate": 30, "Depth": 24, "Crossover": 64, "Diffuse": 12, "Dry": 100, "Spread": 1,
        "Half Rate": 0, "Diff Type": 1, "Boost 12": 0, "After Rec": 0, "Sync": 1, "Division": 2, "Trails": 1,
        "Step": 0, "Scale Ign": 0, "Dry Kill": 0, "Dry Clean": 0, "Feel": 0}
DEMO_TEXT = {"Color": "+8 dB", "Time": "194 ms", "Cluster": "17 %", "Tilt EQ": "Flat", "Feedback": "49 %", "Wet": "+0.9 dB",
             "Texture": "35 %", "Rate": "0.1 Hz", "Depth": "19 %", "Crossover": "0.9 kHz", "Diffuse": "9 %", "Dry": "+0.0 dB",
             "Level": "+0.0 dB"}


def norm_of(p):
    v = DEMO.get(p, 0)
    if p in CHOICES:
        return v / max(1, len(CHOICES[p]) - 1)
    if p in BOOLS or p == "Level":
        return float(v)
    return v / 127.0


def frame(img, k, frames):
    hh = img.height // frames
    return img.crop((0, k * hh, img.width, (k + 1) * hh))


def render_preview(bg, widgets, assets, qrect=None):
    im = bg.copy()
    d = ImageDraw.Draw(im, "RGBA")
    vf = font(FONT_SEMI, 17)
    for wd in widgets:
        p, k = wd["param"], wd["kind"]
        if skin.baked(wd) and k != "seg":
            skin.preview(im, wd, assets, norm_of, DEMO_TEXT.get(p, str(DEMO.get(p, ""))), font(FONT_SEMI, 20), PRINT)
        elif k == "pill":
            on = (int(round(norm_of(p) * (wd["n"] - 1))) == wd["idx"]) if wd["n"] > 1 else (norm_of(p) >= 0.5 and not wd.get("momentary"))
            im.alpha_composite(assets[wd["img"] + ("_on.png" if on else "_off.png")], (wd["x"], wd["y"]))
        elif k == "seg":
            n = wd["frames"]
            im.alpha_composite(frame(assets[wd["strip"]], int(round(norm_of(p) * (n - 1))), n), tuple(wd["box"][:2]))
    for qr in (qrect or []):
        x, y, w, h = map(int, qr.split())
        d.rounded_rectangle([x, y, x + w, y + h], radius=10, outline=(255, 162, 26, 255), width=3)
    return im


def layout_check(name, widgets, rects):
    """Fails the build if a control pokes out of the page or a Q-Link frame cuts a control."""
    errs = []
    for wd in widgets:
        x, y, w, h = wd.get("cell") or widget_box(wd)
        if x < 0 or y < 0 or x + w > W or y + h > HT:
            errs.append("%s: %s off the page (%d %d %d %d)" % (name, wd["param"], x, y, w, h))
        for qr in rects:
            qx, qy, qw, qh = map(int, qr.split())
            inside = x >= qx and y >= qy and x + w <= qx + qw and y + h <= qy + qh
            overlap = x < qx + qw and x + w > qx and y < qy + qh and y + h > qy
            if overlap and not inside:
                errs.append("%s: Q-Link frame %s cuts %s (%d %d %d %d)" % (name, qr, wd["param"], x, y, w, h))
    return errs


def check_params(params_json):
    with open(params_json, encoding="utf-8") as f:
        params = json.load(f)["params"]
    names = [p["name"] for p in params]
    if names != PARAMS:
        for i, (a, b) in enumerate(zip(names, PARAMS)):
            if a != b:
                sys.exit('make_skin: parameter %d is "%s", the skin expects "%s"' % (i, a, b))
        sys.exit("make_skin: the plugin has %d parameters, the skin expects %d" % (len(names), len(PARAMS)))
    for p in params:
        if p["name"] in CHOICES and p.get("choices") and p["choices"] != CHOICES[p["name"]]:
            sys.exit("make_skin: choices of %s differ: %s" % (p["name"], p["choices"]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("params")
    ap.add_argument("out")
    ap.add_argument("--preview")
    ap.add_argument("--scene", help="only write the 3D scene for tools/stomp3d/bake.py into this folder")
    ap.add_argument("--page", default="", help="with --scene: alt = the ALT page")
    a = ap.parse_args()
    check_params(a.params)
    if a.scene:
        face3d.build(alt_widgets() if a.page else face_widgets(), a.page).export(a.scene)
        return
    for page, tail, wfn in (("pedal", "", face_widgets), ("alt", "_alt", alt_widgets)):
        CH[page] = stomp3d.Chassis(CHASSIS + tail)
        if page == "alt":                                # both pages stand on the same box: ALT uses PEDAL's fader caps
            for k in ("top", "bottom", "mid"):
                for c, q in zip(("Color", "Time", "Cluster", "Tilt EQ", "Feedback", "Wet"), ("Texture", "Rate", "Depth", "Crossover", "Diffuse", "Dry")):
                    if abs(CH["pedal"].a["faders"][c][k][0] - CH["alt"].a["faders"][q][k][0]) > .6:
                        sys.exit("make_skin: bake both pages again (bake.py and bake.py --page=alt)")
                    CH["alt"].a["faders"][q]["strip"] = CH["pedal"].a["faders"][c]["strip"]
            for n, pt in CH["pedal"].a["patches"].items():
                if n.startswith("fad_"):
                    CH["alt"].a["patches"][n] = dict(pt, file="../chassis/" + pt["file"], id=dict(zip(("Color", "Time", "Cluster", "Tilt EQ", "Feedback", "Wet"), ("Texture", "Rate", "Depth", "Crossover", "Diffuse", "Dry")))[pt["id"]])
        WG[page] = skin.place(CH[page], wfn(), val_h=24)
        for wd in WG[page]:
            if wd["kind"] == "seg":
                x, y = CH[page].centred(wd["cx"], wd["cy"], wd["w"], wd["h"])
                wd["box"] = [x, y, wd["w"], wd["h"]]
    if os.path.isdir(a.out):
        shutil.rmtree(a.out)
    os.makedirs(a.out)
    assets = {}

    def save(name, im):
        assets[name] = im
        im.save(os.path.join(a.out, name), optimize=True)

    ptr = {"silver": dict(color=(22, 24, 30), width=4.2, edge=(255, 255, 255, 110))}
    for page in ("pedal", "alt"):
        skin.save_parts(CH[page], WG[page], save, ptr, FONT_SEMI)
    save("seg7.png", seg7_strip(face3d.SEG_W - 4, face3d.SEG_H - 4))
    for _, _, wfn, _ in PEDAL_PAGES:
        for wd in wfn():
            if wd["kind"] != "pill":
                continue
            if wd["n"] == 1 and not wd.get("momentary"):
                save(wd["img"] + "_on.png", choice_pill("ON", True, wd["w"], wd["h"]))
                save(wd["img"] + "_off.png", choice_pill("OFF", False, wd["w"], wd["h"]))
            else:
                save(wd["img"] + "_on.png", choice_pill(wd["text"], True, wd["w"], wd["h"]))
                save(wd["img"] + "_off.png", choice_pill(wd["text"], False, wd["w"], wd["h"]))
    backgrounds = {"bg_pedal.png": CH["pedal"].background(), "bg_alt.png": CH["alt"].background(), "bg_midi.png": draw_midi_tab()}
    for n, im in backgrounds.items():
        im.convert("RGB").save(os.path.join(a.out, n), optimize=True)
    bg_bent = bent_board.render_page(bent_spec.SPEC)
    bg_bent.save(os.path.join(a.out, "bg_bent.png"), optimize=True)
    for n, im in bent_board.make_assets(bent_spec.SPEC).items():
        save(n, im)

    cell_defs = {}
    for page in ("pedal", "alt"):
        cell_defs.update(skin.defs(WG[page], PRINT, height=22.0))
    errs = []
    for name, _, wfn, banks in PEDAL_PAGES:
        errs += layout_check(name, wfn(), page_rects(wfn(), banks))
    if errs:
        sys.exit("make_skin: layout problems:\n  " + "\n  ".join(errs))
    with open(os.path.join(a.out, "TUI.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(build_tui(cell_defs)) + "\n")
    with open(os.path.join(a.out, "Q-Links.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(build_qlinks()) + "\n")

    if a.preview:
        os.makedirs(a.preview, exist_ok=True)
        pages = {}
        for name, bgname, wfn, banks in PEDAL_PAGES:
            bg = backgrounds[bgname]
            wg = wfn()
            rects = page_rects(wg, banks)
            if wg in WG.values():
                render_preview(bg, wg, assets).convert("RGB").save(os.path.join(a.preview, "Overtimez - %s (clean).png" % name))
            render_preview(bg, wg, assets, rects[:1]).convert("RGB").save(os.path.join(a.preview, "Overtimez - %s.png" % name))
            render_preview(bg, wg, assets, rects).convert("RGB").save(os.path.join(a.preview, "Overtimez - %s q-links.png" % name))
            pages[name] = render_preview(bg, wg, assets)
        bent_board.page_with_widgets(bg_bent, bent_spec.SPEC, assets, bent_spec.DEMO).convert("RGB").save(
            os.path.join(a.preview, "Overtimez - BENT.png"))
        # catalog screenshot, 1280 x 640: the PEDAL tab (1280 x 628) centred, the 6 px above and below filled with
        # the page's own edge rows
        page = pages["PEDAL"].convert("RGB")
        shot = Image.new("RGB", (W, 640))
        top = (640 - HT) // 2
        shot.paste(page, (0, top))
        shot.paste(page.crop((0, 0, W, 1)).resize((W, top)), (0, 0))
        shot.paste(page.crop((0, HT - 1, W, HT)).resize((W, 640 - HT - top)), (0, top + HT))
        shots = os.path.join(os.path.dirname(os.path.abspath(a.preview)), "screenshots")
        os.makedirs(shots, exist_ok=True)
        shot.save(os.path.join(shots, "overtimez.png"), optimize=True)
    total = sum(os.path.getsize(os.path.join(a.out, n)) for n in os.listdir(a.out))
    print("make_skin: %d files, %.1f KB" % (len(os.listdir(a.out)), total / 1024))


if __name__ == "__main__":
    main()
