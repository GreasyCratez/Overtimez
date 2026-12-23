#!/usr/bin/env python3
"""python tools/stomp3d/check.py   quick loop: draw the skin into build/skin-try, previews into build/prev, compare the
Q-Link map with the checked-out skin's backup (build/backup-skin-*/skins/Q-Links.json), run logo_check. About 10 s."""
import filecmp
import glob
import os
import subprocess
import sys

P = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.exit(1) if subprocess.call([sys.executable, os.path.join(P, "tools", "make_skin.py"), os.path.join(P, "build", "params.json"),
                                os.path.join(P, "build", "skin-try"), "--preview", os.path.join(P, "build", "prev")]) else None
old = sorted(glob.glob(os.path.join(P, "build", "backup-skin-*", "skins", "Q-Links.json")))
same = bool(old) and filecmp.cmp(old[0], os.path.join(P, "build", "skin-try", "Q-Links.json"), shallow=False)
print("Q-Links identical" if same else "ERROR: Q-Links.json differs from the backup (or no backup)")
logo = subprocess.call([sys.executable, os.path.join(P, "..", "GreasyCratez-Handbook", "tools", "logo_check.py"), P])

# a Q-Link frame must not cut through print or a legend
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import json  # noqa: E402
import stomp3d  # noqa: E402

tui = json.load(open(os.path.join(P, "build", "skin-try", "TUI.json"), encoding="utf-8"))
cuts = 0
for chassis in sorted(glob.glob(os.path.join(P, "tools", "chassis*"))):      # chassis = bg_pedal.png, chassis_alt = bg_alt.png
    page = os.path.basename(chassis)[8:]
    ch = stomp3d.Chassis(chassis)
    texts = json.load(open(os.path.join(P, "build", "s3_" + page if page else "s3", "scene.json"), encoding="utf-8"))["texts"]
    for tab in tui["pageData"]["tabs"]:
        if '"bg_%s.png"' % (page or "pedal") not in json.dumps(tab["componentDefinition"]):
            continue
        for i, q in enumerate(tab.get("qlinkBoundsData", [])):
            x, y, w, h = map(float, q.split())
            for t in texts:
                a, b = ch.at(*t["box"][:2], t["slab"]), ch.at(*t["box"][2:], t["slab"])
                inside = a[0] > x and b[0] < x + w and a[1] > y and b[1] < y + h
                apart = b[0] < x or a[0] > x + w or b[1] < y or a[1] > y + h
                if not inside and not apart:
                    cuts += 1
                    print("ERROR: %s Q-Link frame %d cuts through %r at screen %d, %d" % (tab["tabName"], i + 1, t["t"], a[0], a[1]))
print("Q-Link frames: %d cuts" % cuts)
sys.exit(0 if same and not logo and not cuts else 1)
