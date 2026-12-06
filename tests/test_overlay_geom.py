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

import tkinter as tk
from PIL import Image, ImageChops

from shotmill.core.capture import ScreenCapture
from shotmill.core.drawing_overlay import DrawingSession
from shotmill.core.strokes import StrokeStore

root = tk.Tk()
root.withdraw()

cap = ScreenCapture()
virtual = cap.virtual_geometry()
print('virtual desktop:', virtual)
background = cap.grab(virtual)
print('snapshot:', background.size, 'regime:', cap.mode)

session = DrawingSession(root, virtual, StrokeStore(), mode="frozen",
                         background=background)
root.update()


class Ev:
    def __init__(self, x, y):
        self.x, self.y = x, y

session.on_press(Ev(200, 150))
session.on_drag(Ev(900, 700))
session.on_release(Ev(900, 700))
root.update()
print('region:', session.region)

vx, vy, vw, vh = virtual
rx, ry, rw, rh = session.region
samples = []
for i in range(12):
    nx = rx + i * 3
    t0 = time.perf_counter()
    session.region = (nx, ry, rw, rh)
    session._apply_region()
    root.update()
    samples.append((time.perf_counter() - t0) * 1000)
session.region = (rx, ry, rw, rh)
session._apply_region()
root.update()
print('time of one drag frame, MS: min %.1f, mean %.1f, max %.1f'
      % (min(samples), sum(samples) / len(samples), max(samples)))

session.region = (rx, ry, rw, rh)
session._apply_region()
root.update()
time.sleep(0.4)
root.update()

screen = cap._grab_gdi((rx, ry, rw, rh))
expected = background.crop((rx - vx, ry - vy, rx - vx + rw, ry - vy + rh))
print('screen-size:', screen.size, 'crop-in-wait:', expected.size)

if screen.size != expected.size:
    print('!! Different sizes - window and crop do not match')
else:
    diff = ImageChops.difference(screen.convert("RGB"), expected.convert("RGB"))
    bbox = diff.getbbox()
    print('area of divergence (bbox)):', bbox)
    if bbox is None:
        print('MATTER: The window of the area exactly matches the picture ✓')
    else:
        import numpy as np
        arr = np.asarray(diff).sum(axis=2)
        col = arr.mean(axis=0)
        print('average difference in columns (last 40)):',
              [round(float(v), 1) for v in col[-40:]])
        print('average line difference (last 20)):',
              [round(float(v), 1) for v in arr.mean(axis=1)[-20:]])

import numpy as np
arr = np.asarray(screen.convert("RGB"))
right = arr[:, -12:, :]
black = int((right.sum(axis=2) < 30).sum())
print('black pixels in the 12 px band at the right edge:', black, 'from', right.shape[0] * right.shape[1])
print('canvas:', session.canvas.winfo_width(), "x", session.canvas.winfo_height())
print('surface:', session.surface.winfo_width(), "x", session.surface.winfo_height())
print('picture:', session._photo.width() if session._photo else None,
      "x", session._photo.height() if session._photo else None)
print('surface geometry:', session.surface.winfo_geometry())
print("panel:", session.panel.winfo_geometry())
session.close()
root.destroy()
print('Ready')
