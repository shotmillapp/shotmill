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

from screen import grab, make_pattern
from shotmill.core.capture import ScreenCapture
from shotmill.core.drawing_overlay import DrawingSession
from shotmill.core.strokes import StrokeStore, Stroke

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

store = StrokeStore()
session = DrawingSession(root, virtual, store, mode="frozen", background=background,
                         save_dir=str(out), filename_prefix="session")
print('post-start:', session.phase, '(expectation of select)')
assert session.phase == "select"


class Ev:
    def __init__(self, x, y):
        self.x, self.y = x, y

session.on_press(Ev(300, 200))
session.on_drag(Ev(800, 550))
session.on_release(Ev(800, 550))
root.update()
print('post-selection:', session.phase, '(expect draw), area:', session.region)
assert session.phase == "draw"
assert session.region == (virtual[0] + 300, virtual[1] + 200, 500, 350), session.region

px, py = session.panel.winfo_x(), session.panel.winfo_y()
print('panel:', px, py, ' region:', session.region)
assert abs(py - (session.region[1] + session.region[3] + 10)) < 30, 'sub-panel'

root.update()
time.sleep(0.8)
root.update()
grab(cap, virtual, session.surface).save(out / "session_ui.png")
print('interface-shot:', out / "session_ui.png")

session.set_tool("arrow")
session.set_color("#00ff66")
session.store.add(Stroke(tool="arrow", color="#00ff66", width=8,
                          points=[(session.region[0] + 40, session.region[1] + 40),
                                  (session.region[0] + 430, session.region[1] + 280)]))
session._redraw_strokes()
root.update()
time.sleep(0.6)
root.update()
grab(cap, virtual, session.surface).save(out / "session_ui2.png")

session.save()
root.update()
files = sorted(out.glob("session_*.png"), key=lambda p: p.stat().st_mtime)
path = files[-1]
img = Image.open(path).convert("RGB")
arr = np.asarray(img).astype(int)
green = ((arr[:, :, 1] > 180) & (arr[:, :, 0] < 120) & (arr[:, :, 2] < 120)).sum()
print(f"preserved: {path.name} {img.size} (expect 500x350, green pixels: {green}")
assert img.size == (500, 350), f"size {img.size}"
assert green > 20, "shooter didn't hit the file"
print('STATUS: Scenario “area → panel → drawing” works ✓')
root.destroy()
