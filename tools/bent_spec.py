"""bent_spec.py - Overtimez's BENT page: what goes on the denim board (drawn by tools/bent_board.py, the family's shared
board; this file only says what is on this plugin's board).

The board is a 32-bit digital echo with an analog front end and a limiter in the loop, and something is punching in on it:
a time clock is hidden in the copper. The bends:
  CLOCK     a trimmer in series with the codec's crystal Y1     -> the converter clock sags: aliasing, sample-rate steps
  BIT ROT   bodge wires on the delay RAM's data lines (U3)      -> bits stick and flip: sparks and crackle in the echoes
  STARVE    a pot in the supply rail (U5)                       -> the limiter starves: a squashed ceiling, dead zone
  FINGER    two brass body contacts on the clock net            -> the time wanders and a 60 Hz hum follows your playing
  DROPOUT   a cold joint on the DSP's output (U2)               -> the loop drops out for a few tens of ms, at random
  LOOPBACK  a bodge wire from the output jack to the input       -> the wet signal feeds the input: feedback on top of feedback
  DIODES    three positions for the clipper pair D1 / D2         -> Si (factory), Ge (soft, lopsided) or LED (hard)
  BEND      the toggle that switches all of it in (down = the stock echo, bit for bit)
Denim solder mask (a washed mid-blue), a punch clock in the copper, REV GC-39. The mask and the mascot are registered
here, not in bent_board.py, so that file stays identical in every plugin.

Q-Links in COLUMNS (the house direction): the master board draws two rows of four panels, so this file registers a
two-column layout at run time (the way The Lost Hertz does):
  left column  (Q-Link bank 1, spec "top")     Clock, Bit Rot, Starve, Finger
  right column (Q-Link bank 2, spec "bottom")  Dropout, Loopback, Diodes, BEND
"""

import math

import bent_board as bb

bb.MASKS.setdefault("denim", dict(sub=(16, 32, 60), pour=(70, 108, 160), hi=(88, 128, 182), hi2=(116, 156, 208),
                                  hatch=(108, 148, 200), panel=(12, 24, 48), line=(238, 244, 252), dim=(208, 222, 242),
                                  edge=(8, 20, 42), bevel=(96, 136, 188)))

# ---- the mascot: a punch clock ---------------------------------------------------------------------------------
_mascot_mask = bb.mascot_mask


def _clock_mask(kind, x, y, s=1.0):
    """A wall time clock: a boxy case, a round dial with tick marks and two hands, a card slot with a time card sticking out
    of it (punched holes), a lamp on top and a lever on the side."""
    if kind != "clock":
        return _mascot_mask(kind, x, y, s)
    from PIL import Image, ImageDraw
    m = Image.new("L", (bb.W * bb.K, bb.H * bb.K), 0)
    d = ImageDraw.Draw(m)
    extras, dots = [], []

    def T(px, py):
        return (x + px * s, y + py * s)

    def ell(cx, cy, rx, ry, fill=255):
        ax, ay = T(cx, cy)
        bb._ell(d, ax, ay, rx * s, ry * s, fill)

    def poly(points, fill=255):
        d.polygon(bb.pts([T(*q) for q in points]), fill=fill)

    def line(p, q, w, fill=255):
        d.line(bb.pts([T(*p), T(*q)]), fill=fill, width=max(1, int(bb.P(w * s))))

    poly([(14, 52), (166, 52), (172, 236), (8, 236)])                  # the case
    poly([(30, 30), (150, 30), (160, 52), (20, 52)])                   # its hood
    ell(90, 18, 12, 12)                                                # the lamp
    ell(90, 112, 52, 52, 0); ell(90, 112, 46, 46, 255); ell(90, 112, 40, 40, 0)   # the dial: a ring in a recess
    for k in range(12):                                                # tick marks
        a = math.radians(k * 30)
        r0, r1 = (30.0, 38.0) if k % 3 == 0 else (34.0, 38.0)
        line((90 + math.sin(a) * r0, 112 - math.cos(a) * r0), (90 + math.sin(a) * r1, 112 - math.cos(a) * r1), 3.2 if k % 3 == 0 else 2.0)
    line((90, 112), (90, 84), 4.0)                                     # hands: a quarter to nine ... or close to it
    line((90, 112), (66, 124), 5.0)
    ell(90, 112, 5, 5)
    poly([(36, 176), (144, 176), (144, 190), (36, 190)], 0)           # the card slot
    poly([(58, 150), (122, 150), (122, 226), (58, 226)])               # the time card, half out of the slot
    for k in range(3):                                                 # punched holes
        ell(72 + k * 18, 166 + k * 12, 4.2, 4.2, 0)
    line((58, 202), (122, 202), 2.4, 0)
    poly([(172, 120), (200, 112), (206, 126), (174, 140)])             # the lever on the side
    ell(204, 116, 8, 8)
    for px, py in ((20, 66), (160, 66), (16, 222), (164, 222)):        # screws
        dots.append((T(px, py)[0], T(px, py)[1], 2.6 * s))
    return m, extras, dots


