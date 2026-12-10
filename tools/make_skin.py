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
          "Clock", "Bit Rot", "Starve", "Finger", "Dropout", "Loopback", "Diodes", "Bend"]
P = {n: i for i, n in enumerate(PARAMS)}
CHOICES = {"Scale": ["Off", "Chrom", "Harm", "Octave"], "Motion": ["Off", "Sine", "Square", "Env"],
           "Mode": ["Mod", "Short", "Long", "Loop"], "Voicing": ["HiFi", "Focus", "Warm", "Analog"],
           "State": ["Digital", "Compress", "Saturate", "Mangle"], "Spread": ["Off", "Wide", "Ping"],
           "After Rec": ["Play", "Dub"], "Sync": ["Free", "MPC"],
           "Division": ["1/2", "1/4.", "1/4", "1/8.", "1/8", "1/16"], "Preset": ["Left", "Live", "Right"],
           "Diodes": ["Si", "Ge", "LED"]}
BOOLS = ["Tap", "On", "Hold", "Stop", "Clear", "Half Rate", "Diff Type", "Boost 12", "Scale Ign", "Step", "Trails",
         "Dry Kill", "Dry Clean", "Save Left", "Save Right", "Bend"]
MOMENTARY = ("Tap", "Stop", "Clear", "Save Left", "Save Right")
# our own CC assignment (docs/CC-MAP.md)
CCS = [("TIME", 14), ("COLOR", 15), ("CLUSTER", 16), ("TILT EQ", 17), ("FEEDBACK", 18), ("WET", 19), ("TEXTURE", 20),
       ("RATE", 21), ("DEPTH", 22), ("CROSSOVER", 23), ("DIFFUSE", 24), ("DRY", 25), ("SCALE", 26), ("MOTION", 27),
       ("MODE", 28), ("VOICING", 29), ("STATE", 30), ("SPREAD", 31), ("HALF RATE", 32), ("DIFF TYPE", 33),
       ("BOOST 12", 34), ("AFTER REC", 35), ("SCALE IGN", 36), ("STEP", 37), ("TRAILS", 38), ("DRY KILL", 39),
       ("DRY CLEAN", 40), ("DIVISION", 41)]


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
STRIPE = {"red": (255, 70, 80), "violet": (176, 120, 255), "cyan": (70, 215, 240)}
STRIPE_COL = ["red", "violet", "cyan", "cyan", "violet", "red"]     # the six faders, left to right
BG = (14, 16, 20)
# the shared knob_strip() colours (our one knob, LEVEL): brushed silver
RED_KNOB, RED_KNOB_HI, RED_KNOB_LO = (200, 204, 210), (240, 242, 246), (92, 96, 104)
W, HT = 1280, 628
SS = 4

CHEEK = 44
FACE_X, FACE_Y, FACE_W, FACE_H = 44, 6, 1192, 616
COLX = [118, 327, 535, 744, 953, 1161]                  # the six strips
FADER_W, FADER_H = 112, 204
CELL_W = 112
VAL_H = 22
NAME_Y = 58                                              # centre of the printed names above the faders
SUB_Y = 75                                               # the tiny sublabels
CELL_Y = 90                                              # top of the value pill / fader cell
FADER_DY = 28                                            # fader top inside the cell
CELL_H = FADER_DY + FADER_H
BTN_NAME_Y = 346
PILL_Y0, PILL_H, PILL_GAP, PILL_W = 332, 22, 0, 120
BTN_Y, BTN_SIZE = 452, 52                                # the round chrome push buttons
BTN_LAB_Y = 490
STRIP_Y = 520                                            # footswitch strip
FS_Y, FS = 550, 60
LED_Y = FS_Y
HOLD_Y = BTN_Y

SIDE_LINE = PRINT_DIM
FONT_NAME = "Titillium Web"
PILL_DY = 22


def font(path, size):
    return ImageFont.truetype(path, size)


def rgba(rgb, a=255):
    return tuple(rgb) + (a,)


def argb(rgb, a=255):
    return "%02x%02x%02x%02x" % (a, rgb[0], rgb[1], rgb[2])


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


def rotated_text(text, fnt, fill, track=1.5, pad=4, angle=90):
    tmp = ImageDraw.Draw(Image.new("RGBA", (4, 4)))
    widths = [tmp.textlength(ch, font=fnt) for ch in text]
    total = int(sum(widths) + track * (len(text) - 1)) + 2 * pad
    asc, desc = fnt.getmetrics()
    im = Image.new("RGBA", (total, asc + desc + 2 * pad), (0, 0, 0, 0))
    tracked(ImageDraw.Draw(im), (pad, pad), text, fnt, fill, track, anchor="lt")
    return im.rotate(angle, expand=True, resample=Image.BICUBIC)


def downsample(im, w, h):
    return im.resize((w, h), Image.LANCZOS)


def radial(size, inner, outer, centre=(0.5, 0.5), power=1.0):
    im = Image.new("RGB", (size, size))
    px = im.load()
    cx, cy = centre[0] * size, centre[1] * size
    r = size / 2
    for y in range(size):
        for x in range(size):
            t = min(1.0, math.hypot(x - cx, y - cy) / r) ** power
            px[x, y] = mix(inner, outer, t)
    return im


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


def circle_mask(size, r, cx=None, cy=None):
    m = Image.new("L", (size, size), 0)
    cx = size / 2 if cx is None else cx
    cy = size / 2 if cy is None else cy
    ImageDraw.Draw(m).ellipse([cx - r, cy - r, cx + r, cy + r], fill=255)
    return m


