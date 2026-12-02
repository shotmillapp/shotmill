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
sys.path.insert(0, str(ROOT / "app"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import tkinter as tk

from core.capture import ScreenCapture
from core.drawing_overlay import DrawingSession
from core.strokes import StrokeStore
from screen import make_pattern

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
print('region:', session.region, ' canvas:', session.canvas.winfo_width(),
      "x", session.canvas.winfo_height())


def run(label, steps=24, dx=6, dy=2):
    session.on_press(Ev(rx + rw // 2, ry + rh // 2))
    drag, upd = [], []
    time.sleep(0.15)
    root.update()
    for i in range(steps):
        t0 = time.perf_counter()
        session.on_drag(Ev(rx + rw // 2 + i * dx, ry + rh // 2 + i * dy))
        t1 = time.perf_counter()
        root.update()
        t2 = time.perf_counter()
        drag.append((t1 - t0) * 1000)
        upd.append((t2 - t1) * 1000)
    session.on_release(Ev(rx + rw // 2 + (steps - 1) * dx,
                          ry + rh // 2 + (steps - 1) * dy))
    root.update()
    total = [d + u for d, u in zip(drag, upd)]
    print('%-30s drag %.2f | update %.2f | min %.2f medium %.2f max %.2f'
          % (label, sum(drag) / len(drag), sum(upd) / len(upd),
             min(total), sum(total) / len(total), max(total)))
    return total

run('flowchart')

t0 = time.perf_counter()
dim = background.point(lambda v: int(v * 0.5))
print('substrate): %.1f ms' % ((time.perf_counter() - t0) * 1000))

session.close()
root.destroy()
