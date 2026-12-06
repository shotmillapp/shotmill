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

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import tkinter as tk
import numpy as np
from PIL import Image

from shotmill.core.capture import ScreenCapture
from shotmill.core.drawing_overlay import DrawingSession
from shotmill.core.strokes import StrokeStore
from screen import grab_region, make_pattern

root = tk.Tk()
root.withdraw()
cap = ScreenCapture()
virtual = cap.virtual_geometry()
try:
    background = cap.grab(virtual)
    print('screenshot:', background.size)
except Exception as exc:
    print("screenless (%s) — let's take the reference pattern" % exc)
    background = make_pattern(virtual[2], virtual[3])

session = DrawingSession(root, virtual, StrokeStore(), mode="frozen",
                         background=background)
root.update()


class Ev:
    def __init__(self, x, y):
        self.x, self.y = x, y

session.on_press(Ev(300, 200))
session.on_drag(Ev(1100, 800))
session.on_release(Ev(1100, 800))
root.update()
rx, ry, rw, rh = session.region
print('region:', session.region)

time.sleep(0.4)
root.update()

screen = grab_region(cap, (rx, ry, rw, rh), session.surface, virtual[:2])
expected = background.crop((rx - virtual[0], ry - virtual[1],
                            rx - virtual[0] + rw, ry - virtual[1] + rh))
a = np.asarray(screen.convert("RGB")).astype(int)
b = np.asarray(expected.convert("RGB")).astype(int)
d = np.abs(a - b)
print('field-scale:', screen.size, 'crop-in-wait:', expected.size)
print('average difference (inside)):', round(float(d[60:-60, 60:-60].mean()), 3),
      'max:', int(d.max()))
for (px, py) in [(100, 100), (300, 300), (500, 400)]:
    print(f"  pixel ({px},{py}): screen={tuple(a[py, px])} expected={tuple(b[py, px])}")

print('average difference map (blocks 100x100)):')
for by in range(0, rh, 100):
    row = []
    for bx in range(0, rw, 100):
        blk = d[by:by + 100, bx:bx + 100]
        row.append(f"{blk.mean():6.1f}")
    print("  " + " ".join(row))

inner = d[60:-60, 60:-60].mean()
assert inner < 0.5, f"picture under the frame does not match the picture: {inner:.2f}"
print('Status: the picture under the frame coincides with the picture of the pixel in pixel ✓')
session.close()
root.destroy()
