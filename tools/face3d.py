"""Overtimez in 3D (0.2.0): one slate desktop echo between two solid walnut cheeks, seen from the player's chair.
PEDAL and ALT are the same box with two prints. make_skin.py --scene DIR [--page alt] exports a page,
tools/stomp3d/bake.py [--page=alt] bakes it into tools/chassis/ and tools/chassis_alt/. MIT, (c) 2026 GreasyCratez.
"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "stomp3d"))
import stomp3d  # noqa: E402
import gc_mark  # noqa: E402
import skin  # noqa: E402

SEMI = os.path.join(HERE, "fonts", "BarlowSemiCondensed-SemiBold.ttf")
MED = os.path.join(HERE, "fonts", "BarlowSemiCondensed-Medium.ttf")

UNIT = (10, 6, 1260, 616)
CHEEK = 46
FACE = (UNIT[0] + CHEEK, 6, UNIT[2] - 2 * CHEEK, 616)
COLX = [125, 331, 537, 743, 949, 1155]                   # the six strips, even gaps
HEAD_Y, RULE_Y = 30, 46
NAME_Y, SUB_Y = 60, 78                                   # fader names, their shift-layer names
WIN_Y, WIN_W, WIN_H = 103.5, 104, 24                     # value windows
CAP_W, CAP_H = 108, 54
TRAVEL = (167, 274)                                      # cap centre at 127 and at 0
SLOT, SCREWS = (139, 302), (127, 314)
LIST_Y, ROW = 330, 22                                    # the option lamps
PUSH_Y, PUSH = 451, 50
BNAME_Y, BSUB_Y = 488, 505
FS_Y, FS, FOOT_Y = 554, 58, 598                          # footswitches and the names under them
SEG_W, SEG_H = 44, 60
ALT_NAME_Y, ALT_KEY_Y = 346, 366

SLATE, SLATE_LO = (72, 84, 99), (58, 68, 81)
PRINT = (244, 244, 240)
DIM = (190, 204, 222)
AMBER = (244, 190, 104)
GLASS, RIM = (11, 14, 19), (112, 126, 144)
METAL = (196, 199, 206)
KEY_DARK = (24, 28, 35)
SILVER = (205, 208, 213)
VIOLET = (142, 92, 255)
LINES = {"red": (255, 66, 76), "violet": (168, 110, 255), "cyan": (60, 210, 240)}
LAMPS = [(250, 250, 250), (90, 200, 250), (146, 96, 252), (250, 96, 130)]
WALNUT = [(40, 23, 15), (84, 50, 32), (126, 80, 50)]

FADERS = [("COLOR", "TEXTURE"), ("TIME", "RATE"), ("CLUSTER", "DEPTH"), ("TILT EQ", "CROSSOVER"), ("FEEDBACK", "DIFFUSE"), ("WET", "DRY")]
BUTTONS = [("SCALE", "SPREAD"), ("MOTION", "HALF RATE"), ("MODE", "DIFF TYPE"), ("HOLD", "OVERLOAD"), ("VOICING", "AFTER REC"), ("STATE", "LEVEL")]
ALT_LISTS = ["SPREAD", "HALF RATE", "DIFF TYPE", "BOOST 12", "AFTER REC", "LEVEL"]
NOTES = [                                                # (* = amber key word)
    "*TEXTURE:* the character of the STATE.  *DIGITAL* bit crush and aliasing - *COMPRESS* squeeze to sag - *SATURATE* ragged clipping - *MANGLE* how easily it misbiases.",
    "*RATE* and *DEPTH:* the speed and range of MOTION. With a SCALE, DEPTH picks the interval of the sequence; for ENV and sine sequences RATE is the glide.",
    "*CROSSOVER:* where the TILT EQ pivots.  *DIFFUSE:* smear the echoes (DIFF TYPE doubles it).  *DRY:* dry level.  *BOOST 12:* +12 dB of preamp.",
    "*HALF RATE:* 12 bit, half the sample rate.  *AFTER REC:* what LOOP does after the first recording, play it or go straight to overdub.",
    "*LEVEL* is ours: the output level.  *STEP* is on the MIDI page."]


def clock(pr, x, y, r, col):
    """The time-clock dial, printed in amber."""
    with pr.layer() as d:
        d.ellipse([x - r, y - r, x + r, y + r], outline=col + (255,), width=1.9)
        for k in range(12):
            a = math.radians(k * 30)
            r0 = r * (.62 if k % 3 == 0 else .76)
            d.line([(x + math.sin(a) * r0, y - math.cos(a) * r0), (x + math.sin(a) * r * .86, y - math.cos(a) * r * .86)], fill=col + (255,), width=1.5 if k % 3 == 0 else 1.0)
        d.line([(x, y), (x, y - r * .56)], fill=col + (255,), width=1.8)
        d.line([(x, y), (x - r * .36, y + r * .22)], fill=col + (255,), width=2.0)
        d.ellipse([x - 1.8, y - 1.8, x + 1.8, y + 1.8], fill=col + (255,))
    pr.note("clock", (x - r, y - r, x + r, y + r))


def header(pr, sub):
    clock(pr, 90, HEAD_Y - 1, 14.5, AMBER)
    pr.text((115, HEAD_Y), "OVERTIMEZ", MED, 27, PRINT, track=9.5, anchor="lm")
    w = pr.text((1204, HEAD_Y), sub, MED, 18, DIM, track=5, anchor="rm")
    pr.mark(gc_mark, 1204 - w - 60, HEAD_Y - 1, 72, PRINT)
    with pr.layer(opacity=.55) as d:
        d.line([(76, RULE_Y), (1204, RULE_Y)], fill=PRINT + (255,), width=1.0)


def rich(pr, x, y, s, size):
    """A line of small print with amber key words between asterisks."""
    f = stomp3d.ImageFont.truetype(MED, int(size * stomp3d.K))
    for i, part in enumerate(s.split("*")):
        if not part:
            continue
        w = f.getlength(part) / stomp3d.K
        core = part.strip()
        lead = f.getlength(part[:len(part) - len(part.lstrip())]) / stomp3d.K
        if core:
            pr.text((x + lead, y), core, MED, size, AMBER if i % 2 else PRINT, track=0, anchor="lm")
        x += w
    return x


def bays(pr):
    """The six fader bays: a shade darker, with a printed scale the cap slides over."""
    with pr.layer(opacity=.26) as d:
        for x in COLX:
            d.rounded_rectangle([x - 59, 121, x + 59, 321], radius=9, fill=(20, 26, 36, 255))
    with pr.layer(opacity=.30) as d:
        for x in COLX:
            d.rounded_rectangle([x - 59, 121, x + 59, 321], radius=9, outline=(214, 226, 242, 255), width=.9)
    with pr.layer(opacity=.72) as d:
        for x in COLX:
            for k in range(11):
                y = TRAVEL[0] + (TRAVEL[1] - TRAVEL[0]) * k / 10
                n = 15 if k % 5 == 0 else 8
                for s in (-1, 1):
                    d.line([(x + s * 14, y), (x + s * (14 + n), y)], fill=DIM + (255,), width=1.4 if k % 5 == 0 else 1.0, caps=False)


def build(widgets, page=""):
    sc = stomp3d.Scene(
        slabs=[dict(id="face", rect=list(FACE), height=.86, radius=5, color=SLATE, color2=SLATE_LO, finish="powder", bevel=.045,
                    finish_opts=dict(bump=.12, coat=.18), screws=[[x, y] for x in COLX for y in SCREWS])],
        styles={"silver": dict(shape="spun", height=.28, skirt=(172, 176, 184), cap_color=(206, 209, 216), metal=.85, rough=.30)},
        fader_strips=0 if page else 1, camera=dict(zoom=.945, dist=58.0, sy=-.008))
    for x, seed in ((UNIT[0], 2.0), (UNIT[0] + UNIT[2] - CHEEK, 9.4)):
        sc.wood(x, UNIT[1] - 1, CHEEK, UNIT[3] + 2, .98, WALNUT, radius=9, bevel=.075, seed=seed)
    pr = sc.print
    header(pr, "SHIFT LAYER" if page else "HYBRID RACK ECHO")
    bays(pr)
    (alt_print if page else pedal_print)(pr, sc)
    skin.scene(sc, widgets, SEMI, window=GLASS, rim=RIM, key=KEY_DARK)
    return sc


def pedal_print(pr, sc):
    for x, (nm, sb) in zip(COLX, FADERS):
        pr.text((x, NAME_Y), nm, SEMI, 20.5, PRINT, track=2.4)
        pr.text((x, SUB_Y), sb, MED, 17.5, DIM, track=1.4)
    pr.d.line([(COLX[1] + 36, SUB_Y), (COLX[2] - 42, SUB_Y)], fill=DIM, width=1.2)          # joins TIME and CLUSTER
    for k, (x, (nm, sb)) in enumerate(zip(COLX, BUTTONS)):
        pr.text((x, BNAME_Y), nm, SEMI, 19, PRINT, track=2.0)
        pr.text((x, BSUB_Y), sb, MED, 17.5, DIM, track=1.0)
        if k != 3:                                                                       # HOLD is a live button
            sc.push(nm, x, PUSH_Y, PUSH)
    for x, a, b in ((COLX[1], "TEMPO", "(PRESETS)"), (COLX[3], "BYPASS", "(HOLD)")):
        wa, wb = stomp3d.text_width(SEMI, 19, a, 2.0), stomp3d.text_width(MED, 17.5, b, .8)
        x0 = x - (wa + 9 + wb) / 2
        pr.text((x0, FOOT_Y), a, SEMI, 19, PRINT, track=2.0, anchor="lm")
        pr.text((x0 + wa + 9, FOOT_Y), b, MED, 17.5, DIM, track=.8, anchor="lm")
    pr.text((COLX[0], FOOT_Y), "PRESET", SEMI, 18, DIM, track=2.0)
    x, y = COLX[1] - 54, FS_Y
    pr.d.polygon([(x - 6, y - 8), (x - 6, y + 8), (x + 8, y)], fill=(176, 134, 255))         # play
    pr.note("play icon", (x - 6, y - 8, x + 8, y + 8))
    lx = (STOP_X + CLEAR_X) / 2
    pr.text((lx, FOOT_Y), "LOOP", SEMI, 18, DIM, track=3)
    for s in (-1, 1):                                                                    # a bracket under STOP and CLEAR
        pr.d.line([(lx + s * 34, FOOT_Y), (lx + s * 104, FOOT_Y), (lx + s * 104, FOOT_Y - 8)], fill=DIM, width=1.2)
    pr.text((SLOT_X, 528.5), "PRESET SLOTS", SEMI, 17.5, DIM, track=2.4)
    for x in (COLX[1] + 78, COLX[3] - 54):                                               # two small trims, picture only
        sc.push("deco %d" % x, x, FS_Y, 25)
    sc.window(COLX[0], FS_Y, SEG_W, SEG_H, (10, 5, 6), rim=(74, 84, 98))


STOP_X, CLEAR_X = 490, 602
SLOT_X = 1040


def alt_print(pr, sc):
    for x, (_, nm) in zip(COLX, FADERS):
        pr.text((x, 69), nm, SEMI, 20.5, PRINT, track=2.4)
    for x, nm in zip(COLX, ALT_LISTS):
        pr.text((x, ALT_NAME_Y), nm, SEMI, 19, PRINT, track=2.0)
    for i, t in enumerate(NOTES):
        end = rich(pr, 80, 513 + 22 * i, t, 17)
        if end > 1208:
            raise SystemExit("face3d: note %d is too long (%d)" % (i, end))
