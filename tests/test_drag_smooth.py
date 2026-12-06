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
from screen import grab_region, grab_widget, make_pattern

out = ROOT / "reports" / "testout"
out.mkdir(parents=True, exist_ok=True)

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

session.on_press(Ev(200, 150))
session.on_drag(Ev(760, 560))
session.on_release(Ev(760, 560))
root.update()
rx, ry, rw, rh = session.region
print('region:', session.region)

grab_x, grab_y = rx + rw // 2, ry + rh // 2
session.on_press(Ev(grab_x, grab_y))
assert session._move_from is not None, 'relocation did not begin'

steps = []
time.sleep(0.2)
root.update()
for i in range(24):
    t0 = time.perf_counter()
    session.on_drag(Ev(grab_x + i * 6, grab_y + i * 2))
    root.update()
    steps.append((time.perf_counter() - t0) * 1000)
session.on_release(Ev(grab_x + 23 * 6, grab_y + 23 * 2))
root.update()
print('post-transfer:', session.region)
assert session.region != (rx, ry, rw, rh), 'region has not moved'

ordered = sorted(steps)
median = ordered[len(ordered) // 2]
p90 = ordered[int(len(ordered) * 0.9)]
print('step-step:', len(steps))
print('step-time, MS: min %.2f, median %.2f, mean %.2f, p90 %.2f, max %.2f'
      % (min(steps), median, sum(steps) / len(steps), p90, max(steps)))
print('steps longer than 16 ms:', sum(1 for s in steps if s > 16))

bad = []
black = []
session.on_press(Ev(grab_x, grab_y))
for i in range(24):
    session.on_drag(Ev(grab_x + i * 6, grab_y + i * 2))
    root.update()

    x, y, w, h = session.region
    shot = grab_region(cap, (x, y, w, h), session.surface, virtual[:2])
    arr = np.asarray(shot.convert("RGB")).astype(int)
    expected = background.crop((x - virtual[0], y - virtual[1],
                                x - virtual[0] + w, y - virtual[1] + h))
    exp = np.asarray(expected.convert("RGB")).astype(int)

    diff = np.abs(arr[20:-20, 20:-20] - exp[20:-20, 20:-20]).mean()

    strip = arr[:, -6:, :]
    blk = int((strip.sum(axis=2) < 40).sum())
    if diff > 0.5 or blk > strip.shape[0] * 2:
        bad.append((i, round(float(diff), 2), blk))
    black.append(blk)

    if i == 23:
        full = np.asarray(grab_widget(session.surface).convert("RGB")).astype(int)
        sx, sy = x - virtual[0] + w + 8, y - virtual[1] + h // 2
        right = full[sy, sx] if 0 <= sy < full.shape[0] and 0 <= sx < full.shape[1] else None
        if right is not None:
            print('pixel to the right:', right.tolist(),
                  'baseline:', exp[min(h - 1, h // 2), min(w - 1, w - 8)].tolist())

    if i in (0, 12, 23):
        shot.save(out / f"drag_step_{i:02d}.png")
session.on_release(Ev(grab_x + 23 * 6, grab_y + 23 * 2))
root.update()

print('steps with divergence/black stripe:', len(bad), bad[:5])
print('maximum black pixels at the right edge:', max(black))
assert not bad, 'there are pictures with discrepancies or a black stripe'
assert median < 16, f"the median is too long: {median:.1f} ms"
assert p90 < 25, f"p90 frame too long: {p90:.1f} ms"

grab_widget(session.surface).save(out / "resize_handles_ui.png")
print('interface-shot:', out / "resize_handles_ui.png")
session.close()
root.destroy()
print('Status: Drag smooth, no black stripe ✓')