bb.mascot_mask = _clock_mask

# ---- the two-column layout (registered into the shared board at import) -----------------------------------------
COL_X = (40, 962)
ROW_Y = (44, 186, 328, 470)


def _slot_box(row, col):
    return COL_X[row], ROW_Y[col], bb.SLOT_W, bb.SLOT_H


def _qlink_rects():
    return ["%d %d %d %d" % (x - 6, ROW_Y[0] - 6, bb.SLOT_W + 12, ROW_Y[3] + bb.SLOT_H - ROW_Y[0] + 12) for x in COL_X]


bb.slot_box = _slot_box
bb.qlink_rects = _qlink_rects
bb.SLOT_X = list(COL_X)


def qlink_columns(spec):
    return [[c["param"] for c in spec["top"]], [c["param"] for c in spec["bottom"]]]


LPAD = bb.SLOT_W + 14
RPAD = -14


def lpad(k):
    return (COL_X[0] + LPAD, ROW_Y[k] + bb.SLOT_H + 14)


def rpad(k):
    return (COL_X[1] + RPAD, ROW_Y[k] - 14)


# ---- the parts -------------------------------------------------------------------------------------------------
Y1 = (430, 130)       # the codec crystal
U3 = (470, 300)       # delay RAM
U5 = (420, 470)       # supply regulator
BC = (470, 560)       # body contacts (centre)
U2 = (760, 120)       # the DSP
JK = (870, 300)       # the output jack (bodge wire to the input)
JI = (700, 300)       # the input jack
D1 = (850, 450)       # clipper pair
D2 = (850, 500)
U1 = (700, 560)       # the codec


def parts(d, lyr):
    _ = lyr
    bb.crystal(d, Y1[0], Y1[1], "48.000")
    bb.silk_text(d, (Y1[0] - 24, Y1[1] - 34), "Y1", 13)
    bb.trimpot(d, Y1[0] + 80, Y1[1] - 8, 26, 25)
    bb.silk_text(d, (Y1[0] + 66, Y1[1] - 44), "VR1", 12)
    bb.ceramic(d, Y1[0] + 40, Y1[1] + 36, 9, "22p")
    bb.dip(d, U3[0], U3[1], 18, 150, 46, ["DRAM", "4M x 4"], print_size=13)
    bb.silk_text(d, (U3[0] - 80, U3[1] - 36), "U3", 13)
    bb.dip(d, U5[0], U5[1], 8, 90, 36, ["REG", "9V"], print_size=12)
    bb.silk_text(d, (U5[0] - 50, U5[1] - 30), "U5", 13)
    bb.electrolytic(d, U5[0] + 90, U5[1] + 6, 14, "470u")
    bb.electrolytic(d, U5[0] + 130, U5[1] + 6, 11, "100u")
    bb.body_contact(d, BC[0] - 24, BC[1])
    bb.body_contact(d, BC[0] + 24, BC[1])
    bb.silk_text(d, (BC[0], BC[1] + 28), "CLK NET", 11, anchor="mm")
    bb.dip(d, U2[0], U2[1], 28, 210, 56, ["DSP", "32 BIT  48k"], print_size=14)
    bb.silk_text(d, (U2[0] - 108, U2[1] - 40), "U2", 14)
    bb.dip(d, U1[0], U1[1], 20, 160, 44, ["CODEC", "AD / DA"], print_size=13)
    bb.silk_text(d, (U1[0] - 84, U1[1] + 36), "U1", 13)
    # the in / out jacks (pads) and the clipper pair
    for k, (jx, jy, nm) in enumerate(((JI[0], JI[1], "IN"), (JK[0], JK[1], "OUT"))):
        d.ellipse([bb.P(jx - 15), bb.P(jy - 15), bb.P(jx + 15), bb.P(jy + 15)], fill=(190, 190, 196), outline=(40, 40, 46), width=bb.PW(1.4))
        d.ellipse([bb.P(jx - 6), bb.P(jy - 6), bb.P(jx + 6), bb.P(jy + 6)], fill=(30, 30, 36))
        bb.silk_text(d, (jx, jy + 28), nm, 12, anchor="mm")
    bb.glass_diode(d, D1[0], D1[1], (212, 138, 42), (30, 30, 30), 44, 14)
    bb.glass_diode(d, D2[0], D2[1], (212, 138, 42), (30, 30, 30), 44, 14)
    bb.silk_text(d, (D1[0] - 40, D1[1] - 18), "D1", 12)
    bb.silk_text(d, (D2[0] - 40, D2[1] + 20), "D2", 12)
    bb.resistor(d, 770, 830, 400)
    bb.silk_text(d, (800, 380), "LIMIT", 11, anchor="mm")


PRODUCT = "Overtimez"
TABS = ["PEDAL", "ALT", "MIDI", "BENT"]
ACTIVE = 3
DEMO = {"Clock": (0.45, "/3"), "Bit Rot": (0.3, "30 %"), "Starve": (0.0, "Off"), "Finger": (0.5, "50 %"),
        "Dropout": (0.4, "40 %"), "Loopback": (0.25, "25 %"), "Diodes": (1, ""), "Bend": (1, "")}