def brushed(w, h, top, bot, seed=3, strength=10):
    """Brushed aluminium: a soft vertical gradient and faint horizontal grain (kept quiet: no loud texture)."""
    im = linear(w, h, top, bot, 90).convert("RGBA")
    grain = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(grain)
    rnd = random.Random(seed)
    for y in range(h):
        if rnd.random() < 0.55:
            a = rnd.randint(3, strength)
            col = (255, 255, 255, a) if rnd.random() < 0.5 else (60, 64, 76, a)
            x0 = rnd.randint(-w // 2, w // 2)
            d.line([(x0, y), (x0 + rnd.randint(w // 2, w * 2), y)], fill=col, width=1)
    return Image.alpha_composite(im, grain)


def knob_strip(size, frames=127, sweep=300.0):
    """The pedal's knob from above: red anodised aluminium, a knurled skirt, a machined top, a black pointer line."""
    big = size * SS
    c, cy = big / 2, big * 0.48
    base = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    sh = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    ImageDraw.Draw(sh).ellipse([big * 0.06, big * 0.10, big * 0.97, big * 1.0], fill=(0, 0, 0, 120))
    base = Image.alpha_composite(base, sh.filter(ImageFilter.GaussianBlur(big * 0.035)))
    # knurled skirt: fine ridges, lit from the top left
    rim_r = big * 0.47
    rim = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    d = ImageDraw.Draw(rim)
    n = 110
    for k in range(n):
        a0 = 2 * math.pi * k / n
        a1 = 2 * math.pi * (k + 1) / n
        light = 0.5 + 0.5 * math.cos(a0 + 2.3)
        col = mix(RED_KNOB_LO, RED_KNOB_HI, 0.15 + 0.6 * light) if k % 2 == 0 else mix(RED_KNOB_LO, RED_KNOB, 0.35 + 0.4 * light)
        d.polygon([(c, cy), (c + math.cos(a0) * rim_r, cy + math.sin(a0) * rim_r), (c + math.cos(a1) * rim_r, cy + math.sin(a1) * rim_r)],
                  fill=rgba(col))
    base.alpha_composite(rim)
    d = ImageDraw.Draw(base)
    d.ellipse([c - rim_r, cy - rim_r, c + rim_r, cy + rim_r], outline=rgba(RED_KNOB_LO, 255), width=int(SS * 1.2))
    # machined top face with spun rings
    top_r = big * 0.36
    # chamfer ring between skirt and top, then the flat anodised top (a soft sheen, no rings)
    ch_r = top_r + big * 0.025
    base.paste(linear(big, big, mix(RED_KNOB_HI, (255, 255, 255), 0.25), RED_KNOB_LO, 55), (0, 0), circle_mask(big, ch_r, c, cy))
    top = radial(big, mix(RED_KNOB, RED_KNOB_HI, 0.35), mix(RED_KNOB, RED_KNOB_LO, 0.30), centre=(0.38, 0.34), power=1.3)
    base.paste(top, (0, 0), circle_mask(big, top_r, c, cy))
    d = ImageDraw.Draw(base, "RGBA")
    d.ellipse([c - top_r, cy - top_r, c + top_r, cy + top_r], outline=rgba(mix(RED_KNOB_LO, RED_KNOB, 0.4), 200), width=SS)
    strip = Image.new("RGBA", (size, size * frames), (0, 0, 0, 0))
    for fi in range(frames):
        v = fi / (frames - 1)
        ang = math.radians(-90 - sweep / 2 + sweep * v)
        im = base.copy()
        dd = ImageDraw.Draw(im)
        p0 = (c + math.cos(ang) * top_r * 0.10, cy + math.sin(ang) * top_r * 0.10)
        p1 = (c + math.cos(ang) * rim_r * 0.97, cy + math.sin(ang) * rim_r * 0.97)
        w_ = int(big * 0.05)
        dd.line([p0, p1], fill=(18, 14, 16, 255), width=w_)
        dd.ellipse([p0[0] - w_ / 2, p0[1] - w_ / 2, p0[0] + w_ / 2, p0[1] + w_ / 2], fill=(18, 14, 16, 255))
        strip.paste(downsample(im, size, size), (0, fi * size))
    return strip


def chrome(big, r, cx, cy, light=(245, 245, 248), dark=(120, 118, 124)):
    layer = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    layer.paste(linear(big, big, light, dark, 60), (0, 0), circle_mask(big, r, cx, cy))
    return layer


def stomp(size, pressed=False):
    """3PDT footswitch from above: dark nut, chrome ring, domed chrome cap."""
    big = size * SS
    c = big / 2
    im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    sh = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    ImageDraw.Draw(sh).ellipse([big * 0.04, big * 0.08, big * 0.98, big * 1.0], fill=(10, 10, 20, 140))
    im = Image.alpha_composite(im, sh.filter(ImageFilter.GaussianBlur(big * 0.03)))
    d = ImageDraw.Draw(im)
    d.ellipse([big * 0.03, big * 0.03, big * 0.97, big * 0.97], fill=(150, 150, 156, 255))
    im = Image.alpha_composite(im, chrome(big, big * 0.42, c, c, (246, 246, 250), (104, 102, 110)))
    d = ImageDraw.Draw(im)
    d.ellipse([c - big * 0.42, c - big * 0.42, c + big * 0.42, c + big * 0.42], outline=(70, 68, 76, 255), width=SS)
    capr = big * (0.29 if not pressed else 0.275)
    im = Image.alpha_composite(im, chrome(big, capr, c, c + (SS * 2 if pressed else 0), (250, 250, 252), (150, 148, 156)))
    d = ImageDraw.Draw(im)
    for k, a in enumerate((0.24, 0.17)):
        d.ellipse([c - big * a, c - big * a, c + big * a, c + big * a], outline=(150, 148, 156, 160 - 40 * k), width=SS)
    d.ellipse([c - big * 0.16, c - big * 0.21, c - big * 0.02, c - big * 0.11], fill=(255, 255, 255, 170))
    return downsample(im, size, size)


def led_strip(size, colours):
    """LED: chrome bezel and a lens per frame (None = dark)."""
    big = size * SS
    c = big / 2
    strip = Image.new("RGBA", (size, size * len(colours)), (0, 0, 0, 0))
    for fi, col in enumerate(colours):
        im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
        if col:
            glow = Image.new("RGBA", (big, big), (0, 0, 0, 0))
            ImageDraw.Draw(glow).ellipse([c - big * 0.48, c - big * 0.48, c + big * 0.48, c + big * 0.48], fill=rgba(col, 160))
            im = Image.alpha_composite(im, glow.filter(ImageFilter.GaussianBlur(big * 0.10)))
        im = Image.alpha_composite(im, chrome(big, big * 0.29, c, c, (246, 246, 250), (110, 108, 116)))
        d = ImageDraw.Draw(im)
        lens = col if col else (214, 214, 222)
        d.ellipse([c - big * 0.18, c - big * 0.18, c + big * 0.18, c + big * 0.18], fill=rgba(lens))
        if col:
            d.ellipse([c - big * 0.09, c - big * 0.09, c + big * 0.09, c + big * 0.09], fill=rgba(mix(col, (255, 255, 255), 0.6)))
        else:
            d.ellipse([c - big * 0.18, c - big * 0.18, c + big * 0.18, c + big * 0.18], outline=(150, 150, 160, 255), width=SS)
        d.ellipse([c - big * 0.10, c - big * 0.13, c - big * 0.01, c - big * 0.06], fill=(255, 255, 255, 170))
        strip.paste(downsample(im, size, size), (0, fi * size))
    return strip


def pill_button(text, on, w, h, colour, text_off=None, fill_off=(255, 255, 255, 18)):
    big = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    d.rounded_rectangle([SS, SS, w * SS - SS, h * SS - SS], radius=h * SS / 2 - SS,
                        fill=rgba(colour) if on else fill_off, outline=rgba(colour), width=int(SS * 2))
    tracked(d, (w * SS / 2, h * SS / 2), text, font(FONT_SEMI, int(h * SS * 0.44)),
            (255, 255, 255, 255) if on else rgba(text_off or colour), track=SS * 1.2)
    return downsample(big, w, h)


def round_button(size, label, on, colour, ring=SIDE_LINE, off_fill=(14, 18, 40), sub=None):
    big = size * SS
    c = big / 2
    im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    if on:
        glow = Image.new("RGBA", (big, big), (0, 0, 0, 0))
        ImageDraw.Draw(glow).ellipse([big * 0.02, big * 0.02, big * 0.98, big * 0.98], fill=rgba(colour, 150))
        im = Image.alpha_composite(im, glow.filter(ImageFilter.GaussianBlur(big * 0.06)))
    d = ImageDraw.Draw(im)
    d.ellipse([big * 0.08, big * 0.08, big * 0.92, big * 0.92], fill=rgba(colour) if on else rgba(off_fill),
              outline=rgba(ring), width=int(SS * 2.5))
    tracked(d, (c, c - (big * 0.06 if sub else 0)), label, font(FONT_SEMI, int(big * 0.18)),
            (255, 255, 255, 255) if on else rgba(ring), track=SS)
    if sub:
        tracked(d, (c, c + big * 0.14), sub, font(FONT_MED, int(big * 0.10)), (255, 255, 255, 220) if on else rgba(ring, 200), track=SS)
    return downsample(im, size, size)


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


def label(kind, colour, height, just="horizontallyCentred verticallyCentred", style="SemiBold", handle="Data"):
    return Obj([("version", 1),
                ("textStyle", obj(("version", 1),
                                  ("font", obj(("version", 1), ("name", FONT_NAME), ("style", style), ("height", float(height)))),
                                  ("colour", colour), ("justification", just), ("case", "Original"))),
                ("type", kind), ("handleName", handle)])


def focus_child(w, h, accent=(255, 255, 255)):
    return entry("focus", "Focus", obj(("version", 1), ("backgroundColour", "18ffffff"), ("outlineColour", argb(accent)),
                                       ("backgroundInset", 2.0), ("outlineThickness", 1.0)),
                 "0 0 %d %d" % (w, h), "No", "Show", "WhenFocussed")


def knob_acts():
    return [action("Mouse Down", "Q-Link", "Data", ""), action("Double Click", "Show Overlay", "Data", "knob overlay"),
            action("Enter Pressed", "Show Overlay", "Data", "knob overlay")]


def knob_cell_def(strip, size, vcol, pill_dy):
    w = max(size + 40, 150)
    h = size + pill_dy + VAL_H
    kx = (w - size) // 2
    children = [focus_child(w, h),
                entry("knob", "Knob", knob_filmstrip_data(strip, 127), "%d 0 %d %d" % (kx, size, size), "No", "Show", "Always"),
                entry("value", "Label", label("Value", argb(vcol), 20.0), "%d %d %d %d" % ((w - 96) // 2, size + pill_dy - 1, 96, VAL_H),
                      "No", "Show", "Always")]
    return component_definition(knob_acts(), children, "00000000"), w, h



# ------------------------------------------------------------------------------------------------------------------
# Hardware pieces of our own: the fader strip and the radio pills
# ------------------------------------------------------------------------------------------------------------------
FADER_FRAMES = 64
CAP_W, CAP_H = 110, 54
SLOT_TOP, SLOT_BOT = 24, FADER_H - 24
TRAVEL_TOP, TRAVEL_BOT = SLOT_TOP + CAP_H // 2 + 2, SLOT_BOT - CAP_H // 2 - 2


def screw(im, cx, cy, r, seed=0):
    """A Phillips screw head: silver dome, dark cross."""
    d = ImageDraw.Draw(im, "RGBA")
    d.ellipse([cx - r - SS, cy - r, cx + r + SS, cy + r + 2 * SS], fill=(0, 0, 0, 90))
    head = linear(int(2 * r) + 2, int(2 * r) + 2, (214, 218, 224), (112, 116, 124), 60)
    m = Image.new("L", head.size, 0)
    ImageDraw.Draw(m).ellipse([0, 0, head.width - 1, head.height - 1], fill=255)
    im.paste(head, (int(cx - r), int(cy - r)), m)
    d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=(60, 64, 72, 255), width=max(1, SS // 2))
    a = math.radians(20 + seed * 37)
    for k in range(2):
        t = a + k * math.pi / 2
        d.line([(cx - math.cos(t) * r * 0.62, cy - math.sin(t) * r * 0.62), (cx + math.cos(t) * r * 0.62, cy + math.sin(t) * r * 0.62)],
               fill=(40, 44, 52, 255), width=max(2, int(SS * 0.9)))


def fader_cap(colour):
    """A chunky brushed-aluminium cap: knurled top and bottom bands, a smooth band between with a glowing stripe."""
    cw, ch = CAP_W * SS, CAP_H * SS
    cap = linear(cw, ch, (212, 214, 218), (128, 131, 138), 90).convert("RGBA")
    d = ImageDraw.Draw(cap, "RGBA")
    band = int(ch * 0.34)
    mid0, mid1 = band, ch - band
    # knurl: crossed diagonal hatch in the two outer bands
    for y0, y1 in ((0, mid0), (mid1, ch)):
        part = Image.new("RGBA", (cw, y1 - y0), (0, 0, 0, 0))
        dp = ImageDraw.Draw(part, "RGBA")
        step = int(2.4 * SS)
        for k in range(-(y1 - y0), cw + (y1 - y0), step):
            dp.line([(k, 0), (k + (y1 - y0), y1 - y0)], fill=(50, 54, 62, 175), width=SS // 2 + 1)
            dp.line([(k, y1 - y0), (k + (y1 - y0), 0)], fill=(255, 255, 255, 130), width=SS // 2 + 1)
        cap.alpha_composite(part, (0, y0))
    d = ImageDraw.Draw(cap, "RGBA")
    # smooth middle band: horizontal brushing, lighter
    rnd = random.Random(5)
    for y in range(mid0, mid1):
        d.line([(0, y), (cw, y)], fill=(70, 74, 82, 110) if (y // SS) % 2 == 0 else (40, 44, 52, 90))
    d.line([(0, mid0), (cw, mid0)], fill=(60, 64, 72, 200), width=SS)
    d.line([(0, mid1), (cw, mid1)], fill=(60, 64, 72, 200), width=SS)
    # the glowing stripe
    cy = ch / 2
    glow = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    ImageDraw.Draw(glow).rectangle([SS * 2, cy - SS * 1.6, cw - SS * 2, cy + SS * 1.6], fill=rgba(colour, 200))
    cap.alpha_composite(glow.filter(ImageFilter.GaussianBlur(SS * 2.2)))
    d = ImageDraw.Draw(cap, "RGBA")
    d.rectangle([SS * 2, cy - SS * 0.9, cw - SS * 2, cy + SS * 0.9], fill=rgba(mix(colour, (255, 255, 255), 0.35)))
    # bevel
    d.rectangle([0, 0, cw - 1, ch - 1], outline=(52, 56, 64, 255), width=SS)
    d.line([(SS * 2, SS * 1.5), (cw - SS * 2, SS * 1.5)], fill=(255, 255, 255, 140), width=SS)
    m = Image.new("L", (cw, ch), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, cw - 1, ch - 1], radius=5 * SS, fill=255)
    out = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    out.paste(cap, (0, 0), m)
    return out


def fader_strip(colour_name, w=FADER_W, h=FADER_H, frames=FADER_FRAMES):
    """A long dark slot with a Phillips screw above and below, and the chunky cap. Frame 0 = cap at the bottom."""
    colour = STRIPE[colour_name]
    bw, bh = w * SS, h * SS
    cx = bw / 2
    base = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    d = ImageDraw.Draw(base)
    d.rounded_rectangle([cx - 6 * SS, SLOT_TOP * SS, cx + 6 * SS, SLOT_BOT * SS], radius=5 * SS, fill=rgba(SLOT_DARK), outline=(34, 38, 46, 255), width=SS)
    d.line([(cx - 6 * SS, SLOT_TOP * SS + 6 * SS), (cx - 6 * SS, SLOT_BOT * SS - 6 * SS)], fill=(0, 0, 0, 255), width=SS)
    screw(base, cx, 9 * SS, 6 * SS, 0)
    screw(base, cx, bh - 9 * SS, 6 * SS, 1)
    cap = fader_cap(colour)
    capsh = Image.new("RGBA", cap.size, (0, 0, 0, 0))
    capsh.paste((0, 0, 0, 190), (0, 0), cap.getchannel("A"))
    capsh = capsh.filter(ImageFilter.GaussianBlur(3.6 * SS))
    strip = Image.new("RGBA", (w, h * frames), (0, 0, 0, 0))
    for fi in range(frames):
        v = fi / (frames - 1)
        cy = (TRAVEL_BOT - (TRAVEL_BOT - TRAVEL_TOP) * v) * SS
        im = base.copy()
        im.alpha_composite(capsh, (int(cx - cap.width / 2 + 3 * SS), int(cy - cap.height / 2 + 8 * SS)))
        im.alpha_composite(cap, (int(cx - cap.width / 2), int(cy - cap.height / 2)))
        strip.paste(downsample(im, w, h), (0, fi * h))
    return strip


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


DOT_COL = [(250, 250, 250), (110, 205, 245), (180, 130, 250), (245, 120, 150)]


def dot_line(text, row, on, w, h):
    """A printed option line: a small white dot LED (it glows when lit) and a caps word. Transparent otherwise."""
    big = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    col = DOT_COL[row % 4]
    f = font(FONT_MED, int(h * SS * 0.60))
    tw = sum(d.textlength(c, font=f) for c in text) + SS * 1.4 * (len(text) - 1)
    block = 14 * SS + tw
    x0 = (w * SS - block) / 2
    cx, cy = x0 + 3 * SS, h * SS / 2
    if on:
        gl = Image.new("RGBA", big.size, (0, 0, 0, 0))
        ImageDraw.Draw(gl).ellipse([cx - 6 * SS, cy - 6 * SS, cx + 6 * SS, cy + 6 * SS], fill=rgba(col, 190))
        big.alpha_composite(gl.filter(ImageFilter.GaussianBlur(2.5 * SS)))
        d = ImageDraw.Draw(big)
        d.ellipse([cx - 3.2 * SS, cy - 3.2 * SS, cx + 3.2 * SS, cy + 3.2 * SS], fill=rgba(mix(col, (255, 255, 255), 0.5)))
    else:
        d.ellipse([cx - 3 * SS, cy - 3 * SS, cx + 3 * SS, cy + 3 * SS], fill=rgba(mix(col, SLATE_LO, 0.55), 255))
    tracked(d, (x0 + 14 * SS, cy), text, f, rgba(PRINT) if on else rgba(PRINT_DIM, 175), track=SS * 1.4, anchor="lm")
    return downsample(big, w, h)


def chrome_push(size, lit=False):
    """A round chrome push button from above: dark collar, knurled silver ring, domed cap."""
    big = size * SS
    c = big / 2
    im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    sh = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    ImageDraw.Draw(sh).ellipse([big * 0.06, big * 0.10, big * 0.98, big * 1.0], fill=(0, 0, 0, 150))
    im = Image.alpha_composite(im, sh.filter(ImageFilter.GaussianBlur(big * 0.03)))
    if lit:
        gl = Image.new("RGBA", (big, big), (0, 0, 0, 0))
        ImageDraw.Draw(gl).ellipse([big * 0.0, big * 0.0, big, big], fill=rgba(AMBER, 200))
        im = Image.alpha_composite(im, gl.filter(ImageFilter.GaussianBlur(big * 0.05)))
    d = ImageDraw.Draw(im)
    d.ellipse([big * 0.07, big * 0.07, big * 0.93, big * 0.93], fill=(20, 22, 26, 255))
    n = 72
    rr = big * 0.43
    for k in range(n):
        a0, a1 = 2 * math.pi * k / n, 2 * math.pi * (k + 1) / n
        light = 0.5 + 0.5 * math.cos(a0 + 2.3)
        col = mix((120, 124, 132), (236, 238, 242), 0.2 + 0.7 * light) if k % 2 == 0 else mix((100, 104, 112), (200, 204, 210), 0.2 + 0.6 * light)
        d.polygon([(c, c), (c + math.cos(a0) * rr, c + math.sin(a0) * rr), (c + math.cos(a1) * rr, c + math.sin(a1) * rr)], fill=rgba(col))
    d.ellipse([c - rr, c - rr, c + rr, c + rr], outline=(52, 56, 64, 255), width=SS)
    im = Image.alpha_composite(im, chrome(big, big * 0.30, c, c, (250, 250, 252), (146, 150, 158)))
    d = ImageDraw.Draw(im)
    d.ellipse([c - big * 0.30, c - big * 0.30, c + big * 0.30, c + big * 0.30], outline=(70, 74, 82, 255), width=SS)
    d.ellipse([c - big * 0.17, c - big * 0.22, c - big * 0.02, c - big * 0.11], fill=(255, 255, 255, 170))
    return downsample(im, size, size)


def seg7_strip(w, h):
    """Red 7-segment display, one digit, one frame per preset slot: L (left), - (live), r (right)."""
    glyphs = [{"d", "e", "f"}, {"g"}, {"e", "g"}]
    sg = {}
    sw = 0.13
    def seg(name):
        x0, x1, y0, y1, ym = w * 0.2, w * 0.8, h * 0.14, h * 0.86, h * 0.5
        t = w * sw
        return {"a": [x0, y0, x1, y0 + t], "g": [x0, ym - t / 2, x1, ym + t / 2], "d": [x0, y1 - t, x1, y1],
                "f": [x0, y0, x0 + t, ym], "e": [x0, ym, x0 + t, y1], "b": [x1 - t, y0, x1, ym], "c": [x1 - t, ym, x1, y1]}[name]
    strip = Image.new("RGBA", (w, h * 3), (0, 0, 0, 0))
    for fi, lit in enumerate(glyphs):
        big = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
        d = ImageDraw.Draw(big)
        d.rounded_rectangle([SS, SS, w * SS - SS, h * SS - SS], radius=4 * SS, fill=(8, 6, 8, 255), outline=(70, 74, 82, 255), width=SS * 2)
        gl = Image.new("RGBA", big.size, (0, 0, 0, 0))
        dg = ImageDraw.Draw(gl)
        for nm in "abcdefg":
            r = [v * SS for v in seg(nm)]
            if nm in lit:
                dg.rectangle(r, fill=(255, 40, 30, 230))
            else:
                d.rectangle(r, fill=(46, 14, 14, 255))
        big.alpha_composite(gl.filter(ImageFilter.GaussianBlur(2.4 * SS)))
        d = ImageDraw.Draw(big)
        for nm in lit:
            r = [v * SS for v in seg(nm)]
            d.rectangle(r, fill=(255, 120, 100, 255))
        strip.paste(downsample(big, w, h), (0, fi * h))
    return strip


def icon_led_strip(size):
    """The small square beside BYPASS: dark violet when off, a lit violet square when on."""
    big = size * SS
    strip = Image.new("RGBA", (size, size * 2), (0, 0, 0, 0))
    for fi in range(2):
        im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
        if fi:
            gl = Image.new("RGBA", (big, big), (0, 0, 0, 0))
            ImageDraw.Draw(gl).rectangle([big * 0.2, big * 0.2, big * 0.8, big * 0.8], fill=rgba(LED_VIOLET, 230))
            im.alpha_composite(gl.filter(ImageFilter.GaussianBlur(big * 0.10)))
        d = ImageDraw.Draw(im)
        d.rectangle([big * 0.3, big * 0.3, big * 0.7, big * 0.7], fill=rgba(mix(LED_VIOLET, (255, 255, 255), 0.4)) if fi else rgba(mix(LED_VIOLET, SLATE_LO, 0.7)))
        strip.paste(downsample(im, size, size), (0, fi * size))
    return strip


def toggle_icon(im, cx, cy):
    """A small mini toggle switch (decoration): chrome collar, a short lever."""
    d = ImageDraw.Draw(im, "RGBA")
    d.ellipse([cx - 12, cy - 12, cx + 12, cy + 12], fill=(18, 20, 24, 255), outline=(98, 104, 112, 255), width=2)
    d.ellipse([cx - 8, cy - 8, cx + 8, cy + 8], fill=(150, 154, 162, 255))
    d.ellipse([cx - 4, cy - 4, cx + 4, cy + 4], fill=(30, 34, 40, 255))
    d.line([(cx, cy), (cx, cy - 6)], fill=(230, 232, 238, 255), width=3)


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


def value_pills(im, cxs, y):
    pill = Image.new("RGBA", (96, VAL_H), (0, 0, 0, 0))
    ImageDraw.Draw(pill).rounded_rectangle([0, 0, 95, VAL_H - 1], radius=VAL_H // 2, fill=(10, 12, 16, 150))
    for cx in cxs:
        im.alpha_composite(pill, (cx - 48, y))


FADER_NAMES = ["COLOR", "TIME", "CLUSTER", "TILT EQ", "FEEDBACK", "WET"]
FADER_SUBS = ["TEXTURE", "RATE", "DEPTH", "CROSSOVER", "DIFFUSE", "DRY"]
BTN_NAMES = [("SCALE", "SPREAD"), ("MOTION", "HALF RATE"), ("MODE", "DIFF TYPE"), ("HOLD", "OVERLOAD"),
             ("VOICING", "AFTER REC"), ("STATE", "LEVEL")]


def play_icon(d, cx, cy, col):
    d.polygon([(cx - 5, cy - 6), (cx - 5, cy + 6), (cx + 6, cy)], fill=rgba(col))


def draw_pedal_tab():
    im = new_page("HYBRID RACK ECHO")
    d = ImageDraw.Draw(im, "RGBA")
    lab = font(FONT_MED, 19)
    sub = font(FONT_MED, 11)
    for c, nm in enumerate(FADER_NAMES):
        tracked(d, (COLX[c], NAME_Y), nm, lab, rgba(PRINT), track=2.4)
        tracked(d, (COLX[c], SUB_Y), FADER_SUBS[c], sub, rgba(PRINT_DIM, 200), track=1.6)
    d.line([(COLX[1] + 44, SUB_Y), (COLX[2] - 44, SUB_Y)], fill=rgba(PRINT_DIM, 150), width=1)    # joins TIME and CLUSTER
    value_pills(im, COLX, CELL_Y)
    d = ImageDraw.Draw(im, "RGBA")
    bsub = font(FONT_MED, 10)
    for c, (nm, sb) in enumerate(BTN_NAMES):
        tracked(d, (COLX[c], BTN_LAB_Y), nm, font(FONT_SEMI, 16), rgba(PRINT), track=2.2)
        tracked(d, (COLX[c], BTN_LAB_Y + 14), sb, bsub, rgba(PRINT_DIM, 190), track=1.4)
        if c != 3:                                            # the HOLD button is a live widget
            im.alpha_composite(chrome_push(BTN_SIZE), (COLX[c] - BTN_SIZE // 2, BTN_Y - BTN_SIZE // 2))
    d = ImageDraw.Draw(im, "RGBA")
    lf = font(FONT_SEMI, 15)
    tracked(d, (COLX[1], FS_Y + FS // 2 + 11), "TEMPO", lf, rgba(PRINT), track=2.4)
    tracked(d, (COLX[1], FS_Y + FS // 2 + 22), "(PRESETS)", bsub, rgba(PRINT_DIM, 190), track=1.4)
    tracked(d, (COLX[3], FS_Y + FS // 2 + 11), "BYPASS", lf, rgba(PRINT), track=2.4)
    tracked(d, (COLX[3], FS_Y + FS // 2 + 22), "(HOLD)", bsub, rgba(PRINT_DIM, 190), track=1.4)
    play_icon(d, COLX[1] - 52, FS_Y, LED_VIOLET)
    toggle_icon(im, COLX[1] + 78, FS_Y)
    toggle_icon(im, COLX[3] - 54, FS_Y)
    tracked(d, (544, FS_Y + 30), "LOOP", lf, rgba(PRINT_DIM), track=3)
    tracked(d, (1034, STRIP_Y - 1), "PRESET SLOTS", font(FONT_SEMI, 13), rgba(PRINT_DIM), track=3)
    tracked(d, (COLX[0], FS_Y + 42), "PRESET", bsub, rgba(PRINT_DIM, 190), track=2)
    return finish(im)


ALT_NAMES = ["TEXTURE", "RATE", "DEPTH", "CROSSOVER", "DIFFUSE", "DRY"]
ALT_NOTES = [
    "TEXTURE: the character of the STATE. DIGITAL bit crush and aliasing  -  COMPRESS squeeze to sag  -  SATURATE ragged clipping  -  MANGLE how easily it misbiases.",
    "RATE and DEPTH: the speed and range of MOTION. With a SCALE, DEPTH picks the interval of the sequence; for ENV and sine sequences RATE is the glide.",
    "CROSSOVER: where the TILT EQ pivots.  DIFFUSE: smear the echoes (DIFF TYPE doubles it).  DRY: dry level.  BOOST 12: +12 dB of preamp.  HALF RATE: 12 bit, half the sample rate.",
    "AFTER REC: what LOOP does after the first recording, play it or go straight to overdub.  LEVEL is ours: the output level.  STEP is on the MIDI page.",
]


def draw_alt_tab():
    im = new_page("SHIFT LAYER")
    d = ImageDraw.Draw(im, "RGBA")
    lab = font(FONT_MED, 19)
    for c, nm in enumerate(ALT_NAMES):
        tracked(d, (COLX[c], NAME_Y), nm, lab, rgba(PRINT), track=2.4)
    value_pills(im, COLX, CELL_Y)
    d = ImageDraw.Draw(im, "RGBA")
    for c, nm in enumerate(["SPREAD", "HALF RATE", "DIFF TYPE", "BOOST 12", "AFTER REC"]):
        tracked(d, (COLX[c], BTN_NAME_Y), nm, font(FONT_SEMI, 17), rgba(PRINT), track=2.0)
    nf = font(FONT_MED, 16)
    for i, t in enumerate(ALT_NOTES):
        d.text((FACE_X + 44, 500 + i * 28), t, font=nf, fill=rgba(PRINT, 225))
    return finish(im)


def draw_midi_tab():
    im = new_page("SYNC  /  OPTIONS  /  CC")
    d = ImageDraw.Draw(im, "RGBA")
    lab = font(FONT_SEMI, 19)
    for x, y, t in ((MA, 92, "SYNC"), (MA, 190, "DIVISION"), (MA, 332, "TRAILS"), (MA, 392, "STEP"),
                    (MB, 92, "SCALE IGNORE"), (MB, 192, "DRY KILL"), (MB, 292, "DRY CLEAN")):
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
             "SYNC MPC: THE MPC TEMPO SETS THE CENTRE TIME; TIME MOVES ABOUT IT."]
    for i, t in enumerate(notes):
        d.text((640, 452 + i * 26), t, font=font(FONT_MED, 15), fill=rgba(PRINT_DIM, 210))
    return finish(im)


# ------------------------------------------------------------------------------------------------------------------
# Widget tables (one per page)
# ------------------------------------------------------------------------------------------------------------------
def slug(p):
    return p.lower().replace(" ", "")


ALT_PY, ALT_PH, ALT_GAP = 366, 28, 5


def pill_list(p, x, y, w, h, n=None, gap=PILL_GAP, cols=1, texts=None, dots=False):
    texts = texts or [c.upper() for c in CHOICES[p]]
    n = len(texts)
    out = []
    for k, t in enumerate(texts):
        r, c = divmod(k, cols) if cols > 1 else (k, 0)
        out.append(dict(kind="pill", param=p, idx=k, n=n, x=x + c * (w + gap), y=y + r * (h + gap), w=w, h=h,
                        img="pill_%s_%d" % (slug(p), k), text=t, dots=dots, row=k))
    return out


def bool_pill(p, cx, y, w=PILL_W, h=ALT_PH, momentary=False, text="ON"):
    return dict(kind="pill", param=p, idx=1, n=1, x=cx - w // 2, y=y, w=w, h=h, img="pill_%s" % slug(p), text=text, momentary=momentary)


def face_widgets():
    wg = []
    for c, p in enumerate(["Color", "Time", "Cluster", "Tilt EQ", "Feedback", "Wet"]):
        wg.append(dict(kind="fader", param=p, cx=COLX[c], top=CELL_Y, colour=STRIPE_COL[c]))
    for c, p in ((0, "Scale"), (1, "Motion"), (2, "Mode"), (4, "Voicing"), (5, "State")):
        wg += pill_list(p, COLX[c] - PILL_W // 2, PILL_Y0, PILL_W, PILL_H, dots=True)
    wg.append(dict(kind="button", param="Hold", cx=COLX[3], cy=HOLD_Y, size=BTN_SIZE, on="btn_hold_on.png", off="btn_hold_off.png"))
    wg.append(dict(kind="led", param="On", cx=COLX[3] + 54, cy=LED_Y, size=26, strip="led2.png", frames=2))
    wg.append(dict(kind="led", param="Preset", cx=COLX[0], cy=FS_Y, size=60, w=42, strip="seg7.png", frames=3))
    wg.append(dict(kind="stomp", param="Tap", cx=COLX[1], cy=FS_Y, size=FS, momentary=True))
    wg.append(dict(kind="stomp", param="On", cx=COLX[3], cy=FS_Y, size=FS))
    wg.append(bool_pill("Stop", 488, FS_Y - 16, 100, 34, True, "STOP"))
    wg.append(bool_pill("Clear", 600, FS_Y - 16, 100, 34, True, "CLEAR"))
    wg += pill_list("Preset", 904, 530, 80, 36, cols=3, texts=["L", "LIVE", "R"])
    wg.append(bool_pill("Save Left", 944, 574, 100, 34, True, "SAVE L"))
    wg.append(bool_pill("Save Right", 1064, 574, 100, 34, True, "SAVE R"))
    return wg


def alt_widgets():
    wg = []
    for c, p in enumerate(["Texture", "Rate", "Depth", "Crossover", "Diffuse", "Dry"]):
        wg.append(dict(kind="fader", param=p, cx=COLX[c], top=CELL_Y, colour=STRIPE_COL[c]))
    wg += pill_list("Spread", COLX[0] - PILL_W // 2, ALT_PY, PILL_W, ALT_PH, gap=ALT_GAP)
    for c, p in ((1, "Half Rate"), (2, "Diff Type"), (3, "Boost 12")):
        wg.append(bool_pill(p, COLX[c], ALT_PY))
    wg += pill_list("After Rec", COLX[4] - PILL_W // 2, ALT_PY, PILL_W, ALT_PH, gap=ALT_GAP)
    wg.append(dict(kind="knob", param="Level", cx=COLX[5], cy=ALT_PY + 44, size=76, strip="knob_level.png", pill=PILL_DY, vcol=PRINT))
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
    return wg


FACE_BANKS = [["Color", "Time", "Cluster", "Tilt EQ"], ["Feedback", "Wet", "Voicing", "State"],
              ["Scale", "Motion", "Mode", "Hold"], ["Tap", "On", "Stop", "Clear"]]
ALT_BANKS = [["Texture", "Rate", "Depth", "Crossover"], ["Diffuse", "Dry", "After Rec", "Level"],
             ["Spread", "Half Rate", "Diff Type", "Boost 12"]]
MIDI_BANKS = [["Sync", "Division", "Trails", "Step"], ["Scale Ign", "Dry Kill", "Dry Clean"]]
PEDAL_PAGES = [("PEDAL", "bg_pedal.png", face_widgets, FACE_BANKS), ("ALT", "bg_alt.png", alt_widgets, ALT_BANKS),
               ("MIDI", "bg_midi.png", midi_widgets, MIDI_BANKS)]


# ------------------------------------------------------------------------------------------------------------------
# TUI
# ------------------------------------------------------------------------------------------------------------------
cell_defs_size = {}
PILL_DY = 22
KNOB_CELL = "knob_knob_level_76_22"


def fader_cell_def(colour):
    w, h = CELL_W, CELL_H
    kx = (w - FADER_W) // 2
    children = [focus_child(w, h),
                entry("value", "Label", label("Value", argb(PRINT), 20.0), "%d 0 %d %d" % ((w - 96) // 2, 96, VAL_H), "No", "Show", "Always"),
                entry("fader", "Knob", knob_filmstrip_data("fader_%s.png" % colour, FADER_FRAMES), "%d %d %d %d" % (kx, FADER_DY, FADER_W, FADER_H),
                      "No", "Show", "Always")]
    return component_definition(knob_acts(), children, "00000000"), w, h


def widget_box(wd):
    k = wd["kind"]
    if k == "fader":
        return wd["cx"] - CELL_W // 2, wd["top"], CELL_W, CELL_H
    if k == "knob":
        cw, chh = cell_defs_size[cell_name(wd)]
        return wd["cx"] - cw // 2, wd["cy"] - wd["size"] // 2, cw, chh
    if k in ("stomp", "button", "led"):
        s = wd["size"]
        w_ = wd.get("w", s)
        return wd["cx"] - w_ // 2, wd["cy"] - s // 2, w_, s
    return wd["x"], wd["y"], wd["w"], wd["h"]


def cell_name(wd):
    return "knob_%s_%d_%d" % (wd["strip"].split(".")[0], wd["size"], wd["pill"])


def children_for(widgets):
    ch = []
    for wd in widgets:
        p = wd["param"]
        remap = [("Data", H(p))]
        k = wd["kind"]
        x, y, w, h = widget_box(wd)
        if k == "fader":
            ch.append(entry(p, "fader_cell_" + wd["colour"], obj(("version", 1), ("handleName", "Data")), "%d %d %d %d" % (x, y, w, h), "Yes", "Hide", "Always", remap=remap))
        elif k == "knob":
            ch.append(entry(p, cell_name(wd), obj(("version", 1), ("handleName", "Data")), "%d %d %d %d" % (x, y, w, h), "Yes", "Hide", "Always", remap=remap))
        elif k == "pill":
            bid, n = (wd["idx"], wd["n"]) if wd["n"] > 1 else (1, 1)
            ch.append(entry("%s %d" % (p, wd["idx"]), "Button", button_data(wd["img"] + "_on.png", wd["img"] + "_off.png", bid, n),
                            "%d %d %d %d" % (x, y, w, h), "No", "Hide", "Always", remap=remap))
        elif k in ("stomp", "button"):
            if k == "stomp":
                on, off = ("stomp_off.png", "stomp_off.png") if wd.get("momentary") else ("stomp_on.png", "stomp_off.png")
            else:
                on, off = wd["on"], wd["off"]
            ch.append(entry(p, "Button", button_data(on, off, 1, 1), "%d %d %d %d" % (x, y, w, h), "No", "Hide", "Always", remap=remap))
        elif k == "led":
            strip = obj(("version", 2), ("imageType", "FilmStrip"), ("colour", "0"), ("image", wd["strip"]),
                        ("numFrames", wd["frames"]), ("handleName", "Data"))
            ch.append(entry(p + " led", "Image", strip, "%d %d %d %d" % (x, y, w, h), "No", "Hide", "Always", remap=remap))
    return ch


QPAD = 2


def bank_rect(widgets, params):
    boxes = [widget_box(wd) for wd in widgets if wd["param"] in params]
    x0 = min(b[0] for b in boxes) - QPAD
    y0 = min(b[1] for b in boxes) - QPAD
    x1 = max(b[0] + b[2] for b in boxes) + QPAD
    y1 = max(b[1] + b[3] for b in boxes) + QPAD
    return "%d %d %d %d" % (x0, y0, x1 - x0, y1 - y0)


def page_rects(widgets, banks):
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
        "Step": 0, "Scale Ign": 0, "Dry Kill": 0, "Dry Clean": 0}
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
        if k == "fader":
            x, y, w, h = widget_box(wd)
            fi = int(round(norm_of(p) * (FADER_FRAMES - 1)))
            im.alpha_composite(frame(assets["fader_%s.png" % wd["colour"]], fi, FADER_FRAMES), (wd["cx"] - FADER_W // 2, y + FADER_DY))
            tracked(d, (wd["cx"], y + VAL_H / 2), DEMO_TEXT.get(p, str(DEMO.get(p, ""))), vf, rgba(PRINT), track=0.5)
        elif k == "knob":
            s = wd["size"]
            fi = int(round(norm_of(p) * 126))
            im.alpha_composite(frame(assets[wd["strip"]], fi, 127), (wd["cx"] - s // 2, wd["cy"] - s // 2))
            py_ = wd["cy"] - s // 2 + s + wd["pill"]
            im.alpha_composite(assets["pill_val.png"], (wd["cx"] - 48, py_))
            tracked(d, (wd["cx"], py_ + VAL_H / 2), DEMO_TEXT.get(p, str(DEMO.get(p, ""))), vf, rgba(PRINT), track=0.5)
        elif k == "pill":
            on = (int(round(norm_of(p) * (wd["n"] - 1))) == wd["idx"]) if wd["n"] > 1 else (norm_of(p) >= 0.5 and not wd.get("momentary"))
            im.alpha_composite(assets[wd["img"] + ("_on.png" if on else "_off.png")], (wd["x"], wd["y"]))
        elif k in ("stomp", "button"):
            s = wd["size"]
            on = norm_of(p) >= 0.5 and not wd.get("momentary")
            img = assets["stomp_on.png" if on else "stomp_off.png"] if k == "stomp" else assets[wd["on"] if on else wd["off"]]
            im.alpha_composite(img, (wd["cx"] - s // 2, wd["cy"] - s // 2))
        elif k == "led":
            s = wd["size"]
            n = wd["frames"]
            x_, y_, w_, h_ = widget_box(wd)
            im.alpha_composite(frame(assets[wd["strip"]], int(round(norm_of(p) * (n - 1))), n), (x_, y_))
    for qr in (qrect or []):
        x, y, w, h = map(int, qr.split())
        d.rounded_rectangle([x, y, x + w, y + h], radius=10, outline=(255, 162, 26, 255), width=3)
    return im


def layout_check(name, widgets, rects):
    """Fails the build if a control pokes out of the page or a Q-Link frame cuts a control."""
    errs = []
    for wd in widgets:
        x, y, w, h = widget_box(wd)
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
    a = ap.parse_args()
    check_params(a.params)
    if os.path.isdir(a.out):
        shutil.rmtree(a.out)
    os.makedirs(a.out)
    assets = {}

    def save(name, im):
        assets[name] = im
        im.save(os.path.join(a.out, name), optimize=True)

    for cn in STRIPE:
        save("fader_%s.png" % cn, fader_strip(cn))
    save("knob_level.png", knob_strip(76))
    save("stomp_off.png", stomp(FS))
    save("stomp_on.png", stomp(FS, pressed=True))
    save("led2.png", icon_led_strip(26))
    save("seg7.png", seg7_strip(42, 60))
    save("btn_hold_on.png", chrome_push(BTN_SIZE, True))
    save("btn_hold_off.png", chrome_push(BTN_SIZE, False))
    for name, rgba_ in (("pill_val.png", (10, 12, 16, 150)),):
        big = Image.new("RGBA", (96 * SS, VAL_H * SS), (0, 0, 0, 0))
        ImageDraw.Draw(big).rounded_rectangle([0, 0, 96 * SS - 1, VAL_H * SS - 1], radius=VAL_H * SS // 2, fill=rgba_)
        assets[name] = downsample(big, 96, VAL_H)
    for _, _, wfn, _ in PEDAL_PAGES:
        for wd in wfn():
            if wd["kind"] != "pill":
                continue
            if wd["n"] == 1 and not wd.get("momentary"):
                save(wd["img"] + "_on.png", choice_pill("ON", True, wd["w"], wd["h"]))
                save(wd["img"] + "_off.png", choice_pill("OFF", False, wd["w"], wd["h"]))
            elif wd.get("momentary"):
                img = choice_pill(wd["text"], False, wd["w"], wd["h"], momentary=True)
                save(wd["img"] + "_on.png", img)
                save(wd["img"] + "_off.png", img)
            elif wd.get("dots"):
                save(wd["img"] + "_on.png", dot_line(wd["text"], wd["row"], True, wd["w"], wd["h"]))
                save(wd["img"] + "_off.png", dot_line(wd["text"], wd["row"], False, wd["w"], wd["h"]))
            else:
                save(wd["img"] + "_on.png", choice_pill(wd["text"], True, wd["w"], wd["h"]))
                save(wd["img"] + "_off.png", choice_pill(wd["text"], False, wd["w"], wd["h"]))
    backgrounds = {"bg_pedal.png": draw_pedal_tab(), "bg_alt.png": draw_alt_tab(), "bg_midi.png": draw_midi_tab()}
    # value pills under the LEVEL knob are printed into the background (an Image under a value label is not drawn on the MPC)
    for n, im in backgrounds.items():
        if n == "bg_alt.png":
            for wd in alt_widgets():
                if wd["kind"] == "knob":
                    im.alpha_composite(assets["pill_val.png"], (wd["cx"] - 48, wd["cy"] - wd["size"] // 2 + wd["size"] + wd["pill"]))
                    d = ImageDraw.Draw(im, "RGBA")
                    tracked(d, (wd["cx"], BTN_NAME_Y), "LEVEL", font(FONT_SEMI, 19), rgba(PRINT), track=1.4)
        im.convert("RGB").save(os.path.join(a.out, n), optimize=True)
    bg_bent = bent_board.render_page(bent_spec.SPEC)
    bg_bent.save(os.path.join(a.out, "bg_bent.png"), optimize=True)
    for n, im in bent_board.make_assets(bent_spec.SPEC).items():
        save(n, im)

    cell_defs = {}
    for cn in STRIPE:
        cell_defs["fader_cell_" + cn] = fader_cell_def(cn)[0]
    knob_wd = [wd for wd in alt_widgets() if wd["kind"] == "knob"][0]
    kcd, kw, khh = knob_cell_def(knob_wd["strip"], knob_wd["size"], knob_wd["vcol"], knob_wd["pill"])
    cell_defs[cell_name(knob_wd)] = kcd
    cell_defs_size[cell_name(knob_wd)] = (kw, khh)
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
