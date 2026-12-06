# Copyright (C) 2026 Shotmill contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.

import sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import tkinter as tk
import numpy as np
from PIL import Image

from shotmill.core.capture import ScreenCapture
from shotmill.core.drawing_overlay import DrawingSession
from shotmill.core.strokes import StrokeStore, Stroke
from screen import grab, make_pattern

out = ROOT / "reports" / "testout"
out.mkdir(parents=True, exist_ok=True)

root = tk.Tk()
root.withdraw()
cap = ScreenCapture()
virtual = cap.virtual_geometry()
try:
    background = cap.grab(virtual)
except Exception as exc:
    print("screenless (%s) — let's take the reference pattern" % exc)
    background = make_pattern(virtual[2], virtual[3])

session = DrawingSession(root, virtual, StrokeStore(), mode="frozen", background=background,
                         save_dir=str(out), filename_prefix="style")


class Ev:
    def __init__(self, x, y):
        self.x, self.y = x, y

tools = list(session.tool_buttons)
print('toolbox:', tools)
assert tools == ["pointer", "pen", "line", "arrow", "rect", "text", "number", "blur"], tools

session.on_press(Ev(400, 250))
session.on_drag(Ev(900, 600))
session.on_release(Ev(900, 600))
root.update()
assert session.phase == "draw"
rx, ry, rw, rh = session.region
print('region:', session.region)

session.panel.update_idletasks()
panel_h = session.panel.winfo_reqheight()
panel_w = session.panel.winfo_reqwidth()
print(f"panel: {panel_w}x{panel_h} (expectation)")
assert panel_h <= 56, f"panel in several rows: height {panel_h}"
assert panel_w < 620, f"panel too wide: {panel_w}"

border_items = list(getattr(session, "_border_items", []))
widths = sorted({int(float(session.canvas.itemcget(i, "width")))
                 for i in border_items if session.canvas.type(i) == "rectangle"})
print('thickness:', widths)
assert 3 in widths, 'no greasy black frame substrate'
outlines = {session.canvas.itemcget(i, "outline").lower() for i in border_items
            if session.canvas.type(i) == "rectangle"}
print('colouring:', outlines)
assert "#000000" in outlines and "#ffffff" in outlines, outlines

print('substrate:', 'present' if session._dim_photo else 'no',
      '| cut-out:', 'present' if session._sel_item else 'no')
assert session._dim_photo is not None, 'no darkened substrate'
assert session._sel_item is not None, 'no cutout of the selected area'
sel_box = [float(v) for v in session.canvas.coords(session._sel_item)]
sel_bbox = [float(v) for v in session.canvas.bbox(session._sel_item)]
print('cut-out:', sel_box, 'size:', sel_bbox[2] - sel_bbox[0], "x", sel_bbox[3] - sel_bbox[1],
      'expected:', rx, ry, rw, rh)
assert sel_box == [float(rx), float(ry)], sel_box
assert (sel_bbox[2] - sel_bbox[0], sel_bbox[3] - sel_bbox[1]) == (rw, rh), sel_bbox

before = np.asarray(background.convert("RGB")).astype(int)
after = np.asarray(grab(cap, virtual, session.surface).convert("RGB")).astype(int)
rx, ry, rw, rh = session.region
outside_before = before[max(0, ry - 150):ry - 50, 50:350].mean()
outside_after = after[max(0, ry - 150):ry - 50, 50:350].mean()
print(f"brightness outside the area: there was {outside_before:.1f} -> became {outside_after:.1f}")
assert outside_after < outside_before - 10, "it's not dark outside"

session.set_tool("number")
session.on_press(Ev(500, 350))
session.on_release(Ev(500, 350))
session.set_tool("blur")
session.on_press(Ev(520, 370))
session.on_drag(Ev(620, 470))
session.on_release(Ev(620, 470))
root.update()
print('store-cuts:', len(session.store.strokes))
assert len(session.store.strokes) == 2, session.store.strokes
assert any(s.tool == "number" for s in session.store.strokes)
assert any(s.tool == "blur" for s in session.store.strokes)

session.set_tool("pointer")
old_region = session.region
session.on_press(Ev(old_region[0] + 400, old_region[1] + 280))
session.on_drag(Ev(old_region[0] + 460, old_region[1] + 240))
session.on_release(Ev(old_region[0] + 460, old_region[1] + 240))
root.update()
print('field:', old_region, 'afterward:', session.region)
assert session.region[0] == old_region[0] + 60, session.region
assert session.region[1] == old_region[1] - 40, session.region

time.sleep(0.6)
root.update()
grab(cap, virtual, session.surface).save(out / "style_ui.png")
print('interface-shot:', out / "style_ui.png")

session.save()
root.update()
files = sorted(out.glob("style_*.png"), key=lambda p: p.stat().st_mtime)
img = Image.open(files[-1]).convert("RGB")
arr = np.asarray(img).astype(int)
print('preserved:', files[-1].name, img.size)
assert img.size == (rw, rh), img.size

blur_zone = arr[0:100, 0:100]
print('blurred zone: mean |gradient| =',
      round(float(np.abs(np.diff(blur_zone.astype(float), axis=0)).mean()), 2))

print('STATUS: registration ✓')
root.destroy()