SPEC = dict(
    mask="denim",
    title="OVERTIMEZ",
    rev="REV GC-39",
    mascot=("clock", 620, 330, 1.0),
    seed=39,
    top=[
        dict(kind="knob", param="Clock", name="Clock", pad_dx=LPAD, to=(Y1[0] - 36, Y1[1]),
             path=bb.route_hv(lpad(0), (Y1[0] - 36, Y1[1]))),
        dict(kind="knob", param="Bit Rot", name="Bit Rot", pad_dx=LPAD, to=(U3[0] - 76, U3[1]),
             path=bb.route_hv(lpad(1), (U3[0] - 76, U3[1]))),
        dict(kind="knob", param="Starve", name="Starve", pad_dx=LPAD, to=(U5[0] - 46, U5[1]),
             path=bb.route_hv(lpad(2), (U5[0] - 46, U5[1]))),
        dict(kind="knob", param="Finger", name="Finger", pad_dx=LPAD, to=(BC[0] - 40, BC[1]),
             path=bb.route_hv(lpad(3), (BC[0] - 40, BC[1]))),
    ],
    bottom=[
        dict(kind="knob", param="Dropout", name="Dropout", pad_dx=RPAD, to=(U2[0] + 106, U2[1]),
             path=bb.route_hv(rpad(0), (U2[0] + 106, U2[1]))),
        dict(kind="knob", param="Loopback", name="Loopback", pad_dx=RPAD, to=(JK[0] + 16, JK[1]),
             path=bb.route_hv(rpad(1), (JK[0] + 16, JK[1]))),
        dict(kind="seg", param="Diodes", name="Diodes", options=["SI", "GE", "LED"]),
        dict(kind="toggle", param="Bend", name="BEND"),
    ],
    traces=[
        [(Y1[0] + 30, Y1[1]), (Y1[0] + 30, 200), (U1[0] - 90, 200), (U1[0] - 90, U1[1] - 22)],    # crystal -> codec (long way round)
        [(JI[0], JI[1] + 15), (JI[0], 420), (U1[0], 420), (U1[0], U1[1] - 22)],                    # input -> codec
        [(U1[0] + 80, U1[1]), (780, U1[1]), (780, 240), (U2[0] - 40, 240), (U2[0] - 40, U2[1] + 28)],   # codec -> DSP
        [(U3[0] + 76, U3[1]), (560, U3[1]), (560, 200), (U2[0] - 70, 200), (U2[0] - 70, U2[1] + 28)],   # RAM <-> DSP
        [(U2[0] + 60, U2[1] + 28), (U2[0] + 60, 230), (JK[0], 230), (JK[0], JK[1] - 15)],          # DSP -> output
        [(D1[0] + 22, D1[1]), (900, D1[1]), (900, D2[1]), (D2[0] + 22, D2[1])],
        [(D1[0] - 22, D1[1]), (800, D1[1]), (800, 420), (800, 400)],
        [(U5[0] + 46, U5[1]), (U5[0] + 80, U5[1])],
    ],
    parts=parts,
    tape=[(560, 220, 54, 14, 24, 5), (900, 380, 40, 13, -18, 6)],
    wires=[
        ((U3[0] - 40, U3[1] - 24), (U3[0] - 30, 250), (U3[0] + 20, 252), (U3[0] + 44, U3[1] - 24), (240, 200, 40)),      # BIT ROT: data lines
        ((JK[0] - 12, JK[1] + 4), (780, 360), (720, 362), (JI[0] + 12, JI[1] + 4), (60, 160, 236)),                       # LOOPBACK: out -> in
        ((BC[0] - 24, BC[1] - 10), (368, 520), (368, 250), (Y1[0] - 4, Y1[1] + 16), (236, 236, 236)),            # FINGER -> clock net
    ],
    leads=[((U2[0] + 80, U2[1] + 28), (U2[0] + 120, 190), 60, 110, (220, 40, 40), 50),                                     # DROPOUT: cold joint lead
           ((D2[0] + 20, D2[1]), (D2[0] + 70, D2[1] - 10), 0, 180, (230, 230, 230), 40)],
    glue=[(Y1[0] + 80, Y1[1] + 20, 22, 14)],
    kapton=[(U2[0] - 40, U2[1] - 44, 40, 16, -8, 21)],
    sticker=(1186, 400),
    notes=[
        (344, 60, "sag the clock", 19, -3),
        (322, 372, "stick the bits", 19, 3),
        (520, 430, "starve it", 19, -2),
        (486, 520, "touch the net", 19, 2),
        (876, 80, "drop out", 20, -4),
        (766, 340, "out -> in", 19, 3),
        (836, 552, "ge / led", 19, -3),
        (1100, 560, "clock in", 20, 4),
    ],
    arrows=[[(470, 528), (452, 540), (440, 548)]],
    skulls=[(1238, 330, 10)],
    stars=[(340, 520), (930, 100)],
    tag=(1010, 436),
    legend=(380, 596),
)
