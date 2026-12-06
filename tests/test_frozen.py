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

store = StrokeStore()
marquee = (300, 200, 500, 350)
ov = DrawingSession(root, virtual, store, mode="frozen", background=background,
                    region=marquee, save_dir=str(out), filename_prefix="frozen")

ov._redraw_marquee()
store.add(Stroke(tool="arrow", color="#ff0000", width=8,
                 points=[(320, 250), (700, 480)]))
ov._redraw_strokes()
root.update()
time.sleep(1.0)
root.update()

shot = grab(cap, virtual, ov.surface)
shot.save(out / "frozen_ui.png")
print('interface-shot:', out / "frozen_ui.png")

ov.save()
root.update()

files = sorted(out.glob("frozen_*.png"), key=lambda p: p.stat().st_mtime)
path = files[-1]
img = Image.open(path).convert("RGB")
arr = np.asarray(img).astype(int)
red = ((arr[:, :, 0] > 180) & (arr[:, :, 1] < 90) & (arr[:, :, 2] < 90)).sum()
print(f"preserved: {path.name} size {img.size} (expect 500x350, red pixels: {red}")
assert img.size == (500, 350), f"wrong-size: {img.size}"
assert red > 20, "the arrow didn't get into the saved file"
print('Status: Frozen screen is working ✓')
root.destroy()
